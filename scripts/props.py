"""Read named 3D cutouts from the bundled PNG atlases."""
import argparse
from functools import lru_cache
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]/'assets'/'props'
CATALOG = json.loads((ROOT/'catalog.json').read_text(encoding='utf-8'))
TOPICS = {
    'signal': 'clay.headphones', 'calendar': 'work.calendar', 'ledger': 'clay.wallet',
    'journal': 'clay.book', 'notebook': 'clay.book', 'trail': 'clay.pin',
    'postcard': 'trip.plane', 'bloom': 'clay.heart', 'confetti': 'clay.spark'
}


INDUSTRIES = {key: pack+'.'+key for pack,spec in CATALOG.items()
              if spec['family'] == 'scene' for key in spec['items']}


def select(topic, industry, index):
    if industry:
        if industry not in INDUSTRIES:
            raise ValueError(f'Unknown industry {industry!r}. Choose from {list(INDUSTRIES)}')
        return INDUSTRIES[industry] if index == 0 else None
    return TOPICS.get(topic) if index % 2 == 0 else None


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
        cols = spec['columns']
        row, col = divmod(index,cols)
        w, h = sheet.width//cols, sheet.height//2
        box = (col*w,row*h,(col+1)*w,(row+1)*h)
    item = sheet.crop(box)
    # Ignore near-invisible edge noise in the alpha channel when fitting the sprite.
    alpha = item.getchannel('A').point(lambda a: 0 if a<12 else a)
    item.putalpha(alpha)
    bounds = alpha.point(lambda a: 255 if a>96 else 0).getbbox()
    if not bounds:
        raise ValueError(f'Empty sprite: {name}')
    x, y, right, bottom = bounds
    item = item.crop((x-4,y-4,right+4,bottom+4))
    item.thumbnail((extent,extent),Image.LANCZOS)
    return item


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--list',action='store_true')
    parser.add_argument('--out',type=Path,default=Path('out/props.png'))
    parser.add_argument('--export',type=Path,help='Export individual transparent PNGs')
    parser.add_argument('--family',choices=['all','clay','scene'],default='all')
    parser.add_argument('--dark',action='store_true')
    args = parser.parse_args()
    packs = {k:v for k,v in CATALOG.items() if args.family == 'all' or
             args.family == v['family']}
    if args.export:
        args.export.mkdir(parents=True,exist_ok=True)
        for pack,spec in packs.items():
            for key in spec['items']:
                name = pack+'.'+key
                load(name,4096).save(args.export/(name+'.png'))
        return
    if args.list:
        for pack, spec in CATALOG.items():
            print('  '.join(pack+'.'+key for key in spec['items']))
        return
    sheet = Image.new('RGB',(1170, 164*len(packs)), '#f6f7fa')
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=18)
    for row,(pack,spec) in enumerate(packs.items()):
        y = row*164
        dark = args.dark
        if dark:
            draw.rectangle((0,y,sheet.width,y+163),'#132132')
        color = '#ffffff' if dark else '#142538'
        draw.text((25,y+80),pack,font=font,fill=color,anchor='lm')
        for idx,key in enumerate(spec['items']):
            item = load(pack+'.'+key,100)
            x = 150+round((idx+.5)*1000/len(spec['items']))
            sheet.paste(item,(x-item.width//2,y+65-item.height//2),item)
            draw.text((x,y+134),key,font=ImageFont.load_default(size=14 if len(key)>15 else 18),fill=color,anchor='mm')
    args.out.parent.mkdir(parents=True,exist_ok=True)
    sheet.save(args.out)


if __name__ == '__main__':
    main()
