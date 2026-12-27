(() => {
'use strict';
const { groups, questions } = window.ONTHI;
const byId = new Map(questions.map(q => [q.id, q]));
const ic = d => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${d}</svg>`;
const ARROW = ic('<path d="M5 12h14M13 6l6 6-6 6"/>'), BACK = ic('<path d="M19 12H5M11 6l-6 6 6 6"/>');
const SUBJECTS = {
  anh: { name: 'Tiếng Anh', desc: 'Phát âm, từ vựng, ngữ pháp, hội thoại, đọc hiểu', exam: { mc: 40, tf: 0, min: 50 },
    icon: ic('<path d="M4 5h16v11H11l-5 4v-4H4z"/><path d="M8 9h8M8 12h5"/>') },
  dia: { name: 'Địa lí', desc: 'Tự nhiên, dân cư, nông nghiệp và công nghiệp', exam: { mc: 24, tf: 4, min: 50 },
    icon: ic('<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/>') },
  su: { name: 'Lịch sử', desc: 'Kháng chiến, bảo vệ Tổ quốc, công cuộc Đổi mới', exam: { mc: 24, tf: 4, min: 50 },
    icon: ic('<path d="M3 9l9-5 9 5zM5 9v9M10 9v9M14 9v9M19 9v9M3 20h18"/>') },
  ktpl: { name: 'Kinh tế và Pháp luật', desc: 'Hội nhập, bảo hiểm, an sinh xã hội, kinh doanh, thu chi gia đình', exam: { mc: 24, tf: 4, min: 50 },
    icon: ic('<path d="M12 4v16M7 20h10M5 7h14M5 7l-3 7h6zM19 7l-3 7h6z"/>') },
  sinh: { name: 'Sinh học', desc: 'Quy luật di truyền, đột biến, di truyền người và quần thể', exam: { mc: 40, tf: 0, min: 50 },
    icon: ic('<path d="M7 3c0 9 10 9 10 18M17 3c0 9-10 9-10 18M8 6h8M8 18h8M10 9.5h4M10 14.5h4"/>') },
};
const LV = { NB: 'Nhận biết', TH: 'Thông hiểu', VD: 'Vận dụng', VDC: 'Vận dụng cao' };
const TOPICS = { 'TRỌNG ÂM': 'Trọng âm', 'PHÁT ÂM': 'Phát âm', 'TỪ VỰNG': 'Từ vựng', 'CỤM ĐỘNG TỪ': 'Cụm động từ',
  'SẮP XẾP HỘI THOẠI': 'Sắp xếp hội thoại', 'NGỮ PHÁP': 'Ngữ pháp', 'ĐIỀN VÀO HỘI THOẠI': 'Điền hội thoại', 'ĐỌC HIỂU': 'Đọc hiểu' };
const topic = q => q.tp ? TOPICS[q.tp.replace(/\s*\(.*/, '')] || q.tp : '';
const TF_PTS = [0, .1, .25, .5, 1];

const $ = s => document.querySelector(s), app = $('#app');
const load = (k, d) => { try { return JSON.parse(localStorage.getItem('onthi.' + k)) ?? d; } catch { return d; } };
const save = (k, v) => { try { localStorage.setItem('onthi.' + k, JSON.stringify(v)); } catch { /* chế độ riêng tư */ } };
let state = load('state', {});        // id -> 1 đúng ở lần gần nhất, 0 sai
let history = load('history', []);
let ses = load('session', null);
if (ses && !ses.ids.every(id => byId.has(id))) ses = null;
let timer = 0;

const shuffle = a => { a = [...a]; for (let i = a.length - 1; i > 0; i--) { const j = Math.random() * (i + 1) | 0; [a[i], a[j]] = [a[j], a[i]]; } return a; };
const fmt = n => n.toLocaleString('vi-VN', { maximumFractionDigits: 2 });
const bar = p => `<div class="bar"><i style="transform:scaleX(${p})"></i></div>`;
const wrongIds = s => questions.filter(q => state[q.id] === 0 && (!s || q.s === s)).map(q => q.id);

/* ---------- Chấm điểm ---------- */
const answered = (q, a) => q.t === 'mc' ? a != null : !!a && [0, 1, 2, 3].every(i => a[i] != null);
const hits = (q, a) => q.a.filter((v, i) => a && a[i] === v).length;
const correct = (q, a) => q.t === 'mc' ? a === q.a : hits(q, a) === 4;
const points = (q, a) => q.t === 'mc' ? (a === q.a ? .25 : 0) : TF_PTS[hits(q, a)];
const maxPts = q => q.t === 'mc' ? .25 : 1;
function grade(s) {
  let got = 0, max = 0, right = 0;
  s.ids.forEach(id => { const q = byId.get(id), a = s.ans[id]; got += points(q, a); max += maxPts(q); right += correct(q, a); });
  return { score: Math.round(got / max * 1000) / 100, right, total: s.ids.length };
}
function record(q, a) { state[q.id] = +correct(q, a); save('state', state); badge(); }
function badge() { const n = wrongIds().length, b = $('#wrongCount'); b.hidden = !n; b.textContent = n; }

/* ---------- Tạo bài ---------- */
// Trộn theo cụm để các câu chung một đoạn văn luôn đứng cạnh nhau.
function pick(list, n, mix) {
  const units = [], seen = {};
  list.forEach(q => { if (q.g && seen[q.g]) seen[q.g].push(q); else { const u = [q]; if (q.g) seen[q.g] = u; units.push(u); } });
  const out = [];
  for (const u of mix ? shuffle(units) : units) { if (out.length >= n) break; out.push(...u.slice(0, n - out.length)); }
  return out;
}
function begin(ids, o) {
  const order = {};
  ids.forEach(id => { if (byId.get(id).t === 'mc') order[id] = o.mix ? shuffle([0, 1, 2, 3]) : [0, 1, 2, 3]; });
  ses = { ids, order, ans: {}, cur: 0, ...o, start: Date.now(), end: o.min ? Date.now() + o.min * 6e4 : 0, done: false };
  save('session', ses);
  go('#/lam-bai');
}
// Đề gốc có vài câu lặp lại, chỉ khác một hai chữ; một bài thi thử chỉ lấy một câu trong số đó.
function same(p, q) {
  if (p.t !== 'mc' || !p.q || p.g || p.ctx || p.a !== q.a || p.o.join('|') !== q.o.join('|')) return false;
  const w = x => new Set(x.q.toLowerCase().split(/\s+/)), A = w(p), B = w(q), both = [...A].filter(x => B.has(x)).length;
  return both / (A.size + B.size - both) > .85;
}
function beginExam(s) {
  const e = SUBJECTS[s].exam;
  const of = t => shuffle(questions.filter(q => q.s === s && q.t === t)).filter((q, i, all) => !all.slice(0, i).some(p => same(p, q)));
  begin([...pick(of('mc'), e.mc, true), ...pick(of('tf'), e.tf, true)].map(q => q.id), { s, title: `Thi thử ${SUBJECTS[s].name}`, mode: 'exam', min: e.min, mix: true });
}
function go(h) { if (location.hash === h) route(); else location.hash = h; }

/* ---------- Hiển thị câu hỏi ---------- */
function stem(q) {
  if (q.q) return q.q;
  return q.g ? `Chọn phương án phù hợp nhất cho chỗ trống (${q.n}).` : q.in;
}
function body(q, a, show, order, locked) {
  const L = 'ABCD', ctx = (q.g ? groups[q.g] : '') + (q.ctx || '');
  const c = ctx ? `<div class="ctx" tabindex="0" role="group" aria-label="Tư liệu của câu hỏi">${ctx}</div>` : '';
  // Đoạn văn / bảng số liệu đứng trước câu hỏi trắc nghiệm; câu đúng/sai có lời dẫn trước tư liệu.
  const head = q.t === 'mc' && (q.g || q.q) ? `${c}<p class="q">${stem(q)}</p>` : `<p class="q">${stem(q)}</p>${c}`;
  if (q.t === 'mc') return head + `<div class="opts">${(order || [0, 1, 2, 3]).map((o, i) => {
    const good = o === q.a, mine = a === o;
    const cls = show ? (good ? 'ok' : mine ? 'no' : '') : mine ? 'sel' : '';
    const v = show ? (good ? (mine ? 'Bạn chọn đúng' : 'Đáp án đúng') : mine ? 'Bạn chọn' : '') : '';
    return `<button class="opt ${cls}" data-o="${o}" ${locked ? 'disabled' : `aria-pressed="${mine}"`}><span class="k">${L[i]}</span><span class="tx">${q.o[o]}</span>${v ? `<em class="v">${v}</em>` : ''}</button>`;
  }).join('')}</div>`;
  return head + `<div class="opts">${q.o.map((t, i) => {
    const m = a ? a[i] : null, sh = show === 'each' ? m != null : show;
    const ok = m === q.a[i];
    const b = (val, lb) => `<button data-i="${i}" data-v="${+val}" class="${m === val ? (sh ? (ok ? 'ok' : 'no') : 'sel') : ''}" ${locked || sh ? 'disabled' : `aria-pressed="${m === val}"`} aria-label="Ý ${'abcd'[i]}: ${lb}">${lb}</button>`;
    return `<div class="st ${sh ? (ok ? 'ok' : 'no') : ''}"><p><b>${'abcd'[i]})</b> ${t}${sh ? `<span class="v">${ok ? 'Chính xác' : m == null ? 'Chưa trả lời' : 'Chưa đúng'} – đáp án: ${q.a[i] ? 'Đúng' : 'Sai'}</span>${q.u?.includes(i) ? '<span class="warn">Đề gốc đánh dấu * ở ý này, nên hỏi lại thầy cô.</span>' : ''}` : ''}</p><div class="ds">${b(true, 'Đúng')}${b(false, 'Sai')}</div></div>`;
  }).join('')}</div>`;
}
const tags = (q, n) => `<div class="tags"><span>Câu ${n}</span><span class="m">${q.t === 'mc' ? 'Trắc nghiệm' : 'Đúng / Sai'}</span>${topic(q) ? `<span class="m">${topic(q)}</span>` : ''}${q.lv ? `<span class="m">${LV[q.lv]}</span>` : ''}</div>`;

/* ---------- Trang ---------- */
let warmQ = null, warmA = null;
function warm(next) {
  if (next || !warmQ) {
    const pool = questions.filter(q => q.t === 'mc' && q.q && !q.g && !q.ctx && q !== warmQ && q.o.join('').length < 150);
    warmQ = pool[Math.random() * pool.length | 0]; warmA = null;
  }
  return `<header><span>Khởi động: ${SUBJECTS[warmQ.s].name}</span><button class="link" id="warmNext">Câu khác</button></header>${body(warmQ, warmA, warmA != null, null, warmA != null)}`;
}
function home() {
  const active = ses && !ses.done;
  app.innerHTML = `
  ${active ? `<section class="card resume"><div><strong>Bạn đang làm dở: ${ses.title}</strong><br><span class="mute">Đã trả lời ${count(ses)}/${ses.ids.length} câu</span></div><a class="btn" href="#/lam-bai">Làm tiếp</a></section>` : ''}
  <section class="hero"><div><h1>Ôn cuối kì lớp 12, <mark>biết ngay đúng sai</mark></h1>
    <p class="lead">${questions.length} câu trắc nghiệm và đúng/sai môn Anh, Địa, Sử, Sinh, Kinh tế và Pháp luật. Câu nào sai được lưu lại để bạn ôn đến khi làm đúng.</p>
    <a class="btn" href="#mon" id="toSub">Chọn môn để ôn ${ARROW}</a></div>
    <div class="card warm" id="warm">${warm()}</div></section>
  <section id="mon"><h2 class="sec">Chọn môn</h2><div class="subs">${Object.entries(SUBJECTS).map(([k, s]) => {
    const all = questions.filter(q => q.s === k), ok = all.filter(q => state[q.id] === 1).length, tf = all.filter(q => q.t === 'tf').length;
    return `<a class="card sub ${k}" href="#/mon/${k}"><span class="ic">${s.icon}</span><h3>${s.name}</h3><p>${s.desc}</p>${bar(ok / all.length)}<small>Đã làm đúng ${ok}/${all.length} câu (${all.length - tf} trắc nghiệm${tf ? `, ${tf} đúng/sai` : ''})</small><span class="go">Vào ôn ${ARROW}</span></a>`;
  }).join('')}</div></section>`;
  $('#toSub').onclick = e => { e.preventDefault(); $('#mon').scrollIntoView(); $('#mon a').focus({ preventScroll: true }); };
  const box = $('#warm');
  box.onclick = e => {
    if (e.target.closest('#warmNext')) { box.innerHTML = warm(true); $('#warmNext').focus(); return; }
    const o = e.target.closest('[data-o]');
    if (o && warmA == null) { warmA = +o.dataset.o; box.innerHTML = warm(); say(warmA === warmQ.a ? 'Chính xác' : 'Chưa đúng'); $('#warmNext').focus({ preventScroll: true }); }
  };
}
const chip = (name, v, lb, on, type = 'radio') => `<label class="chip"><input type="${type}" name="${name}" value="${v}" ${on ? 'checked' : ''}><span>${lb}</span></label>`;
function setup(k) {
  const s = SUBJECTS[k]; if (!s) return go('#/');
  const all = questions.filter(q => q.s === k), tf = all.some(q => q.t === 'tf'), tps = [...new Set(all.map(topic).filter(Boolean))];
  app.innerHTML = `<div class="setup ${k}"><a class="back" href="#/">${BACK} Tất cả môn</a><h1>${s.name}</h1>
  <section class="card exam"><div><h2>Thi thử có bấm giờ</h2><p>${s.exam.mc} câu trắc nghiệm${s.exam.tf ? `, ${s.exam.tf} câu đúng/sai` : ''}, ${s.exam.min} phút, thang điểm 10</p></div><button class="btn" id="exam">Vào thi thử</button></section>
  <form class="card form"><h2>Tự luyện theo ý bạn</h2>
    ${tf ? `<fieldset><legend>Dạng câu</legend><div class="chips">${chip('t', 'all', 'Cả hai', true)}${chip('t', 'mc', 'Trắc nghiệm')}${chip('t', 'tf', 'Đúng / Sai')}</div></fieldset>` : ''}
    ${tps.length ? `<fieldset><legend>Chủ đề (không chọn nghĩa là lấy tất cả)</legend><div class="chips">${tps.map(t => chip('tp', t, t, false, 'checkbox')).join('')}</div></fieldset>` : ''}
    <fieldset><legend>Số câu</legend><div class="chips">${chip('n', 10, '10', true)}${chip('n', 20, '20')}${chip('n', 40, '40')}${chip('n', 999, 'Tất cả')}</div></fieldset>
    <fieldset><legend>Xem đáp án</legend><div class="chips">${chip('m', 'learn', 'Ngay sau mỗi câu', true)}${chip('m', 'test', 'Sau khi nộp bài')}</div></fieldset>
    <fieldset><legend>Thứ tự</legend><div class="chips">${chip('x', 1, 'Trộn câu và đáp án', true)}${chip('x', 0, 'Theo đề gốc')}</div></fieldset>
    <div class="row"><button class="btn start">Bắt đầu</button><span class="mute" id="avail" aria-live="polite"></span></div></form></div>`;
  const f = $('form'), get = () => {
    const d = new FormData(f), t = d.get('t') || 'all', tp = d.getAll('tp');
    const list = all.filter(q => (t === 'all' || q.t === t) && (!tp.length || tp.includes(topic(q))));
    return { d, list, n: Math.min(+d.get('n'), list.length) };
  };
  const upd = () => { $('#avail').textContent = `Bài gồm ${get().n} câu`; };
  f.onchange = upd; upd();
  f.onsubmit = async e => {
    e.preventDefault(); if (!await mayReplace()) return;
    const { d, list, n } = get(), mix = d.get('x') === '1';
    begin(pick(list, n, mix).map(q => q.id), { s: k, title: `Luyện ${s.name}`, mode: d.get('m'), mix, min: 0 });
  };
  $('#exam').onclick = async () => { if (await mayReplace()) beginExam(k); };
}
const mayReplace = async () => !ses || ses.done || !count(ses) || ask('Bỏ bài đang làm dở?', `Bài “${ses.title}” chưa nộp sẽ bị thay bằng bài mới.`, 'Làm bài mới', 'Giữ bài cũ');
const count = s => s.ids.filter(id => answered(byId.get(id), s.ans[id])).length;

function quiz() {
  if (!ses) return go('#/'); if (ses.done) return go('#/ket-qua');
  const learn = ses.mode === 'learn';
  app.innerHTML = `<div class="quiz ${ses.s}"><div class="qhead"><h1>${ses.title}</h1><div id="pb">${bar(0)}</div>${ses.end ? '<span class="time" id="time" role="timer"></span>' : ''}</div>
  <section><div class="card qcard" id="qc"></div><div class="qnav"><button class="btn ghost" id="prev">${BACK} Câu trước</button><button class="btn" id="next"></button></div></section>
  <aside class="card side"><h2 id="cnt"></h2><div class="pal" id="pal"></div><button class="btn ghost" id="sub">Nộp bài</button><p class="keys">Phím tắt: ← → chuyển câu${ses.ids.some(id => byId.get(id).t === 'mc') ? ', A B C D chọn đáp án' : ''}</p></aside></div>`;
  $('#pb').className = 'bar'; $('#pb').innerHTML = '<i></i>';
  const draw = () => {
    const id = ses.ids[ses.cur], q = byId.get(id), a = ses.ans[id], n = count(ses), last = ses.cur === ses.ids.length - 1;
    const show = learn && (q.t === 'tf' ? 'each' : a != null);
    $('#qc').innerHTML = tags(q, ses.cur + 1) + body(q, a, show, ses.order[id], learn && answered(q, a));
    $('#pb i').style.transform = `scaleX(${n / ses.ids.length})`;
    $('#cnt').textContent = `Đã làm ${n}/${ses.ids.length} câu`;
    $('#prev').disabled = !ses.cur;
    $('#next').innerHTML = last ? 'Nộp bài' : `Câu tiếp ${ARROW}`;
    $('#sub').hidden = last;
    $('#pal').innerHTML = ses.ids.map((x, i) => {
      const y = byId.get(x), v = ses.ans[x], d = answered(y, v), c = d ? (learn ? (correct(y, v) ? 'ok' : 'no') : 'done') : '';
      return `<button class="${c}" data-go="${i}" ${i === ses.cur ? 'aria-current="true"' : ''} aria-label="Câu ${i + 1}${d ? (c === 'ok' ? ', đúng' : c === 'no' ? ', sai' : ', đã làm') : ', chưa làm'}">${i + 1}</button>`;
    }).join('');
    const pal = $('#pal'), on = pal.querySelector('[aria-current]');
    if (on.offsetTop < pal.scrollTop || on.offsetTop + on.offsetHeight > pal.scrollTop + pal.clientHeight) pal.scrollTop = on.offsetTop - pal.clientHeight / 2;
  };
  const move = i => {
    if (i < 0 || i >= ses.ids.length) return;
    ses.cur = i; save('session', ses); draw();
    toTop();
    say(`Câu ${i + 1}`);
  };
  const choose = (sel, fn) => {
    const id = ses.ids[ses.cur], q = byId.get(id), was = answered(q, ses.ans[id]);
    fn(q, id); save('session', ses);
    if (learn && !was && answered(q, ses.ans[id])) record(q, ses.ans[id]);
    draw();
    const el = $(sel); if (el && !el.disabled) el.focus({ preventScroll: true }); else if (learn && answered(q, ses.ans[id])) $('#next').focus({ preventScroll: true });
  };
  const chooseMc = o => choose(`[data-o="${o}"]`, (q, id) => { ses.ans[id] = o; if (learn) say(o === q.a ? 'Chính xác' : 'Chưa đúng'); });
  $('#qc').onclick = e => {
    const b = e.target.closest('button'); if (!b || b.disabled) return;
    if (b.dataset.o) chooseMc(+b.dataset.o);
    else choose(`[data-i="${b.dataset.i}"][data-v="${b.dataset.v}"]`, (q, id) => {
      const v = b.dataset.v === '1', a = ses.ans[id] || [null, null, null, null];
      a[+b.dataset.i] = v; ses.ans[id] = a; if (learn) say(v === q.a[+b.dataset.i] ? 'Chính xác' : 'Chưa đúng');
    });
  };
  const submit = async () => {
    const left = ses.ids.length - count(ses), cur = ses;
    if (left && !await ask('Nộp bài ngay?', `Bạn còn ${left} câu chưa làm xong. Câu bỏ trống không được tính điểm.`, 'Nộp bài', 'Làm tiếp')) return;
    if (cur === ses && !ses.done) finish();
  };
  $('#prev').onclick = () => move(ses.cur - 1);
  $('#next').onclick = () => ses.cur === ses.ids.length - 1 ? submit() : move(ses.cur + 1);
  $('#sub').onclick = submit;
  $('#pal').onclick = e => { const b = e.target.closest('[data-go]'); if (b) move(+b.dataset.go); };
  onkeydown = e => {
    if (e.ctrlKey || e.metaKey || e.altKey || $('#dlg').open) return;
    if (e.key === 'ArrowRight') move(ses.cur + 1);
    else if (e.key === 'ArrowLeft') move(ses.cur - 1);
    else { const i = 'abcd'.indexOf(e.key.toLowerCase()), b = e.key.length === 1 && i >= 0 && document.querySelectorAll('#qc [data-o]')[i]; if (b && !b.disabled) chooseMc(+b.dataset.o); }
  };
  if (ses.end) {
    const tick = () => {
      const s = Math.max(0, Math.ceil((ses.end - Date.now()) / 1000)), t = $('#time');
      t.textContent = `${s / 60 | 0}:${String(s % 60).padStart(2, '0')}`; t.classList.toggle('low', s < 300);
      if (!s) { if ($('#dlg').open) $('#dlg').close(); finish(); }
    };
    timer = setInterval(tick, 500); tick();
    if (ses.done) return;
  }
  draw();
}
function finish() {
  clearInterval(timer);
  // Chế độ luyện đã ghi từng câu; ở đây ghi nốt các câu đã trả lời (kể cả đúng/sai làm dở).
  ses.ids.forEach(id => { const a = ses.ans[id]; if (a != null) record(byId.get(id), a); });
  ses.done = true; ses.used = Math.round((Math.min(Date.now(), ses.end || Infinity) - ses.start) / 1000);
  const g = grade(ses);
  history = [{ t: Date.now(), s: ses.s, title: ses.title, ...g }, ...history].slice(0, 50);
  save('history', history); save('session', ses);
  go('#/ket-qua');
}
function result() {
  if (!ses || !ses.done) return go('#/');
  const g = grade(ses), wrong = ses.ids.filter(id => !correct(byId.get(id), ses.ans[id]));
  const msg = g.score >= 9 ? 'Rất chắc bài!' : g.score >= 7 ? 'Khá tốt, còn vài chỗ cần rà lại' : g.score >= 5 ? 'Đã qua mức trung bình, ôn thêm nhé' : 'Xem lại câu sai rồi thử lần nữa';
  app.innerHTML = `<div class="${ses.s}"><section class="card res"><div class="score" style="--p:${g.score * 10}%"><b>${fmt(g.score)}</b><span>trên 10 điểm</span></div>
  <div class="info"><h1>${msg}</h1><p>${ses.title}: đúng trọn vẹn ${g.right}/${g.total} câu, làm trong ${ses.used / 60 | 0} phút ${ses.used % 60} giây.${ses.ids.some(id => byId.get(id).t === 'tf') ? ' Câu đúng/sai được 0,1 – 0,25 – 0,5 – 1 điểm khi đúng 1 – 2 – 3 – 4 ý.' : ''}</p>
  <div class="row">${wrong.length ? `<button class="btn" id="redo">Làm lại ${wrong.length} câu sai</button>` : ''}<a class="btn ghost" href="${SUBJECTS[ses.s] ? '#/mon/' + ses.s : '#/'}">Làm bài khác</a></div></div></section>
  <div class="filter"><h2 class="sec">Xem lại bài</h2><div class="chips">${chip('f', 'w', `Câu sai (${wrong.length})`, wrong.length)}${chip('f', 'a', `Tất cả (${g.total})`, !wrong.length)}</div></div><div class="rev" id="rev"></div></div>`;
  const draw = all => {
    $('#rev').innerHTML = ses.ids.map((id, i) => {
      const q = byId.get(id); if (!all && !wrong.includes(id)) return '';
      return `<article class="card qcard ${q.s}">${tags(q, i + 1)}${body(q, ses.ans[id], true, ses.order[id], true)}</article>`;
    }).join('') || '<div class="card empty"><h2>Không có câu sai</h2><p>Bạn làm đúng toàn bộ bài này.</p></div>';
  };
  draw(!wrong.length);
  document.querySelectorAll('[name=f]').forEach(r => { r.onchange = () => draw(r.value === 'a'); });
  if (wrong.length) $('#redo').onclick = () => begin(wrong, { s: ses.s, title: 'Làm lại câu sai', mode: 'learn', mix: true, min: 0 });
}
function wrongs() {
  const total = wrongIds().length;
  app.innerHTML = `<div class="page"><h1>Câu sai cần ôn</h1><p class="mute">Làm đúng lại một câu thì câu đó tự rời khỏi danh sách.</p>${total ? `<div class="list">${Object.entries(SUBJECTS).map(([k, s]) => {
    const n = wrongIds(k).length; return n ? `<div class="card item ${k}"><div><h2 style="font-size:1.15rem">${s.name}</h2><span class="mute">${n} câu</span></div><button class="btn" data-s="${k}">Ôn câu sai</button></div>` : '';
  }).join('')}</div>` : '<div class="card empty"><h2>Chưa có câu sai nào</h2><p>Khi bạn làm sai, câu đó sẽ xuất hiện ở đây.</p><a class="btn" href="#/">Chọn môn để ôn</a></div>'}</div>`;
  app.querySelectorAll('[data-s]').forEach(b => { b.onclick = async () => {
    const s = b.dataset.s; if (await mayReplace()) begin(pick(wrongIds(s).map(i => byId.get(i)), 999, true).map(q => q.id), { s, title: `Câu sai ${SUBJECTS[s].name}`, mode: 'learn', mix: true, min: 0 });
  }; });
}
function log() {
  app.innerHTML = `<div class="page"><h1>Kết quả đã làm</h1><p class="mute">Lưu trên trình duyệt này, tối đa 50 bài gần nhất.</p>${history.length ? `<div class="list">${history.map(h => `<div class="card item ${h.s}"><div><strong>${h.title}</strong><br><span class="mute">${new Date(h.t).toLocaleString('vi-VN', { dateStyle: 'short', timeStyle: 'short' })}, đúng ${h.right}/${h.total} câu</span></div><b class="pt">${fmt(h.score)} điểm</b></div>`).join('')}</div><p style="margin-top:24px"><button class="btn ghost" id="clr">Xóa toàn bộ tiến độ</button></p>` : '<div class="card empty"><h2>Chưa có bài nào</h2><p>Nộp bài đầu tiên để xem điểm ở đây.</p><a class="btn" href="#/">Chọn môn để ôn</a></div>'}</div>`;
  if (history.length) $('#clr').onclick = async () => {
    if (!await ask('Xóa toàn bộ tiến độ?', 'Điểm, danh sách câu sai và bài đang làm sẽ mất, không khôi phục được.', 'Xóa hết', 'Giữ lại')) return;
    state = {}; history = []; ses = null; ['state', 'history', 'session'].forEach(k => { try { localStorage.removeItem('onthi.' + k); } catch { /* bỏ qua */ } }); badge(); log();
  };
}

/* ---------- Khung ---------- */
const toTop = () => scrollTo({ top: 0, behavior: 'instant' });
function say(t) { $('#live').textContent = t; }
function ask(t, p, yes, no) {
  const d = $('#dlg'); $('#dlgT').textContent = t; $('#dlgP').textContent = p; $('#dlgYes').textContent = yes; $('#dlgNo').textContent = no;
  return new Promise(r => { let v = false; $('#dlgYes').onclick = () => { v = true; d.close(); }; $('#dlgNo').onclick = () => d.close(); d.onclose = () => r(v); d.showModal(); });
}
function route(first) {
  clearInterval(timer); onkeydown = null; if ($('#dlg').open) $('#dlg').close();
  const h = location.hash.slice(2), [p, k] = h.split('/');
  document.querySelectorAll('.top nav a').forEach(a => { if (a.getAttribute('href') === '#/' + h) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); });
  ({ mon: () => setup(k), 'lam-bai': quiz, 'ket-qua': result, 'cau-sai': wrongs, 'lich-su': log }[p] || home)();
  if (first !== true) { toTop(); app.focus({ preventScroll: true }); }
}
$('.skip').onclick = e => { e.preventDefault(); app.focus(); };
addEventListener('hashchange', route);
badge(); route(true);
})();
