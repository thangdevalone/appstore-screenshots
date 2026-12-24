"""Original backgrounds. Keep the copy area clear on either end."""
import math
from PIL import Image, ImageDraw


def paint(config, size):
    w, h = size
    bg, a, b = config['colors']
    name = config['motif']
    canvas = Image.new('RGBA', size, bg)
    d = ImageDraw.Draw(canvas)
    u = w / 1000
    def box(x, y, r):
        return ((x-r)*u, y*h-r*u, (x+r)*u, y*h+r*u)
    def line(points, color, thickness=5):
        d.line([(x*u, y*h) for x, y in points], color, width=max(1, round(thickness*u)), joint='curve')
    def circle(x, y, r, color, stroke=0):
        if stroke:
            d.ellipse(box(x,y,r), outline=color, width=max(1, round(stroke*u)))
        else:
            d.ellipse(box(x,y,r), fill=color)
    def poly(points, color):
        d.polygon([(x*u, y*h) for x, y in points], color)
    ui = config.get('profile') or [.2]*8
    phase = sum(n*v for n,v in enumerate(ui))
    if name == 'flow':
        # Smooth contours derived from the vertical distribution of UI contrast.
        for j,level in enumerate(ui):
            path = [(x,.34+j*.082+.075*math.sin(x*.006+phase+j*.47)
                     +.1*level*math.sin(x*.012+phase)) for x in range(-10,1020,4)]
            poly(path+[(1010,1),(0,1)], [a,b,bg][j%3])
    elif name == 'signal':
        for i in range(70):
            x = 15*i
            r = .035 + .13*abs(math.sin(i*.42+phase)*math.cos(i*.17+ui[i%8]))
            line([(x,.59-r),(x,.59+r)], b if i%4==0 else a, 8)
    elif name == 'ledger':
        for i in range(13):
            x = i*90
            line([(x,.29),(x,1)], a, 2)
        for i in range(18):
            line([(0,.31+.046*i),(1000,.31+.046*i)], a, 2)
        line([(0,.89),(180,.73),(340,.75),(650,.47),(820,.54),(1040,.35)], b, 15)
    elif name == 'sprint':
        for i,t in enumerate([.34,.45,.49,.72,.76,.88]):
            poly([(0,t+.17),(1000,t-.1),(1000,t-.08+i%3*.026),(0,t+.19+i%3*.026)], a if i%2 else b)
    elif name == 'orbit':
        for i in range(8):
            circle(500,.615,180+54*i,a if i!=5 else b, 4 if i!=5 else 12)
        for x,y in [(40,.54),(935,.48),(114,.79)]:
            circle(x,y,22,b)
    elif name == 'notebook':
        for i in range(14):
            line([(0,.35+.05*i),(1000,.35+.05*i)],a,3)
        line([(65,.3),(65,1)],b,3)
        for i in range(8):
            circle(30,.37+i*.085,12,b)
    elif name == 'calendar':
        d.rounded_rectangle((40*u,.31*h,960*u,1.1*h),radius=60*u,fill=a)
        for i in range(7):
            x=110+130*i
            d.rounded_rectangle(((x-15)*u,.291*h,(x+15)*u,.34*h),radius=15*u,fill=b)
            for j in range(8):
                circle(x,.42+j*.08,29,b if (i+j)%7==0 else bg)
    elif name == 'trail':
        for i in range(18):
            line([(x,.37+i*.038+.03*math.sin(x*.013+i*.31+phase)+.045*math.cos(x*.005+i*.14)) for x in range(-10,1020,5)],b if i%6==0 else a, 5 if i%6==0 else 2)
    elif name == 'cinema':
        for x in (14,941):
            for i in range(13):
                y=(i*.054-.01)*h
                d.rounded_rectangle((x*u,y,(x+45)*u,y+.03*h),radius=8*u,fill=a)
        line([(0,.7),(1000,.7)],b,6)
    elif name == 'market':
        for i in range(10):
            x=i*100
            c=a if i%2 else b
            d.rectangle((x*u,.35*h,(x+100)*u,h),c)
            circle(x+50,.35,50,c)
    elif name == 'bloom':
        for x,y,r in ((65,.43,62),(910,.75,87),(90,.93,40),(945,.36,25)):
            for i in range(7):
                t = i*math.tau/7
                circle(x+math.cos(t)*r,y+math.sin(t)*r*u/h,r*.64,a)
            circle(x,y,r*.65,b)
    elif name == 'postcard':
        for i in range(-1,24):
            for x in (0,986):
                line([(x,.045*i),(x+14,.045*i+.018)],a if i%2 else b,16)
        for i in range(3):
            line([(x,.54+i*.025+.012*math.sin(x*.019)) for x in range(0,1010,6)],a,4)
    elif name == 'arcade':
        for i in range(20):
            for j in range(12):
                if (i*j+2*j+i)%9<3:
                    x,y=i*50*u,h*.34+j*50*u
                    d.rectangle((x,y,x+49*u,y+49*u),a if (i+j)%4 else b)
        for i in range(14):
            line([(0,.69+i*.024),(1000,.69+i*.024)],a,3)
    elif name == 'dawn':
        circle(500,.59,565,a)
        for i in range(11):
            line([(0,.62+i*.037),(1000,.62+i*.037)],b,3+i*3)
    elif name == 'ripple':
        for i in range(5):
            poly([(x,.36+.135*i+.037*math.sin(x*.006+i+phase)) for x in range(-10,1020,4)]+[(1010,1),(0,1)], [a,b,bg][i%3])
    elif name == 'studio':
        poly([(0,.36),(1000,.52),(1000,1),(0,1)],a)
        poly([(0,.78),(1000,.56),(1000,1),(0,1)],b)
    elif name == 'journal':
        for y in (.032,.041,.96):
            line([(65,y),(935,y)],a,3)
        for x in (35,965):
            line([(x,.32),(x,.84)],b,2)
            poly([(x,.29),(x-12,.31),(x,.33),(x+12,.31)],a)
    elif name == 'gallery':
        for x,y,sx,sy in [(55,.05,1,1),(945,.05,-1,1),(55,.61,1,-1),(945,.61,-1,-1)]:
            line([(x+sx*105,y),(x,y),(x,y+.05*sy)],a,8)
        line([(0,.665),(1000,.665)],b,4)
    elif name == 'confetti':
        for i in range(18):
            x=(i*79)%185+(806 if i%2 else 0)
            y=.32+.065*(i//2)
            if i%3==0:
                circle(x,y,26,b,10)
            elif i%3==1:
                line([(x-13,y-.014),(x+13,y+.014)],a,17)
            else:
                poly([(x,y-.02),(x+25,y+.01),(x-27,y+.01)],b)
    else:
        raise ValueError(f'Unknown motif: {name}')
    if config.get('flip'):
        canvas = canvas.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    scale = config.get('scale',1)
    if scale > 1:
        margin = int(h*(1-1/scale)/2)
        canvas = canvas.crop((0,margin,w,h-margin)).resize(size,Image.LANCZOS)
    if config.get('quiet'):
        mask = Image.new('L',(1,h))
        mask.putdata([round(255*min(1,max(0,(y/h-.26)/.13))) for y in range(h)])
        if config['quiet']=='bottom':
            mask = mask.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        canvas = Image.composite(canvas,Image.new('RGBA',size,bg),mask.resize(size))
    return canvas
