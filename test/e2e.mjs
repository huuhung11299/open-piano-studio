// node e2e.mjs <sheet MuseScore.pdf>: đi trọn đường giáo viên → học viên trên kho dữ liệu tạm
import { chromium } from 'playwright'; import { spawn, execFileSync } from 'child_process'; import { mkdtempSync, mkdirSync, rmSync } from 'fs'; import { tmpdir } from 'os'; import { join } from 'path';
const PDF = process.argv[2]; if (!PDF) { console.log('Cần đường dẫn một PDF xuất từ MuseScore'); process.exit(2); }
const R = join(import.meta.dirname, '..'), D = mkdtempSync(tmpdir() + '/lopdan-'), PY = R + '/.venv/bin/python', env = { ...process.env, LOPDAN_DATA: D, LOPDAN_LANG: 'vi' }, PORT = 4793, U = 'http://127.0.0.1:' + PORT, SH = R + '/shots'; mkdirSync(SH, { recursive: true });
const mk = (u, n) => execFileSync(PY, ['-m', 'lopdan', 'giao-vien', u, n], { cwd: R, env }).toString().match(/Mật khẩu: (\S+)/)[1]; const pwA = mk('co-an', 'Lớp piano cô An'), pwB = mk('thay-binh', 'Thầy Bình');
const srv = spawn(PY, ['-m', 'lopdan', 'chay', '--port', PORT], { cwd: R, env, stdio: ['ignore', 'ignore', 'inherit'] });
let bad = 0; const eq = (n, a, b) => { const ok = JSON.stringify(a) === JSON.stringify(b); console.log(ok ? '✓' : '✗', n, ok ? '' : `${JSON.stringify(a)} ≠ ${JSON.stringify(b)}`); if (!ok) bad++; }, ok = (n, v) => eq(n, !!v, true);
for (let i = 0; i < 50; i++) { try { await fetch(U); break; } catch { await new Promise(r => setTimeout(r, 200)); } }
const b = await chromium.launch({ channel: process.env.CI ? undefined : 'chrome', args: ['--autoplay-policy=no-user-gesture-required'] });
try {
  const T = await b.newContext({ viewport: { width: 1180, height: 820 } }), t = await T.newPage(); t.on('pageerror', e => eq('lỗi JS', e.message, '')); t.on('dialog', d => d.accept());
  const login = async (p, u, w) => { await p.goto(U + '/dang-nhap'); await p.fill('[name=user]', u); await p.fill('[name=pw]', w); await p.click('main button'); };
  await t.goto(U + '/'); await t.screenshot({ path: SH + '/trang-dau.png' }); await t.goto(U + '/quan-ly'); ok('chưa đăng nhập thì bị đưa về trang đăng nhập', t.url().endsWith('/dang-nhap'));
  await login(t, 'co-an', 'sai'); ok('sai mật khẩu', await t.isVisible('.err')); await login(t, 'co-an', pwA); ok('đăng nhập', t.url().endsWith('/quan-ly'));
  await t.fill('#lop .inline input', 'Lớp <b>thứ Bảy</b>'); await t.click('#lop .inline button'); ok('tên lớp không chạy thành mã HTML', (await t.textContent('#lop .grow b')).includes('<b>'));
  await t.setInputFiles('[name=pdf]', PDF); await t.fill('#bai form.card [name=title]', 'Bài thử'); await t.check('[name=quyen]'); await t.click('#bai form.card > button'); await t.waitForSelector('#bai .row', { timeout: 60000 });
  ok('PDF MuseScore nghe được', !(await t.textContent('#bai .row small')).includes('chỉ xem'));
  const junk = async (name, body) => { await t.setInputFiles('[name=pdf]', { name, mimeType: 'application/pdf', buffer: body }); await t.check('[name=quyen]'); await t.click('#bai form.card > button'); await t.waitForLoadState(); return t.textContent('.note'); };
  eq('file giả PDF bị từ chối', await junk('x.pdf', Buffer.from('xin chao')), 'File này không phải PDF.'); eq('PDF hỏng bị từ chối', await junk('x.pdf', Buffer.from('%PDF-1.4 hong')), 'Không mở được file PDF này.');
  const blank = execFileSync(PY, ['-c', 'import pymupdf,sys;d=pymupdf.open();p=d.new_page();p.draw_rect((80,80,300,300));sys.stdout.buffer.write(d.tobytes())']); ok('PDF không có nốt thì chỉ xem', (await junk('ban-quet.pdf', blank)).includes('chỉ xem được'));
  await t.fill('#trang [name=name]', 'Lớp piano cô An'); await t.fill('#trang [name=about]', 'Dạy piano cho người mới'); await t.fill('#trang [type=color]', '#9f1239'); await t.click('#trang form.card button'); await t.screenshot({ path: SH + '/quan-ly.png', fullPage: true });
  const link = await t.getAttribute('[data-copy]', 'data-copy');

  const S = await b.newContext({ viewport: { width: 1180, height: 820 } }), s = await S.newPage(); s.on('pageerror', e => eq('lỗi JS học viên', e.message, ''));
  await s.goto(link); eq('học viên thấy bài, không cần tài khoản', await s.locator('.songs li').count(), 2); await s.screenshot({ path: SH + '/lop.png' });
  await S.route('**/score.json', async r => { await new Promise(f => setTimeout(f, 1500)); await r.continue(); });
  await s.click('.songs a:has-text("Bài thử")'); ok('chưa tải xong nốt thì nút Nghe còn khoá', await s.isDisabled('#play')); await s.waitForSelector('#play:enabled'); await S.unroute('**/score.json'); await s.waitForFunction(() => document.querySelector('.pg img').complete); await s.click('#play'); await s.waitForFunction(() => document.querySelector('.cur'), null, { timeout: 15000 });
  const X = () => s.evaluate(() => { const r = document.querySelector('.cur').getBoundingClientRect(); return r.left + r.top * 10000; }); const x1 = await X(); await s.waitForTimeout(2500); ok('con trỏ chạy theo nhạc', await X() !== x1); await s.screenshot({ path: SH + '/bai.png' });
  await s.click('#play'); const x2 = await X(); await s.waitForTimeout(600); eq('bấm Dừng thì đứng', await X(), x2);
  // con trỏ phải nằm đúng trên đầu nốt: vùng ảnh dưới con trỏ có mực
  const sc = await s.evaluate(async () => (await fetch('score.json')).json()); ok('ô nhịp nằm trong trang', sc.measures.every(m => { const p = sc.pages[m.page]; return m.x0 >= p.x - 1 && m.x1 <= p.x + p.w + 1 && m.y1 <= p.y + p.h + 1; }));
  const at = async m => { const M = sc.measures[m], P = sc.pages[M.page], r = await s.locator('.pg').nth(M.page).evaluate(e => { e.scrollIntoView(); scrollBy(0, -80); const r = e.getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; }); await s.mouse.click(r[0] + ((M.x0 + M.x1) / 2 - P.x) / P.w * r[2], r[1] + ((M.y0 + M.y1) / 2 - P.y) / P.h * r[3]); };
  await s.click('#loop'); await at(1); await at(2); eq('lặp đoạn', [await s.textContent('#st'), await s.locator('.sel').count()], ['Lặp ô 2 tới 3', 2]); await s.waitForTimeout(500); await s.screenshot({ path: SH + '/lap.png' });
  await s.selectOption('#hand', '0'); await s.click('#practice'); await s.waitForSelector('.kp-want'); eq('tập thì dừng phát', await s.textContent('#play'), 'Nghe'); await s.screenshot({ path: SH + '/tap.png' });
  const km = await s.evaluate(async () => (await import('/static/keyboard-piano.js')).KEYMAP); let n = 0; for (; n < 300 && !(await s.textContent('#st')).startsWith('Xong'); n++) { const w = await s.evaluate(() => { const k = document.querySelector('.kp-want'), all = [...document.querySelectorAll('.kp-k')].map(k => +k.dataset.midi); return k ? [+k.dataset.midi, Math.max(...all)] : null; }); if (!w) break; const sh = Math.max(-36, Math.min(36, w[1] - 79)), c = Object.keys(km).find(c => km[c] + sh === w[0]); await s.keyboard.press(c); }
  eq('bấm hết đoạn bằng bàn phím', await s.textContent('#st'), 'Xong, không sai nốt nào');
  ok('không tràn ngang', await s.evaluate(() => document.documentElement.scrollWidth <= innerWidth)); await s.setViewportSize({ width: 390, height: 844 }); await s.reload(); await s.waitForTimeout(500); ok('điện thoại không tràn ngang', await s.evaluate(() => document.documentElement.scrollWidth <= innerWidth)); await s.screenshot({ path: SH + '/dien-thoai.png' });
  await t.setViewportSize({ width: 390, height: 844 }); await t.goto(U + '/quan-ly'); ok('quản lý trên điện thoại không tràn ngang', await t.evaluate(() => document.documentElement.scrollWidth <= innerWidth)); await t.screenshot({ path: SH + '/quan-ly-dt.png' }); ok('bản tiếng Việt không lộ mã khuôn', !/\{\{|\}\}/.test(await t.content())); ok('đếm lượt mở', (await t.textContent('#lop small')).includes('mở 2 lượt'));

  // tiếng Anh: mọi trang không còn sót chữ Việt (trừ tên riêng do giáo viên đặt)
  const E = await b.newContext({ viewport: { width: 1180, height: 820 } }), e = await E.newPage(), VI = /[ăâđêôơưàảãáạằẳẵắặầẩẫấậèẻẽéẹềểễếệìỉĩíịòỏõóọồổỗốộờởỡớợùủũúụừửữứựỳỷỹýỵ]/i;
  await login(e, 'co-an', pwA); await e.goto(U + '/quan-ly?lang=en'); await e.fill('#trang [name=name]', 'Anna Piano'); await e.fill('#trang [name=about]', ''); await e.selectOption('#trang [name=lang]', 'en'); await e.click('#trang form.card button'); eq('báo bằng tiếng Anh', await e.textContent('.note'), 'Site saved.');
  const sot = async (n, u) => { const r = await E.request.get(u), h = (await r.text()).replace(/Tiếng Việt|Lớp &lt;b&gt;thứ Bảy&lt;\/b&gt;|Bài thử/g, ''); eq('không sót tiếng Việt: ' + n, (h.match(/[^<>"]*/g) || []).filter(x => VI.test(x)), []); }; const one = await e.getAttribute('#bai .row:has-text("Bài thử") a', 'href');
  for (const [n, u] of [['quản lý', '/quan-ly'], ['trang đầu', '/'], ['bài', one], ['không có trang', '/lop/khong-co/']]) await sot(n, U + u); await sot('lớp', link); await e.screenshot({ path: SH + '/quan-ly-en.png', fullPage: true });
  const N = await b.newContext({ viewport: { width: 1180, height: 820 } }), nn = await N.newPage(); await nn.goto(link + one.split('/')[3] + '/'); eq('học viên mới thấy tiếng giáo viên chọn', await nn.textContent('#play'), 'Play'); await nn.click('#play:enabled'); await nn.waitForFunction(() => document.querySelector('#play').textContent === 'Stop'); await nn.screenshot({ path: SH + '/bai-en.png' });
  await nn.click('.lang'); eq('học viên tự đổi tiếng', [await nn.textContent('#play'), await nn.getAttribute('html', 'lang')], ['Nghe', 'vi']); await nn.goto(link); eq('nhớ tiếng đã chọn', await nn.getAttribute('html', 'lang'), 'vi');

  // ngăn cách giữa các giáo viên
  const bai = await t.getAttribute('#bai .row:has-text("Bài thử") a', 'href'), id = bai.split('/')[3], B = await b.newContext(), q = await B.newPage(); await login(q, 'thay-binh', pwB); eq('giáo viên khác không xem được bài', (await q.goto(U + bai)).status(), 404);
  const post = (c, u, f, o = U) => c.request.post(U + u, { form: f, headers: { origin: o }, maxRedirects: 0 }).then(r => r.status()); eq('giáo viên khác không xoá được bài, lớp', [await post(B, '/quan-ly/bai/' + id, { act: 'xoa' }), await post(B, '/quan-ly/lop/1', { act: 'xoa' })], [404, 404]);
  eq('trang lạ không gửi form thay được', [await post(T, '/quan-ly/lop/1', { act: 'xoa' }, 'https://xau.example'), await T.request.post(U + '/quan-ly/lop/1', { form: { act: 'xoa' }, maxRedirects: 0 }).then(r => r.status())], [403, 403]);
  eq('không lấy được PDF gốc hay file lạ', [(await S.request.get(link + id + '/source.pdf')).status(), (await S.request.get(link + id + '/..%2f..%2flop.db')).status()], [404, 404]);
  await t.click('#bai .row:has-text("Bài thử") summary'); await t.uncheck('#bai .row:has-text("Bài thử") [type=checkbox]'); await t.click('#bai .row:has-text("Bài thử") button.main'); eq('bỏ giao thì học viên hết xem', (await S.request.get(link + id + '/score.json')).status(), 404);
  await t.click('#lop .row summary'); await t.click('[value=link]'); eq('đổi link thì link cũ hỏng', (await S.request.get(link)).status(), 404);
  for (let i = 0; i < 11; i++) await login(q, 'co-an', 'doan' + i); ok('đoán mật khẩu nhiều lần thì bị chặn', (await q.textContent('.err')).includes('15 phút'));
} catch (e) { eq('chạy trọn', e.message.slice(0, 600), ''); }
await b.close(); srv.kill(); rmSync(D, { recursive: true, force: true }); console.log(bad ? `HỎNG ${bad}` : 'ĐẠT HẾT'); process.exit(bad ? 1 : 0);
