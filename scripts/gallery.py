"""Compare presets using real screenshots from a screens.json file."""
import argparse
import json
from pathlib import Path
from PIL import Image, ImageDraw
import render


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('config', type=Path)
    parser.add_argument('--styles', help='Comma-separated preset names')
    parser.add_argument('--out', type=Path, default=Path('out/gallery'))
    parser.add_argument('--size')
    parser.add_argument('--lang')
    args = parser.parse_args()
    cfg = json.loads(args.config.read_text(encoding='utf-8'))
    lang = args.lang or cfg.get('langs', ['en'])[0]
    size = args.size or cfg.get('sizes', ['6.9'])[0]
    device = render.SIZES[size][2]
    presets = sorted(p.stem for p in Path(render.STYLES).glob('*.json'))
    names = args.styles.split(',') if args.styles else presets
    if not set(names) <= set(presets):
        parser.error('Unknown style. Choose from ' + ', '.join(presets))
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    cfg.pop('template', None)
    cfg.pop('styleOverrides', None)
    screens = [dict(s) for s in cfg['screens'] if not s.get('devices') or device in s['devices']]
    if not screens:
        parser.error('No matching screens')
    for screen in screens:
        for key in ('style', 'layout', 'shot2'):
            screen.pop(key, None)
    examples = cfg.get('galleryScreens', {})
    items = []
    default_brand = cfg.get('brand') or {}
    for name in names:
        selected = examples.get(name)
        pages = [s for s in screens if s['id'] in selected] if selected else screens
        if not pages:
            parser.error('Missing source for ' + name)
        cfg['brand'] = cfg.get('galleryBrands', {}).get(pages[0]['id'], default_brand)
        cfg.update(style=name, out=str(out/name), screens=pages[:2 if name == 'spread' else 1])
        files, errors = render.render_all(cfg, str(args.config.resolve().parent), [lang], [size], quiet=True)
        if errors or not files:
            parser.error(f'{name}: {errors}')
        with Image.open(files[0]) as src:
            thumb = src.copy()
            thumb.thumbnail((350, 600), Image.LANCZOS)
        items.append((name, thumb))
        print(name, flush=True)
    for start in range(0, len(items), 10):
        group = items[start:start+10]
        cols = min(5, len(group))
        dx = max(im.width for _, im in group) + 30
        dy = max(im.height for _, im in group) + 94
        sheet = Image.new('RGB', (cols*dx+18, ((len(group)+cols-1)//cols)*dy+18), '#f0f0ec')
        draw = ImageDraw.Draw(sheet)
        for i, (name, im) in enumerate(group):
            x, y = i%cols*dx+24, i//cols*dy+24
            sheet.paste(im, (x,y))
            draw.text((x,y+im.height+15), f'{start+i+1:02}   {name}', font=render.load_font('sans', 23, 700), fill='#142621')
        sheet.save(out/f'gallery-{start//10+1}.jpg',quality=94,subsampling=0)


if __name__ == '__main__':
    main()
