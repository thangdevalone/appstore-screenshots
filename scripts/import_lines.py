"""Import flat, absolute M/C Bézier stroke sheets. No external SVG resources."""
import argparse
from pathlib import Path
import re
import xml.etree.ElementTree as ET
import numpy as np
from PIL import Image,ImageDraw

ROOT = Path(__file__).resolve().parents[1]/'assets'/'local-lines'


def sample(node):
    commands = re.findall(r'[A-Za-z]|[-+]?(?:\d*\.)?\d+', node.attrib['d'])
    if commands[0]!='M' or any(commands[i]!='C' for i in range(3,len(commands),7)):
        raise ValueError('Expected one absolute M and explicit C commands per path')
    point = np.array(commands[1:3],float)
    result = [point]
    t = np.linspace(0,1,96)[:,None]
    for k in range(3,len(commands),7):
        a,b,c = np.array(commands[k+1:k+7],float).reshape(3,2)
        result.extend((1-t)**3*point+3*(1-t)**2*t*a+3*(1-t)*t*t*b+t**3*c)
        point = c
    return np.array(result),float(node.attrib.get('stroke-width',5))


def split(source,gap):
    root = ET.parse(source).getroot()
    if any(e.tag.split('}')[-1]!='path' or 'transform' in e.attrib for e in root):
        raise ValueError('Use a flat sheet of simple paths without transforms')
    groups = []
    for node in root:
        pts,stroke = sample(node)
        lo,hi = pts.min(axis=0),pts.max(axis=0)
        group = [(pts,stroke)]
        for prev in groups[:]:
            if np.all(prev[0]<=hi+gap) and np.all(lo<=prev[1]+gap):
                groups = [g for g in groups if g is not prev]
                group.extend(prev[2])
                lo,hi = np.minimum(lo,prev[0]),np.maximum(hi,prev[1])
        groups.append((lo,hi,group))
    return groups


def render(group):
    lo,hi,paths = group
    pad = max(s for _,s in paths)
    scale = 1800/(max(hi-lo)+2*pad)
    size = tuple(np.ceil((hi-lo+2*pad)*scale).astype(int))
    mask = Image.new('L',size)
    d = ImageDraw.Draw(mask)
    for pts,s in paths:
        points = list(map(tuple,(pts-lo+pad)*scale))
        width = max(1,round(s*scale))
        d.line(points,255,width=width,joint='curve')
        r = width/2
        for x,y in (points[0],points[-1]):
            d.ellipse((x-r,y-r,x+r,y+r),255)
    mask.thumbnail((600,600),Image.LANCZOS)
    item = Image.new('RGBA',mask.size,'#14263a')
    item.putalpha(mask)
    return item


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('--gap',type=float,default=45)
    parser.add_argument('--out',type=Path,default=ROOT)
    args=parser.parse_args()
    groups = split(args.source,args.gap)
    if not groups:
        parser.error('No paths found')
    args.out.mkdir(parents=True,exist_ok=True)
    sheet = Image.new('RGB',(1100,130*((len(groups)+4)//5)),'#fafaf7')
    pen = ImageDraw.Draw(sheet)
    for i,g in enumerate(groups):
        im = render(g)
        name = f'line-{i+1:02}'
        im.save(args.out/(name+'.png'))
        im.thumbnail((172,82),Image.LANCZOS)
        x,y = (i%5)*220+110,(i//5)*130+52
        sheet.paste(im,(x-im.width//2,y-im.height//2),im)
        pen.text((x,y+51),name,fill='#345068',anchor='mm',font_size=16)
    sheet.save(args.out/'preview.png')
    print(len(groups),'motifs:',args.out/'preview.png')


if __name__=='__main__':
    main()
