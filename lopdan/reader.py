"""Đọc nốt chính xác từ PDF do MuseScore xuất (vector + font nhạc). Không phải OCR.
read(path) -> dict: pages, measures, notes, order (thứ tự chơi có lặp), bpm, quality"""
import sys, json, re, collections
from fractions import Fraction as F
import pymupdf

# ký hiệu: SMuFL (MuseScore 3/4) và font MScore đời cũ (MuseScore 2)
HEAD = {0xE0A4: 1, 0xE0A3: 2, 0xE0A2: 4, 0xE0A0: 8, 0xE12D: 1, 0xE12C: 2, 0xE12B: 4, 0xE0A9: 1}
REST = {0xE4E3: 4, 0xE4E4: 2, 0xE4E5: 1, 0xE4E6: F(1, 2), 0xE4E7: F(1, 4), 0xE4E8: F(1, 8), 0xE4E9: F(1, 16),
        0xE100: 4, 0xE101: 2, 0xE107: 1, 0xE109: F(1, 2), 0xE10A: F(1, 4), 0xE10B: F(1, 8), 0xE4F4: 4}
FULL = {0xE4E3, 0xE100}
FLAG = {0xE240: 1, 0xE241: 1, 0xE242: 2, 0xE243: 2, 0xE244: 3, 0xE245: 3, 0xE246: 4, 0xE247: 4,
        0xE190: 1, 0xE194: 1, 0xE191: 2, 0xE197: 2, 0xE195: 2, 0xE192: 3, 0xE196: 3, 0xE198: 3}
ACC = {0xE260: -1, 0xE261: 0, 0xE262: 1, 0xE263: 2, 0xE264: -2, 0xE114: -1, 0xE113: 0, 0xE10E: 1, 0xE11A: 2, 0xE11E: -2}
# khoá: (bậc diatonic của dòng dưới cùng, dịch quãng 8). C4 = 28
CLEF = {0xE050: (30, 0), 0xE053: (30, 1), 0xE052: (30, -1), 0xE062: (18, 0), 0xE065: (18, 1), 0xE064: (18, -1),
        0xE19E: (30, 0), 0xE19C: (18, 0), 0xE19F: (30, 0), 0xE1D8: (30, 0), 0xE19D: (18, 0), 0xE05C: (24, 0)}
DOT = {0xE1E7, 0xE127}
SEMI = [0, 2, 4, 5, 7, 9, 11]
SHARP, FLAT = [3, 0, 4, 1, 5, 2, 6], [6, 2, 5, 1, 4, 0, 3]


class Page: pass


def load(pg):
    P = Page(); P.w, P.h = pg.rect.width, pg.rect.height
    P.hl, P.vl, P.quads, P.curves, P.g, P.text = [], [], [], [], [], []
    for d in pg.get_drawings():
        it = d['items']; kinds = ''.join(i[0] for i in it); r = d['rect']
        if d['type'] == 'f' and kinds in ('llll', 'lll') or d['type'] == 'f' and kinds in ('re', 'qu'):
            fill = d.get('fill') or (0, 0, 0)
            if min(fill) > .8 or r.width > .8 * P.w: continue
            if kinds == 're' or kinds == 'qu':
                pts = [r.tl, r.tr, r.br, r.bl] if kinds == 're' else [it[0][1].ul, it[0][1].ur, it[0][1].lr, it[0][1].ll]
            else: pts = [i[1] for i in it]
            if r.height < 1.2 and r.width > 8: P.hl.append((r.x0, r.x1, (r.y0 + r.y1) / 2, r.height))
            elif r.width < 3.5 and r.height > 6: P.vl.append(((r.x0 + r.x1) / 2, r.y0, r.y1, r.width))
            else: P.quads.append([(p.x, p.y) for p in pts])
            continue
        if 'c' in kinds and len(it) <= 4 and kinds.count('c') >= 1:
            c = it[0]
            if c[0] == 'c': P.curves.append((c[1].x, c[1].y, c[4].x, c[4].y))
            continue
        for i in it:
            if i[0] != 'l': continue
            a, b = i[1], i[2]; w = d.get('width') or 0
            if abs(a.y - b.y) < .15 and abs(a.x - b.x) > .5: P.hl.append((min(a.x, b.x), max(a.x, b.x), a.y, w))
            elif abs(a.x - b.x) < .15: P.vl.append((a.x, min(a.y, b.y), max(a.y, b.y), w))
            elif w > 1.2: P.quads.append([(a.x, a.y - w / 2), (b.x, b.y - w / 2), (b.x, b.y + w / 2), (a.x, a.y + w / 2)])
    for b in pg.get_text('rawdict')['blocks']:
        for l in b.get('lines', []):
            for s in l['spans']:
                t = ''.join(c['c'] for c in s['chars'])
                if t.strip() and ord(t.strip()[0]) < 0xE000:
                    P.text.append((s['chars'][0]['origin'][0], s['chars'][0]['origin'][1], t, s['size'], s['font'], s['bbox']))
                for c in s['chars']:
                    o = ord(c['c'])
                    if 0xE000 <= o or ('MScore' in s['font'] and c['c'].isdigit()):
                        P.g.append((o, c['origin'][0], c['origin'][1], s['size']))
    v = []  # vạch nhịp bị vẽ thành từng đoạn chạm nhau
    for a in sorted(P.vl, key=lambda a: (round(a[0], 1), a[1])):
        for i in range(len(v) - 1, max(-1, len(v) - 12), -1):
            b = v[i]
            if abs(b[0] - a[0]) < .12 and b[1] - .1 <= a[1] <= b[2] + .6 and abs(b[3] - a[3]) < .1: v[i] = (a[0], b[1], max(b[2], a[2]), a[3]); break
        else: v.append(a)
    P.vb = v
    return P


def staves(P):
    rows = collections.defaultdict(list)
    for x0, x1, y, w in P.hl: rows[round(y * 5)].append((x0, x1, y, w))
    lines = []
    for k in sorted(rows):
        seg = sorted(rows[k]); cur = list(seg[0])
        for s in seg[1:]:
            if s[0] <= cur[1] + 1.5: cur[1] = max(cur[1], s[1])
            else: lines.append(cur); cur = list(s)
        lines.append(cur)
    lines = sorted([l for l in lines if l[1] - l[0] > 60], key=lambda l: l[2])
    m = []
    for l in lines:
        for q in m:
            if abs(q[2] - l[2]) < .3 and l[0] <= q[1] + 2 and l[1] >= q[0] - 2: q[0] = min(q[0], l[0]); q[1] = max(q[1], l[1]); break
        else: m.append(l)
    out, i = [], 0
    while i + 4 < len(m):
        g = m[i:i + 5]; d = [g[j + 1][2] - g[j][2] for j in range(4)]
        lx, ty, by = g[0][0], g[0][2], g[4][2]  # khuông thật luôn mở đầu bằng khoá nhạc; dòng kẻ phụ dính nhau thì không
        if any(o in CLEF and -3 < x - lx < 40 and ty - 4 <= y <= by + 4 for o, x, y, z in P.g) and max(d) - min(d) < .5 and 2.5 < d[0] < 12 and max(x[0] for x in g) - min(x[0] for x in g) < 4:
            out.append(dict(x0=min(x[0] for x in g), x1=max(x[1] for x in g), top=g[0][2], bot=g[4][2], sp=(g[4][2] - g[0][2]) / 4)); i += 5
        else: i += 1
    return out


def systems(P, st):
    S = []
    for s in st:
        if S:
            a = S[-1][-1]
            if any(v[1] <= a['bot'] - a['sp'] and v[2] >= s['top'] + s['sp'] and v[1] >= S[-1][0]['top'] - 2 for v in P.vb if v[2] - v[1] > s['top'] - a['bot'] + 2 * s['sp'] and s['x0'] - 3 <= v[0] <= s['x1'] + 3):
                S[-1].append(s); continue
        S.append([s])
    return S


def pitch(st, clef, y):
    pos = round((st['bot'] - y) / (st['sp'] / 2)); return clef[0] + pos + 7 * clef[1], pos


def midi(dia, alt): return 12 * (dia // 7) + SEMI[dia % 7] + alt + 12


def keysig(st, clef, accs):
    """accs: [(x, y, alt)] đã sắp theo x -> dict bậc->alt, số dấu khớp"""
    accs = [a[:3] for a in accs]
    for order, a in ((SHARP, 1), (FLAT, -1)):
        n = 0
        for x, y, alt in accs:
            if n < 7 and alt == a and pitch(st, clef, y)[0] % 7 == order[n]: n += 1
            else: break
        if n: return {order[i]: a for i in range(n)}, n
    return {}, 0


def read_system(P, sy, carry):
    sp = sy[0]['sp']; X0, X1 = sy[0]['x0'], max(s['x1'] for s in sy)
    top, bot = sy[0]['top'], sy[-1]['bot']; n = len(sy)
    size = 4 * sp
    # vạch nhịp: phủ đúng một khuông (hoặc cả hệ) ở MỌI khuông
    bars = []
    for x, y0, y1, w in sorted(P.vb):
        if not (X0 - 3 <= x <= X1 + 4): continue
        hit = [i for i, s in enumerate(sy) if y0 <= s['top'] + .35 * sp and y1 >= s['bot'] - .35 * sp and y0 >= top - .6 * sp and y1 <= bot + .6 * sp and (abs(y0 - s['top']) < .35 * sp or any(abs(y0 - q['top']) < .35 * sp for q in sy)) and any(abs(y1 - q['bot']) < .35 * sp for q in sy)]
        if hit: bars.append((x, set(hit), w))
    full = [v[0] for v in P.vb if X0 + 3 * sp < v[0] <= X1 + 4 and abs(v[1] - top) < .4 * sp and abs(v[2] - bot) < .4 * sp]
    joint = [b for b in bars if len(set().union(*(q[1] for q in bars if abs(q[0] - b[0]) < .2))) == n]
    sep = {round(b[0]) for b in joint if b[0] > X0 + 3 * sp}; bars = joint
    if n > 1 and len({round(f) for f in full}) >= .3 * len(sep) and full: bars = [b for b in bars if b[0] <= X0 + 3 * sp or any(abs(b[0] - f) < 1.3 * sp for f in full)]
    cols = []
    for x, h, w in bars:
        if cols and x - cols[-1][1] < 1.3 * sp: cols[-1][1] = x; cols[-1][2] |= h; cols[-1][3] = max(cols[-1][3], w)
        else: cols.append([x, x, set(h), w])
    cols = [c for c in cols if len(c[2]) == n]
    edges = [c for c in cols if c[0] > X0 + 3 * sp]
    G = [g for g in P.g if X0 - 2 * sp <= g[1] <= X1 + 2 * sp]

    def near(y): return min(range(n), key=lambda i: max(sy[i]['top'] - y, y - sy[i]['bot'], 0))
    def inside(y, m=9): return top - m * sp <= y <= bot + m * sp
    heads = [dict(x=x, y=y, dur=HEAD[o], w=(1.18 if HEAD[o] < 4 else 1.7) * s / 4, grace=s < .82 * size, s=s) for o, x, y, s in G if o in HEAD and inside(y, 10)]
    own = getattr(P, 'own', None)
    heads = [h for h in heads if own(h['y']) is sy]
    ledg = [(a, b, y) for a, b, y, w in P.hl if b - a < 4.5 * sp]
    for h in heads:
        i = near(h['y'])
        for a, b in zip(range(n), range(1, n)):
            A, B = sy[a], sy[b]
            if A['bot'] + .7 * sp < h['y'] < B['top'] - .7 * sp:
                la = any(abs(y - A['bot'] - sp) < .2 * sp and p - .3 * sp < h['x'] + h['w'] / 2 < q + .3 * sp for p, q, y in ledg)
                lb = any(abs(y - B['top'] + sp) < .2 * sp and p - .3 * sp < h['x'] + h['w'] / 2 < q + .3 * sp for p, q, y in ledg)
                if la != lb: i = a if la else b
        h['st'] = i
        s = sy[i]; h['off'] = abs((s['bot'] - h['y']) / (sp / 2) - round((s['bot'] - h['y']) / (sp / 2)))
    # đuôi nốt
    def isbar(v): return any(c[0] - .1 <= v[0] <= c[1] + .1 for c in cols) and any(abs(v[1] - s['top']) < .35 * sp or abs(v[1] - s['bot']) < .35 * sp for s in sy) and any(abs(v[2] - s['bot']) < .35 * sp or abs(v[2] - s['top']) < .35 * sp for s in sy)
    stems = [v for v in P.vl if v[2] - v[1] > 1.2 * sp and v[3] < .45 * sp and X0 <= v[0] <= X1 + sp and not isbar(v)]
    stems = [dict(x=v[0], y0=v[1], y1=v[2], h=[]) for v in stems]
    for h in heads:
        h['stem'] = None
        if h['dur'] >= 4: continue
        c = [s for s in stems if s['y0'] - .45 * sp <= h['y'] <= s['y1'] + .45 * sp and min(abs(s['x'] - h['x']), abs(s['x'] - h['x'] - h['w'])) < .28 * sp]
        if c: h['stem'] = min(c, key=lambda s: min(abs(s['x'] - h['x']), abs(s['x'] - h['x'] - h['w']))); h['stem']['h'].append(h)
    stems = [s for s in stems if s['h']]
    for s in stems:  # hợp âm nằm giữa hai khuông: cả chùm thuộc về một khuông
        if len({h['st'] for h in s['h']}) > 1:
            ys = [h['y'] for h in s['h']]; tip = s['y0'] if min(ys) - s['y0'] > s['y1'] - max(ys) else s['y1']
            k = near(tip)
            for h in s['h']: h['st'] = k
    beams = []
    for q in P.quads:
        xs = [p[0] for p in q]; ys = [p[1] for p in q]; a, b = min(xs), max(xs)
        if b - a < .6 * sp or max(ys) < top - 12 * sp or min(ys) > bot + 12 * sp: continue
        L = [p[1] for p in q if p[0] < (a + b) / 2]; R = [p[1] for p in q if p[0] >= (a + b) / 2]
        if len(L) != 2 or len(R) != 2: continue
        th = abs(L[0] - L[1])
        if not .2 * sp < th < .9 * sp: continue
        beams.append((a, b, sum(L) / 2, sum(R) / 2))
    par = {}
    def find(a):
        while par.setdefault(a, a) != a: a = par[a]
        return a
    for i, s in enumerate(stems):
        ys = [h['y'] for h in s['h']]; s['up'] = min(ys) - s['y0'] > s['y1'] - max(ys)
        s['nb'] = 0; s['g'] = i; find(i)
    for a, b, ya, yb in beams:
        on = []
        for i, s in enumerate(stems):
            if a - .25 * sp <= s['x'] <= b + .25 * sp:
                y = ya + (yb - ya) * (s['x'] - a) / (b - a)
                if s['y0'] - .5 * sp <= y <= s['y1'] + .5 * sp: s['nb'] += 1; on.append(i)
        for i in on[1:]: par[find(i)] = find(on[0])
    for i, s in enumerate(stems): s['g'] = find(i)
    for o, x, y, z in G:
        if o in FLAG:
            c = [s for s in stems if abs(s['x'] - x) < .5 * sp and s['y0'] - sp <= y <= s['y1'] + sp]
            if c: min(c, key=lambda s: abs(s['x'] - x))['nb'] += FLAG[o]
    dots = sorted((x, y) for o, x, y, z in G if o in DOT)
    for h in heads:
        r = h['x'] + h['w']
        d = [x for x, y in dots if 0 <= x - r + .1 * sp and x - r < 3.2 * sp and -.75 * sp <= y - h['y'] <= .3 * sp + (.45 * sp)]
        h['dots'] = len({round(x / (.3 * sp)) for x in d}) if d else 0
        if h['dots'] and min(d) - r > 1.9 * sp: h['dots'] = 0
        h['dots'] = min(h['dots'], 2)
    # sự kiện: hợp âm + dấu lặng
    ev = []
    for s in stems:
        g = all(h['grace'] for h in s['h'])
        base = min(s['h'], key=lambda h: abs((h['x'] + h['w'] if s['up'] else h['x']) - s['x']))
        d = F(max(h['dur'] for h in s['h'])); d = d if d >= 2 else F(1, 2 ** s['nb'])
        k = min(2, max(h['dots'] for h in s['h'])); d *= {0: 1, 1: F(3, 2), 2: F(7, 4)}[k]
        ev.append(dict(x=base['x'], d=d, h=s['h'], st=min(h['st'] for h in s['h']), grace=g, up=s['up'], stem=s))
    whole = [h for h in heads if h['dur'] >= 4]
    for h in sorted(whole, key=lambda h: (h['st'], h['x'])):
        for e in ev:
            if e.get('whole') and e['st'] == h['st'] and abs(e['x'] - h['x']) < 1.9 * sp: e['h'].append(h); break
        else: ev.append(dict(x=h['x'], d=F(h['dur']) * (F(3, 2) if h['dots'] else 1), h=[h], st=h['st'], grace=False, whole=1, up=None, stem=None))
    lone = [h for h in heads if h['dur'] < 4 and not h['stem']]
    lone = [h for h in lone if not any(k is not h and k['stem'] and abs(k['y'] - h['y']) < .2 * sp and abs(k['x'] - h['x']) < .5 * sp for k in heads)]
    lost = len(lone)
    for h in lone: ev.append(dict(x=h['x'], d=F(h['dur']), h=[h], st=h['st'], grace=h['grace'], up=None, stem=None, lone=1))
    for o, x, y, z in G:
        if o in REST and inside(y, 5) and own(y) is sy and z > .8 * size:
            i = near(y); d = F(REST[o])
            k = [1 for a, b in dots if 0 < a - x < 2.6 * sp and abs(b - y) < 1.3 * sp and not any(abs(h['x'] + h['w'] - a) < .9 * sp and abs(h['y'] - b) < .8 * sp for h in heads)]
            ev.append(dict(x=x, d=d * (F(3, 2) if k else 1), h=[], st=i, grace=False, full=o in FULL, rest=1, up=None, stem=None))
    # khoá, hoá biểu, nhịp
    marks = []
    for o, x, y, z in G:
        if o in CLEF and own(y) is sy: marks.append((x, near(y), 'c', CLEF[o]))
    accs = [(x, y, ACC[o], near(y), z) for o, x, y, z in G if o in ACC and own(y) is sy]
    note_acc, key_acc = [], collections.defaultdict(list)
    for a in sorted(accs):
        c = [h for h in heads if abs(h['y'] - a[1]) < .3 * sp and 0 < h['x'] - a[0] < 5.2 * sp]
        zone = a[0] < X0 + 14 * sp or any(0 < a[0] - b[0] < 10 * sp for b in cols)
        c = [h for h in c if not any(a[0] < e[0] < h['x'] for e in edges)]
        (note_acc.append((a, min(c, key=lambda h: h['x']))) if c else key_acc[a[3]].append(a))
    first = min([e['x'] for e in ev], default=X1)
    keyat = []
    for i in range(n):
        cl = [m for m in marks if m[1] == i]; c0 = min(cl)[3] if cl else carry['clef'].get(i, (30, 0) if i < n - 1 else (18, 0))
        # đầu hệ: gồm cả dấu vô tình trùng dòng với nốt gần đó
        al = sorted(a for a in accs if a[3] == i and a[0] < first - .2 * sp and a[0] > X0 + 1.5 * sp)
        k, m = keysig(sy[i], c0, al)
        if not m and len(al) > 1:  # hoá biểu in lạ (Loser, tay trái): đàn piano hai khuông cùng hoá biểu, lấy của khuông kia
            for j in range(n):
                cj = [q for q in marks if q[1] == j]; bl = sorted(a for a in accs if a[3] == j and a[0] < first - .2 * sp and a[0] > X0 + 1.5 * sp)
                kj, mj = keysig(sy[j], min(cj)[3] if cj else carry['clef'].get(j, (30, 0) if j < n - 1 else (18, 0)), bl)
                if j != i and mj == len(al) and all(a[2] == b[2] for a, b in zip(al, bl)): k, m = kj, mj; break
        if m:
            used = {a[0] for a in al[:m]}
            note_acc = [(a, h) for a, h in note_acc if not (a[3] == i and a[0] in used)]
        keyat.append((X0 - 9, i, k))
        rest_ = [a for a in key_acc[i] if a[0] > first]
        grp = []
        for a in rest_:
            if grp and a[0] - grp[-1][-1][0] < 2.2 * sp: grp[-1].append(a)
            else: grp.append([a])
        for g in grp:
            if not any(0 < g[0][0] - b[1] < 4 * sp for b in cols) and not any(0 < b[0] - g[-1][0] < 3 * sp for b in cols): continue
            c = max([m for m in marks if m[1] == i and m[0] < g[0][0]], default=(0, i, 'c', c0))[3]
            k, m = keysig(sy[i], c, [a for a in g if a[2] != 0]); keyat.append((g[0][0], i, k))
    ts = []
    for o, x, y, z in G:
        v = o - 0xE080 if 0xE080 <= o <= 0xE089 else int(chr(o)) if o < 128 else None
        if v is not None:
            for s in sy:
                if s['top'] <= y <= s['bot'] + .3 * sp and z > .7 * size: ts.append((round(x), y < (s['top'] + s['bot']) / 2 + .6 * sp and abs(y - s['bot']) > .7 * sp, v, x, s['top']))
        if o in (0xE08A, 0xE08B): ts.append((round(x), None, 4 if o == 0xE08A else 2, x, sy[0]['top']))
    sigs = []
    for x in sorted({t[0] for t in ts}):
        if sigs and x - sigs[-1][0] < 2.5 * sp: continue
        q = [t for t in ts if 0 <= t[0] - x < 2.5 * sp and t[4] == min(u[4] for u in ts if 0 <= u[0] - x < 2.5 * sp)]
        if q[0][1] is None: sigs.append((q[0][3], F(4))); continue
        q = sorted(q, key=lambda t: t[3])
        a = ''.join(str(t[2]) for t in q if t[1]); b = ''.join(str(t[2]) for t in q if not t[1])
        if a and b and int(b): sigs.append((q[0][3], F(int(a) * 4, int(b))))
    # 8va
    ott = []
    for o, x, y, z in G:
        if o in (0xE510, 0xE511, 0xE512, 0xE516, 0xE514, 0xE515, 0xE51C): ott.append((x, y, 2 if o in (0xE514, 0xE515) else 1))
    for x, y, t, z, f, b in P.text:
        if re.fullmatch(r'\s*(8|8va|8vb|15ma)\s*', t) and 'MScore' not in f and X0 < x < X1 and own(y) is sy and (y < top or y > bot): ott.append((x, y, 2 if '15' in t else 1))
    ospan = []
    for x, y, k in ott:
        seg = sorted((a, b) for a, b, yy, w in P.hl if abs(yy - y) < 2.6 * sp and b - a < 60 * sp and a > x - .5 * sp and not any(abs(yy - (s['top'] + j * sp)) < .3 for s in sy for j in range(-8, 13)))
        e = x + 2 * sp
        for a, b in seg:
            if a - e < 3 * sp: e = max(e, b)
        i = near(y); up = y < sy[i]['top']
        if e > x + 3 * sp: ospan.append((x - sp, e + .5 * sp, i, 12 * k if up else -12 * k))
    if carry.get('dbg'): print('ott', ospan, 'sig', sigs, 'key', keyat, 'bars', [round(c[0]) for c in cols])
    # ô nhịp
    xs = [X0] + [c[0] for c in edges]
    if not edges or X1 - edges[-1][1] > 4 * sp: xs.append(X1)
    acc = collections.defaultdict(dict); M = []
    b0 = max(first - 3.0 * sp, X0)
    for i in range(len(xs) - 1):
        a, b = xs[i], xs[i + 1]
        es = [e for e in ev if a - .1 * sp < e['x'] < b]
        for s in sigs:
            if a - .5 * sp <= s[0] < b - 3.5 * sp: carry['len'] = s[1]
        M.append(dict(x0=max(a, b0) if i == 0 else a, x1=b, ev=es, len=carry['len']))
    for s in sigs:
        if s[0] >= xs[-1] - 4 * sp: carry['len'] = s[1]
    for m in M:
        mem = {}
        for e in sorted(m['ev'], key=lambda e: e['x']):
            for h in e['h']:
                i = h['st']; cl = [q for q in marks if q[1] == i and q[0] < h['x']]
                c = max(cl)[3] if cl else carry['clef'].get(i, (30, 0) if i < n - 1 else (18, 0))
                dia, _ = pitch(sy[i], c, h['y'])
                k = max([q for q in keyat if q[1] == i and q[0] < h['x']], key=lambda q: q[0])[2]
                for a, hh in note_acc:
                    if hh is h or (abs(hh['y'] - h['y']) < .1 and hh['st'] == i and abs(hh['x'] - h['x']) < 1.3 * sp): mem[(i, dia)] = a[2]
                alt = mem.get((i, dia), k.get(dia % 7, 0))
                h['p'] = midi(dia, alt) + sum(o[3] for o in ospan if o[2] == i and o[0] <= h['x'] <= o[1])
    for i in range(n):
        cl = [q for q in marks if q[1] == i]
        if cl: carry['clef'][i] = max(cl)[3]
    # dấu lặp
    rd = collections.Counter()
    for o, x, y, z in G:
        if o in (0xE044, 0xE127) or o in (0xE040, 0xE041, 0xE043):
            for j, c in enumerate(cols):
                for s in sy:
                    if min(abs(y - s['top'] - 1.5 * sp), abs(y - s['top'] - 2.5 * sp)) < .35 * sp:
                        if 0 < x - c[1] < 1.3 * sp and not any(abs(h['x'] + h['w'] - x) < 1.4 * sp and h['x'] > c[1] for h in heads): rd[(j, 'S')] += 1
                        if 0 < c[0] - x < 1.5 * sp and not any(0 < x - h['x'] - h['w'] < 1.4 * sp for h in heads): rd[(j, 'E')] += 1
    for (j, k), v in rd.items():
        if v < 2: continue
        x = cols[j][0]
        for m in M:
            if k == 'S' and abs(m['x0'] - x) < 1.5 * sp or k == 'S' and x <= M[0]['x0'] and m is M[0]: m['rs'] = 1
            if k == 'E' and abs(m['x1'] - x) < 1.5 * sp: m['re'] = 1
    for x, y, t, z, f, b in P.text:
        q = re.fullmatch(r'\s*([1-4])\.(?:\s*[,-]?\s*([2-4])\.)?\s*', t)
        if q and top - 14 * sp < y < top - 1.2 * sp and own(y) is sy:
            seg = [(p, r) for p, r, yy, w in P.hl if -2.6 * sp < yy - y < .3 * sp and p - 1.5 * sp <= x <= r and r - p > 4 * sp]
            if seg:
                p, r = max(seg, key=lambda v: v[1] - v[0])
                for m in M:
                    if min(m['x1'], r) - max(m['x0'], p) > .5 * (m['x1'] - m['x0']): m['volta'] = [int(v) for v in q.groups() if v]
    # chùm ba
    tup = [(sum(b[0::2]) / 2, y, int(t)) for x, y, t, z, f, b in P.text if t.strip() in ('3', '5', '6', '7') and z < 14 and own(y) is sy for t in [t.strip()]]
    tup += [(x + .5 * sp, y, o - 0xE880) for o, x, y, z in G if 0xE883 <= o <= 0xE887]
    ties = [(a, b, c, d) if a < c else (c, d, a, b) for a, b, c, d in P.curves]
    for m in M: m.update(sp=sp, tup=tup, top=top, bot=bot)
    for h in heads:
        h['tie'] = h['tin'] = False
        r = h['x'] + h['w'] / 2
        for a, b, c, d in ties:
            if abs(b - d) > .45 * sp: continue
            if -.6 * sp < a - r < 1.6 * sp + h['w'] / 2 and abs(b - h['y']) < 1.35 * sp:
                t = [k for k in heads if k['st'] == h['st'] and abs(k['y'] - h['y']) < .2 * sp and k['x'] > h['x'] + .8 * sp and abs(k['x'] + k['w'] / 2 - c) < 1.9 * sp]
                if t or c > X1 - 2.5 * sp or any(abs(c - e[0]) < 1.5 * sp for e in edges): h['tie'] = True
    return M, lost, heads


def solve(m, tuplets=(), tol=1.35, mode=0):
    """thời điểm từng sự kiện trong ô; trả (điểm lệch, tổng dài, [(ev, t, d)])"""
    sp = m['sp']; L = m['len']
    es = sorted([e for e in m['ev'] if not e['grace']], key=lambda e: e['x'])
    if not es: return 0, L, []
    dur = {}
    for e in es:
        d = e['d']
        if e.get('full') and sum(1 for q in es if q['st'] == e['st']) == 1: d = L
        for ids, r in tuplets:
            if id(e) in ids: d = d * r
        dur[id(e)] = d
    beats = [e for e in es if not (e.get('full') and dur[id(e)] == L)]
    out = [(e, F(0), L) for e in es if e.get('full') and dur[id(e)] == L]
    cols = []
    for e in beats:
        if cols and e['x'] - cols[-1][0]['x'] < tol * sp: cols[-1].append(e)
        else: cols.append([e])
    ends = []; who = []; t = F(0); bad = 0
    for i, c in enumerate(cols):
        if i:
            f = [q for q in ends if q > t]
            if not f: bad += 5; break
            if mode:  # ưu tiên khuông có nốt tại cột này: khuông kia có thể giấu dấu lặng
                by = [{q for q, s in who if s == k and q > t} for k in {e['st'] for e in c}]
                by = [b for b in by if b]; com = set.intersection(*by) if by else set()
                t = min(com) if com else min(set().union(*by)) if by else min(f)
            else: t = min(f)
        for e in c: ends.append(t + dur[id(e)]); who.append((t + dur[id(e)], e['st'])); out.append((e, t, dur[id(e)]))
    T = max(ends, default=L)
    # mọi giọng phải khép ở đúng cuối ô
    bad += abs(float(T - L)) * 2
    per = [max([t + d for e, t, d in out if e['st'] == s] or [L]) for s in {e['st'] for e in es}]
    bad += .5 * sum(1 for p in per if p != T)
    # một giọng (cùng khuông, cùng chiều đuôi) không được chồng lên chính nó
    v = collections.defaultdict(list)
    for e, t, d in out:
        if e['up'] is not None: v[(e['st'], e['up'])].append((t, d))
    for q in v.values():
        q.sort(key=lambda z: z[0])
        bad += .5 * sum(1 for a, b in zip(q, q[1:]) if a[0] + a[1] > b[0])
    return bad, T, out


def groups(m):
    """các nhóm có thể là chùm ba: có số 3 phía trên/dưới"""
    sp = m['sp']; res = []; es = sorted([e for e in m['ev'] if not e['grace']], key=lambda e: e['x'])
    bg = collections.defaultdict(list)
    for e in es:
        if e['stem'] and e['stem']['nb']: bg[e['stem']['g']].append(e)
    for x, y, n in m['tup']:
        if not m['x0'] < x < m['x1']: continue
        r = {3: F(2, 3), 5: F(4, 5), 6: F(2, 3), 7: F(4, 7)}[n]; best = None
        for g in bg.values():
            for i in range(len(g)):
                for j in range(i + 1, len(g)):
                    q = g[i:j + 1]
                    if sum(e['d'] for e in q) not in (n * min(e['d'] for e in q), n * F(1, 2), n * F(1, 4)): continue
                    c = (q[0]['x'] + q[-1]['x']) / 2 + .6 * sp
                    if abs(c - x) < 1.5 * sp and (best is None or abs(c - x) < best[0]): best = (abs(c - x), q)
        if not best:
            for s in {e['st'] for e in es}:
                g = [e for e in es if e['st'] == s]
                for i in range(len(g)):
                    for j in range(i + 1, min(i + 7, len(g))):
                        q = g[i:j + 1]
                        if sum(e['d'] for e in q) not in (n * F(1), n * F(1, 2), n * F(1, 4)): continue
                        c = (q[0]['x'] + q[-1]['x']) / 2 + .6 * sp
                        if abs(c - x) < 1.6 * sp and (best is None or abs(c - x) < best[0]): best = (abs(c - x), q)
        if best: res.append(({id(e) for e in best[1]}, r))
    auto = []
    for g in bg.values():
        if len(g) in (3, 6) and len({e['d'] for e in g}) == 1: auto.append(({id(e) for e in g}, F(2, 3)))
    return res, auto


def fit(m):
    marked, auto = groups(m); best = None
    subs = [marked, []] if marked else [[]]
    if auto: subs += [auto] + [[a] for a in auto]
    for k, tp in enumerate(subs):
        for tol in (1.35, .9, 1.7, .5, 2.7):
            for mode in (0, 1):
                r = solve(m, tp, tol, mode); s = r[0] + (.01 * k)
                if best is None or s < best[0]: best = (s, r[1], r[2])
                if best[0] == 0: return best
    if best[0] >= .5:
        q = anchor(m, subs)
        if q: return q
    return best


def anchor(m, subs):
    """một khuông đủ phách thì lấy nó làm thước, khuông kia đặt theo vị trí ngang"""
    sp = m['sp']; L = m['len']; main = [e for e in m['ev'] if not e['grace']]
    for s in sorted({e['st'] for e in main}, key=lambda s: -sum(1 for e in main if e['st'] == s)):
        for tp in subs:
            r = solve(dict(m, ev=[e for e in main if e['st'] == s]), tp)
            if r[0] >= .4 or len(r[2]) < 2: continue
            pts = sorted({(e['x'], t) for e, t, d in r[2]}) + [(m['x1'], L)]; out = list(r[2])
            for k in {e['st'] for e in main} - {s}:
                o = sorted([e for e in main if e['st'] == k], key=lambda e: e['x']); ts = []
                for e in o:
                    c = min(pts, key=lambda p: abs(p[0] - e['x']))
                    if abs(c[0] - e['x']) < 1.2 * sp: ts.append(c[1]); continue
                    a = max([p for p in pts if p[0] <= e['x']], default=pts[0]); b = min([p for p in pts if p[0] > e['x']], default=pts[-1])
                    ts.append(F(round(float(a[1] + (b[1] - a[1]) * F((e['x'] - a[0]) / max(1e-6, b[0] - a[0])).limit_denominator(1000)) * 8), 8))
                for e, t in zip(o, ts):
                    nx = min([u for u in ts if u > t], default=L); out.append((e, t, min(e['d'], max(nx - t, F(1, 8)))))
            return .45, L, out
    return None


def read(path, dbg=False):
    doc = pymupdf.open(path); pages = []; MM = []; notes = []; lost = 0
    carry = dict(clef={}, len=F(4), dbg=dbg); bpm = None; texts = []; nst = []
    for pi, pg in enumerate(doc):
        P = load(pg); st = staves(P); SY = systems(P, st); pages.append(dict(w=P.w, h=P.h))
        def own(y, SY=SY): return min(SY, key=lambda s: max(s[0]['top'] - y, y - s[-1]['bot'], 0))
        P.own = own
        for t in P.text: texts.append((pi, t[2]))
        if bpm is None:
            for o, x, y, z in P.g:
                if o in (0xECA5, 0xE1D5, 0xECA7, 0xECA3) or 'q' == o:
                    s = ''.join(t[2] for t in sorted(P.text) if abs(t[1] - y) < 4 and 0 < t[0] - x < 60)
                    q = re.search(r'=\s*(\d{2,3})', s)
                    if q:
                        dotted = any(g[0] == 0xECB7 and 0 < g[1] - x < 14 and abs(g[2] - y) < 6 for g in P.g)
                        bpm = int(q[1]) * {0xECA7: .5, 0xECA3: 2}.get(o, 1) * (1.5 if dotted else 1); break
        for si, sy in enumerate(SY):
            nst.append(len(sy)); M, lo, _ = read_system(P, sy, carry); lost += lo
            for m in M:
                if not m['ev'] and m['x1'] - m['x0'] < 6 * m['sp']: continue
                s, T, out = fit(m); i = len(MM)
                L = m['len'] if T >= m['len'] or i else T
                if T > m['len']: L = T
                if s >= .4 and any(max([t + d for e, t, d in out if e['st'] == k] or [0]) == m['len'] for k in range(len(sy))): L = m['len']
                if s < 1 and T < m['len']: L = T
                MM.append(dict(page=pi, sys=si, x0=m['x0'], x1=m['x1'], y0=m['top'], y1=m['bot'], len=float(L), ok=(s < .4 or (i == 0 and T < m['len'])), s=round(float(s), 2),
                               rs=m.get('rs', 0), re=m.get('re', 0), volta=m.get('volta')))
                for e, t, d in out:
                    for h in e['h']: notes.append(dict(m=i, t=t, d=d, p=h['p'], s=h['st'], n=len(sy), pg=pi, x=h['x'] + h['w'] / 2, y=h['y'], tie=h['tie'], ok=h['off'] < .3))
                for e in m['ev']:
                    if e['grace']:
                        nx = min([q for q in out if q[0]['x'] > e['x'] and q[0]['st'] == e['st'] and q[0]['h']], key=lambda q: q[0]['x'], default=None)
                        if nx:
                            for h in e['h']: notes.append(dict(m=i, t=nx[1], d=F(1, 8), p=h['p'], s=h['st'], n=len(sy), pg=pi, x=h['x'] + h['w'] / 2, y=h['y'], tie=False, g=1, ok=True))
    # nối dấu nối
    start = []; a = F(0)
    for m in MM: start.append(a); a += F(m['len']).limit_denominator(96)
    ix = collections.defaultdict(list)
    for n in notes: n['abs'] = start[n['m']] + n['t']; ix[(n['p'], n['abs'], n['s'])].append(n)
    for n in sorted(notes, key=lambda n: -n['abs']):
        if n['tie']:
            q = [k for k in ix[(n['p'], n['abs'] + n['d'], n['s'])] if k is not n]
            if q: n['d'] += q[0]['d']; q[0]['held'] = 1
    # thứ tự chơi với dấu lặp và khung 1/2
    order = []; i = 0; rs = 0; passn = 1; guard = 0
    while i < len(MM) and guard < 5000:
        guard += 1; m = MM[i]
        if m['rs'] and rs != i: rs = i; passn = 1
        if m['volta'] and passn not in m['volta']: i += 1; continue
        order.append(i)
        if m['re']:
            more = passn < max([2] + [v for q in MM[rs:i + 3] for v in (q['volta'] or [])] if m['volta'] else [2])
            if more: passn += 1; i = rs; continue
            if not (i + 1 < len(MM) and MM[i + 1]['volta']): passn = 1; rs = i + 1
        i += 1
    ok = sum(m['ok'] for m in MM)
    jumps = sorted({t.strip() for _, t in texts if re.search(r'D\.\s?[SC]\.|Fine|Coda|al ', t)})
    return dict(pages=pages, measures=MM, order=order, bpm=bpm, jumps=jumps, staves=max(nst or [0]), quality=round(ok / max(1, len(MM)), 3), lost=lost,
                notes=[dict(m=n['m'], t=round(float(n['t']), 4), d=round(float(n['d']), 4), p=n['p'], s=n['s'], n=n['n'], pg=n['pg'], x=round(n['x'], 1), y=round(n['y'], 1), **({'h': 1} if n.get('held') else {}), **({'g': 1} if n.get('g') else {})) for n in notes])


if __name__ == '__main__':
    for f in sys.argv[1:]:
        r = read(f); bad = [(i + 1, m['s'], m['page'] + 1) for i, m in enumerate(r['measures']) if not m['ok']]
        ps = [n['p'] for n in r['notes']] or [0]
        print(f.split('/')[-1][:34].ljust(34), 'ô', len(r['measures']), 'đúng', r['quality'], 'nốt', len(r['notes']), 'lạc', r['lost'], 'khuông', r['staves'], 'bpm', r['bpm'], 'chơi', len(r['order']), 'cao độ', min(ps), max(ps), r['jumps'], bad[:9])
