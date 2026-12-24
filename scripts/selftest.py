"""Tự kiểm tra skill: dựng MỌI preset trên MỌI cỡ (iPhone, iPad, Android, tablet) bằng ảnh chụp giả.

Cách dùng:
  python selftest.py [--out thư_mục] [--styles a,b] [--sizes 6.9,ipad-13]

Báo lỗi nếu: preset hỏng, sai cỡ ảnh ra, thiếu asset/icon, token màu sai. In bảng tóm tắt và
ghi ảnh xem nhanh sheet-<preset>.png (mỗi hàng một loại máy) để nhìn bằng mắt.
"""
import argparse
import json
import os
import sys
import time
import traceback

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render  # noqa: E402

SHOT_SIZES = {'iphone': (1206, 2622), 'ipad': (2064, 2752), 'android': (1080, 2400), 'tablet': (1200, 1920)}


def fake_shot(size, hue, label):
    """Ảnh chụp giả có thanh trạng thái, tiêu đề, thẻ nội dung — đủ để thấy bố cục."""
    W, H = size
    im = Image.new('RGB', size, (248, 248, 252))
    d = ImageDraw.Draw(im)
    u = W / 100
    f = render.load_font(None, int(u * 3.2), 600)
    d.text((u * 7, u * 4.5), '9:41', font=f, fill=(20, 20, 24))
    big = render.load_font(None, int(u * 7), 800)
    d.text((u * 6, H * 0.08), label, font=big, fill=(20, 20, 24))
    y = H * 0.16
    i = 0
    while y < H * 0.9:
        h = u * (34 if i % 3 == 0 else 16)
        col = render.rgba(render.mix(hue, '#ffffff', 0.15 + 0.25 * (i % 3)))
        d.rounded_rectangle((u * 6, y, W - u * 6, y + h), radius=u * 4, fill=col)
        d.rounded_rectangle((u * 10, y + u * 3, u * 40, y + u * 7), radius=u * 2, fill=(255, 255, 255))
        y += h + u * 4
        i += 1
    d.rounded_rectangle((u * 6, H - u * 18, W - u * 6, H - u * 6), radius=u * 6, fill=(255, 255, 255))
    return im


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'out', 'selftest'))
    ap.add_argument('--styles')
    ap.add_argument('--sizes', default='6.9,6.5,ipad-13,play-phone,play-tablet-10')
    ap.add_argument('--brand', default='#ff4f8b')
    ap.add_argument('--templates', help='chỉ thử các template này (mặc định: tất cả; "none" để bỏ qua)')
    args = ap.parse_args()
    out = os.path.abspath(args.out)
    shots = os.path.join(out, 'shots')
    for dev, sz in SHOT_SIZES.items():
        os.makedirs(os.path.join(shots, dev), exist_ok=True)
        for i, (sid, hue) in enumerate([('01', '#ff4f8b'), ('02', '#3b6cff'), ('03', '#1fbf75'), ('04', '#ff9f1c')]):
            fake_shot(sz, hue, f'Screen {sid}').save(os.path.join(shots, dev, f'{sid}.png'))

    screens = [
        {'id': '01', 'text': {'en': {'icon': 'heart', 'headline': 'Count *every day* together', 'sub': 'Every second of your story, saved',
                                     'features': ['bell:Reminders', 'calendar-heart:Anniversaries', 'lock:Private']}}},
        {'id': '02', 'text': {'en': {'eyebrow': 'NEW', 'headline': 'A very long headline that must shrink to fit in three lines max *nicely*',
                                     'sub': 'Subtitle that is also quite long to check wrapping across two lines on every device size'}}},
        {'id': '03', 'shot2': 'shots/{device}/04.png', 'layout': 'duo', 'text': {'en': {'headline': 'Two *screens*', 'sub': 'Duo layout'}}},
        {'id': '04', 'text': {'en': {'headline': 'Your *milestones*', 'award': {'lines': ['Week', '01']}}}},
    ]
    styles = args.styles.split(',') if args.styles else sorted(f[:-5] for f in os.listdir(render.STYLES) if f.endswith('.json'))
    sizes = args.sizes.split(',')
    fails, report = [], []
    for name in styles:
        cfg = {'style': name, 'brand': {'primary': args.brand}, 'langs': ['en'], 'sizes': sizes, 'out': name,
               'shots': {'iphone': 'shots/iphone/{id}.png', 'ipad': 'shots/ipad/{id}.png', 'android': 'shots/android/{id}.png',
                         'tablet': 'shots/tablet/{id}.png'},
               'screens': screens}
        t = time.time()
        try:
            outputs, problems = render.render_all(cfg, out, quiet=True)
            for p in outputs:
                sz = p.split(os.sep)[-2]
                im = Image.open(p)
                if im.size != render.SIZES[sz][:2] or im.mode != 'RGB':
                    problems.append(f'{p}: sai cỡ/mode {im.size} {im.mode}')
            problems = [x for x in problems if 'chưa có headline' not in x]
            expected = len(screens) * len(sizes)
            if len(outputs) != expected:
                problems.append(f'chỉ ra {len(outputs)}/{expected} ảnh')
            if problems:
                fails.append((name, problems))
            # ảnh xem nhanh: mỗi hàng một cỡ
            rows = []
            for sz in sizes:
                ims = [Image.open(os.path.join(out, name, 'en', sz, s['id'] + '.png')) for s in screens
                       if os.path.exists(os.path.join(out, name, 'en', sz, s['id'] + '.png'))]
                th = 520
                rows.append([im.resize((round(im.width * th / im.height), th)) for im in ims])
            Wsh = max(sum(t.width for t in r) + 16 * (len(r) + 1) for r in rows)
            sheet = Image.new('RGB', (Wsh, len(rows) * (520 + 16) + 16), (236, 236, 240))
            y = 16
            for r in rows:
                x = 16
                for t_ in r:
                    sheet.paste(t_, (x, y)); x += t_.width + 16
                y += 536
            sheet.save(os.path.join(out, f'sheet-{name}.png'))
            report.append(f'{"OK " if not problems else "LỖI"} {name:16s} {len(outputs):3d} ảnh  {time.time() - t:5.1f}s')
        except Exception as e:  # noqa: BLE001
            fails.append((name, [f'{type(e).__name__}: {e}', traceback.format_exc(limit=3)]))
            report.append(f'LỖI {name:16s} exception')
    # chế độ template: mọi template × iPhone/iPad/Android (bỏ qua cỡ iPad nếu template chưa có bản iPad)
    tpls = [] if args.templates == 'none' else (args.templates.split(',') if args.templates else render.list_templates())
    tsizes = ['6.9', '6.5', 'ipad-13', 'play-phone']
    for name in tpls:
        cfg = {'template': name, 'langs': ['en'], 'sizes': tsizes, 'out': 'tpl-' + name,
               'shots': {'iphone': 'shots/iphone/{id}.png', 'ipad': 'shots/ipad/{id}.png', 'android': 'shots/android/{id}.png'},
               'screens': screens}
        t = time.time()
        try:
            outputs, problems = render.render_all(cfg, out, quiet=True)
            has_ipad = 'ipad' in render.load_template(name)['sizes']
            problems = [x for x in problems if 'chưa có headline' not in x and not ('chưa có bản ipad' in x and not has_ipad)]
            for p in outputs:
                im = Image.open(p)
                if im.size != render.SIZES[p.split(os.sep)[-2]][:2]:
                    problems.append(f'{p}: sai cỡ {im.size}')
            expected = len(screens) * (len(tsizes) - (0 if has_ipad else 1))
            if len(outputs) != expected:
                problems.append(f'chỉ ra {len(outputs)}/{expected} ảnh')
            if problems:
                fails.append(('template ' + name, problems))
            report.append(f'{"OK " if not problems else "LỖI"} tpl:{name:12s} {len(outputs):3d} ảnh  {time.time() - t:5.1f}s'
                          + ('' if has_ipad else '  (chưa có iPad)'))
        except Exception as e:  # noqa: BLE001
            fails.append(('template ' + name, [f'{type(e).__name__}: {e}', traceback.format_exc(limit=3)]))
            report.append(f'LỖI tpl:{name:12s} exception')
    print('\n'.join(report))
    if fails:
        print('\nCHI TIẾT LỖI:')
        for n, ps in fails:
            print(f'- {n}:')
            for p in ps:
                print('    ' + p)
        sys.exit(1)
    print(f'\nTất cả {len(styles)} preset × {len(sizes)} cỡ và {len(tpls)} template đều dựng được. Ảnh xem nhanh: {out}/sheet-*.png')


if __name__ == '__main__':
    main()
