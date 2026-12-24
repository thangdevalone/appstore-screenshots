"""Store portraits with a continuous background and angled devices."""
import math
import props
import numpy as np
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageOps


def sticker(kind, size, color):
    """Light a rounded relief using normals from a smoothed silhouette."""
    n = 420
    mask = Image.new('L', (n, n))
    pen = ImageDraw.Draw(mask)
    if kind == 'heart':
        pen.polygon([(210 + 10.9 * 16 * math.sin(t)**3,
                      185 - 11 * (13*math.cos(t)-5*math.cos(2*t)-2*math.cos(3*t)-math.cos(4*t)))
                     for t in np.linspace(0, 2*math.pi, 400)], 255)
    else:
        pen.rounded_rectangle((25, 50, 395, 315), 117, 255)
        pen.polygon([(117, 275), (93, 377), (231, 291)], 255)
    mask = mask.filter(ImageFilter.GaussianBlur(10)).point(lambda v: 255 if v > 124 else 0)
    height = np.asarray(mask.filter(ImageFilter.GaussianBlur(50)), dtype=float)
    # Smooth quantization before computing the surface normals.
    for _ in range(3):
        for axis in (0, 1):
            height = sum(np.roll(height, k, axis) for k in range(-5, 6)) / 11
    dy, dx = np.gradient(height)
    z = 1 / np.sqrt(1 + dx*dx + dy*dy)
    x, y = -dx*z, -dy*z
    diffuse = np.clip(.72*z - .41*x - .55*y, 0, 1)
    gloss = np.clip(.83*z - .29*x - .476*y, 0, 1)**25
    rim = np.clip(.45*z + .61*x + .65*y, 0, 1)**7
    rgb = np.array(color[:3]) * (.51 + .61*diffuse[..., None])
    rgb += (170*gloss + 85*rim)[..., None]
    art = Image.fromarray(np.clip(rgb, 0, 255).astype('uint8'))
    art.putalpha(mask.filter(ImageFilter.GaussianBlur(1)))
    if kind == 'chat':
        for cx in (137, 210, 283):
            ImageDraw.Draw(art).ellipse((cx-19, 168, cx+19, 206), '#ffffff')
    return art.resize((size, size), Image.LANCZOS)


def arrow(canvas, x, y, unit, color, reverse):
    # A loop followed by a tapered tip.
    d = ImageDraw.Draw(canvas)
    def point(a, b):
        return (x + a*unit, y + (-1 if reverse else 1)*b*unit)
    pts = []
    for coords in [[(0, 0), (-.33, .75), (.72, .67), (.41, .23)],
                   [(.41, .23), (.25, -.03), (-.17, .67), (.76, .96)]]:
        for t in np.linspace(0, 1, 75):
            weights = [(1-t)**3, 3*t*(1-t)**2, 3*t*t*(1-t), t**3]
            pts.append(point(*(sum(a*b for a,b in zip(axis, weights)) for axis in zip(*coords))))
    for path in [pts, [point(.46, 1.03), point(.76, .96), point(.63, .68)]]:
        d.line(path, color, width=max(3, int(unit*.055)), joint='curve')


def compose(api, entries, size, device, base='.'):
    w, h = size
    count = len(entries)
    if entries[0][2]["spread"].get("variant") == "duet":
        return duet(api, entries, size, device)
    if entries[0][2]["spread"].get("variant") == "skyline":
        return skyline(api, entries, size, device, base)
    art = entries[0][2]['spread']
    canvas = Image.new('RGBA', (count*w, h), art['paper'])
    d = ImageDraw.Draw(canvas)
    # One sweeping stroke continues across the crop boundary.
    path = [(i, int(h*(.51 + .22*math.cos(i/w*math.pi+.65)))) for i in range(-w//2, w*count+w//2, 3)]
    d.polygon([(x, y-w*.17) for x,y in path] + [(x,y+w*.17) for x,y in reversed(path)], art['ribbon'])
    if art.get('ornaments'):
        d.line([(x, y+int(w*.205)) for x,y in path], art['ribbon'], width=int(w*.012))
    for i, (shot, text, style) in enumerate(entries):
        top_aligned = art.get('variant') in ('upright','parallel','split')
        split = art.get('variant') == 'split' and count > 1
        low = not top_aligned and i % 2
        page = Image.new('RGBA', size)
        head = text['headline']
        sub = text.get('sub', '')
        height = api.text_height(head, style, w, 'headline')
        if sub:
            height += .038*w + api.text_height(sub, style, w, 'sub')
        if height > .39*w:
            raise ValueError('spread: rút tiêu đề còn hai dòng và phụ đề còn một dòng')
        y = h - .105*w - height if low else .105*w
        end = api.draw_text(page, head, style, w, y, 'headline')
        if sub:
            api.draw_text(page, sub, style, w, end+.038*w, 'sub')
        canvas.alpha_composite(page, (i*w, 0))
        mark = style['spread'].get('line')
        if mark and not top_aligned:
            spec = {'type':'line','name':mark,'size':.18,'color':art['ink'],
                    'x':.15 if low else .82,'y':1-.58*w/h if low else .58*w/h,
                    'angle':35 if low else -35}
            layer = Image.new('RGBA',size)
            api.draw_decor(layer,[spec],unit=w)
            canvas.alpha_composite(layer,(i*w,0))
        if split and i == 0:
            if style['spread'].get('asset'):
                floating(api,canvas,props.load(style['spread']['asset'],round(.32*w)),.27*w,1.60*w,13,w)
            continue
        if top_aligned and page.getchannel('A').crop((round(.69*w),0,w,round(.33*w))).getbbox():
            continue
        asset = style['spread'].get('asset')
        if asset:
            item = props.load(asset,round(.164*w))
        elif not art.get('ornaments'):
            continue
        else:
            glyph = text.get('icon') if art['sticker']=='chat' else None
            item = sticker('badge' if glyph else art['sticker'], round(.235*w), api.rgba(art['stickerColor']))
            if glyph:
                icon = api.render_icon(glyph, round(.099*w), '#ffffff')
                api.over(item, icon, (item.width-icon.width)/2, item.height*.43-icon.height/2)
        cx, cy = (i+(.83 if low else .16))*w, h-.615*w if low else .615*w
        if top_aligned:
            cx,cy = (i+.82)*w,.205*w
        floating(api,canvas,item,cx,cy,12 if low else -10,w)
        if art.get('ornaments'):
            arrow(canvas, (i+(.08 if low else .72))*w, h-.49*w if low else .50*w, .135*w, art['ink'], bool(low))
    place_series(api, canvas, entries, size, device, art.get('variant') == 'bridge')
    return canvas.convert('RGB')


def place_series(api, canvas, entries, size, device, paired):
    w,h = size
    count = len(entries)
    for i, (shot, text, style) in enumerate(entries):
        low = i % 2
        dev = style['device']
        variant = entries[0][2]['spread'].get('variant')
        if variant == 'split' and count > 1:
            # Four shared cuts plus a smaller closing phone below the same title band.
            closing = i == count-1
            sw = min(.53*w if closing else .63*w,1.43*w/(shot.height/shot.width+.06))
            phone = api.build_device(shot,round(sw),dev,device)
            phone = phone.rotate(24,Image.BICUBIC,expand=True)
            cx = (i+(.735 if closing else 1))*w
            cy = (1.19 if closing else 1.37)*w
            api.place_device(canvas,phone,cx-phone.width/2,cy-phone.height/2,dev)
            continue
        if variant == 'parallel' and count > 1:
            # Rotate on the wide canvas, preserving the same pitch across all cuts.
            sw = min(.69*w, 1.56*w/(shot.height/shot.width+.06))
            phone = api.build_device(shot,round(sw),dev,device)
            phone = phone.rotate(-19,Image.BICUBIC,expand=True)
            x = (i+.5)*w-phone.width/2
            y = .575*w-phone.getchannel('A').getbbox()[1]
            api.place_device(canvas,phone,x,y,dev)
            continue
        if variant in ('upright','parallel','split'):
            sw = min(.65*w, (h-.72*w)/(shot.height/shot.width+.07))
            phone = api.build_device(shot, round(sw), dev, device)
            api.place_device(canvas,phone,(i+.5)*w-phone.width/2,.59*w,dev)
            continue
        # Work in pairs. The lead phone crosses the seam, its partner
        # reserves space for that edge. An unpaired last phone stays upright.
        lead = paired and not low and i+1 < count
        if lead:
            sw = min(.76*w, (h-.49*w)/(shot.height/shot.width+.04))
            phone = api.build_device(shot, round(sw), dev, device)
            phone = phone.rotate(-15, Image.BICUBIC, expand=True)
            left,top,right,_ = phone.getchannel('A').getbbox()
            # Bound the visible silhouette, excluding transparent rotation padding.
            if right-left > 1.15*w:
                scale = 1.15*w/(right-left)
                phone = phone.resize((round(phone.width*scale),round(phone.height*scale)), Image.LANCZOS)
                left,top,right,_ = phone.getchannel('A').getbbox()
            x = (i+1.17)*w-right
            y = .54*w-top
        else:
            partner = paired and low
            margin = .73 if (style['spread'].get('asset') or style['spread'].get('line') or
                             style['spread'].get('ornaments')) else .53
            sw = min((.695 if partner else .78)*w, (h-(margin+.04)*w)/(shot.height/shot.width+.06))
            phone = api.build_device(shot, round(sw), dev, device)
            x = (i+(.59 if partner else .5))*w-phone.width/2
            y = h-margin*w-phone.height if low else margin*w
        api.place_device(canvas, phone, x, y, dev)


def floating(api, canvas, image, cx, cy, angle, width):
    item = image.rotate(angle, Image.BICUBIC, expand=True)
    x, y = cx-item.width/2, cy-item.height/2
    pad = int(width*.045)
    mask = Image.new('L', (item.width+2*pad,item.height+2*pad))
    mask.paste(item.getchannel('A'),(pad,pad))
    shadow = Image.new('RGBA',mask.size,(10,45,82))
    shadow.putalpha(mask.filter(ImageFilter.GaussianBlur(pad*.32)).point(lambda a:a*.22))
    api.over(canvas,shadow,x-pad,y-pad+width*.022)
    api.over(canvas,item,x,y)


def cloud(width):
    im = Image.new('RGBA',(width,round(width*.5)))
    d = ImageDraw.Draw(im)
    for x,y,r in ((.25,.31,.14),(.52,.23,.22),(.74,.30,.15),(.87,.37,.08),(.13,.39,.065)):
        for j in range(60):
            u = j/60
            radius = width*r*(1-u)
            cx,cy = width*(x-.15*r*u),width*(y-.59*r*u)
            d.ellipse((cx-radius,cy-radius,cx+radius,cy+radius), (round(217+38*u**.4),round(235+20*u**.4),255))
    d.rounded_rectangle((width*.13,width*.345,width*.88,width*.45),width*.05,(227,242,255))
    return im.convert("RGBa").filter(ImageFilter.GaussianBlur(width*.009)).convert("RGBA")


def plane(width):
    im = Image.new('RGBA',(width,width))
    d = ImageDraw.Draw(im)
    for pts,c in [([(0,.33),(1,.1),(.3,.56)],'#ffca69'),
                  ([(.3,.56),(1,.1),(.35,.89)],'#e86421'),
                  ([(.35,.89),(.46,.59),(.58,.68)],'#af3f12'),
                  ([(.41,.59),(1,.1),(.78,.87)],'#ff9030')]:
        d.polygon([(x*width,y*width) for x,y in pts],c)
    return im


def skyline(api, entries, size, device, base):
    """One tall gradient, with large phones that can extend across a cut."""
    w,h = size
    n = len(entries)
    art = entries[0][2]['spread']
    if art.get('backdrop'):
        with Image.open(Path(base)/art['backdrop']) as src:
            canvas = ImageOps.fit(src.convert('RGBA'), (w*n,h), method=Image.LANCZOS)
    else:
        canvas = Image.new('RGBA',(w*n,h))
        line = ImageDraw.Draw(canvas)
        for y in range(h):
            line.line((0,y,n*w,y),api.mix(art['paper'],art['ribbon'],y/h))
        for j in range(n+1):
            width = round(w*(.58 if j%2 else .46))
            api.over(canvas,cloud(width),j*w-width*.53,h*(.215 if j%2 else .33))
    for j,(shot,text,style) in enumerate(entries):
        lower = j%2
        page = Image.new('RGBA',size)
        head,sub = text['headline'],text.get('sub','')
        height = api.text_height(head,style,w,'headline')
        if sub:
            height += w*.028+api.text_height(sub,style,w,'sub')
        if height > w*.425:
            raise ValueError('skyline: hãy rút ngắn tiêu đề hoặc phụ đề')
        top = h-.106*w-height if lower else .106*w
        end = api.draw_text(page,head,style,w,top,'headline')
        if sub:
            api.draw_text(page,sub,style,w,end+.028*w,'sub')
        canvas.alpha_composite(page,(j*w,0))
    place_series(api, canvas, entries, size, device, True)
    for j,(_,text,style) in enumerate(entries):
        u = j%5 if j < 5 else 3 if j%2 else 4
        x,y = (.82,h/w-.61) if j%2 else (.15,.61)
        cx,cy = (j+x)*w,y*w
        prop = style['spread'].get('prop')
        if prop:
            with Image.open(Path(base)/prop['file']) as src:
                item = src.convert('RGBA')
                if prop.get('box'):
                    item = item.crop(tuple(prop['box']))
            extent = round(prop.get('width',.24)*w)
            item.thumbnail((extent,extent),Image.LANCZOS)
            floating(api,canvas,item,(j+prop.get('x',x))*w,prop.get('y',y)*w,prop.get('angle',0),w)
            continue
        asset = style['spread'].get('asset')
        if asset:
            floating(api,canvas,props.load(asset,round(.185*w)),cx,cy,0,w)
            continue
        if not art.get('ornaments') and not art.get('plane'):
            continue
        glyph = text.get('icon')
        if u==0 and art.get('plane'):
            item = plane(round(.21*w))
        else:
            item = sticker('badge' if glyph else 'chat',round(.201*w),api.rgba(art['stickerColor']))
            if glyph:
                sym = api.render_icon(glyph,round(.087*w),'#ffffff')
                api.over(item,sym,(item.width-sym.width)/2,item.height*.43-sym.height/2)
        if top_aligned:
            cx,cy = (i+.82)*w,.205*w
        floating(api,canvas,item,cx,cy,12 if u%2==0 else -13,w)
        for k,(dx,dy,r) in enumerate([(-.066,-.12,.024),(.058,.087,.019),(.051,-.106,.014)]):
            api.draw_decor(canvas,[dict(type='sphere',x=(cx+dx*w)/(n*w),y=(cy+dy*w)/h,r=r,color=['#ffbc3d','#24d3b5','#ffffff'][k])],unit=w)
    return canvas.convert('RGB')


def duet(api, entries, size, device):
    """Three real captures on five panels. Panels two and four continue their neighbours."""
    if len(entries) != 5:
        raise ValueError('duet requires exactly five panels')
    w, h = size
    canvas = Image.new('RGBA', (5*w, h), entries[0][2]['spread']['paper'])
    for i, (_, text, style) in enumerate(entries):
        page = Image.new('RGBA', size)
        top = (.115, .125, 1.565, .125, .115)[i] * w
        end = api.draw_text(page, text['headline'], style, w, top, 'headline')
        if text.get('sub'):
            api.draw_text(page, text['sub'], style, w, end+.048*w, 'sub')
        bounds = page.getchannel('A').getbbox()
        limit = (.49, .56, h/w-.055, .56, .49)[i]
        if bounds and bounds[3] > limit*w:
            raise ValueError(f'duet: shorten text on panel {i+1}')
        canvas.alpha_composite(page, (i*w, 0))

    for i, x, y, scale, angle in ((0,1.028,1.605,.91,26), (2,2.51,.55,.748,-13),
                                  (4,3.98,1.63,.91,-26)):
        shot, _, style = entries[i]
        dev = style['device']
        width = min(scale*w, scale*w*2.18*shot.width/shot.height)
        phone = api.build_device(shot, round(width), dev, device)
        phone = phone.rotate(angle, Image.BICUBIC, expand=True)
        api.place_device(canvas, phone, x*w-phone.width/2, y*w-phone.height/2, dev)
    for i, x, y, scale, angle in ((0,.225,1.68,.345,12), (1,1.53,.825,.40,-10),
                                  (3,3.46,.945,.47,6), (4,4.785,1.67,.33,-15)):
        asset = entries[i][2]['spread'].get('asset')
        if asset:
            floating(api, canvas, props.load(asset,round(scale*w)), x*w, y*w, angle, w)
    return canvas.convert('RGB')
