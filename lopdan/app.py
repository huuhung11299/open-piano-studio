"""Lớp Đàn: trang dạy piano của giáo viên. Dữ liệu nằm trong một thư mục (LOPDAN_DATA): lop.db + songs/."""
import os, re, sys, json, time, shutil, secrets, sqlite3, subprocess, functools, datetime
from io import BytesIO
from flask import Flask, g, has_app_context, request, session, redirect, render_template, abort, flash, send_from_directory, url_for
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.middleware.proxy_fix import ProxyFix

SCHEMA = """
CREATE TABLE IF NOT EXISTS teacher(id INTEGER PRIMARY KEY, user TEXT UNIQUE NOT NULL, pw TEXT NOT NULL, ver INTEGER NOT NULL DEFAULT 1, name TEXT NOT NULL, about TEXT NOT NULL DEFAULT '', color TEXT NOT NULL DEFAULT '#0f766e', logo INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS class(id INTEGER PRIMARY KEY, teacher INTEGER NOT NULL REFERENCES teacher(id) ON DELETE CASCADE, name TEXT NOT NULL, token TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS song(id TEXT PRIMARY KEY, teacher INTEGER NOT NULL REFERENCES teacher(id) ON DELETE CASCADE, title TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', bpm INTEGER NOT NULL, playable INTEGER NOT NULL, quality REAL NOT NULL, pages INTEGER NOT NULL, at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS lesson(class INTEGER NOT NULL REFERENCES class(id) ON DELETE CASCADE, song TEXT NOT NULL REFERENCES song(id) ON DELETE CASCADE, PRIMARY KEY(class, song));
CREATE TABLE IF NOT EXISTS hit(day TEXT NOT NULL, class INTEGER NOT NULL REFERENCES class(id) ON DELETE CASCADE, song TEXT NOT NULL REFERENCES song(id) ON DELETE CASCADE, n INTEGER NOT NULL, PRIMARY KEY(day, class, song));
"""
LANGS = ('vi', 'en')
MAX_SONGS, MAX_CLASSES, MB = 200, 50, 1 << 20


def connect(data):
    os.makedirs(data + '/songs', exist_ok=True); d = sqlite3.connect(data + '/lop.db', timeout=10); d.row_factory = sqlite3.Row
    d.execute('PRAGMA foreign_keys=ON'); d.execute('PRAGMA journal_mode=WAL'); d.executescript(SCHEMA)
    if 'lang' not in [r[1] for r in d.execute('PRAGMA table_info(teacher)')]: d.execute("ALTER TABLE teacher ADD COLUMN lang TEXT NOT NULL DEFAULT 'vi'")  # kho tạo từ bản đầu
    return d


def default_lang(): return 'vi' if os.environ.get('LOPDAN_LANG', 'en').lower().startswith('vi') else 'en'


def L(vi, en):
    """Chọn câu theo ngôn ngữ của lượt xem: khách tự bấm đổi, rồi tới tiếng giáo viên đặt, rồi tới mặc định."""
    return vi if (g.get('lang', 'vi') if has_app_context() else default_lang()) == 'vi' else en


def add_teacher(data, user, name, pw=None):
    if not re.fullmatch(r'[a-z0-9-]{3,30}', user): raise SystemExit(L('Tên đăng nhập: 3 đến 30 ký tự, chỉ chữ thường, số và dấu gạch ngang.', 'Username: 3 to 30 characters, lowercase letters, digits and hyphens only.'))
    pw = pw or secrets.token_urlsafe(9); d = connect(data)
    with d: d.execute('INSERT INTO teacher(user,pw,name,lang) VALUES(?,?,?,?) ON CONFLICT(user) DO UPDATE SET pw=excluded.pw, ver=ver+1', (user, generate_password_hash(pw), name, default_lang()))
    d.close(); return pw


def ink(color):
    r, g_, b = (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)); f = lambda v: v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4
    return '#fff' if .2126 * f(r) + .7152 * f(g_) + .0722 * f(b) < .4 else '#111'


def create_app(data=None):
    data = os.path.abspath(data or os.environ.get('LOPDAN_DATA', 'data')); connect(data).close(); app = Flask(__name__); app.jinja_env.globals.update(ink=ink, L=L)
    kf = data + '/secret.key'
    if not os.path.exists(kf):
        with os.fdopen(os.open(kf, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as f: f.write(secrets.token_hex(32))
    app.config.update(SECRET_KEY=open(kf).read(), MAX_CONTENT_LENGTH=20 * MB, SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SECURE=bool(os.environ.get('LOPDAN_HTTPS')), PERMANENT_SESSION_LIFETIME=30 * 86400)
    if os.environ.get('LOPDAN_PROXY'): app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
    fails = {}

    def db():
        if 'db' not in g: g.db = connect(data)
        return g.db

    @app.teardown_appcontext
    def close(_):
        d = g.pop('db', None); d and d.close()

    one = lambda q, *a: db().execute(q, a).fetchone(); rows = lambda q, *a: db().execute(q, a).fetchall()

    def run(q, *a):
        with db(): return db().execute(q, a)

    @app.before_request
    def guard():  # chặn trang khác gửi form thay giáo viên
        if request.method == 'POST' and (request.headers.get('Origin') or '').split('://')[-1] != request.host: abort(403)

    @app.before_request
    def lang():
        q = request.args.get('lang'); g.pick = q in LANGS and q; g.lang = g.pick or (request.cookies.get('lang') if request.cookies.get('lang') in LANGS else None); g.asked = bool(g.lang); g.lang = g.lang or default_lang()

    @app.context_processor
    def ctx(): return dict(lang=g.lang)

    def follow(t):  # học viên chưa tự chọn thì theo tiếng giáo viên đặt
        if not g.asked: g.lang = t['lang']
        return t

    @app.after_request
    def headers(r):
        r.headers.setdefault('Content-Security-Policy', "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'self'; base-uri 'none'; form-action 'self'")
        if g.get('pick'): r.set_cookie('lang', g.pick, max_age=365 * 86400, samesite='Lax', httponly=True, secure=app.config['SESSION_COOKIE_SECURE'])
        r.headers['X-Content-Type-Options'] = 'nosniff'; r.headers['Referrer-Policy'] = 'same-origin'
        if not request.path.startswith('/static/'): r.headers['X-Robots-Tag'] = 'noindex'; r.headers.setdefault('Cache-Control', 'private, no-cache')
        return r

    def me():
        t = one('SELECT * FROM teacher WHERE id=?', session.get('t', 0)); return t if t and t['ver'] == session.get('v') else None

    def teacher(f):
        @functools.wraps(f)
        def w(*a, **k):
            g.me = me(); g.me and follow(g.me); return f(*a, **k) if g.me else redirect(url_for('login'))
        return w

    text = lambda k, n: re.sub(r'\s+', ' ', request.form.get(k, '')).strip()[:n]
    back = lambda h='': redirect(url_for('manage') + h)
    mine = lambda table, i: one(f'SELECT * FROM {table} WHERE id=? AND teacher=?', i, g.me['id']) or abort(404)

    @app.get('/')
    def home(): return render_template('home.html', me=me())

    @app.route('/dang-nhap', methods=['GET', 'POST'])
    def login():
        if request.method == 'GET': return render_template('login.html', err=None)
        now, ip = time.time(), request.remote_addr; F = fails[ip] = [t for t in fails.get(ip, []) if now - t < 900]
        if len(F) >= 10: return render_template('login.html', err=L('Sai quá nhiều lần. Hãy thử lại sau 15 phút.', 'Too many attempts. Try again in 15 minutes.')), 429
        t = one('SELECT * FROM teacher WHERE user=?', text('user', 30).lower())
        if not check_password_hash(t['pw'] if t else DUMMY, request.form.get('pw', '')[:200]) or not t: F.append(now); return render_template('login.html', err=L('Tên đăng nhập hoặc mật khẩu chưa đúng.', 'Wrong username or password.')), 401
        session.clear(); session.permanent = True; session['t'], session['v'] = t['id'], t['ver']; fails.pop(ip, None); return back()

    @app.post('/dang-xuat')
    def logout(): session.clear(); return redirect('/')

    # ---- giáo viên
    @app.get('/quan-ly')
    @teacher
    def manage():
        i = g.me['id']; week = (datetime.date.today() - datetime.timedelta(6)).isoformat()
        C = rows('SELECT c.*, (SELECT COALESCE(SUM(n),0) FROM hit WHERE class=c.id AND day>=?) week, (SELECT COUNT(*) FROM lesson WHERE class=c.id) songs FROM class c WHERE teacher=? ORDER BY id', week, i); on = {(r['class'], r['song']) for r in rows('SELECT l.* FROM lesson l JOIN class c ON c.id=l.class WHERE c.teacher=?', i)}
        return render_template('manage.html', t=g.me, classes=C, songs=rows('SELECT * FROM song WHERE teacher=? ORDER BY at DESC', i), on=on)

    @app.post('/quan-ly/trang')
    @teacher
    def save_site():
        color = request.form.get('color', ''); name = text('name', 60)
        if not name or not re.fullmatch(r'#[0-9a-fA-F]{6}', color): flash(L('Tên trang không được để trống.', 'The site name cannot be empty.')); return back()
        f = request.files.get('logo'); logo = g.me['logo']
        if f and f.filename:
            from PIL import Image
            try:
                im = Image.open(BytesIO(f.read()))
                if im.format not in ('PNG', 'JPEG', 'WEBP') or im.width * im.height > 40e6: raise ValueError
                im = im.convert('RGBA'); im.thumbnail((400, 400)); im.save(f'{data}/logo-{g.me["id"]}.webp', quality=90); logo = int(time.time())
            except Exception: flash(L('Logo phải là ảnh PNG, JPG hoặc WebP.', 'The logo must be a PNG, JPG or WebP image.')); return back()
        lg = request.form.get('lang'); run('UPDATE teacher SET name=?, about=?, color=?, logo=?, lang=? WHERE id=?', name, text('about', 200), color, logo, lg if lg in LANGS else g.me['lang'], g.me['id']); flash(L('Đã lưu trang.', 'Site saved.')); return back()

    @app.post('/quan-ly/mat-khau')
    @teacher
    def save_pw():
        a, b = request.form.get('old', ''), request.form.get('new', '')
        if not check_password_hash(g.me['pw'], a[:200]): flash(L('Mật khẩu hiện tại chưa đúng.', 'The current password is wrong.'))
        elif not 8 <= len(b) <= 200: flash(L('Mật khẩu mới cần ít nhất 8 ký tự.', 'The new password needs at least 8 characters.'))
        else: run('UPDATE teacher SET pw=?, ver=ver+1 WHERE id=?', generate_password_hash(b), g.me['id']); session['v'] = g.me['ver'] + 1; flash(L('Đã đổi mật khẩu.', 'Password changed.'))
        return back()

    @app.post('/quan-ly/lop')
    @teacher
    def add_class():
        n = text('name', 60)
        if n and one('SELECT COUNT(*) n FROM class WHERE teacher=?', g.me['id'])['n'] < MAX_CLASSES: run('INSERT INTO class(teacher,name,token) VALUES(?,?,?)', g.me['id'], n, secrets.token_urlsafe(9)); flash(L(f'Đã tạo lớp {n}.', f'Class {n} created.'))
        return back('#lop')

    @app.post('/quan-ly/lop/<int:i>')
    @teacher
    def edit_class(i):
        c = mine('class', i); a = request.form.get('act')
        if a == 'ten' and text('name', 60): run('UPDATE class SET name=? WHERE id=?', text('name', 60), i); flash(L('Đã đổi tên lớp.', 'Class renamed.'))
        elif a == 'link': run('UPDATE class SET token=? WHERE id=?', secrets.token_urlsafe(9), i); flash(L(f'Lớp {c["name"]} có link mới, link cũ hết dùng được.', f'Class {c["name"]} has a new link. The old one no longer works.'))
        elif a == 'xoa': run('DELETE FROM class WHERE id=?', i); flash(L(f'Đã xoá lớp {c["name"]}.', f'Class {c["name"]} deleted.'))
        return back('#lop')

    @app.post('/quan-ly/bai')
    @teacher
    def add_song():
        f = request.files.get('pdf'); i = g.me['id']
        if not f or not f.filename or not request.form.get('quyen'): flash(L('Hãy chọn file PDF và đánh dấu ô xác nhận quyền sử dụng.', 'Choose a PDF file and tick the permission box.')); return back('#bai')
        if one('SELECT COUNT(*) n FROM song WHERE teacher=?', i)['n'] >= MAX_SONGS: flash(L(f'Mỗi trang chứa tối đa {MAX_SONGS} bài.', f'Each site holds up to {MAX_SONGS} songs.')); return back('#bai')
        sid = secrets.token_hex(8); d = f'{data}/songs/{sid}'; os.makedirs(d); f.save(d + '/source.pdf')
        try:
            if open(d + '/source.pdf', 'rb').read(1024).find(b'%PDF-') < 0: raise ValueError(L('File này không phải PDF.', 'This file is not a PDF.'))
            p = subprocess.run([sys.executable, '-m', 'lopdan.sheet', d + '/source.pdf', d], capture_output=True, text=True, timeout=90, cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))), preexec_fn=limits)
            if p.returncode: app.logger.warning('sheet %s: %s', sid, p.stderr[-800:]); e = p.stderr.strip().split('\n')[-1]; raise ValueError({'E_PASSWORD': L('PDF có mật khẩu, hãy bỏ mật khẩu rồi tải lại.', 'The PDF is password protected. Remove the password and upload it again.'), 'E_PAGES': L('PDF phải có từ 1 đến 40 trang.', 'The PDF must have 1 to 40 pages.'), 'E_SIZE': L('Trang PDF có khổ bất thường.', 'The PDF has an unusual page size.')}.get(e) or L('Không mở được file PDF này.', 'This PDF could not be opened.'))
            r = json.loads(p.stdout.strip().split('\n')[-1])
        except (ValueError, subprocess.TimeoutExpired) as e:
            shutil.rmtree(d, ignore_errors=True); flash(L('PDF này nặng quá, xử lý không kịp.', 'This PDF is too complex to process.') if isinstance(e, subprocess.TimeoutExpired) else str(e)); return back('#bai')
        title = text('title', 90) or re.sub(r'[_\s]+', ' ', os.path.splitext(f.filename)[0]).strip()[:90] or L('Bài chưa đặt tên', 'Untitled')
        run('INSERT INTO song VALUES(?,?,?,?,?,?,?,?,?)', sid, i, title, '', int(min(240, max(30, r['bpm'] or 80))), int(r['playable']), r['quality'], r['pages'], int(time.time()))
        with db():
            for c in rows('SELECT id FROM class WHERE teacher=?', i):
                if request.form.get(f'c{c["id"]}'): db().execute('INSERT INTO lesson VALUES(?,?)', (c['id'], sid))
        flash(L(f'Đã thêm bài {title}.', f'{title} added.') + ('' if r['playable'] else L(' Máy không đọc được nốt trong PDF này nên học viên chỉ xem được, chưa nghe được.', ' No notes could be read from this PDF, so students can view it but not play it.'))); return back('#bai')

    @app.post('/quan-ly/bai/<i>')
    @teacher
    def edit_song(i):
        s = mine('song', i)
        if request.form.get('act') == 'xoa': run('DELETE FROM song WHERE id=?', i); shutil.rmtree(f'{data}/songs/{s["id"]}', ignore_errors=True); flash(L(f'Đã xoá bài {s["title"]}.', f'{s["title"]} deleted.')); return back('#bai')
        bpm = request.form.get('bpm', type=int) or s['bpm']
        with db():
            db().execute('UPDATE song SET title=?, note=?, bpm=? WHERE id=?', (text('title', 90) or s['title'], request.form.get('note', '').strip()[:500], min(240, max(30, bpm)), i))
            for c in rows('SELECT id FROM class WHERE teacher=?', g.me['id']): db().execute('INSERT OR IGNORE INTO lesson VALUES(?,?)' if request.form.get(f'c{c["id"]}') else 'DELETE FROM lesson WHERE class=? AND song=?', (c['id'], i))
        flash(L('Đã lưu bài ', 'Saved: ') + (text('title', 90) or s['title']) + '.'); return back('#bai')

    @app.get('/quan-ly/xem/<i>/')
    @teacher
    def preview(i): return render_template('song.html', t=g.me, s=mine('song', i), back=url_for('manage') + '#bai', cls=None)

    @app.get('/quan-ly/xem/<i>/<f>')
    @teacher
    def preview_file(i, f): return song_file(mine('song', i)['id'], f)

    # ---- học viên: chỉ cần link lớp
    def klass(tok):
        c = one('SELECT * FROM class WHERE token=?', tok) or abort(404); return c, follow(one('SELECT * FROM teacher WHERE id=?', c['teacher']))

    def in_class(c, i): return one('SELECT s.* FROM song s JOIN lesson l ON l.song=s.id WHERE l.class=? AND s.id=?', c['id'], i) or abort(404)

    def song_file(i, f):
        if not re.fullmatch(r'score\.json|p\d{1,2}\.webp', f): abort(404)
        r = send_from_directory(f'{data}/songs/{i}', f); r.headers['Cache-Control'] = 'private, max-age=86400'; return r

    @app.get('/lop/<tok>/')
    def class_page(tok):
        c, t = klass(tok); return render_template('class.html', t=t, c=c, songs=rows('SELECT s.* FROM song s JOIN lesson l ON l.song=s.id WHERE l.class=? ORDER BY s.at DESC', c['id']))

    @app.get('/lop/<tok>/<i>/')
    def class_song(tok, i):
        c, t = klass(tok); s = in_class(c, i); run('INSERT INTO hit VALUES(?,?,?,1) ON CONFLICT DO UPDATE SET n=n+1', datetime.date.today().isoformat(), c['id'], i)
        return render_template('song.html', t=t, s=s, back=url_for('class_page', tok=tok), cls=c)

    @app.get('/lop/<tok>/<i>/<f>')
    def class_file(tok, i, f): return song_file(in_class(klass(tok)[0], i)['id'], f)

    @app.get('/logo/<int:i>')
    def logo(i): r = send_from_directory(data, f'logo-{i}.webp'); r.headers['Cache-Control'] = 'public, max-age=86400'; return r

    @app.errorhandler(404)
    def e404(_): return render_template('error.html', h=L('Không tìm thấy trang', 'Page not found'), m=L('Link có thể đã được đổi. Hãy hỏi lại giáo viên link mới của lớp.', 'The link may have been replaced. Ask your teacher for the new one.')), 404

    @app.errorhandler(413)
    def e413(_): return render_template('error.html', h=L('File quá lớn', 'File too large'), m=L('Mỗi file tối đa 20 MB.', 'The limit is 20 MB per file.')), 413
    return app


DUMMY = generate_password_hash(secrets.token_hex(8))  # tài khoản không có thật cũng tốn thời gian như thật


def limits():
    try:
        import resource; resource.setrlimit(resource.RLIMIT_CPU, (80, 80)); resource.setrlimit(resource.RLIMIT_FSIZE, (100 * MB, 100 * MB))
        if sys.platform == 'linux': resource.setrlimit(resource.RLIMIT_AS, (1500 * MB, 1500 * MB))
    except (ImportError, ValueError, OSError): pass
