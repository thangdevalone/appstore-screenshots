"""Read named 3D cutouts from the bundled PNG atlases."""
import argparse
from functools import lru_cache
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]/'assets'/'props'
CATALOG = json.loads((ROOT/'catalog.json').read_text(encoding='utf-8'))
TOPICS = {
    'signal': 'clay.headphones', 'calendar': 'clay.book', 'ledger': 'clay.wallet',
    'journal': 'clay.book', 'notebook': 'clay.book', 'trail': 'clay.pin',
    'postcard': 'clay.pin', 'bloom': 'clay.heart', 'confetti': 'clay.spark'
}


@lru_cache(maxsize=2)
def atlas(pack):
    with Image.open(ROOT/(pack+'.png')) as src:
        return src.convert('RGBA')


def load(name, extent):
    pack, _, key = name.partition('.')
    if pack not in CATALOG or key not in CATALOG[pack]['items']:
        raise ValueError(f'Unknown asset {name!r}. Run scripts/props.py --list')
    spec = CATALOG[pack]
    index = spec['items'].index(key)
    sheet = atlas(pack)
    if 'boxes' in spec:
        box = spec['boxes'][index]
    else:
        row, col = divmod(index,3)
        box = (col*512,row*512,(col+1)*512,(row+1)*512)
    item = sheet.crop(box)
    # Ignore near-invisible edge noise in the alpha channel when fitting the sprite.
    alpha = item.getchannel('A').point(lambda a: 0 if a<12 else a)
    item.putalpha(alpha)
    bounds = alpha.point(lambda a: 255 if a>96 else 0).getbbox()
    if not bounds:
        raise ValueError(f'Empty sprite: {name}')
    item = item.crop(bounds)
    item.thumbnail((extent,extent),Image.LANCZOS)
    return item


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--list',action='store_true')
    parser.add_argument('--out',type=Path,default=Path('out/props.png'))
    args = parser.parse_args()
    if args.list:
        for pack, spec in CATALOG.items():
            print('  '.join(pack+'.'+key for key in spec['items']))
        return
    sheet = Image.new('RGB',(1350, 206*len(CATALOG)), '#f6f7fa')
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=20)
    for row,(pack,spec) in enumerate(CATALOG.items()):
        y = row*206
        dark = row%2
        if dark:
            draw.rectangle((0,y,sheet.width,y+205),'#132132')
        color = '#ffffff' if dark else '#142538'
        draw.text((25,y+100),pack,font=font,fill=color,anchor='lm')
        for idx,key in enumerate(spec['items']):
            item = load(pack+'.'+key,142)
            x = 245+idx*198
            sheet.paste(item,(x-item.width//2,y+87-item.height//2),item)
            draw.text((x,y+178),key,font=font,fill=color,anchor='mm')
    args.out.parent.mkdir(parents=True,exist_ok=True)
    sheet.save(args.out)


if __name__ == '__main__':
    main()
