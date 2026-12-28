"""python -m lopdan.sheet <pdf> <thư mục ra>: PDF → ảnh từng trang + score.json. Chạy ở tiến trình riêng vì PDF là dữ liệu lạ."""
import sys, os, json
import pymupdf
from PIL import Image
from . import reader

W, MAX_PAGES = 1800, 40


def convert(pdf, out):
    os.makedirs(out, exist_ok=True); doc = pymupdf.open(pdf, filetype='pdf')
    if doc.needs_pass: raise SystemExit('PDF có mật khẩu, hãy bỏ mật khẩu rồi tải lại.')
    if not 0 < len(doc) <= MAX_PAGES: raise SystemExit(f'PDF phải có từ 1 đến {MAX_PAGES} trang.')
    try: sc = reader.read(pdf)
    except Exception as e: print('reader', repr(e), file=sys.stderr); sc = dict(measures=[], notes=[], order=[], bpm=None, quality=0)
    pages = []
    for i, p in enumerate(doc):
        c, ms = p.rect, [m for m in sc['measures'] if m['page'] == i]; z = W / c.width
        if c.height * z > W * 4: raise SystemExit('Trang PDF có khổ bất thường.')
        px = p.get_pixmap(matrix=pymupdf.Matrix(z, z), colorspace=pymupdf.csGRAY, alpha=False); im = Image.frombytes('L', (px.width, px.height), px.samples)
        box = im.point(lambda v: 255 if v < 200 else 0).getbbox(); k = 14 * z  # cắt lề trắng, chừa đủ chỗ quanh khuông
        if box: im = im.crop((max(0, int(box[0] - k)), max(0, int(box[1] - k)), min(im.width, int(box[2] + k)), min(im.height, int(box[3] + k)))); x, y = max(0, int(box[0] - k)) / z, max(0, int(box[1] - k)) / z
        else: x = y = 0
        im.save(f'{out}/p{i}.webp', quality=82, method=5); pages.append(dict(x=round(x, 2), y=round(y, 2), w=round(im.width / z, 2), h=round(im.height / z, 2)))
    n = sc['notes']; keep = dict(pages=pages, bpm=sc.get('bpm'), quality=sc['quality'], order=sc['order'],
        measures=[{k: m[k] for k in ('page', 'x0', 'x1', 'y0', 'y1', 'len')} for m in sc['measures']], notes=[{k: v[k] for k in ('m', 't', 'd', 'p', 's', 'x')} | dict(h=int(bool(v.get('h', v.get('held'))))) for v in n])
    json.dump(keep, open(f'{out}/score.json', 'w'), separators=(',', ':'), default=float)
    print(json.dumps(dict(pages=len(pages), quality=sc['quality'], bpm=sc.get('bpm') and float(sc['bpm']), playable=len(n) > 8)))


if __name__ == '__main__': convert(sys.argv[1], sys.argv[2])
