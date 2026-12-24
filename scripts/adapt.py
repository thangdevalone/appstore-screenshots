"""Infer one palette per app, then balance each frame against its source UI."""
from collections import Counter
import colorsys
import re
import unicodedata
from pathlib import Path

import numpy as np
from PIL import Image, ImageColor

TOPICS = {
    'signal': 'voice|speech|listen|speaking|audio|podcast|record|nghe|noi|phat am|thu am|luyen am',
    'calendar': 'calendar|dates|countdown|anniversary|reminder|lich hen|ngay hen|ngay ky niem|dem nguoc|nhac hen',
    'ledger': 'expense|finance|budget|analytics|wallet|chart|thu chi|tai chinh|bieu do|ngan sach|chi tieu',
    'sprint': 'fitness|running|workout|cycling|chay bo|the thao|tap luyen',
    'orbit': 'sync|device|cloud|dong bo|ket noi',
    'notebook': 'notes|study|flashcard|learning|lesson|on tap|on cau|ghi chu|hoc|bai hoc',
    'trail': 'map|hike|outdoors|ban do|di bo|chi duong',
    'cinema': 'video|film|movie|phim',
    'market': 'shopping|shop|food|cart|menu|mua sam|don hang|thuc don',
    'bloom': 'couple|love|plant|garden|tinh yeu|cap doi|cay canh|tam anh',
    'postcard': 'travel|trip|tour|du lich|chuyen di',
    'arcade': 'game|gaming|tro choi|diem so',
    'dawn': 'meditation|sleep|morning|giac ngu|thien',
    'ripple': 'water|weather|health|uong nuoc|thoi tiet|suc khoe',
    'studio': 'design|interior|thiet ke|noi that',
    'journal': 'book|reading|journal|doc sach|nhat ky',
    'gallery': 'camera|photos|photo|album|chup anh|thu vien anh',
    'confetti': 'event|reward|achievement|thanh tich|su kien|hoan thanh',
}


def topic(text):
    text = unicodedata.normalize('NFD', text.lower().replace('đ', 'd'))
    text = re.sub('[^a-z0-9]+', ' ', ''.join(c for c in text if not unicodedata.combining(c)))
    return next((k for k, terms in TOPICS.items() if re.search(r'\b(?:'+terms+r')\b', text)), None)


def analyze(paths):
    counts = Counter()
    flat = Counter()
    detail, profiles = {}, {}
    for sid, path in paths:
        if not path or not Path(path).is_file():
            continue
        with Image.open(path) as src:
            rgb = src.convert('RGB')
            im = rgb.resize((128, 256), Image.LANCZOS)
            sample = np.asarray(rgb.resize((160,320), Image.NEAREST))
        gray = np.asarray(im.convert('L'), dtype=float)
        detail[sid] = float((np.abs(np.diff(gray,axis=0)) > 24).mean())
        profiles[sid] = [float(v.std()/128) for v in np.array_split(gray,8)]
        # Use recurring UI colours, favouring buttons over large photographs.
        values = sample.reshape(-1,3)
        colors = Counter(map(tuple,(values//16).tolist()))
        edge = Counter(map(tuple,(sample[np.r_[0:54,269:320]].reshape(-1,3)//16).tolist()))
        # Solid fills are more reliable than neighbouring shades in a photo.
        for key,n in Counter(map(tuple,values.tolist())).most_common(80):
            h,s,v = colorsys.rgb_to_hsv(*(c/255 for c in key))
            if n >= 30 and s>.33 and v>.23 and not .69<h<.82:
                flat[key] += min(n,850)**.5 * s * (.5 + v*.5)
        for key,n in colors.most_common(100):
            rgb = tuple(16*c+8 for c in key)
            h,s,v = colorsys.rgb_to_hsv(*(c/255 for c in rgb))
            if n < 12 or s < .19 or v < .19 or .69 < h < .82:
                continue
            counts[rgb] += min(n,1300)**.48 * s**1.35 * (.65+v*.35) * (1+min(2,edge[key]/n*3))
    # Neutral surfaces keep a monochrome treatment when there is no clear accent.
    rgb = counts.most_common(1)[0][0] if counts else (56, 68, 72)
    if flat:
        rgb = flat.most_common(1)[0][0]
    return '#%02x%02x%02x' % rgb, detail, profiles


def infer(api, cfg, base, langs, sizes):
    if cfg.get('style','').endswith('.json'):
        return cfg
    if cfg.get('adaptive') is False:
        return dict(cfg,style='clean') if cfg.get('style','auto')=='auto' else cfg
    paths, votes, topics = [], Counter(), {}
    for sc in cfg['screens']:
        for lang in langs:
            for sz in sizes:
                path = api.shot_path(cfg, sc, base, lang, api.SIZES[sz][2])
                if path and Path(path).is_file():
                    paths.append((sc['id'], path))
                    break
            else:
                continue
            break
        text = next(iter((sc.get('text') or {}).values()), {})
        key = topic(sc.get('topic','')) or topic(' '.join([text.get('headline',''),text.get('sub',''),sc['id']]))
        if key:
            votes[key] += 1
            topics[sc['id']] = key
    color, detail, profiles = analyze(paths)
    mode = cfg.get('style','auto')
    if mode == 'auto':
        mode = topic(cfg.get('category','')) or (votes.most_common(1)[0][0] if votes else 'clean')
    return dict(cfg, style=mode, _topics=topics, brand={'primary':color, **(cfg.get('brand') or {})}, _detail=detail, _profiles=profiles, _auto=cfg.get('style','auto')=='auto')


def luminance(color):
    rgb = [c/255 for c in ImageColor.getrgb(color)[:3]]
    return sum(w*(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4)
               for v,w in zip(rgb,(.2126,.7152,.0722)))


def theme(api, st, cfg):
    mix = api.mix
    bg, text = st['background'], st['text']
    p = cfg['brand']['primary']
    dark = luminance(text['color']) > .45
    white, black = '#ffffff', '#000000'
    ink, ground = (white,black) if dark else (black,white)
    depth = {'brand-bold':.42,'bold':.36,'brand-glass':.48,'aurora':.77,'sunset':.51,
             'mono':.96,'pastel':.84,'brand-soft':.92,'brand-minimal':.995,'clean':.945}
    paper = mix(p, ground, depth.get(st['name'], .69 if dark else .91))
    while dark and luminance(paper) > .125:
        paper = mix(paper,black,.13)
    fg = mix(p, ink, .93 if dark else .81)
    accent = p
    for i in range(11):
        accent = mix(p,ink,i/10)
        a,b = sorted((luminance(accent),luminance(paper)))
        if (b+.05)/(a+.05) >= 6.3:
            break
    other = cfg['brand'].get('secondary') or mix(p, ink, .38)
    if dark and luminance(other) < .25:
        other = mix(other, white, .38)
    text.update(color=fg,subColor=mix(fg,paper,.16),accent=accent,accent2=mix(accent,fg,.55),
                accentBg=accent,accentText=paper,underlineColor=accent,iconColor=accent,
                iconBg=mix(paper,accent,.13),featureColor=fg,featureBg=paper,featureIconColor=accent)
    kind = bg['type']
    if kind == 'pattern':
        bg['colors'] = [paper,mix(paper,accent if dark else p,.56),other]
    elif kind == 'solid':
        bg['color'] = paper
    elif kind == 'linear':
        bg['colors'] = [paper,mix(paper,p,.18),mix(paper,p,.32)]
    elif kind == 'blobs':
        bg['base'] = paper
        for i,blob in enumerate(bg['blobs']):
            blob['color'] = mix(paper, p if i%2 else other, .32)
    if cfg['_auto']:
        st['layout'] = 'center'
        st['device']['width'] = .725
    if st.get('spread'):
        if 'bloom' in cfg['_topics'].values() or topic(cfg.get('category',''))=='bloom':
            st['spread']['sticker'] = 'heart'
        st['spread'].update(paper=paper,ink=accent,ribbon=mix(paper,p,.36),stickerColor=other)
    return st


def balance(api, st, cfg, sc, index):
    detail = cfg['_detail'].get(sc['id'],0)
    bg = st['background']
    if cfg['_auto'] and st['name']=='clean' and bg.get('type')=='solid':
        paper = bg['color']
        accent = cfg['brand']['primary']
        bg = st['background'] = dict(type='pattern',motif='flow',
            colors=[paper,api.mix(paper,accent,.52),api.mix(paper,accent,.35)])
    if bg['type']=='pattern':
        if cfg['_auto'] and (sc.get('topic') or not cfg.get('category')):
            bg['motif'] = cfg['_topics'].get(sc['id'],bg['motif'])
        bg['profile'] = cfg['_profiles'].get(sc['id'], [])
        # Pattern position and weight respond to visible UI, not a random seed.
        paper, a, b = bg['colors']
        density = min(1, detail*6)
        bg['colors'] = [paper,api.mix(a,paper,density*.74),api.mix(b,paper,density*.72)]
        bg['scale'] = 1 + .14*density + .035*(index%3)
        bg['flip'] = bool(index%2)
        bg['quiet'] = 'bottom' if st.get('layout')=='top' else 'top'
    if detail > .115:
        st['decor'] = []
        if st.get('layout') in ('tilt','bottom','top'):
            st['layout'] = 'center'
            if bg['type']=='pattern':
                bg['quiet'] = 'top'
    return st
