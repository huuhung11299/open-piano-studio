// Phát sheet: con trỏ chạy trên ảnh trang, đổi tốc độ, chọn tay, lặp đoạn, tập chờ đúng nốt bằng bàn phím.
import { createPiano } from './keyboard-piano.js';
const L = (vi, en) => document.documentElement.lang === 'en' ? en : vi;
const $ = i => document.getElementById(i), sheet = $('sheet'), S = await (await fetch('score.json')).json(), BPM = +sheet.dataset.bpm, pgs = [...sheet.querySelectorAll('.pg')];

// ---- tiếng đàn: 27 nốt mẫu, nốt giữa thì kéo cao độ
const SEMI = { C: 0, Ds: 3, Fs: 6, A: 9 }, FILES = ['A0', ...[1, 2, 3, 4, 5, 6].flatMap(o => ['C', 'Ds', 'Fs', 'A'].map(n => n + o)), 'C7', 'A7'].map(f => [f, 12 * (+f.at(-1) + 1) + SEMI[f.slice(0, -1)]]);
let ac, out, buf, loading; const live = new Map();
const unlock = () => { if (!ac) { ac = new AudioContext(); out = ac.createDynamicsCompressor(); out.connect(ac.destination); } if (ac.state !== 'running') ac.resume(); return loading ||= Promise.all(FILES.map(async ([f, p]) => [p, await ac.decodeAudioData(await (await fetch(`/static/piano/${f}.mp3`)).arrayBuffer())])).then(b => { buf = b; }).catch(e => { loading = null; throw e; }); };
const hit = (p, at, dur, vel) => {
  const [q, b] = buf.reduce((a, c) => Math.abs(c[0] - p) < Math.abs(a[0] - p) ? c : a), s = ac.createBufferSource(), g = ac.createGain(); s.buffer = b; s.playbackRate.value = 2 ** ((p - q) / 12); g.gain.setValueAtTime(vel, at);
  s.connect(g).connect(out); s.start(at); const end = t => { g.gain.cancelScheduledValues(t); g.gain.setTargetAtTime(0, t, .09); s.stop(t + .6); }; if (dur) { g.gain.setValueAtTime(vel, at + dur); g.gain.setTargetAtTime(0, at + dur, .09); s.stop(at + dur + .6); } return end;
};
const sound = { on(p, v) { unlock().then(() => { sound.off(p); live.set(p, hit(p, ac.currentTime, 0, v)); }).catch(() => {}); }, off(p) { live.get(p)?.(ac.currentTime); live.delete(p); } };

// ---- vẽ lên trang
const cur = document.createElement('i'); cur.className = 'cur';
const place = (e, m, x0, w) => { const M = S.measures[m], P = S.pages[M.page], pc = (v, t) => 100 * v / t + '%'; e.style.left = pc(x0 - P.x, P.w); e.style.top = pc(M.y0 - P.y - 6, P.h); e.style.height = pc(M.y1 - M.y0 + 12, P.h); if (w) e.style.width = pc(w, P.w); const pg = pgs[M.page]; if (e.parentNode !== pg) pg.append(e); };
let shown = null; const show = (m, x) => { place(cur, m, x); const M = S.measures[m], line = M.page + '/' + M.y0; if (line !== shown) { shown = line; const r = cur.getBoundingClientRect(), bottom = innerHeight - document.querySelector('.dock').offsetHeight; if (r.top < 10 || r.bottom > bottom - 10) scrollBy({ top: r.top - Math.max(16, (bottom - r.height) / 3), behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' }); } };
const paintSel = () => { document.querySelectorAll('.sel').forEach(e => e.remove()); if (sel) for (let m = sel[0]; m <= sel[1]; m++) { const e = document.createElement('i'), M = S.measures[m]; e.className = 'sel'; place(e, m, M.x0, M.x1 - M.x0); } };

// ---- dòng thời gian (đơn vị phách), đã tính lặp lại trong sheet
let sel = null, picking = 0, hand = '', from = 0;
const selText = () => sel ? L('Lặp ô ', 'Looping measures ') + (sel[0] + 1) + L(' tới ', ' to ') + (sel[1] + 1) : '';
const byM = S.measures.map(() => []); for (const n of S.notes) byM[n.m].push(n);
const orderOf = () => sel ? Array.from({ length: sel[1] - sel[0] + 1 }, (_, i) => sel[0] + i) : S.order.slice(from);
const timeline = () => { const ev = [], cs = []; let at = 0; for (const m of orderOf()) { const xs = new Map(); for (const n of byM[m]) { xs.set(n.t, Math.min(n.x, xs.get(n.t) ?? 1e9)); if (!n.h && (hand === '' || n.s === +hand)) ev.push({ at: at + n.t, d: n.d, p: n.p, s: n.s }); } if (!xs.size) xs.set(0, S.measures[m].x0 + 10); for (const [t, x] of xs) cs.push({ at: at + t, m, x }); at += S.measures[m].len; } ev.sort((a, b) => a.at - b.at); cs.sort((a, b) => a.at - b.at); return { ev, cs, len: at }; };

// ---- phát
let T = null, timer = 0; const rate = () => BPM / 60 * $('tempo').value / 100, st = t => { $('st').textContent = t; };
const pos = () => T.beat + (ac.currentTime - T.t0) * T.r;
const tick = () => {
  if (!T) return; const b = pos(); while (T.i < T.ev.length && T.ev[T.i].at < b + .25 * T.r) { const n = T.ev[T.i++], t = Math.max(ac.currentTime, T.t0 + (n.at - T.beat) / T.r); T.ends.push(hit(n.p, t, Math.max(.1, n.d / T.r), n.s ? .45 : .7)); if (T.ends.length > 200) T.ends.splice(0, 100); }
  while (T.c + 1 < T.cs.length && T.cs[T.c + 1].at <= b) T.c++; const c = T.cs[Math.max(0, T.c)]; if (T.last !== T.c) { T.last = T.c; show(c.m, c.x); }
  if (b >= T.len) { if (sel) begin(); else { stop(); from = 0; } }
};
const begin = () => { T = { ...timeline(), beat: 0, t0: ac.currentTime + .08, r: rate(), i: 0, c: 0, last: -1, ends: [] }; };
const stop = () => { clearInterval(timer); if (T) for (const e of T.ends) try { e(ac.currentTime); } catch {} T = null; $('play').textContent = L('Nghe', 'Play'); $('play').setAttribute('aria-pressed', false); };
const play = async () => { endPractice(); st(L('Đang tải tiếng đàn…', 'Loading the piano…')); try { await unlock(); } catch { return st(L('Không tải được tiếng đàn, hãy thử lại', 'Could not load the piano, please try again')); } st(selText()); stop(); begin(); timer = setInterval(tick, 25); $('play').textContent = L('Dừng', 'Stop'); $('play').setAttribute('aria-pressed', true); };
$('play').onclick = () => { if (T) { const c = T.cs[Math.max(0, T.c)]; stop(); if (!sel) from = Math.max(0, S.order.indexOf(c.m)); } else play(); };
$('tempo').oninput = () => { $('tv').textContent = $('tempo').value + '%'; if (T) { const b = pos(); T.beat = b; T.t0 = ac.currentTime; T.r = rate(); } };
$('hand').onchange = () => { hand = $('hand').value; $('hand').blur(); if (T) play(); if (piano) startPractice(); };

// ---- lặp đoạn: bấm nút, chọn ô đầu rồi ô cuối
$('loop').onclick = () => { stop(); if (sel || picking) { sel = null; picking = 0; st(''); } else { picking = 1; st(L('Bấm ô nhịp đầu', 'Click the first measure')); } $('loop').setAttribute('aria-pressed', !!(sel || picking)); $('loop').textContent = sel || picking ? L('Bỏ lặp', 'Stop looping') : L('Lặp đoạn', 'Loop'); paintSel(); if (piano) startPractice(); };
sheet.onclick = e => {
  const pg = e.target.closest('.pg'); if (!pg) return; const r = pg.getBoundingClientRect(), i = pgs.indexOf(pg), P = S.pages[i], x = P.x + (e.clientX - r.left) / r.width * P.w, y = P.y + (e.clientY - r.top) / r.height * P.h, m = S.measures.findIndex(M => M.page === i && x >= M.x0 && x < M.x1 && y > M.y0 - 25 && y < M.y1 + 25); if (m < 0) return;
  if (picking === 1) { sel = [m, m]; picking = 2; st(L('Bấm ô nhịp cuối', 'Click the last measure')); return paintSel(); }
  if (picking === 2) { sel = [Math.min(sel[0], m), Math.max(sel[0], m)]; picking = 0; st(selText()); paintSel(); return piano ? startPractice() : play(); }
  if (sel) return; from = Math.max(0, S.order.indexOf(m)); piano ? startPractice() : play();
};

// ---- tập: máy chờ đúng nốt
let piano = null;
const endPractice = () => { if (!piano) return; piano.destroy(); piano = null; $('keys').hidden = true; $('practice').setAttribute('aria-pressed', false); st(selText()); };
const startPractice = () => {
  const main = hand === '' ? 0 : +hand, steps = new Map(), rest = []; let at = 0;
  for (const m of orderOf()) { for (const n of byM[m]) { if (n.h) continue; const b = +(at + n.t).toFixed(4); if (n.s === main) { if (!steps.has(b)) steps.set(b, { beat: b, m, x: n.x, notes: [], auto: [] }); steps.get(b).notes.push(n.p); } else if (hand === '') rest.push({ midi: n.p, beat: b, dur: n.d }); } at += S.measures[m].len; }
  const seq = [...steps.values()].sort((a, b) => a.beat - b.beat); for (const r of rest) { const s = seq.findLast(s => s.beat <= r.beat); s?.auto.push({ midi: r.midi, after: r.beat - s.beat, dur: r.dur }); }
  if (!seq.length) return st(L('Đoạn này không có nốt cho tay đã chọn', 'No notes here for the chosen hand')); let wrong = 0; const say = i => st(`${i}/${seq.length}` + (wrong ? L(', nhầm ', ', wrong: ') + wrong : '')); show(seq[0].m, seq[0].x); say(0);
  piano.lesson(seq, { bpm: rate() * 60, onStep: s => { const n = seq[s.index]; if (n) show(n.m, n.x); say(s.index); }, onWrong: () => { wrong++; }, onDone: r => { st(r.wrong ? L(`Xong, nhầm ${r.wrong} lần`, `Finished, wrong notes: ${r.wrong}`) : L('Xong, không sai nốt nào', 'Finished with no wrong notes')); } });
};
$('practice').onclick = e => { e.currentTarget.blur(); if (piano) return endPractice(); stop(); unlock().catch(() => {}); $('keys').hidden = false; piano = createPiano($('keys'), { global: true, sound, label: L('Đàn piano', 'Piano') }); $('practice').setAttribute('aria-pressed', true); startPractice(); };
document.addEventListener('visibilitychange', () => { if (document.hidden) stop(); });
for (const i of ['play', 'loop', 'practice']) $(i).disabled = false; // tải xong nốt mới cho bấm
