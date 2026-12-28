# Open Piano Studio (Lớp Đàn)

[English](README.md) · **Tiếng Việt**

**Trang dạy piano của riêng giáo viên.** Tải sheet PDF bạn tự soạn lên, gửi học viên một link. Học viên nghe, tập chậm, lặp đoạn khó và tập bằng bàn phím máy tính, không cần tài khoản.

![Trang bài học](docs/demo.png)

## Có gì

- Đọc nốt từ PDF xuất từ MuseScore, con trỏ chạy theo nhạc ngay trên sheet.
- Chỉnh tốc độ 30–130%, nghe riêng từng tay, lặp lại đoạn đã chọn.
- Tập chờ đúng nốt bằng [keyboard-piano](https://github.com/huuhung11299/keyboard-piano).
- Chia bài theo lớp, mỗi lớp một link riêng, đổi link bất cứ lúc nào.
- Tên trang, logo, màu của giáo viên. Nhiều giáo viên dùng chung một máy chủ, không thấy bài của nhau.
- Giao diện tiếng Việt và tiếng Anh, giáo viên chọn tiếng cho học viên, ai cũng tự đổi được.
- Không theo dõi học viên, chỉ đếm số lượt mở bài.

## Cài đặt

Cần Python 3.12 trở lên.

```bash
export LOPDAN_LANG=vi
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m lopdan giao-vien co-an "Lớp piano cô An"   # in ra mật khẩu
.venv/bin/python -m lopdan chay --port 8080
```

Mở http://127.0.0.1:8080. Chạy lại lệnh `giao-vien` với cùng tên đăng nhập để đặt mật khẩu mới.

Khi đưa lên mạng, đặt sau một proxy có HTTPS (Caddy, nginx, Cloudflare Tunnel) và thêm biến môi trường:

| Biến | Việc |
|---|---|
| `LOPDAN_DATA` | Thư mục dữ liệu, mặc định `./data`. Sao lưu thư mục này là đủ |
| `LOPDAN_LANG` | Ngôn ngữ mặc định, `vi` hoặc `en` (bỏ trống là `en`) |
| `LOPDAN_HTTPS=1` | Cookie đăng nhập chỉ đi qua HTTPS |
| `LOPDAN_PROXY=1` | Tin địa chỉ khách do proxy gửi. Chỉ bật khi thật sự có proxy phía trước |

## Giới hạn

- Chỉ nghe được PDF xuất từ phần mềm soạn nhạc, thử nhiều nhất với MuseScore. Bản quét và ảnh chụp chỉ xem được.
- Dấu nhảy đoạn (D.S., D.C., Coda) chưa được chơi theo. Dấu lặp và khung 1, 2 thì có.
- Bản quá nhiều bè có thể đọc sai vài ô nhịp. Trang quản lý báo tỉ lệ đọc chắc để giáo viên nghe lại.
- Mỗi file tối đa 20 MB và 40 trang.

## Kiểm thử

`cd test && npm install && node e2e.mjs <sheet MuseScore.pdf>` (cần Chrome).

## Bản quyền

Mã nguồn theo [AGPL-3.0](LICENSE): được dùng, sửa, kinh doanh; cho người khác dùng bản đã sửa qua mạng thì phải công khai mã đã sửa. Tiếng đàn [Salamander Grand Piano](lopdan/static/piano/LICENSE.txt) của Alexander Holm, CC BY 3.0. `keyboard-piano.js` theo giấy phép MIT.

Giáo viên chịu trách nhiệm về quyền sử dụng sheet mình tải lên.
