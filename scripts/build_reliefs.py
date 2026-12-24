"""Bake matte reliefs from the bundled Lucide glyphs. Keep LICENSE-lucide.txt."""
import json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageColor

ROOT = Path(__file__).resolve().parents[1]/'assets'


def relief(font, glyph, color):
    mask = Image.new('L',(480,480))
    draw = ImageDraw.Draw(mask)
    l,t,r,b = draw.textbbox((0,0),glyph,font=font)
    draw.text(((480-r-l)/2,(480-b-t)/2),glyph,255,font=font)
    a = np.asarray(mask.filter(ImageFilter.GaussianBlur(1.4)),dtype='f')/255
    z = np.asarray(mask.filter(ImageFilter.GaussianBlur(13)),dtype='f')/255
    for _ in range(2):
        for axis in (0,1):
            z = sum(np.roll(z,n,axis) for n in range(-3,4))/7
    y,x = np.gradient(z*32)
    light = (.74+.36*x+.57*y)/np.sqrt(1+x*x+y*y)
    base = np.asarray(ImageColor.getrgb(color),dtype='f')
    rgb = base*(.58+.52*light[:,:,None]) + 36*np.maximum(light[:,:,None],0)**5
    tile = Image.new('RGBA',mask.size)
    for k in range(12,0,-1):
        side = Image.new('RGBA', mask.size,tuple(int(i*(.60+.012*k)) for i in base))
        side.putalpha(mask)
        tile.alpha_composite(side,(k//3,k))
    surface = Image.fromarray(np.clip(np.dstack([rgb,255*a]),0,255).astype('uint8'))
    tile.alpha_composite(surface)
    return tile.resize((320,320),Image.LANCZOS)


if __name__=='__main__':
    keys = json.loads((ROOT/'icons/codepoints.json').read_text())
    font = ImageFont.truetype(str(ROOT/'icons/lucide.ttf'),390)
    for group,spec in json.loads((ROOT/'props/catalog.json').read_text()).items():
        if 'color' not in spec:
            continue
        atlas = Image.new('RGBA',(1600,640))
        for i,key in enumerate(spec['items']):
            atlas.paste(relief(font,chr(keys[key]),spec['color']),((i%5)*320,(i//5)*320))
        atlas.save(ROOT/'props'/(group+'.png'))
