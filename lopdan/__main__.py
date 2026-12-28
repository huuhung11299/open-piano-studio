"""python -m lopdan chay [--port 8080] | python -m lopdan giao-vien <tên đăng nhập> "<Tên trang>" (chạy lại để đặt mật khẩu mới)"""
import argparse, os
from .app import L, add_teacher, create_app

p = argparse.ArgumentParser(prog='lopdan'); s = p.add_subparsers(dest='cmd', required=True); r = s.add_parser('run', aliases=['chay'], help=L('chạy web', 'start the site')); r.add_argument('--host', default='127.0.0.1'); r.add_argument('--port', type=int, default=8080)
t = s.add_parser('teacher', aliases=['giao-vien'], help=L('tạo tài khoản giáo viên hoặc đặt lại mật khẩu', 'create a teacher or reset the password')); t.add_argument('user'); t.add_argument('name')
a = p.parse_args(); data = os.environ.get('LOPDAN_DATA', 'data')
if a.cmd in ('teacher', 'giao-vien'): print(L('Đăng nhập: ', 'Username: ') + a.user + L('\nMật khẩu: ', '\nPassword: ') + add_teacher(data, a.user, a.name))
else:
    from waitress import serve
    print(f'http://{a.host}:{a.port}'); serve(create_app(data), host=a.host, port=a.port, threads=8, max_request_body_size=21 << 20)
