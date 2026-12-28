"""python -m lopdan chay [--port 8080] | python -m lopdan giao-vien <tên đăng nhập> "<Tên trang>" (chạy lại để đặt mật khẩu mới)"""
import argparse, os
from .app import add_teacher, create_app

p = argparse.ArgumentParser(prog='lopdan'); s = p.add_subparsers(dest='cmd', required=True); r = s.add_parser('chay', help='chạy web'); r.add_argument('--host', default='127.0.0.1'); r.add_argument('--port', type=int, default=8080)
t = s.add_parser('giao-vien', help='tạo tài khoản giáo viên hoặc đặt lại mật khẩu'); t.add_argument('user'); t.add_argument('name')
a = p.parse_args(); data = os.environ.get('LOPDAN_DATA', 'data')
if a.cmd == 'giao-vien': print(f'Đăng nhập: {a.user}\nMật khẩu: {add_teacher(data, a.user, a.name)}')
else:
    from waitress import serve
    print(f'Lớp Đàn: http://{a.host}:{a.port}'); serve(create_app(data), host=a.host, port=a.port, threads=8, max_request_body_size=21 << 20)
