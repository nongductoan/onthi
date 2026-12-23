"""Chuyển các file đề .docx và .pdf thành assets/data.js.

Quy ước trong file Word: phương án / mệnh đề IN ĐẬM là đáp án đúng.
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
PDF_FILE, PDF_SUBJ = "Đề cương GDKT và PL 12 đã tô đáp án.pdf", "ktpl"
EXPECTED = {("ktpl", "mc"): 60, ("ktpl", "tf"): 15, ("anh", "mc"): 61, ("dia", "mc"): 68, ("dia", "tf"): 11, ("su", "mc"): 60, ("su", "tf"): 15}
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


def main():
    groups, qs = {}, []
    for f in FILES:
        qs += parse(*f, groups)
    qs += parse_pdf()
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
