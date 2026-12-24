"""Dựng ảnh App Store từ ảnh chụp màn hình app — chạy hoàn toàn trên máy, không cần Figma.

Cách dùng:
  python render.py <screens.json> [--lang vi] [--only 01-home] [--size 6.9]

screens.json (đường dẫn tương đối tính từ thư mục chứa file này):
{
  "style": "auto",                 # tên preset trong styles/ hoặc đường dẫn tới file .json
  "styleOverrides": {...},           # ghi đè một phần style (màu thương hiệu, font...)
  "sizes": ["6.9", "6.5"],           # cỡ xuất, xem SIZES
  "langs": ["vi", "en"],
  "shots": "shots/{lang}/{id}.png",  # ảnh chụp nguyên màn simulator
  "out": "out",                      # ra: out/{lang}/{size}/{id}.png + out/preview-{lang}.png
  "screens": [
    {"id": "01-home", "layout": "bottom",
     "text": {"vi": {"headline": "Đếm *từng ngày* bên nhau", "sub": "..."}, "en": {...}}}
  ]
}
Trong headline, chữ đặt giữa *...* được tô màu nhấn (accent).
"""
import argparse
import adapt
import props
import copy
import json
import math
import unicodedata
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
STYLES = os.path.join(os.path.dirname(HERE), 'styles')

ASSETS = os.path.join(os.path.dirname(HERE), 'assets')

# Cỡ ảnh store (dọc) -> (rộng, cao, loại máy)
SIZES = {
    '6.9': (1320, 2868, 'iphone'),       # App Store: bắt buộc (hoặc 6.5)
    '6.7': (1290, 2796, 'iphone'),
    '6.5': (1242, 2688, 'iphone'),
    '6.3': (1206, 2622, 'iphone'),
    '6.1': (1179, 2556, 'iphone'),
    'ipad-13': (2064, 2752, 'ipad'),     # App Store: bắt buộc nếu app chạy trên iPad
    'ipad-12.9': (2048, 2732, 'ipad'),
    'play-phone': (1080, 1920, 'android'),   # Google Play điện thoại (9:16)
    'play-phone-tall': (1080, 2340, 'android'),
    'play-tablet-7': (1200, 1920, 'tablet'),
    'play-tablet-10': (1600, 2560, 'tablet'),
}
# Tỉ lệ cao/rộng hợp lệ của ảnh chụp theo loại máy (để bắt nhầm ảnh iPhone vào khung iPad...)
SHOT_RATIO = {'iphone': (1.9, 2.3), 'android': (1.6, 2.4), 'ipad': (1.25, 1.45), 'tablet': (1.25, 1.7)}

FONT_FALLBACKS = [
    '/System/Library/Fonts/SFNS.ttf',
    '/Library/Fonts/Arial Unicode.ttf',
    '/System/Library/Fonts/Supplemental/Arial Unicode.ttf',
    '/System/Library/Fonts/Helvetica.ttc',
    '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
]

# Họ font đặt tên ngắn (font hệ thống macOS, đều có đủ dấu tiếng Việt). Dùng trong style:
# "font": "serif", "accentFont": "serif-italic", "subFont": "rounded"... Thêm "-italic" để lấy bản nghiêng.
# Máy không có font đó (Linux) thì tự lùi về FONT_FALLBACKS.
_SYS = '/System/Library/Fonts/'
_SUP = _SYS + 'Supplemental/'
FONT_FAMILIES = {
    # font biến thiên: (đường dẫn, bản nghiêng, trục cố định)
    'sans': {'var': _SYS + 'SFNS.ttf', 'italic': _SYS + 'SFNSItalic.ttf'},
    'condensed': {'var': _SYS + 'SFNS.ttf', 'axes': {'width': 62}},
    'compressed': {'var': _SYS + 'SFNS.ttf', 'axes': {'width': 40}},
    'expanded': {'var': _SYS + 'SFNS.ttf', 'axes': {'width': 135}},
    'rounded': {'var': _SYS + 'SFNSRounded.ttf'},
    'compact': {'var': _SYS + 'SFCompact.ttf', 'italic': _SYS + 'SFCompactItalic.ttf'},
    'serif': {'var': _SYS + 'NewYork.ttf', 'italic': _SYS + 'NewYorkItalic.ttf'},
    'mono': {'var': _SYS + 'SFNSMono.ttf', 'italic': _SYS + 'SFNSMonoItalic.ttf'},
    # bộ nhiều mặt chữ (.ttc): tự dò mặt theo tên (Bold, Light, Italic...)
    'avenir': {'ttc': _SYS + 'Avenir Next.ttc'},
    'helvetica': {'ttc': _SYS + 'HelveticaNeue.ttc', 'skip': ('Condensed',)},
    'helvetica-condensed': {'ttc': _SYS + 'HelveticaNeue.ttc', 'only': 'Condensed'},
    'baskerville': {'ttc': _SUP + 'Baskerville.ttc'},
    'palatino': {'ttc': _SYS + 'Palatino.ttc'},
    'cochin': {'ttc': _SUP + 'Cochin.ttc'},
    'marion': {'ttc': _SUP + 'Marion.ttc'},
    'caslon': {'file': _SUP + 'BigCaslon.ttf'},
    'georgia': {'files': {(400, 0): _SUP + 'Georgia.ttf', (700, 0): _SUP + 'Georgia Bold.ttf',
                          (400, 1): _SUP + 'Georgia Italic.ttf', (700, 1): _SUP + 'Georgia Bold Italic.ttf'}},
    'din': {'file': _SUP + 'DIN Condensed Bold.ttf'},
    'script': {'ttc': _SUP + 'SnellRoundhand.ttc'},
    'hand': {'ttc': _SYS + 'Noteworthy.ttc'},
    'marker': {'ttc': _SYS + 'MarkerFelt.ttc'},
    'chalk': {'ttc': _SUP + 'ChalkboardSE.ttc'},
    'typewriter': {'ttc': _SUP + 'AmericanTypewriter.ttc', 'skip': ('Condensed',)},
    'poster': {'ttc': _SUP + 'Phosphate.ttc', 'only': 'Solid'},
}
_STYLE_WEIGHTS = [('ultra light', 200), ('ultralight', 200), ('thin', 150), ('light', 300), ('regular', 400),
                  ('roman', 400), ('book', 400), ('italic', 400), ('medium', 500), ('demi bold', 600),
                  ('semibold', 600), ('demibold', 600), ('heavy', 850), ('black', 900), ('wide', 700),
                  ('solid', 700), ('bold', 700)]
_ttc_faces = {}


def _face_weight(style):
    s = style.lower()
    w = 400
    for key, val in _STYLE_WEIGHTS:  # khoá dài/đặc thù đứng trước khi trùng ('demi bold' trước 'bold')
        if key in s and key != 'italic':
            w = val
            break
    if 'condensed black' in s:
        w = 900
    return w


def _resolve_family(name, weight):
    """'serif-italic' -> (đường dẫn, index, trục biến thiên|None). None nếu không có trên máy."""
    italic = name.endswith('-italic')
    fam = FONT_FAMILIES.get(name[:-7] if italic else name)
    if not fam:
        return None
    if 'var' in fam:
        p = fam.get('italic') if italic and fam.get('italic') else fam['var']
        return (p, 0, fam.get('axes', {})) if os.path.exists(p) else None
    if 'file' in fam:
        return (fam['file'], 0, None) if os.path.exists(fam['file']) else None
    if 'files' in fam:
        opts = [(abs(w - weight) + (0 if it == italic else 1000), p) for (w, it), p in fam['files'].items() if os.path.exists(p)]
        return (min(opts)[1], 0, None) if opts else None
    p = fam['ttc']
    if not os.path.exists(p):
        return None
    if p not in _ttc_faces:
        faces = []
        for i in range(40):
            try:
                faces.append((i, ImageFont.truetype(p, 20, index=i).getname()[1]))
            except Exception:
                break
        _ttc_faces[p] = faces
    best = None
    for i, style in _ttc_faces[p]:
        if fam.get('only') and fam['only'] not in style:
            continue
        if any(s in style for s in fam.get('skip', ())):
            continue
        score = abs(_face_weight(style) - weight) + (0 if ('Italic' in style) == italic else 1000)
        if best is None or score < best[0]:
            best = (score, i)
    return (p, best[1], None) if best else None


# ---------- tiện ích ----------

def rgba(h):
    h = h.lstrip('#')
    if len(h) == 3:
        h = ''.join(c * 2 for c in h)
    vals = [int(h[i:i + 2], 16) for i in range(0, len(h), 2)]
    return tuple(vals + [255] * (4 - len(vals)))


def deep_merge(a, b):
    out = copy.deepcopy(a)
    for k, v in (b or {}).items():
        out[k] = deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def mix(c1, c2, t):
    a, b = rgba(c1), rgba(c2)
    return '#' + ''.join(f'{round(a[i] + (b[i] - a[i]) * t):02x}' for i in range(3))


def brand_palette(brand):
    """Từ màu chủ đạo của app sinh ra bộ màu dùng được trong style qua token $tên (vd "$primary", "$ink@60")."""
    p = brand.get('primary', '#3b6cff')
    sec = brand.get('secondary') or mix(p, '#ffffff', 0.45)
    pal = {
        'primary': p, 'secondary': sec,
        'primaryLight': mix(p, '#ffffff', 0.45), 'primarySoft': mix(p, '#ffffff', 0.9), 'primaryMist': mix(p, '#ffffff', 0.96),
        'primaryDark': mix(p, '#000000', 0.35), 'primaryDeep': mix(p, '#000000', 0.78), 'primaryNight': mix(p, '#000000', 0.88),
        'ink': brand.get('ink') or mix(p, '#000000', 0.84), 'inkSoft': mix(mix(p, '#000000', 0.84), '#ffffff', 0.38),
        'white': '#ffffff', 'black': '#000000',
    }
    pal.update({k: v for k, v in brand.items() if isinstance(v, str) and v.startswith('#')})
    return pal


def resolve_tokens(obj, pal):
    if isinstance(obj, dict):
        return {k: resolve_tokens(v, pal) for k, v in obj.items()}
    if isinstance(obj, list):
        return [resolve_tokens(v, pal) for v in obj]
    if isinstance(obj, str) and obj.startswith('$'):
        name, _, alpha = obj[1:].partition('@')
        if name not in pal:
            raise ValueError(f'Token màu không tồn tại: {obj} (có: {", ".join(sorted(pal))})')
        col = pal[name]
        return col + (f'{round(int(alpha) * 2.55):02x}' if alpha else '')
    return obj


_font_cache = {}


def load_font(path, size, weight):
    key = (path, size, weight)
    if key in _font_cache:
        return _font_cache[key]
    cands, fixed = [], {}
    if path and not os.sep in path and not path.lower().endswith(('.ttf', '.otf', '.ttc')):
        r = _resolve_family(path, weight)
        if r:
            cands.append((r[0], r[1])); fixed = r[2] or {}
        elif path.split('-italic')[0] not in FONT_FAMILIES:
            raise ValueError(f'Không có họ font "{path}". Có: {", ".join(sorted(FONT_FAMILIES))} (+ "-italic"), '
                             f'hoặc đường dẫn .ttf/.otf')
    elif path:
        cands.append((path, 0))
    for p, idx in cands + [(x, 0) for x in FONT_FALLBACKS]:
        if not p or not os.path.exists(p):
            continue
        f = ImageFont.truetype(p, size, index=idx)
        try:  # font biến thiên (SF Pro...): đặt độ đậm, độ rộng + cỡ quang học hiển thị
            axes = f.get_variation_axes()
            vals = []
            for a in axes:
                n = (a['name'].decode() if isinstance(a['name'], bytes) else a['name']).lower()
                if n in fixed:
                    vals.append(max(a['minimum'], min(a['maximum'], fixed[n])))
                elif n == 'weight':
                    vals.append(max(a['minimum'], min(a['maximum'], weight)))
                elif n.startswith('optical'):
                    vals.append(a['maximum'] if size >= 60 else a['default'])
                else:
                    vals.append(a['default'])
            f.set_variation_by_axes(vals)
        except Exception:
            pass
        _font_cache[key] = f
        return f
    return ImageFont.load_default(size)


def over(canvas, im, x, y):
    """Dán RGBA có alpha lên canvas, chấp nhận toạ độ âm / tràn mép."""
    x, y = int(round(x)), int(round(y))
    l, t = max(0, -x), max(0, -y)
    r, b = min(im.width, canvas.width - x), min(im.height, canvas.height - y)
    if r <= l or b <= t:
        return
    canvas.alpha_composite(im.crop((l, t, r, b)), (x + l, y + t))


def rmask(size, box, radius, ss=3):
    """Mặt nạ chữ nhật bo góc có khử răng cưa."""
    m = Image.new('L', (size[0] * ss, size[1] * ss), 0)
    ImageDraw.Draw(m).rounded_rectangle([c * ss for c in box], radius * ss, fill=255)
    return m.resize(size, Image.LANCZOS)


# ---------- nền ----------

def render_background(bg, size):
    W, H = size
    kind = bg.get('type', 'solid')
    if kind == 'pattern':
        import patterns
        return patterns.paint(bg, size)
    if kind == 'solid':
        return Image.new('RGBA', size, rgba(bg.get('color', '#ffffff')))
    if kind == 'linear':
        cols = np.array([rgba(c) for c in bg['colors']], np.float32)
        a = math.radians(bg.get('angle', 180))  # như CSS: 180 = trên xuống dưới
        dx, dy = math.sin(a), -math.cos(a)
        ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
        proj = xs * dx + ys * dy
        corners = [0 * dx + 0 * dy, W * dx, H * dy, W * dx + H * dy]
        t = (proj - min(corners)) / (max(corners) - min(corners))
        stops = np.linspace(0, 1, len(cols))
        out = np.stack([np.interp(t, stops, cols[:, c]) for c in range(4)], axis=-1)
        return Image.fromarray(out.astype(np.uint8))
    if kind == 'blobs':
        k = 4  # vẽ nhỏ rồi phóng to: nhanh và mượt
        small = Image.new('RGBA', (W // k, H // k), rgba(bg.get('base', '#000000')))
        unit = bg.get('unit', W)
        for b in bg.get('blobs', []):
            col = rgba(b['color'])
            layer = Image.new('RGBA', small.size, col[:3] + (0,))  # mép mờ về đúng màu, không ngả đen
            cx, cy, r = b['x'] * W / k, b['y'] * H / k, b['r'] * unit / k
            ImageDraw.Draw(layer).ellipse([cx - r, cy - r, cx + r, cy + r], fill=col)
            layer = layer.filter(ImageFilter.GaussianBlur(r * b.get('blur', 0.6)))
            small.alpha_composite(layer)
        return small.resize(size, Image.BICUBIC)
    raise ValueError(f'Không hỗ trợ background.type={kind}')


def add_noise(img, amount):
    rng = np.random.default_rng(7)
    a = np.asarray(img).astype(np.int16)
    n = rng.normal(0, 255 * amount, a.shape[:2])[:, :, None]
    a[:, :, :3] = np.clip(a[:, :, :3] + n, 0, 255)
    return Image.fromarray(a.astype(np.uint8))


def _shade(color, f):
    c = rgba(color)
    if f >= 0:
        return tuple(int(v + (255 - v) * f) for v in c[:3]) + (c[3],)
    return tuple(int(v * (1 + f)) for v in c[:3]) + (c[3],)


_asset_cache = {}


def load_asset(kind, name):
    key = (kind, name)
    if key not in _asset_cache:
        p = os.path.join(ASSETS, kind, name + '.png')
        if not os.path.exists(p):
            have = sorted(f[:-4] for f in os.listdir(os.path.dirname(p))) if os.path.isdir(os.path.dirname(p)) else []
            raise ValueError(f'Không có {kind}/{name}. Có: {", ".join(have[:30])}...')
        _asset_cache[key] = Image.open(p).convert('RGBA')
    return _asset_cache[key]


def tint(img, color):
    """Tô lại màu cho hình 3D (dùng bản white/white-matte) mà vẫn giữ đổ bóng, phản chiếu."""
    from PIL import ImageOps
    g = img.convert('L')
    c = rgba(color)
    out = ImageOps.colorize(g, black=mix(color, '#000000', 0.7), mid=color[:7], white=mix(color, '#ffffff', 0.85), midpoint=150).convert('RGBA')
    out.putalpha(img.split()[3])
    return out


_icon_font = {}
_codepoints = None


def icon_char(name):
    global _codepoints
    if _codepoints is None:
        _codepoints = json.loads(Path(ASSETS, 'icons', 'codepoints.json').read_text(encoding='utf-8'))
    if name not in _codepoints:
        near = [k for k in _codepoints if name.split('-')[0] in k][:12]
        raise ValueError(f'Không có icon "{name}" (bộ Lucide). Gần giống: {", ".join(near)}')
    return chr(_codepoints[name])


def render_icon(name, size, color):
    """Icon Lucide thành ảnh RGBA vuông size px."""
    f = _icon_font.get(size)
    if f is None:
        f = _icon_font[size] = ImageFont.truetype(os.path.join(ASSETS, 'icons', 'lucide.ttf'), size)
    ch = icon_char(name)
    im = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    bb = d.textbbox((0, 0), ch, font=f)
    d.text(((size - (bb[2] - bb[0])) / 2 - bb[0], (size - (bb[3] - bb[1])) / 2 - bb[1]), ch, font=f, fill=rgba(color))
    return im


def icon_badge(name, size, color, bg=None, shape='chip', border=None):
    """Icon đặt trong ô bo (chip) / tròn (circle) / trơn (plain)."""
    im = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    if bg and shape != 'plain':
        r = size * (0.5 if shape == 'circle' else 0.28)
        im.paste(Image.new('RGBA', (size, size), rgba(bg)), (0, 0), rmask((size, size), (0, 0, size - 1, size - 1), r))
        if border:
            ring = Image.new('L', (size * 3, size * 3), 0)
            ImageDraw.Draw(ring).rounded_rectangle((0, 0, size * 3 - 1, size * 3 - 1), r * 3, outline=255, width=max(3, size // 16))
            im.paste(Image.new('RGBA', (size, size), rgba(border)), (0, 0), ring.resize((size, size), Image.LANCZOS))
    g = render_icon(name, int(size * (0.52 if shape != 'plain' else 1.0)), color)
    im.alpha_composite(g, ((size - g.width) // 2, (size - g.height) // 2))
    return im


def draw_decor(canvas, items, index=0, unit=None):
    """Hoạ tiết. Vẽ bằng code: dots, sphere, ring, tile. Tài sản riêng tuỳ chọn: shape (hình 3D trong
    assets/shapes, có thể "tint" theo màu app), line (nét vẽ tay trong assets/local-lines, tô màu "color"),
    icon (icon Lucide, có thể kèm nền "bg")."""
    W, H = canvas.size
    U = unit or W
    for it in items or []:
        if it.get('only') and index not in it['only']:
            continue
        x, y = it.get('x', 0.5), it.get('y', 0.5)
        flip = bool(it.get('flipX'))
        if it.get('alternate') and index % 2:
            x = 1 - x
            flip = not flip
        kind = it['type']
        if kind == 'asset':
            item = props.load(it['name'], round(U*it.get('size',.16)))
            if it.get('angle'):
                item = item.rotate(it['angle'], Image.BICUBIC, expand=True)
            over(canvas,item,x*W-item.width/2,y*H-item.height/2)
            continue
        if kind in ('shape', 'line', 'icon'):
            sz = max(8, int(U * it.get('size', 0.15)))
            if kind == 'shape':
                im = load_asset('shapes', it['name'])
                if it.get('tint'):
                    im = tint(im, it['tint'])
            elif kind == 'line':
                a = load_asset('local-lines', it['name']).split()[3]
                im = Image.new('RGBA', a.size, rgba(it.get('color', '#000000'))[:3] + (0,))
                im.putalpha(a.point(lambda v: v * rgba(it.get('color', '#000000'))[3] // 255))
            else:
                im = icon_badge(it['name'], sz, it.get('color', '#000000'), it.get('bg'), it.get('shape', 'circle'))
            if kind != 'icon':
                s_ = sz / max(im.size)
                im = im.resize((max(1, round(im.width * s_)), max(1, round(im.height * s_))), Image.LANCZOS)
            if flip:
                im = im.transpose(Image.FLIP_LEFT_RIGHT)
            ang = it.get('angle', 0) * (-1 if flip else 1)
            if ang:
                im = im.rotate(ang, resample=Image.BICUBIC, expand=True)
            if it.get('opacity', 1) < 1:
                im.putalpha(im.split()[3].point(lambda v: int(v * it['opacity'])))
            if it.get('blur'):
                im = im.filter(ImageFilter.GaussianBlur(it['blur'] * sz))
            over(canvas, im, x * W - im.width / 2, y * H - im.height / 2)
            continue
        if kind == 'dots':
            r = max(1.5, U * it.get('r', 0.003))
            sp = U * it.get('spacing', 0.045)
            x0, y0, x1, y1 = it.get('region', [0, 0, 1, 1])
            if it.get('alternate') and index % 2:
                x0, x1 = 1 - x1, 1 - x0
            layer = Image.new('RGBA', canvas.size, (0, 0, 0, 0))
            d = ImageDraw.Draw(layer)
            col = rgba(it.get('color', '#ffffff40'))
            yy = y0 * H
            while yy < y1 * H:
                xx = x0 * W
                while xx < x1 * W:
                    d.ellipse([xx - r, yy - r, xx + r, yy + r], fill=col)
                    xx += sp
                yy += sp
            canvas.alpha_composite(layer)
            continue
        r = U * it.get('r', 0.08)
        size = int(r * 2) + 4
        k = 3
        S = size * k
        yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
        cx = cy = S / 2
        R = r * k
        dist = np.hypot(xx - cx, yy - cy)
        # ánh sáng từ góc trên trái
        lx, ly = cx - R * 0.45, cy - R * 0.5
        light = 1 - np.clip(np.hypot(xx - lx, yy - ly) / (R * 1.9), 0, 1)
        if kind == 'sphere':
            mask = np.clip(R - dist + 1, 0, 1)
        elif kind == 'ring':
            t = it.get('thickness', 0.42)
            mask = np.clip(R - dist + 1, 0, 1) * np.clip(dist - R * (1 - t) + 1, 0, 1)
            mid = R * (1 - t / 2)
            light = np.clip(light * 0.7 + 0.3 * (1 - np.abs(dist - mid) / (R * t / 2)), 0, 1)
        elif kind == 'tile':
            half = R * 0.78
            mask = ((np.abs(xx - cx) < half) & (np.abs(yy - cy) < half)).astype(np.float32)
        else:
            raise ValueError(f'Không hỗ trợ decor.type={kind}')
        dark = np.array(_shade(it['color'], -0.45), np.float32)
        base = np.array(rgba(it['color']), np.float32)
        hi = np.array(_shade(it['color'], 0.65) if not it.get('highlight') else rgba(it['highlight']), np.float32)
        l3 = light[:, :, None]
        col = np.where(l3 < 0.5, dark + (base - dark) * (l3 / 0.5), base + (hi - base) * ((l3 - 0.5) / 0.5))
        out = np.dstack([col[:, :, :3], mask * base[3]]).astype(np.uint8)
        im = Image.fromarray(out).resize((size, size), Image.LANCZOS)
        if kind == 'tile' and it.get('angle'):
            im = im.rotate(it['angle'], resample=Image.BICUBIC, expand=True)
        if it.get('blur'):
            im = im.filter(ImageFilter.GaussianBlur(it['blur'] * r))
        over(canvas, im, x * W - im.width / 2, y * H - im.height / 2)


def draw_laurel(canvas, cx, cy, h, color, lines, font_path):
    """Huy hiệu vòng nguyệt quế + 1–3 dòng chữ ở giữa."""
    k = 3
    w = int(h * 2.2)
    layer = Image.new('RGBA', (w * k, int(h * 1.2) * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    col = rgba(color)
    ocx, ocy = w * k / 2, h * 0.55 * k
    R = h * 0.5 * k
    for side in (-1, 1):
        for i in range(7):
            ang = -55 + i * 21  # các lá xếp theo cung tròn hai bên, hở ở trên, khép ở dưới
            px = ocx + side * R * 1.55 * math.cos(math.radians(ang))
            py = ocy + R * 1.0 * math.sin(math.radians(ang))
            lw, lh = R * 0.12, R * 0.36
            leaf = Image.new('RGBA', (int(lh * 2), int(lh * 2)), (0, 0, 0, 0))
            ImageDraw.Draw(leaf).ellipse([lh - lw, lh * 0.3, lh + lw, lh * 1.7], fill=col)
            alpha = 155 - ang  # lá chạy dọc cành, nghiêng ra ngoài 25°
            leaf = leaf.rotate(alpha if side > 0 else -alpha, resample=Image.BICUBIC)
            layer.alpha_composite(leaf, (int(px - lh), int(py - lh)))
    layer = layer.resize((w, int(h * 1.2)), Image.LANCZOS)
    over(canvas, layer, cx - w / 2, cy - h * 0.55)
    dr = ImageDraw.Draw(canvas)
    sizes = [0.15, 0.27, 0.15] if len(lines) == 3 else [0.24] * len(lines)
    total = sum(s * h * 1.15 for s in sizes)
    y = cy - total / 2
    for t, sz in zip(lines, sizes):
        f = load_font(font_path, max(8, int(h * sz)), 700 if sz > 0.2 else 500)
        tw = f.getlength(t)
        dr.text((cx - tw / 2, y), t, font=f, fill=col)
        y += sz * h * 1.15


# ---------- chữ ----------

def parse_rich(text):
    """'Đếm *từng ngày* bên nhau' -> [(từ, có_nhấn)], giữ xuống dòng cứng '\\n'."""
    words, accent, buf = [], False, ''
    for ch in text:
        if ch == '*':
            if buf:
                words.append((buf, accent)); buf = ''
            accent = not accent
        elif ch in ' \n':
            if buf:
                words.append((buf, accent)); buf = ''
            if ch == '\n':
                words.append(('\n', accent))
        else:
            buf += ch
    if buf:
        words.append((buf, accent))
    # gộp mảnh dính liền (vd "*từng*ngày") vẫn là từ riêng: chấp nhận
    return words


def wlen(font, word, track=0):
    return font.getlength(word) + track * max(0, len(word) - 1)


def wrap(words, fonts, max_w, box_pad=0):
    base, accf, track = fonts
    space = base.getlength(' ') + track
    lines, cur, cur_w = [], [], 0
    for w, acc in words:
        if w == '\n':
            lines.append(cur); cur, cur_w = [], 0
            continue
        ww = wlen(accf if acc else base, w, track) + (2 * box_pad if acc else 0)
        add = ww if not cur else cur_w + space + ww
        if cur and add > max_w:
            lines.append(cur); cur, cur_w = [(w, acc, ww)], ww
        else:
            cur.append((w, acc, ww)); cur_w = add
    if cur:
        lines.append(cur)
    return lines


def balanced(words, font, max_w, box_pad=0):
    """Ngắt dòng đều nhau: thu hẹp bề rộng tới mức vẫn giữ số dòng, tránh chữ mồ côi."""
    lines = wrap(words, font, max_w, box_pad)
    if len(lines) < 2:
        return lines
    lo, hi = max_w * 0.4, max_w
    for _ in range(14):
        mid = (lo + hi) / 2
        if len(wrap(words, font, mid, box_pad)) == len(lines):
            hi = mid
        else:
            lo = mid
    return wrap(words, font, hi, box_pad)


def text_width(st, W):
    return min(W * st['text'].get('width', 0.86), st.get('_U', W) * 1.25)


TEXT_FAMILIES = (None, 'sans', 'rounded', 'compact', 'avenir', 'helvetica')  # hợp cả cho chữ nhỏ


def sub_font(ts):
    """Font chữ phụ: subFont, hoặc font headline nếu là font đọc tốt ở cỡ nhỏ, không thì sans."""
    if ts.get('subFont'):
        return ts['subFont']
    f = ts.get('font')
    return f if f in TEXT_FAMILIES or (f and (os.sep in f or f.lower().endswith(('.ttf', '.otf')))) else 'sans'


# Font thay thế khi font chọn thiếu ký tự (vd New York không có "Đ")
FONT_SUBSTITUTE = {'compressed': 'condensed', 'expanded': 'sans', 'serif': 'baskerville', 'serif-italic': 'baskerville-italic', 'caslon': 'baskerville',
                   'poster': 'condensed', 'din': 'condensed', 'script': 'serif-italic'}
_cover_cache = {}
_BARE = {'Đ': 'D', 'đ': 'd', 'Ơ': 'O', 'ơ': 'o', 'Ư': 'U', 'ư': 'u', 'Ø': 'O', 'ø': 'o', 'Ł': 'L', 'ł': 'l'}


def covers(name, text, weight=600):
    """Font (tên họ/đường dẫn) có đủ glyph cho mọi ký tự trong text không."""
    chars = {c for c in text if not c.isspace() and c not in '*'}
    key = (name, weight, frozenset(chars))
    if key not in _cover_cache:
        f = load_font(name, 48, weight)
        ndm = f.getmask('\U0010FFFD')
        nd = (ndm.size, bytes(ndm))
        ok = True
        for c in chars:
            try:
                m = f.getmask(c)
                bb = m.getbbox()
            except Exception:
                m, bb = None, None
            if (bb is None and c.isalnum()) or (m is not None and (m.size, bytes(m)) == nd):
                ok = False  # không có glyph / ra ô trống
                break
            base = _BARE.get(c) or unicodedata.normalize('NFD', c)[0]
            if base != c and bb is not None:
                mb = f.getmask(base)
                if sum(bytes(m)) < sum(bytes(mb)) * (1.024 if c in _BARE else 1.03):  # dấu/gạch ngang bị mất (vd New York: Đ thành D)
                    ok = False
                    break
        _cover_cache[key] = ok
    return _cover_cache[key]


def pick_font(name, text, weight=600):
    """Lùi dần theo FONT_SUBSTITUTE tới khi đủ glyph (đúng độ đậm sẽ vẽ); cuối cùng là sans."""
    seen = set()
    while name and name not in seen:
        seen.add(name)
        if covers(name, text, weight):
            return name
        name = FONT_SUBSTITUTE.get(name, 'sans')
    return name


def text_fonts(ts, size, which, text=''):
    """(font thường, font từ nhấn, giãn chữ px) cho headline hoặc chữ phụ."""
    if which == 'headline':
        fam = pick_font(ts.get('font'), text, ts['weight'])
        base = load_font(fam, size, ts['weight'])
        af, aw, sc = ts.get('accentFont'), ts.get('accentWeight', ts['weight']), ts.get('accentScale', 1)
        acc_text = ' '.join(w for w, a in parse_rich(text) if a)
        acc = load_font(pick_font(af or fam, acc_text, aw), int(size * sc), aw) if (af or aw != ts['weight'] or sc != 1) else base
        return base, acc, size * ts.get('tracking', 0)
    f = load_font(pick_font(sub_font(ts), text, ts['subWeight']), size, ts['subWeight'])
    return f, f, size * ts.get('subTracking', 0)


def text_block(text, st, W, which):
    """Trả về (lines, fonts, line_h) đã tự co cỡ cho vừa số dòng tối đa. fonts = (thường, nhấn, giãn chữ)."""
    ts = st['text']
    U = st.get('_U', W)
    size = int(U * (ts['size'] if which == 'headline' else ts['subSize']))
    max_lines = ts.get('maxLines', 3) if which == 'headline' else ts.get('subMaxLines', 3)
    max_w = text_width(st, W)
    if which == 'headline' and ts.get('uppercase'):
        text = text.upper()
    words = parse_rich(text)
    while True:
        fonts = text_fonts(ts, size, which, text)
        box_pad = fonts[1].size * 0.14 if which == 'headline' and ts.get('accentStyle') == 'box' else 0
        lines = balanced(words, fonts, max_w, box_pad)
        spacing = fonts[0].getlength(' ') + fonts[2]
        if len(lines) <= max_lines and all(sum(w for _, _, w in row) + spacing * (len(row)-1) <= max_w for row in lines):
            break
        if size <= max(2, U * 0.022):
            raise ValueError(f'Chữ không vừa khung, hãy rút gọn: {text[:60]}')
        size = int(size * 0.94)
    lh = size * (ts.get('lineHeight', 1.12) if which == 'headline' else ts.get('subLineHeight', 1.3))
    if which == 'headline' and any(c.isupper() and len(unicodedata.normalize('NFD', c)) > 1 for c in text):
        lh = max(lh, size * 1.16)  # chữ hoa có dấu (Ệ, Ặ, Ữ) cần thêm chỗ phía trên
    # Reserve enough height for accents, ascenders and descenders across lines.
    if len(lines) > 1:
        extents = []
        for word, accent in words:
            if word == '\n':
                continue
            f = fonts[int(accent)]
            _, y0, _, y1 = f.getbbox(word)
            center = f.getmetrics()[0] / 2
            extents.append((y0 - center, y1 - center))
        if extents:
            extra = 0.25 if ts.get('accentStyle') == 'box' else 0.12
            lh = max(lh, max(b for _, b in extents) - min(a for a, _ in extents) + size * extra)
    return lines, fonts, lh


def _word_layer(word, font, lh, ascent, pad):
    w = int(font.getlength(word)) + pad * 2
    return Image.new('RGBA', (w, int(lh) + pad * 2), (0, 0, 0, 0)), (pad, pad + (lh - ascent) / 2)


def draw_word(canvas, x, y, word, font, lh, ascent, fill, ts, accent, track=0):
    """Vẽ một từ. Từ nhấn có thể: color | box | outline | gradient (ts.accentStyle)."""
    draw = ImageDraw.Draw(canvas)
    style = ts.get('accentStyle', 'color') if accent else 'color'
    ty = y + (lh - ascent) / 2
    if style == 'color' and track:
        for ch in word:  # giãn chữ: vẽ từng ký tự
            draw.text((x, ty), ch, font=font, fill=fill)
            x += font.getlength(ch) + track
    elif style == 'color':
        draw.text((x, ty), word, font=font, fill=fill)
    elif style == 'box':
        size = font.size
        bbox = draw.textbbox((x, ty), word, font=font)
        px, py = size * 0.14, size * 0.06
        box = Image.new('RGBA', canvas.size, (0, 0, 0, 0))
        b = (bbox[0] - px, bbox[1] - py, bbox[2] + px, bbox[3] + py)
        ImageDraw.Draw(box).rounded_rectangle(b, size * 0.12, fill=rgba(ts.get('accentBg', '#ffffff')))
        if ts.get('accentTilt'):
            box = box.rotate(ts['accentTilt'], center=((b[0] + b[2]) / 2, (b[1] + b[3]) / 2), resample=Image.BICUBIC)
        canvas.alpha_composite(box)
        ImageDraw.Draw(canvas).text((x, ty), word, font=font, fill=rgba(ts.get('accentText', '#000000')))
    elif style == 'outline':
        pad = 8
        layer, (lx, ly) = _word_layer(word, font, lh, ascent, pad)
        d = ImageDraw.Draw(layer)
        sw = max(2, round(font.size * ts.get('outlineWidth', 0.035)))
        d.text((lx, ly), word, font=font, fill=fill, stroke_width=sw, stroke_fill=fill)
        d.text((lx, ly), word, font=font, fill=(0, 0, 0, 0))  # khoét ruột chữ
        over(canvas, layer, x - pad, y - pad)
    elif style == 'gradient':
        pad = 4
        layer, (lx, ly) = _word_layer(word, font, lh, ascent, pad)
        m = Image.new('L', layer.size, 0)
        ImageDraw.Draw(m).text((lx, ly), word, font=font, fill=255)
        c1, c2 = np.array(rgba(ts.get('accent', '#ffffff')), np.float32), np.array(rgba(ts.get('accent2', '#ffffff')), np.float32)
        span = ts.get('_gradSpan') or (x, x + layer.width)
        xs = np.clip((np.arange(layer.width) + x - pad - span[0]) / max(1, span[1] - span[0]), 0, 1)
        row = (c1[None, :] * (1 - xs[:, None]) + c2[None, :] * xs[:, None])
        grad = np.repeat(row[None, :, :], layer.height, axis=0).astype(np.uint8)
        g = Image.fromarray(grad)
        g.putalpha(Image.fromarray((np.asarray(m).astype(np.float32) * grad[:, :, 3] / 255).astype(np.uint8)))
        over(canvas, g, x - pad, y - pad)


def draw_wave(canvas, x0, x1, y, color, thick):
    k = 3
    w, h = int((x1 - x0) * k), int(thick * 6 * k)
    layer = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    amp, period = thick * 1.2 * k, thick * 7 * k
    pts = [(i, h / 2 + amp * math.sin(2 * math.pi * i / period)) for i in range(0, w, 2)]
    d.line(pts, fill=rgba(color), width=int(thick * k), joint='curve')
    layer = layer.resize((w // k, h // k), Image.LANCZOS)
    over(canvas, layer, x0, y - h / k / 2)


def draw_text(canvas, text, st, W, y, which, x_center=None):
    if not text:
        return y
    ts = dict(st['text'])
    if which == 'headline' and ts.get('uppercase'):
        text = text.upper()
    lines, (font, accf, track), lh = text_block(text, st, W, which)
    color = rgba(ts['color'] if which == 'headline' else ts.get('subColor', ts['color']))
    accent = rgba(ts.get('accent', ts['color']))
    space = font.getlength(' ') + track
    align = ts.get('align', 'center')
    xc = W / 2 if x_center is None else x_center
    margin = (W - text_width(st, W)) / 2
    ascent = font.getmetrics()[0]
    acc_ascent = accf.getmetrics()[0]
    is_head = which == 'headline'
    if not is_head:
        ts['accentStyle'] = 'color'
    last_acc = None
    for line in lines:
        lw = sum(w for _, _, w in line) + space * (len(line) - 1)
        x = margin if align == 'left' else xc - lw / 2
        if is_head and ts.get('accentStyle') == 'gradient':
            ts['_gradSpan'] = (x, x + lw)
        for word, acc, ww in line:
            f, asc = (accf, acc_ascent) if acc else (font, ascent)
            yy = y + (ascent - asc) / 2  # canh chung đường chân chữ khi từ nhấn khác font/cỡ
            offset = f.size * 0.14 if acc and ts.get('accentStyle') == 'box' else 0
            draw_word(canvas, x + offset, yy, word, f, lh, asc, accent if (acc and ts.get('accentStyle', 'color') in ('color', 'outline')) else color, ts, acc, track)
            if acc:
                last_acc = (x if last_acc is None or last_acc[2] != y else last_acc[0], x + ww, y)
            x += ww + space
        y += lh
    if is_head and ts.get('underline') == 'wave' and lines:
        if last_acc is None:
            lw = sum(w for _, _, w in lines[-1]) + space * (len(lines[-1]) - 1)
            x0 = margin if align == 'left' else xc - lw / 2
            last_acc = (x0, x0 + lw, y - lh)
        base_y = last_acc[2] + (lh - acc_ascent) / 2 + (ascent - acc_ascent) / 2 + acc_ascent  # đường chân chữ
        draw_wave(canvas, last_acc[0], last_acc[1], base_y + accf.getmetrics()[1] * 0.85 + font.size * 0.04,
                  ts.get('underlineColor', ts.get('accent', ts['color'])), font.size * 0.07)
        y += lh * 0.3
    return y


def text_height(text, st, W, which):
    if not text:
        return 0
    lines, _, lh = text_block(text, st, W, which)
    wave = which == 'headline' and st['text'].get('underline') == 'wave'
    return lh * len(lines) + (lh * 0.3 if wave else 0)


# ---------- khung máy ----------

FRAME_DEFAULTS = {  # bo góc màn hình, viền (theo tỉ lệ bề rộng màn hình)
    'iphone': {'screenRadius': 0.135, 'bezel': 0.042},
    'android': {'screenRadius': 0.075, 'bezel': 0.03},
    'ipad': {'screenRadius': 0.04, 'bezel': 0.032},
    'tablet': {'screenRadius': 0.035, 'bezel': 0.035},
}


def frame_for(dev, device):
    """Khung thực tế cho loại máy: 'auto' (mặc định) chọn theo máy; flat/none giữ nguyên."""
    f = dev.get('frame', 'auto')
    if f in ('auto', 'iphone', 'device'):
        return device
    return f


def build_device(shot, sw, dev, device='iphone'):
    """Dựng máy (RGBA) có màn hình rộng sw px chứa ảnh chụp."""
    frame = frame_for(dev, device)
    kind = device if frame in ('flat', 'none') else frame
    d = FRAME_DEFAULTS.get(kind, FRAME_DEFAULTS['iphone'])
    s = shot.convert('RGB')
    sh = round(s.height * sw / s.width)
    r_scr = round(sw * (dev.get('screenRadius', d['screenRadius']) if kind == 'iphone' else d['screenRadius']))
    if frame in FRAME_DEFAULTS:
        bez = round(sw * d['bezel'])
    elif frame == 'flat':
        bez = max(2, round(sw * dev.get('border', 0.012)))
    else:
        bez = 0
    btn = round(sw * (0.009 if frame == 'iphone' else 0.006)) if frame in ('iphone', 'android') else 0
    W, H = sw + 2 * bez + 2 * btn, sh + 2 * bez
    img = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    ox = btn
    if frame in FRAME_DEFAULTS:
        edge, body = rgba(dev.get('edge', '#5a5a62')), rgba(dev.get('color', '#16161a'))
        bh = sh + 2 * bez
        buttons = {'iphone': (('l', 0.165, 0.035), ('l', 0.225, 0.065), ('l', 0.305, 0.065), ('r', 0.26, 0.105)),
                   'android': (('r', 0.2, 0.09), ('r', 0.32, 0.05))}.get(frame, ())
        for side, y0, length in buttons:
            x0 = 0 if side == 'l' else W - btn * 2
            box = (x0, round(bh * y0), x0 + btn * 2, round(bh * (y0 + length)))
            img.paste(Image.new('RGBA', (W, H), edge), (0, 0), rmask((W, H), box, btn))
        outer = (ox, 0, ox + sw + 2 * bez - 1, H - 1)
        img.paste(Image.new('RGBA', (W, H), edge), (0, 0), rmask((W, H), outer, r_scr + bez))
        ring = max(2, round(bez * 0.16))
        inner = (ox + ring, ring, ox + sw + 2 * bez - 1 - ring, H - 1 - ring)
        img.paste(Image.new('RGBA', (W, H), body), (0, 0), rmask((W, H), inner, r_scr + bez - ring))
    elif frame == 'flat':
        outer = (0, 0, W - 1, H - 1)
        img.paste(Image.new('RGBA', (W, H), rgba(dev.get('color', '#ffffff'))), (0, 0), rmask((W, H), outer, r_scr + bez))
    screen = s.resize((sw, sh), Image.LANCZOS)
    img.paste(screen, (ox + bez, bez), rmask((sw, sh), (0, 0, sw - 1, sh - 1), r_scr))
    black = Image.new('RGBA', (W, H), (0, 0, 0, 255))
    if frame == 'iphone' and dev.get('island', False):
        iw, ih, top = sw * 0.313, sw * 0.092, sw * 0.027
        x0 = ox + bez + (sw - iw) / 2
        img.paste(black, (0, 0), rmask((W, H), (round(x0), round(bez + top), round(x0 + iw), round(bez + top + ih)), ih / 2))
    elif frame == 'android' and dev.get('camera', False):  # camera đục lỗ
        dia, top = sw * 0.032, sw * 0.03
        cx = ox + bez + sw / 2
        img.paste(black, (0, 0), rmask((W, H), (round(cx - dia / 2), round(bez + top), round(cx + dia / 2), round(bez + top + dia)), dia / 2))
    elif frame in ('ipad', 'tablet'):  # camera trên viền
        dia = max(4, bez * 0.28)
        cx, cy = ox + bez + sw / 2, bez / 2
        img.paste(Image.new('RGBA', (W, H), (40, 40, 46, 255)), (0, 0), rmask((W, H), (round(cx - dia / 2), round(cy - dia / 2), round(cx + dia / 2), round(cy + dia / 2)), dia / 2))
    return img


def place_device(canvas, D, x, y, dev):
    strength = dev.get('shadow', 0.4)
    if strength > 0:
        k = 4
        pad = int(D.width * 0.2)
        a = Image.new('L', ((D.width + 2 * pad) // k, (D.height + 2 * pad) // k), 0)
        a.paste(D.split()[3].resize((D.width // k, D.height // k)), (pad // k, pad // k))
        a = a.filter(ImageFilter.GaussianBlur(D.width * 0.035 / k)).resize((D.width + 2 * pad, D.height + 2 * pad), Image.BICUBIC)
        a = a.point(lambda v: int(v * strength))
        shadow = Image.new('RGBA', a.size, rgba(dev.get('shadowColor', '#000000'))[:3] + (0,))
        shadow.putalpha(a)
        over(canvas, shadow, x - pad, y - pad + D.height * 0.02)
    over(canvas, D, x, y)


# ---------- bố cục ----------

def place_with_plate(canvas, D, x, y, dev, U):
    plate = dev.get('backplate')
    if plate:  # tấm kính mờ phía sau máy
        pad = U * plate.get('pad', 0.035)
        pw, ph = int(D.width + pad * 2), int(D.height + pad * 2)
        r = U * plate.get('radius', 0.09)
        layer = Image.new('RGBA', (pw, ph), (0, 0, 0, 0))
        m = rmask((pw, ph), (0, 0, pw - 1, ph - 1), r)
        layer.paste(Image.new('RGBA', (pw, ph), rgba(plate.get('color', '#ffffff26'))), (0, 0), m)
        if plate.get('border'):
            bw = max(2, int(U * 0.003))
            ring = Image.new('L', (pw, ph), 0)
            ImageDraw.Draw(ring).rounded_rectangle((0, 0, pw - 1, ph - 1), r, outline=255, width=bw)
            layer.paste(Image.new('RGBA', (pw, ph), rgba(plate['border'])), (0, 0), ring)
        over(canvas, layer, x - pad, y - pad)
    place_device(canvas, D, x, y, dev)


def parse_feature(f):
    if isinstance(f, dict):
        return f.get('icon'), f.get('label', '')
    icon, _, label = f.partition(':')
    return (icon.strip() or None, label.strip()) if label else (None, icon.strip())


def features_layout(features, st, W):
    """Các viên 'icon + nhãn' dưới phụ đề, tự xuống hàng. Trả về [(hàng, rộng)], font, cao viên."""
    ts, U = st['text'], st.get('_U', W)
    font = load_font(sub_font(ts), max(10, int(U * ts.get('featureSize', 0.03))), 600)
    ph = font.size * 2.0
    items = []
    for f in features:
        icon, label = parse_feature(f)
        w = font.getlength(label) + font.size * (1.9 if icon else 1.2) + (font.size * 1.25 if icon else 0)
        items.append((icon, label, w))
    gap = font.size * 0.6
    rows, cur, cw = [], [], 0
    for it in items:
        add = it[2] if not cur else cw + gap + it[2]
        if cur and add > text_width(st, W):
            rows.append((cur, cw)); cur, cw = [it], it[2]
        else:
            cur.append(it); cw = add
    if cur:
        rows.append((cur, cw))
    return rows, font, ph, gap


def draw_features(canvas, features, st, W, y):
    if not features:
        return y
    ts = st['text']
    rows, font, ph, gap = features_layout(features, st, W)
    left = (W - text_width(st, W)) / 2
    for row, rw in rows:
        x = left if ts.get('align') == 'left' else (W - rw) / 2
        for icon, label, w in row:
            pill = Image.new('RGBA', (int(w) + 2, int(ph) + 2), (0, 0, 0, 0))
            pill.paste(Image.new('RGBA', pill.size, rgba(ts.get('featureBg', '#ffffff26'))), (0, 0),
                       rmask(pill.size, (0, 0, pill.width - 1, pill.height - 1), ph / 2))
            tx = font.size * 0.6
            if icon:
                g = render_icon(icon, int(font.size * 1.2), ts.get('featureIconColor', ts.get('accent', ts['color'])))
                pill.alpha_composite(g, (int(font.size * 0.7), int((ph - g.height) / 2)))
                tx = font.size * 0.7 + g.width + font.size * 0.45
            ImageDraw.Draw(pill).text((tx, (ph - font.getmetrics()[0]) / 2 - font.size * 0.06), label, font=font,
                                      fill=rgba(ts.get('featureColor', ts['color'])))
            over(canvas, pill, x, y)
            x += w + gap
        y += ph + gap
    return y - gap


def render_screen(shot, shot2, text, st, size, bg_img, index=0, device='iphone'):
    W, H = size[:2]
    U = min(W, H / 2.1727)  # đơn vị cỡ chữ/hoạ tiết: giữ tỉ lệ đẹp cả trên iPad (khung rộng)
    st = dict(st, _U=U)
    canvas = bg_img.copy()
    dev = deep_merge(st['device'], st['device'].get(device) if isinstance(st['device'].get(device), dict) else {})
    ts = st['text']
    layout = st.get('layout', 'bottom')
    if device in ('ipad', 'tablet') and layout in ('tilt', 'duo'):
        layout = st.get('tabletLayout', 'bottom')  # máy nghiêng/2 máy trông vụng trên khung rộng
    top = H * ts.get('top', 0.07) * (0.85 if device in ('ipad', 'tablet') else 1)
    gap = U * ts.get('gap', 0.04)
    head, sub, eyebrow = text.get('headline', ''), text.get('sub', ''), text.get('eyebrow', '')
    award = text.get('award')
    icon = text.get('icon')
    features = text.get('features') or []
    draw_decor(canvas, [d for d in st.get('decor', []) if not d.get('front')], index, U)

    eb_style = deep_merge(st, {'text': {'subColor': ts.get('eyebrowColor', ts.get('accent', ts['color'])),
                                        'subSize': ts['subSize'] * (1.0 if ts.get('eyebrowStyle') == 'pill' else 0.82), 'subWeight': ts.get('eyebrowWeight', 700), 'align': ts.get('align', 'center'),
                                        'subFont': ts.get('eyebrowFont', sub_font(ts)),
                                        'subTracking': ts.get('eyebrowTracking', 0.08)}})
    award_h = U * ts.get('awardSize', 0.22)
    icon_sz = int(U * ts.get('iconSize', 0.13))
    left = (W - text_width(st, W)) / 2

    def eyebrow_h():
        return text_height(eyebrow, eb_style, W, 'sub') * (1.15 if ts.get('eyebrowStyle') == 'pill' else 1) + gap * 0.6 if eyebrow else 0

    def draw_eyebrow(y):
        if not eyebrow:
            return y
        if ts.get('eyebrowStyle') == 'pill':
            lines, (font, _, track), lh = text_block(eyebrow, eb_style, W, 'sub')
            tw = wlen(font, eyebrow, track)
            ph, pw = lh * 1.15, tw + font.size * 1.4
            x0 = left if ts.get('align') == 'left' else (W - pw) / 2
            pill = Image.new('RGBA', canvas.size, (0, 0, 0, 0))
            ImageDraw.Draw(pill).rounded_rectangle((x0, y, x0 + pw, y + ph), ph / 2, fill=rgba(ts.get('eyebrowBg', '#ffffff26')))
            canvas.alpha_composite(pill)
            draw_word(canvas, x0 + font.size * 0.7, y + (ph - lh) / 2, eyebrow, font, lh, font.getmetrics()[0],
                      rgba(ts.get('eyebrowColor', ts.get('accent', ts['color']))), ts, False, track)
            return y + ph + gap * 0.6
        return draw_text(canvas, eyebrow, eb_style, W, y, 'sub') + gap * 0.6

    def draw_icon(y):
        if not icon:
            return y
        b = icon_badge(icon, icon_sz, ts.get('iconColor', ts.get('accent', ts['color'])), ts.get('iconBg', '#ffffff26'),
                       ts.get('iconStyle', 'chip'), ts.get('iconBorder'))
        over(canvas, b, left if ts.get('align') == 'left' else (W - icon_sz) / 2, y)
        return y + icon_sz + gap * 0.7

    def text_stack(y):
        y = draw_icon(y)
        y = draw_eyebrow(y)
        y = draw_text(canvas, head, st, W, y, 'headline')
        if award:
            draw_laurel(canvas, W / 2, y + gap + award_h / 2, award_h, ts.get('awardColor', ts['color']), award.get('lines', []), ts.get('awardFont', sub_font(ts)))
            y += gap + award_h
        if sub:
            y = draw_text(canvas, sub, st, W, y + gap * 0.6, 'sub')
        if features:
            y = draw_features(canvas, features, st, W, y + gap)
        return y

    feat_h = 0
    if features:
        rows, _, ph, fg = features_layout(features, st, W)
        feat_h = gap + len(rows) * (ph + fg) - fg
    tall = (icon_sz + gap * 0.7 if icon else 0) + eyebrow_h() + text_height(head, st, W, 'headline') \
        + (text_height(sub, st, W, 'sub') + gap * 0.6 if sub else 0) + (gap + award_h if award else 0) + feat_h
    ox, oy = W * dev.get('offsetX', 0), H * dev.get('offsetY', 0)
    if device in ('ipad', 'tablet'):
        ox = 0
    if dev.get('alternate') and index % 2:
        ox = -ox
    ratio = shot.height / shot.width
    wide = device in ('ipad', 'tablet')

    def dev_width(default, avail_h=None):
        w = W * dev.get('tabletWidth' if wide else 'width', 0.8 if wide else default)
        if wide and avail_h:
            w = min(w, avail_h / (ratio * 1.04))  # máy rộng: không cho tràn quá nhiều
        return round(w)

    if tall + 2 * top > H * 0.8:
        raise ValueError('Khối chữ quá cao, hãy rút gọn nội dung')
    if layout == 'top':
        dev_bottom = H * dev.get('bottom', 0.66)
        if wide:
            dev_bottom = max(dev_bottom, H - tall - top * 2)
        dev_bottom = min(dev_bottom, H - tall - 2 * max(gap, top * 0.65) - 2 * max(oy, 0))
        D = build_device(shot, dev_width(0.80, dev_bottom * 1.25), dev, device)
        place_with_plate(canvas, D, (W - D.width) / 2 + ox, dev_bottom - D.height + oy, dev, U)
        text_stack(dev_bottom + (H - dev_bottom - tall) / 2)
    else:
        tb = text_stack(top)
        if layout == 'bottom':
            D = build_device(shot, dev_width(0.80, (H - tb) * 1.1), dev, device)
            place_with_plate(canvas, D, (W - D.width) / 2 + ox, tb + U * 0.09 + oy, dev, U)
        elif layout == 'center':
            avail = H - tb - U * 0.18
            dw = round(min(W * dev.get('tabletWidth' if wide else 'width', 0.74), avail / (ratio * 1.03)))
            D = build_device(shot, dw, dev, device)
            place_with_plate(canvas, D, (W - D.width) / 2 + ox, tb + U * 0.09 + oy, dev, U)
        elif layout == 'tilt':
            D = build_device(shot, dev_width(0.76), dev, device)
            ang = dev.get('angle', -9)
            if dev.get('alternate') and index % 2:
                ang = -ang
            D = D.rotate(ang, resample=Image.BICUBIC, expand=True)
            place_device(canvas, D, (W - D.width) / 2 + W * 0.03 + ox, tb + U * 0.04 + oy, dev)
        elif layout == 'duo':
            if shot2 is None:
                raise ValueError('layout "duo" cần "shot2" (ảnh màn thứ hai, khác ảnh chính)')
            dw = round(W * dev.get('duoWidth', 0.60))
            back = build_device(shot2, dw, dev, device)
            front = build_device(shot, dw, dev, device)
            place_device(canvas, back, W * 0.04, tb + U * 0.08, dev)
            place_device(canvas, front, W - W * 0.04 - front.width, tb + U * 0.2, dev)
        else:
            raise ValueError(f'Không hỗ trợ layout={layout}')
    draw_decor(canvas, [d for d in st.get('decor', []) if d.get('front')], index, U)
    return canvas


# ---------- chế độ template: mẫu thiết kế có sẵn (assets/templates) + ảnh chụp + chữ ----------

TEMPLATES = os.path.join(ASSETS, 'templates')
TPL_ASPECT = 1179 / 2532
TEXT_BASE = {'color': '#ffffff', 'subColor': '#ffffffcc', 'accent': '#ffffff', 'align': 'center', 'size': 0.085,
             'subSize': 0.038, 'weight': 760, 'subWeight': 500, 'width': 0.86, 'font': 'sans', 'maxLines': 3,
             'subMaxLines': 2}


def list_templates():
    return sorted(d for d in os.listdir(TEMPLATES) if os.path.exists(os.path.join(TEMPLATES, d, 'template.json'))) \
        if os.path.isdir(TEMPLATES) else []


def load_template(name):
    path = os.path.join(TEMPLATES, name, 'template.json')
    if not os.path.exists(path):
        raise SystemExit(f'Không có template "{name}". Có: {", ".join(list_templates())}')
    t = json.loads(Path(path).read_text(encoding='utf-8'))
    t['_dir'] = os.path.join(TEMPLATES, name)
    return t


def _tpl_group(t, device):
    """Chọn bộ khung hợp loại máy: iPhone/Android -> '6.7', iPad/tablet -> 'ipad'."""
    key = 'ipad' if device in ('ipad', 'tablet') else '6.7'
    return key, t['sizes'].get(key)


def strip_island(shot):
    """Xoá dynamic island bị chụp dính trong ảnh (viên thuốc đen giữa thanh trạng thái), tô lại bằng nền hai bên.
    Trả về (ảnh, hộp island hoặc None)."""
    import numpy as np
    a = np.asarray(shot.convert('RGB')).astype(np.float32)
    H, W = a.shape[:2]
    y_end, x0b, x1b = int(H * 0.08), int(W * 0.25), int(W * 0.75)
    dark = a[:y_end, x0b:x1b].max(axis=2) < 28
    if dark.mean() > 0.5:  # app nền tối: island không thấy, khỏi xử lý
        return shot, None
    ys, xs = np.nonzero(dark)
    if len(ys) < 50:
        return shot, None
    # lấy cụm đen lớn nhất quanh giữa (bỏ chữ giờ / icon đen lẻ)
    cols = dark.sum(axis=0) > 0
    c = (x1b - x0b) // 2
    if not cols[c]:
        return shot, None
    l, r = c, c
    while l > 0 and cols[l - 1]:
        l -= 1
    while r < len(cols) - 1 and cols[r + 1]:
        r += 1
    rows = np.nonzero(dark[:, l:r + 1].any(axis=1))[0]
    t, b = rows.min(), rows.max()
    x0, x1 = l + x0b, r + x0b
    bw, bh = (x1 - x0) / W, (b - t) / H
    fill = dark[t:b + 1, l:r + 1].mean()
    if not (0.18 < bw < 0.45 and 0.015 < bh < 0.07 and fill > 0.65):
        return shot, None
    p = max(3, round(W * 0.006))
    xa, xb = max(0, x0 - p), min(W - 1, x1 + p)
    out = a.copy()
    for y in range(max(0, t - p), min(H, b + p + 1)):
        left, right = a[y, xa], a[y, xb]
        tt = np.linspace(0, 1, xb - xa + 1)[:, None]
        out[y, xa:xb + 1] = left * (1 - tt) + right * tt
    res = Image.fromarray(out.clip(0, 255).astype(np.uint8))
    return res, (x0, t, x1, b)


def fit_status_to_notch(shot, island, notch):
    """Máy mẫu có tai thỏ: dời giờ (trái) và sóng/pin (phải) vào hai 'tai' cạnh notch, canh giữa theo chiều cao notch."""
    import numpy as np
    a = np.asarray(shot.convert('RGB')).astype(np.int16)
    H, W = a.shape[:2]
    band_h = int(island[3] + (island[3] - island[1]) * 0.35) if island else int(H * 0.065)
    band = a[:band_h]
    bg = np.median(np.concatenate([band[:, :8].reshape(-1, 3), band[:, -8:].reshape(-1, 3)]), axis=0)
    ink = np.abs(band - bg).max(axis=2) > 40
    res = shot.convert('RGB').copy()
    plain = np.where(ink[..., None], np.nan, band.astype(float))
    row_std = np.nanmean(np.nanstd(plain, axis=1))  # nền trơn: mỗi hàng gần như một màu
    if ink.mean() > 0.12 or row_std > 5:
        return res  # thanh trạng thái nằm trên ảnh/nền nhiều màu: dời sẽ lộ vệt, giữ nguyên
    clusters = []
    for lo, hi in ((0, 0.36), (0.64, 1.0)):
        sub = ink[:, int(W * lo):int(W * hi)]
        ys, xs = np.nonzero(sub)
        if len(ys) < 20:
            clusters.append(None)
            continue
        box = (xs.min() + int(W * lo), ys.min(), xs.max() + int(W * lo) + 1, ys.max() + 1)
        clusters.append(res.crop(box))
    # xoá cả dải trạng thái về màu nền (dải dọc theo nền thật nếu có gradient)
    left_col = res.crop((0, 0, 4, band_h)).resize((1, band_h)).resize((W, band_h))
    res.paste(left_col, (0, 0))
    cy = notch['y1'] * H * 0.52
    ears = ((0, notch['x0'] * W), (notch['x1'] * W, W))
    ks = [min(1.0, (e1 - e0) * 0.62 / im.width, notch['y1'] * H * 0.62 / im.height)
          for im, (e0, e1) in zip(clusters, ears) if im is not None]
    k = min(ks) if ks else 1.0  # cùng một tỉ lệ cho giờ và biểu tượng
    for im, (e0, e1) in zip(clusters, ears):
        if im is None:
            continue
        ew = e1 - e0
        if k < 1:
            im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
        res.paste(im, (round(e0 + (ew - im.width) / 2), round(cy - im.height / 2)))
    return res


def _crop_aspect(shot, aspect):
    sw, sh = shot.size
    if abs(sh / sw - 1 / aspect) < 0.002:
        return shot
    if sh / sw > 1 / aspect:  # ảnh dài hơn màn mẫu: cắt bớt đáy (giữ thanh trạng thái)
        return shot.crop((0, 0, sw, round(sw / aspect)))
    nw = round(sh * aspect)
    return shot.crop(((sw - nw) // 2, 0, (sw - nw) // 2 + nw, sh))


def _affine_to(shot, poly, size, aspect=TPL_ASPECT):
    """Đặt ảnh chụp vào hình chữ nhật xoay poly (TL, TR, BR, BL) trên canvas cỡ size."""
    shot = _crop_aspect(shot, aspect)
    (x0, y0), (x1, y1), _, (x3, y3) = poly
    w = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
    # thu ảnh về gần cỡ đích trước để nội suy đẹp
    if shot.width > w * 1.3:
        shot = shot.resize((round(w * 1.15), round(w * 1.15 / aspect)), Image.LANCZOS)
    sw, sh = shot.size
    # ma trận xuôi: (u,v) ảnh -> (x,y) canvas; PIL cần nghịch đảo
    a, b = (x1 - x0) / sw, (x3 - x0) / sh
    c, d = (y1 - y0) / sw, (y3 - y0) / sh
    det = a * d - b * c
    ia, ib, ic, id_ = d / det, -b / det, -c / det, a / det
    coeffs = (ia, ib, -(ia * x0 + ib * y0), ic, id_, -(ic * x0 + id_ * y0))
    return shot.convert('RGBA').transform(size, Image.AFFINE, coeffs, resample=Image.BICUBIC, fillcolor=(0, 0, 0, 0))


def _poly(s, k, dx, dy):
    import math
    th = math.radians(s['angle'])
    up = (math.sin(th), -math.cos(th))
    rt = (math.cos(th), math.sin(th))
    cx, cy, hw, hh = s['cx'] * k + dx, s['cy'] * k + dy, s['w'] * k / 2, s['h'] * k / 2
    return [(cx - rt[0] * hw + up[0] * hh, cy - rt[1] * hw + up[1] * hh), (cx + rt[0] * hw + up[0] * hh, cy + rt[1] * hw + up[1] * hh),
            (cx + rt[0] * hw - up[0] * hh, cy + rt[1] * hw - up[1] * hh), (cx - rt[0] * hw - up[0] * hh, cy - rt[1] * hw - up[1] * hh)]


def _calm_y(canvas, top, bottom, th, tw, y_mid):
    """Trong vùng trống, dời khối chữ lên/xuống tới dải ít chi tiết nhất (tránh đè lên hình 3D/đồ trang trí)."""
    import numpy as np
    W = canvas.width
    top, bottom = int(max(0, top)), int(min(canvas.height, bottom))
    if bottom - top <= th + 4:
        return y_mid
    x0, x1 = int((W - tw) / 2), int((W + tw) / 2)
    g = np.asarray(canvas.convert('L').crop((x0, top, x1, bottom)).reduce(2), dtype=np.float32)
    e = np.abs(np.diff(g, axis=0)).mean(axis=1)
    e = np.r_[e, e[-1:]]
    e = np.minimum(e, np.percentile(e, 95) + 1)
    k = max(1, int(th / 2))
    win = np.convolve(e, np.ones(k), 'valid')
    if len(win) == 0:
        return y_mid
    i_mid = int(np.clip((y_mid - top) / 2, 0, len(win) - 1))
    i_best = int(np.argmin(win))
    if win[i_best] < win[i_mid] * 0.7:  # chỉ dời khi giữa vùng rõ ràng bị vướng
        return top + i_best * 2
    return y_mid


def _legible_veil(canvas, color, y, th, tw, U):
    """Nếu nền sau khối chữ có mảng gần màu chữ (vd ống/hình 3D sáng sau chữ trắng), phủ một lớp mờ
    cùng màu nền phía sau chữ để luôn đọc được."""
    import numpy as np
    W, H = canvas.size
    m = U * 0.05
    x0, x1 = int(max(0, (W - tw) / 2 - m)), int(min(W, (W + tw) / 2 + m))
    y0, y1 = int(max(0, y - m)), int(min(H, y + th + m))
    if y1 - y0 < 8:
        return
    box = np.asarray(canvas.convert('RGB').crop((x0, y0, x1, y1)), dtype=np.float32)
    lum = box[..., 0] * 0.299 + box[..., 1] * 0.587 + box[..., 2] * 0.114
    lt = float(np.dot(np.array(rgba(color)[:3], dtype=np.float32), [0.299, 0.587, 0.114]))
    close = np.abs(lum - lt) < 75
    if close.mean() < 0.05:
        return
    far = box[~close]
    if len(far) < 50:  # gần như cả nền cùng tông với chữ: lấy màu đối lập
        tone = (20, 20, 24) if lt > 128 else (245, 245, 248)
    else:
        tone = tuple(int(v) for v in np.median(far, axis=0))
    a = int(min(235, 140 + close.mean() * 400))
    veil = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(veil).rounded_rectangle((x0, y0, x1, y1), radius=U * 0.08, fill=tone + (a,))
    canvas.alpha_composite(veil.filter(ImageFilter.GaussianBlur(U * 0.07)))


def render_template(t, frame_idx, shots, text, size, device, text_over=None):
    """Ghép: nền mẫu + ảnh chụp vào từng màn hình (giữ vật trang trí đè lên) + chữ vào vùng trống."""
    W, H = size
    key, grp = _tpl_group(t, device)
    fr = grp['frames'][frame_idx % len(grp['frames'])]
    d = os.path.join(t['_dir'], key)
    bg = Image.open(os.path.join(d, fr['id'] + '.jpg')).convert('RGB')
    mask = Image.open(os.path.join(d, fr['id'] + '-mask.png')).convert('L')
    k = W / bg.width
    nh = round(bg.height * k)
    bg = bg.resize((W, nh), Image.LANCZOS)
    mask = mask.resize((W, nh), Image.BILINEAR)
    tx = fr.get('text')
    # lệch tỉ lệ (vd Android 9:16): cắt dọc, giữ phía có chữ
    if nh >= H:
        dy = 0 if (tx and tx['side'] == 'top') else -(nh - H) if tx else -(nh - H) // 2
        canvas = Image.new('RGB', (W, H))
        canvas.paste(bg, (0, dy))
        m = Image.new('L', (W, H))
        m.paste(mask, (0, dy))
    else:  # khung thấp hơn: kéo dãn nền phần thiếu bằng màu mép
        dy = (H - nh) // 2 if not tx else (H - nh if tx['side'] == 'bottom' else 0)
        canvas = bg.resize((W, H), Image.LANCZOS)
        canvas.paste(bg, (0, dy))
        m = Image.new('L', (W, H))
        m.paste(mask, (0, dy))
    canvas = canvas.convert('RGBA')
    import numpy as np
    ma = np.asarray(m)
    for i, s in enumerate(fr['screens']):
        shot = shots[min(i, len(shots) - 1)]
        if shot is None:
            continue
        lvl = 255 - i * 60
        sel = np.clip(30 - np.abs(ma.astype(np.int16) - lvl), 0, 30) * (255 / 30)
        sel = np.where(ma > 0, sel, 0).astype(np.uint8)
        aspect = s['w'] / s['h']  # theo đúng màn hình này (máy tai thỏ cao hơn chút)
        cut = s.get('cutout')
        shot = _crop_aspect(shot, aspect)
        isl = None
        if cut or device == 'android':  # máy mẫu đã có notch/island (hoặc Android): bỏ island chụp dính trong ảnh
            shot, isl = strip_island(shot)
        if cut and cut['type'] == 'notch' and device != 'android':
            shot = fit_status_to_notch(shot, isl, cut)
        poly = _poly(s, k, 0, dy)
        if cut and cut['type'] == 'island' and device == 'android':
            # Android: phủ island của máy mẫu bằng ảnh chụp (máy Android không có island)
            cover = Image.new('L', (W, H), 0)
            (x0, y0), (x1, y1), _, (x3, y3) = poly
            def at(u, v):
                return (x0 + (x1 - x0) * u + (x3 - x0) * v, y0 + (y1 - y0) * u + (y3 - y0) * v)
            pad = 0.01
            ImageDraw.Draw(cover).polygon([at(cut['x0'] - pad, cut['y0'] - pad), at(cut['x1'] + pad, cut['y0'] - pad),
                                           at(cut['x1'] + pad, cut['y1'] + pad), at(cut['x0'] - pad, cut['y1'] + pad)], fill=255)
            sel = np.maximum(sel, np.asarray(cover))
        layer = _affine_to(shot, poly, (W, H), aspect)
        la = np.asarray(layer).copy()
        la[..., 3] = (la[..., 3].astype(np.uint16) * sel // 255).astype(np.uint8)
        canvas.alpha_composite(Image.fromarray(la))
    # chữ
    ts = deep_merge(deep_merge(TEXT_BASE, t.get('text') or {}), text_over or {})
    if not fr.get('dark', True) and 'color' not in (t.get('text') or {}) and 'color' not in (text_over or {}):
        ts.update(color='#15151a', subColor='#15151acc', accent=ts.get('accent') if ts.get('accent') != '#ffffff' else '#15151a')
    U = min(W, H / 2.1727)
    if device in ('ipad', 'tablet'):  # khung rộng: chữ to hơn cho cân với máy lớn
        ts['size'] *= 1.3
        ts['subSize'] *= 1.25
    st = {'text': ts, '_U': U}
    head, sub = text.get('headline', ''), text.get('sub', '')
    if tx:
        y0, y1 = tx['y0'] * k + dy, tx['y1'] * k + dy
        y0, y1 = max(y0, 0), min(y1, H)
    else:  # không có chỗ trống: đặt chữ trên đầu, thêm nền mờ cho dễ đọc
        y0, y1 = 0, H * 0.3
    pad = (y1 - y0) * 0.12 + U * 0.03
    gap = U * 0.035
    for _ in range(12):
        th = text_height(head, st, W, 'headline') + (gap * 0.6 + text_height(sub, st, W, 'sub') if sub else 0)
        if th <= (y1 - y0) - 2 * pad or ts['size'] < 0.04:
            break
        ts['size'] *= 0.92
        ts['subSize'] *= 0.94
    if not tx:
        veil = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(veil).rectangle((0, 0, W, y1), fill=(0, 0, 0, 110))
        canvas.alpha_composite(veil.filter(ImageFilter.GaussianBlur(U * 0.06)))
    y = y0 + ((y1 - y0) - th) / 2
    y = _calm_y(canvas, y0 + pad * 0.5, y1 - pad * 0.5, th, W * ts.get('width', 0.86), y)
    if tx:
        _legible_veil(canvas, ts.get('color', '#ffffff'), y, th, W * ts.get('width', 0.86), U)
    y = draw_text(canvas, head, st, W, y, 'headline')
    if sub:
        draw_text(canvas, sub, st, W, y + gap * 0.6, 'sub')
    return canvas


def render_all_template(cfg, base, langs, sizes, only, quiet):
    t = load_template(cfg['template'])
    screens = cfg['screens']
    out_dir = os.path.join(base, cfg.get('out', 'out'))
    problems, outputs = [], []
    for lang in langs:
        for size_name in sizes:
            W, H, device = SIZES[size_name]
            key, grp = _tpl_group(t, device)
            if not grp:
                problems.append(f'[{size_name}] template "{cfg["template"]}" chưa có bản {key} — bỏ cỡ này hoặc dùng "style"')
                continue
            for i, sc in enumerate(screens):
                if (only and sc['id'] not in only) or (sc.get('devices') and device not in sc['devices']):
                    continue
                sp = shot_path(cfg, sc, base, lang, device)
                if not sp or not os.path.exists(sp):
                    problems.append(f'[{size_name}] thiếu ảnh chụp {device}: {sp or "(chưa khai báo shots cho " + device + " — thêm shots." + device + " hoặc dùng {device} trong đường dẫn)"}')
                    continue
                shots = [Image.open(sp).convert('RGB')]
                if sc.get('shot2'):
                    p2 = shot_path(cfg, sc, base, lang, device, 'shot2')
                    if p2 and os.path.exists(p2):
                        shots.append(Image.open(p2).convert('RGB'))
                text = (sc.get('text') or {}).get(lang) or {}
                if not text.get('headline'):
                    problems.append(f'[{size_name}] {sc["id"]}: chưa có headline cho "{lang}"')
                fi = sc.get('frame', i + 1) - 1
                img = render_template(t, fi, shots, text, (W, H), device,
                                      deep_merge(cfg.get('templateText') or {}, sc.get('templateText') or {})).convert('RGB')
                p = os.path.join(out_dir, lang, size_name, sc['id'] + '.png')
                os.makedirs(os.path.dirname(p), exist_ok=True)
                img.save(p)
                outputs.append(p)
                if not quiet:
                    print(p)
    return outputs, problems


# ---------- chương trình ----------

def load_style(cfg, base):
    ref = cfg.get('style', 'clean')
    path = ref if ref.endswith('.json') else os.path.join(STYLES, ref + '.json')
    if not os.path.isabs(path) and not os.path.exists(path):
        path = os.path.join(base, path)
    if not os.path.exists(path):
        have = sorted(f[:-5] for f in os.listdir(STYLES) if f.endswith('.json'))
        raise SystemExit(f'Không có style "{ref}". Có: {", ".join(have)}')
    st = json.loads(Path(path).read_text(encoding='utf-8'))
    pal = brand_palette(cfg.get('brand') or st.get('brandDefault') or {})
    if '_detail' in cfg:
        st = adapt.theme(sys.modules[__name__], resolve_tokens(st, pal), cfg)
    return resolve_tokens(deep_merge(st, cfg.get('styleOverrides')), pal)


def shot_path(cfg, sc, base, lang, device, key='shot'):
    """Ảnh chụp theo máy: "shots" là chuỗi (có thể chứa {device}) hoặc {"iphone": ..., "ipad": ...}."""
    pat = sc.get(key) if key == 'shot2' else (sc.get('shot') or cfg['shots'])
    if isinstance(pat, dict):
        pat = pat.get(device) or (pat.get('iphone') if device == 'android' and cfg.get('androidUseIphoneShots', False) else None)
        if not pat:
            return None
    elif '{device}' not in pat and device not in ('iphone',) and not (device == 'android' and cfg.get('androidUseIphoneShots', False)):
        return None
    return os.path.join(base, pat.format(lang=lang, id=sc['id'], device=device))


def make_bg(style, st, size, i, wide_bg, sc):
    sbg = st['background']
    if sbg.get('type') == 'cycle':  # mỗi màn một màu trong danh sách
        sbg = dict(sbg, type='solid', color=sbg['colors'][i % len(sbg['colors'])])
    if wide_bg is not None and not (sc.get('style') or {}).get('background'):
        img = wide_bg.crop((size[0] * i, 0, size[0] * (i + 1), size[1]))
    else:
        img = render_background(sbg, size[:2])
    if sbg.get('noise'):
        img = add_noise(img, sbg['noise'])
    return img


def render_all(cfg, base, langs=None, sizes=None, only=None, quiet=False):
    langs = langs or cfg.get('langs', ['en'])
    sizes = sizes or cfg.get('sizes', ['6.9'])
    for sz in sizes:
        if sz not in SIZES:
            raise SystemExit(f'Cỡ "{sz}" không hỗ trợ. Có: {", ".join(SIZES)}')
    ids = [screen.get('id') for screen in cfg.get('screens', [])]
    if not ids or any(not isinstance(v, str) or not v.strip() or v in ('.', '..') or '/' in v or chr(92) in v for v in ids + langs):
        return [], ['Cần screens với id và mã ngôn ngữ hợp lệ, không chứa đường dẫn']
    if len(set(ids)) != len(ids):
        return [], ['Các màn phải có id khác nhau']
    if only and only.difference(ids):
        return [], ['Không có id: ' + ', '.join(sorted(only.difference(ids)))]
    if cfg.get('template'):
        return render_all_template(cfg, base, langs, sizes, only, quiet)
    cfg = adapt.infer(sys.modules[__name__], cfg, base, langs, sizes)
    if not quiet and '_detail' in cfg:
        print('Style', cfg['style'], '•', cfg['brand']['primary'])
    style = load_style(cfg, base)
    screens = cfg['screens']
    out_dir = os.path.join(base, cfg.get('out', 'out'))
    problems, outputs = [], []
    for lang in langs:
        for size_name in sizes:
            W, H, device = SIZES[size_name]
            previews = []
            bg = style['background']
            wide_bg = None
            if bg.get('span'):  # nền liền mạch chạy qua tất cả ảnh
                wide_bg = render_background(deep_merge(bg, {'unit': W}), (W * len(screens), H))
            panoramic = bool(style.get('spread')) and device in ('iphone', 'android') and H >= 2.12*W
            pending = []
            active = [sc for sc in screens if not sc.get('devices') or device in sc['devices']]
            # A change to any slide can affect both neighbouring edges.
            if panoramic and only and not any(sc['id'] in only for sc in active):
                continue

            def save_image(img, sid):
                assert img.size == (W, H)
                p = os.path.join(out_dir, lang, size_name, sid + '.png')
                os.makedirs(os.path.dirname(p), exist_ok=True)
                img.save(p)
                outputs.append(p)
                if not quiet:
                    print(p)
                previews.append(img)

            for i, sc in enumerate(screens):
                if panoramic and sc not in active:
                    continue
                if not panoramic and only and sc['id'] not in only:
                    continue
                if sc.get('devices') and device not in sc['devices']:
                    continue
                st = deep_merge(style, resolve_tokens(sc.get('style') or {}, brand_palette(cfg.get('brand') or {})))
                if sc.get('layout'):
                    st['layout'] = sc['layout']
                elif st.get('layoutCycle'):  # bố cục xen kẽ theo thứ tự màn
                    st['layout'] = st['layoutCycle'][i % len(st['layoutCycle'])]
                if '_detail' in cfg:
                    st = adapt.balance(sys.modules[__name__], st, cfg, sc, i)
                    st = deep_merge(st, resolve_tokens(cfg.get('styleOverrides') or {}, brand_palette(cfg['brand'])))
                    st = deep_merge(st, resolve_tokens(sc.get('style') or {}, brand_palette(cfg['brand'])))
                    if sc.get('layout'):
                        st['layout'] = sc['layout']
                sp = shot_path(cfg, sc, base, lang, device)
                if not sp or not os.path.exists(sp):
                    problems.append(f'[{size_name}] thiếu ảnh chụp {device}: {sp or "(chưa khai báo shots cho " + device + " — thêm shots." + device + " hoặc dùng {device} trong đường dẫn)"}')
                    continue
                shot = Image.open(sp)
                lo, hi = SHOT_RATIO[device]
                r = shot.height / shot.width
                if not lo <= r <= hi:
                    problems.append(f'[{size_name}] {sp}: tỉ lệ {shot.width}x{shot.height} không phải ảnh {device} — chụp lại đúng máy')
                    continue
                shot2 = None
                if sc.get('shot2'):
                    p2 = shot_path(cfg, sc, base, lang, device, 'shot2')
                    if p2 and os.path.exists(p2):
                        shot2 = Image.open(p2)
                    else:
                        st['layout'] = 'bottom'
                text = (sc.get('text') or {}).get(lang) or {}
                if not text.get('headline'):
                    problems.append(f'[{size_name}] {sc["id"]}: chưa có headline cho "{lang}"')
                asset = sc.get('asset',cfg.get('asset','auto' if panoramic else None))
                if asset == 'auto':
                    key = cfg.get('_topics',{}).get(sc['id']) or adapt.topic(sc.get('topic',''))
                    asset = props.select(key,cfg.get('industry'),i)
                if asset and panoramic:
                    st['spread']['asset'] = asset
                elif asset:
                    st['decor'] = list(st.get('decor',[])) + [dict(type='asset',name=asset,x=.085,y=.53,size=.135)]
                mark = sc.get('line')
                if mark:
                    if panoramic and st['spread'].get('variant')!='skyline':
                        st['spread']['line'] = mark
                    elif not panoramic:
                        st['decor'] = list(st.get('decor',[])) + [dict(type='line',name=mark,x=.915,y=.5,size=.14,color=st['text']['color'])]
                if panoramic:
                    if not text.get('headline'):
                        continue
                    pending.append((shot, text, st))
                    continue
                img = render_screen(shot, shot2, text, st, (W, H), make_bg(style, st, (W, H), i, wide_bg, sc), i, device).convert('RGB')
                save_image(img, sc['id'])
            if panoramic and pending and len(pending) == len(active):
                import spread
                try:
                    panorama = spread.compose(sys.modules[__name__], pending, (W,H), device, base)
                except ValueError as error:
                    problems.append(f'[{size_name}] {lang}: {error}')
                    continue
                finally:
                    for source, _, _ in pending:
                        source.close()
                for j, sc in enumerate(active):
                    save_image(panorama.crop((j*W, 0, (j+1)*W, H)), sc['id'])
                del panorama
            if previews:  # ảnh xem nhanh cả bộ, từng cỡ
                th = 900
                thumbs = [im.resize((round(im.width * th / im.height), th), Image.LANCZOS) for im in previews]
                gap = 0 if panoramic and not cfg.get('previewGaps') else 20
                sheet = Image.new('RGB', (sum(t.width for t in thumbs) + 40 + gap * (len(thumbs)-1), th + 40), (240, 240, 244))
                x = 20
                for t in thumbs:
                    sheet.paste(t, (x, 20)); x += t.width + gap
                pp = os.path.join(out_dir, f'preview-{lang}-{size_name}.png')
                sheet.save(pp)
                if not quiet:
                    print(pp)
    return outputs, problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('config')
    ap.add_argument('--lang')
    ap.add_argument('--only', help='chỉ dựng các id này, phân tách bằng dấu phẩy')
    ap.add_argument('--size', help='chỉ dựng các cỡ này, phân tách bằng dấu phẩy, vd 6.9,ipad-13')
    args = ap.parse_args()
    base = os.path.dirname(os.path.abspath(args.config))
    cfg = json.loads(Path(args.config).read_text(encoding='utf-8'))
    outputs, problems = render_all(cfg, base, [args.lang] if args.lang else None,
                             args.size.split(',') if args.size else None,
                             set(args.only.split(',')) if args.only else None)
    if not outputs and not problems:
        problems.append('Không có màn phù hợp với thiết bị đã chọn')
    if problems:
        print('CẦN XỬ LÝ:\n  ' + '\n  '.join(problems), file=sys.stderr)
        sys.exit(2)


if __name__ == '__main__':
    main()
