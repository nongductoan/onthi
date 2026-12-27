"""Chuyển các file đề .docx và .pdf thành assets/data.js.

Quy ước trong file Word: phương án / mệnh đề IN ĐẬM là đáp án đúng.
File Sinh học còn giữ hình (assets/sinh), chỉ số trên/dưới và gạch chân.
Trong file PDF: phương án TÔ VÀNG là đúng; câu đúng/sai có chữ Đ hoặc S ở lề trái
(dấu * đi kèm được giữ lại để nhắc người học kiểm tra lại đáp án).
Cách dùng:  python -m pip install python-docx pymupdf
            python tools/build_data.py
"""
import html, json, re, sys
from pathlib import Path
import docx
import pymupdf
from docx.table import Table
from docx.text.paragraph import Paragraph

ROOT = Path(__file__).resolve().parent.parent
FILES = [
    ("Anh12_1_TrongAm_PhatAm.docx", "anh", "mc"),
    ("Anh12_2_ConLai.docx", "anh", "mc"),
    ("Dia12_HKI_TracNghiem.docx", "dia", "mc"),
    ("Dia12_HKI_DungSai.docx", "dia", "tf"),
    ("Su12_HKI_TracNghiem.docx", "su", "mc"),
    ("Su12_HKI_DungSai.docx", "su", "tf"),
]
SINH_FILE = "TN_s12_hs_dap_an.docx"
PDF_FILE, PDF_SUBJ = "Đề cương GDKT và PL 12 đã tô đáp án.pdf", "ktpl"
EXPECTED = {("sinh", "mc"): 54, ("ktpl", "mc"): 60, ("ktpl", "tf"): 15, ("anh", "mc"): 61, ("dia", "mc"): 68, ("dia", "tf"): 11, ("su", "mc"): 60, ("su", "tf"): 15}
# Đáp án sửa tay, thay cho đáp án đánh dấu trong file đề.
FIXES = {"su-tf-6": [False, False, True, False]}
QSTART = re.compile(r"^\s*(?:Câu|Question)\s*(\d+)\s*[.:;]?\s*(?:\(?\s*(NB|TH|VDC|VD)\s*\)?)?\s*[.:;]?\s*")


def chars(p):
    """Danh sách (ký tự, đậm, nghiêng, gạch chân); gộp khoảng trắng thừa."""
    out = []
    for r in p._p.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}r"):
        from docx.text.run import Run
        run = Run(r, p)
        for c in run.text:
            if c in "\n\xa0":
                c = " "
            out.append((c, bool(run.bold), bool(run.italic), bool(run.underline)))
    return out


def text(cs):
    return "".join(c[0] for c in cs)


def clean(cs):
    res = []
    for c in cs:
        if c[0].isspace():
            if res and res[-1][0] != " ":
                res.append((" ",) + c[1:])
        else:
            res.append(c)
    while res and res[-1][0] == " ":
        res.pop()
    return res


def is_bold(cs):
    letters = [c for c in cs if c[0].isalnum()]
    return bool(letters) and sum(c[1] for c in letters) / len(letters) > 0.6


def markup(cs, bold=True, italic=True, underline=False):
    cs = clean(cs)
    b = [c[1] for c in cs]
    if bold:  # nới in đậm ra trọn từ ("khôn|g")
        i = 0
        while i < len(cs):
            if cs[i][0] == " ":
                i += 1
                continue
            j = i
            while j < len(cs) and cs[j][0] != " ":
                j += 1
            v = sum(b[i:j]) * 2 > j - i
            b[i:j] = [v] * (j - i)
            i = j
        for i in range(1, len(cs) - 1):
            if cs[i][0] == " ":
                b[i] = b[i - 1] and b[i + 1]
    out, cur = "", ()
    for k, c in enumerate(cs):
        want = tuple(t for t, on in (("strong", bold and b[k]), ("em", italic and c[2]), ("u", underline and c[3])) if on)
        if c[0] == " " and not (underline and c[3]):
            want = cur if set(cur) <= {"strong", "em"} else ()
        if want != cur:
            out += "".join(f"</{t}>" for t in reversed(cur)) + "".join(f"<{t}>" for t in want)
            cur = want
        out += html.escape(c[0], quote=False)
    out += "".join(f"</{t}>" for t in reversed(cur))
    return out.replace("25oC", "25°C")


def table_html(t):
    rows = []
    for r in t.rows:
        rows.append([[" ".join(x.text.split()) for x in c.paragraphs if x.text.strip()] for c in r.cells])
    esc = lambda ps: "<br>".join(html.escape(p, quote=False) for p in ps)
    if len(rows) == 1 and len(rows[0]) == 1:
        return "".join(f"<p>{html.escape(p, quote=False)}</p>" for p in rows[0][0])
    if len(rows[0]) == 2 and rows[0][0] and rows[0][0][0].endswith(":"):
        return '<dl class="talk">' + "".join(f"<dt>{esc(a)}</dt><dd>{esc(b)}</dd>" for a, b in rows) + "</dl>"
    h = "".join(f'<th scope="col">{esc(c)}</th>' for c in rows[0])
    body = "".join("<tr>" + "".join(f"<td>{esc(c)}</td>" for c in r) + "</tr>" for r in rows[1:])
    return f'<div class="tbl"><table><thead><tr>{h}</tr></thead><tbody>{body}</tbody></table></div>'


def split_options(cs, start):
    """Tách một dòng thành các phương án, lần lượt theo chữ cái kế tiếp."""
    s, pos, marks = text(cs), 0, []
    for k in range(start, 4):
        m = re.compile(rf"(?<![^\W\d_]){'ABCD'[k]}\s*\.").search(s, pos)
        if not m or (not marks and s[: m.start()].strip()):
            break
        marks.append((m.start(), m.end()))
        pos = m.end()
    return [cs[e: marks[i + 1][0] if i + 1 < len(marks) else len(cs)] for i, (_, e) in enumerate(marks)]


def parse(name, subj, kind, groups):
    qs, cur = [], None
    topic = instr = ""
    group, pending = None, None
    for el in docx.Document(ROOT / name).element.body:
        if el.tag.endswith("}tbl"):
            t = table_html(Table(el, None))
            if subj == "anh":
                if pending is None:
                    pending = []
                pending.append(t)
                group = f"g{len(groups) + 1}"
                groups[group] = "".join(pending)
                pending = None
            else:
                cur["ctx"].append(t)
            continue
        if not el.tag.endswith("}p"):
            continue
        cs = chars(Paragraph(el, None))
        s = text(cs)
        if not s.strip():
            continue
        m = QSTART.match(s)
        if m:
            cur = {"id": f"{subj}-{kind}-{m[1]}", "n": int(m[1]), "s": subj, "t": kind, "ctx": []}
            if m[2]:
                cur["lv"] = m[2]
            if topic:
                cur["tp"] = topic
            if instr and kind == "mc":
                cur["in"] = instr
            if group:
                cur["g"] = group
            cur["_o"] = []
            qs.append(cur)
            rest = cs[m.end():]
            cur["q"] = markup(rest, bold=not is_bold(rest), underline=subj == "anh")
            continue
        if subj == "anh":
            h = re.match(r"^\s*[IVX]+\.\s*(.+)", s)
            if h:
                topic, instr, group, pending = h[1].strip(), "", None, None
                continue
            if re.match(r"\s*(Mark the letter|Read the following)", s):
                instr, group, cur = " ".join(s.split()), None, None
                continue
            if s.startswith("Conversation "):
                pending = [f"<p>{markup(cs)}</p>"]
                continue
        if cur is None:
            continue
        if kind == "mc":
            opts = split_options(cs, len(cur["_o"]))
            if opts:
                cur["_o"] += opts
            elif cur["_o"]:
                raise SystemExit(f"{cur['id']}: dòng lạ sau phương án: {s!r}")
            else:
                cur["ctx"].append(f"<p>{markup(cs, underline=subj == 'anh')}</p>")
        else:
            k = len(cur["_o"])
            mm = re.match(rf"\s*{'abcd'[k]}\s*\)", s) if k < 4 else None
            if mm:
                cur["_o"].append(cs[mm.end():])
            elif k:  # dòng nối tiếp của mệnh đề trước
                cur["_o"][-1] += [(" ", False, False, False)] + cs
            else:
                cur["ctx"].append(f"<p>{markup(cs)}</p>")
    for q in qs:
        opts = q.pop("_o")
        assert len(opts) == 4, f"{q['id']}: {len(opts)} phương án"
        good = [is_bold(o) for o in opts]
        q["o"] = [markup(o, bold=False, italic=False, underline=q.get("tp", "").startswith("PHÁT ÂM")) for o in opts]
        assert all(q["o"]), f"{q['id']}: phương án rỗng"
        if kind == "mc":
            assert sum(good) == 1, f"{q['id']}: {sum(good)} đáp án đúng"
            q["a"] = good.index(True)
        else:
            q["a"] = good
        if q["ctx"] and q["q"].startswith("Cho bảng dữ liệu sau về"):  # câu dẫn bị ngắt dòng trong Word
            q["q"] += " " + q["ctx"].pop(0)[3:-4]
        if kind == "mc" and q["ctx"] and q["q"].endswith(":"):  # câu hỏi thật nằm sau bảng số liệu
            lead, q["q"] = q["q"], q["ctx"].pop()[3:-4]
            q["ctx"].insert(0, f"<p>{lead}</p>")
        q["ctx"] = "".join(q["ctx"])
        if not q["ctx"]:
            del q["ctx"]
    return qs


def pdf_lines(page):
    """Các dòng của trang: (y, [(ký tự, đậm, False, False, được tô)]), và dấu Đ/S ở lề [(y, dấu)]."""
    hl = [a.rect for a in page.annots() if a.type[1] == "Highlight"]
    seen, items, marks = {}, [], []
    for b in page.get_text("rawdict")["blocks"]:
        for ln in b.get("lines", []):
            for sp in ln["spans"]:
                txt = "".join(c["c"] for c in sp["chars"]).strip()
                if sp["bbox"][0] < 60:
                    if txt:
                        marks.append((sp["origin"][1], txt))
                    continue
                for c in sp["chars"]:
                    x, y = c["origin"]
                    # Phần tô vàng được vẽ chồng chữ lần nữa: bỏ ký tự trùng vị trí.
                    if y < 66 or any(abs(x - u) < 1 and abs(y - v) < 1.5 for u, v in seen.get(c["c"], ())):
                        continue
                    seen.setdefault(c["c"], []).append((x, y))
                    mid = pymupdf.Point((c["bbox"][0] + c["bbox"][2]) / 2, y - 3)
                    items.append((y, x, (c["c"], bool(sp["flags"] & 16), False, False, any(mid in h for h in hl))))
    lines = []
    for y, x, c in sorted(items, key=lambda i: i[0]):
        if not lines or y - lines[-1][0] > 4:
            lines.append((y, []))
        lines[-1][1].append((x, c))
    return [(y, [c for _, c in sorted(l, key=lambda i: i[0])]) for y, l in lines], marks


def parse_pdf():
    qs, cur, kind, used = [], None, "mc", 0
    space = (" ", False, False, False, False)
    lit = lambda cs: (lambda v: sum(v) / len(v) if v else 0)([c[4] for c in cs if c[0].isalnum()])
    total = 0
    for page in pymupdf.open(ROOT / PDF_FILE):
        lines, marks = pdf_lines(page)
        total += len(marks)
        for y, cs in lines:
            s = text(cs).strip()
            if not s:
                continue
            if s.startswith("PHẦN"):
                if s.startswith("PHẦN III"):
                    break
                kind, cur = ("tf" if s.startswith("PHẦN II") else "mc"), None
                continue
            m = QSTART.match(text(cs))
            if m:
                cur = {"id": f"{PDF_SUBJ}-{kind}-{m[1]}", "n": int(m[1]), "s": PDF_SUBJ, "t": kind,
                       "_q": cs[m.end():], "_c": [], "_o": [], "_m": []}
                qs.append(cur)
                continue
            if cur is None:
                continue
            if kind == "mc":
                opts = split_options(cs, len(cur["_o"]))
                if opts:
                    cur["_o"] += opts
                else:
                    (cur["_o"][-1] if cur["_o"] else cur["_q"]).extend([space] + cs)
                continue
            mark = [t for v, t in marks if abs(v - y) < 5]
            if mark:
                lab = re.match(r"\s*[abcd]\s*\)", text(cs))
                assert lab, f"{cur['id']}: dấu {mark} không nằm cạnh mệnh đề: {s!r}"
                cur["_o"].append(cs[lab.end():])
                cur["_m"].append(mark[0])
                used += 1
            elif cur["_o"]:
                cur["_o"][-1].extend([space] + cs)
            else:
                cur["_c"].extend([space] + cs)
    assert used == total, f"PDF: dùng {used}/{total} dấu Đ/S"
    for q in qs:
        opts, marks = q.pop("_o"), q.pop("_m")
        stem, ctx = q.pop("_q"), q.pop("_c")
        q["q"] = markup(stem, bold=not is_bold(stem))
        if ctx:
            q["ctx"] = f"<p>{markup(ctx, bold=False)}</p>"
        assert len(opts) == 4, f"{q['id']}: {len(opts)} phương án"
        q["o"] = [markup(o, bold=False) for o in opts]
        assert all(q["o"]) and q["q"], f"{q['id']}: nội dung rỗng"
        shares = [lit(o) for o in opts]
        assert all(v < .1 or v > .9 for v in shares), f"{q['id']}: vùng tô không rõ {shares}"
        good = [v > .9 for v in shares]
        if q["t"] == "mc":
            assert sum(good) == 1, f"{q['id']}: {sum(good)} đáp án được tô"
            q["a"] = good.index(True)
        else:
            assert good == [m[0] == "Đ" for m in marks], f"{q['id']}: dấu Đ/S lệch với vùng tô"
            q["a"] = good
            if any("*" in m for m in marks):
                q["u"] = [i for i, m in enumerate(marks) if "*" in m]
    return qs


# Kiểu gen dạng phân số là ảnh trong Word: gõ lại thành chữ cho nét.
SINH_FRAC = {28: ("AB", "ab"), 29: ("Ab", "aB"), 30: ("Ab", "aB")}
SINH_ALT = {35: "Cặp nhiễm sắc thể tương đồng mang gene P a B và P a b", 36: "Đoạn d e f tạo vòng rồi tách khỏi nhiễm sắc thể",
            37: "Nhiễm sắc thể A B C D E F G H thành A D C B E F G H", 39: "Bộ nhiễm sắc thể có 22 cặp thường, hai chiếc X và một chiếc Y",
            40: "Ghi chú: hình vuông là nam, hình tròn là nữ; màu trắng là tóc xoăn, màu đen là tóc thẳng",
            47: "Biểu đồ tần số allele B: quần thể 1 là 0,3; quần thể 2 là 0,5; quần thể 3 là 0,6; quần thể 4 là 0,2",
            48: "Biểu đồ tròn: AA 12%, Aa 36%, aa 52%", 54: "Biểu đồ tỉ lệ AA : Aa : aa. P 7:2:1; F1 16:8:1; F2 3:4:3; F3 4:4:1"}
SINH_PED = ["bố và mẹ tóc xoăn, con trai tóc thẳng, con gái tóc xoăn", "bố và mẹ tóc xoăn, con trai tóc xoăn, con gái tóc thẳng",
            "bố tóc xoăn, mẹ tóc thẳng, con trai tóc xoăn, con gái tóc thẳng", "bố tóc thẳng, mẹ tóc xoăn, con trai tóc thẳng, con gái tóc xoăn"]
SINH_TOPICS = [(16, "Quy luật Mendel và mở rộng"), (26, "Di truyền giới tính"), (30, "Liên kết gene và hoán vị gene"), (34, "Đột biến nhiễm sắc thể"),
               (35, "Liên kết gene và hoán vị gene"), (37, "Đột biến nhiễm sắc thể"), (40, "Di truyền học người"), (45, "Di truyền ngoài nhân"), (54, "Di truyền quần thể")]
# Câu 28 trong file có A trùng B và C trùng D: sửa B, D để chỉ còn một đáp án đúng.
SINH_OPTS = {(28, 1): "<u>AB</u> và <u>ab</u>", (28, 3): "<u>Ab</u> và <u>ab</u>"}


def rich(cs):
    """HTML giữ in đậm, nghiêng, gạch chân, chỉ số trên/dưới; '\ufffc' là ảnh."""
    out, cur = "", ()
    for c, b, i, u, v, _ in clean(cs):
        want = tuple(t for t in cur if t in ("strong", "em")) if c == " " else tuple(t for t, on in (("strong", b), ("em", i), ("u", u), (v, v)) if on)
        if want != cur:
            out += "".join(f"</{t}>" for t in reversed(cur)) + "".join(f"<{t}>" for t in want)
            cur = want
        out += html.escape(c, quote=False)
    return out + "".join(f"</{t}>" for t in reversed(cur))


def parse_sinh():
    from docx.text.run import Run
    doc, W = docx.Document(ROOT / SINH_FILE), "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    qs, cur = [], None
    for p in doc.paragraphs:
        cs = []
        for r in p._p.iter(W + "r"):
            run = Run(r, p)
            fmt = (bool(run.bold), bool(run.italic), bool(run.underline), "sup" if run.font.superscript else "sub" if run.font.subscript else "")
            cs += [(" " if c in "\n\t\xa0" else c.replace("Χ", "X")) and ((" " if c in "\n\t\xa0" else c.replace("Χ", "X")),) + fmt + (None,) for c in run.text]
            for e in r.iter("{http://schemas.openxmlformats.org/drawingml/2006/main}blip"):
                rid = e.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed")
                cs.append(("\ufffc", False, False, False, "", doc.part.related_parts[rid].blob))
        lead = []
        while cs and (cs[0][0].isspace() or cs[0][5]):  # ảnh neo ở đầu dòng "Câu ..."
            lead += [c for c in cs[:1] if c[5]]
            cs = cs[1:]
        s = text(cs)
        m = QSTART.match(s)
        if m:
            cur = {"id": f"sinh-mc-{m[1]}", "n": int(m[1]), "s": "sinh", "t": "mc", "tp": next(t for n, t in SINH_TOPICS if int(m[1]) <= n), "_q": [cs[m.end():]], "_o": []}
            cur["_q"] += [lead] if lead else []
            qs.append(cur)
            continue
        if cur is None or not (s.strip() or lead):
            continue
        if cur["n"] == 10:  # đề ghi nhầm phương án C thành D
            k = s.index(" D. ") + 1
            cs[k] = ("C",) + cs[k][1:]
        opts = split_options(cs, len(cur["_o"]))
        if opts:
            cur["_o"] += opts
        elif s.strip() != "Hình 1":
            assert not cur["_o"], f"{cur['id']}: dòng lạ sau phương án: {s!r}"
            cur["_q"].append(lead + cs)
    fig = ROOT / "assets" / "sinh"
    fig.mkdir(exist_ok=True)

    def img(blob, name, alt, scale):
        px = pymupdf.Pixmap(blob)
        if px.alpha:  # mép phải của ảnh PNG trong suốt, bỏ đi để không thành vệt đen
            px = pymupdf.Pixmap(px, px.width, px.height, pymupdf.IRect(0, 0, px.width - 3, px.height))
        if px.alpha or px.colorspace.n != 3:
            px = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.Pixmap(px, 0) if px.alpha else px)
        (fig / f"{name}.jpg").write_bytes(blob if blob[:2] == b"\xff\xd8" else px.tobytes("jpeg", jpg_quality=90))
        w = min(round(px.width * scale), 640)
        return f'<img class="fig" src="assets/sinh/{name}.jpg" width="{w}" height="{round(px.height * w / px.width)}" alt="{alt}">'

    for q in qs:
        n, parts, opts = q["n"], q.pop("_q"), q.pop("_o")
        assert len(opts) == 4, f"{q['id']}: {len(opts)} phương án"
        lines = []
        for part in parts:
            h = rich(part)
            for c in (c for c in part if c[5]):
                a, b = SINH_FRAC.get(n, ("", ""))
                h = h.replace("\ufffc", f' <span class="frac"><span>{a}</span><span>{b}</span></span> ' if a else img(c[5], f"cau-{n}", SINH_ALT[n], 1 if n != 40 else 1.2), 1)
            lines.append(h.strip())
        q["q"] = re.sub(r"  +", " ", "<br>".join(lines)).replace("<br><img", "<img").replace('"><br>', '">')
        good = [is_bold(o) for o in opts]
        q["o"] = []
        for k, o in enumerate(opts):
            pic = next((c[5] for c in o if c[5]), None)
            q["o"].append(img(pic, f"cau-{n}{'abcd'[k]}", "Phả hệ: " + SINH_PED[k], 1.3) if pic else SINH_OPTS.get((n, k)) or rich([(c[0], False) + c[2:] for c in o]))
        if n == 40:  # đáp án là ảnh nên file đánh dấu bằng chữ cái màu đỏ
            good = [x.font.color is not None and str(x.font.color.rgb) == "FF0000" for p in doc.paragraphs if p.text.startswith("A. ") and p._p.xpath(".//a:blip") for x in p.runs if x.text.strip(" .\t")]
        assert sum(good) == 1 and len(good) == 4, f"{q['id']}: đáp án {good}"
        assert all(q["o"]) and len(set(q["o"])) == 4, f"{q['id']}: phương án rỗng hoặc trùng {q['o']}"
        q["a"] = good.index(True)
    return qs


def main():
    groups, qs = {}, []
    for f in FILES:
        qs += parse(*f, groups)
    qs += parse_pdf()
    qs += parse_sinh()
    ids = {q["id"]: q for q in qs}
    for i, a in FIXES.items():
        ids[i]["a"] = a
    for (s, t), n in EXPECTED.items():
        nums = [q["n"] for q in qs if q["s"] == s and q["t"] == t]
        skip = {6} if (s, t) == ("ktpl", "tf") else set()  # đề gốc không có câu 6
        assert nums == [i for i in range(1, n + 1) if i not in skip], f"{s}/{t}: số câu không liên tục {nums}"
    out = json.dumps({"groups": groups, "questions": qs}, ensure_ascii=False, separators=(",", ":"))
    (ROOT / "assets" / "data.js").write_text(f"window.ONTHI={out};\n", encoding="utf-8")
    print(len(qs), "câu,", len(groups), "đoạn dùng chung")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
