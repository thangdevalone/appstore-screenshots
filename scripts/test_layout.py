"""Check actual ink bounds independently for each headline word."""
import unittest
from unittest.mock import patch

from PIL import Image

import render
import adapt
import tempfile
from pathlib import Path


class LayoutTest(unittest.TestCase):
    def test_vietnamese(self):
        for preset in ('clean', 'brand-bold', 'brand-minimal', 'brand-soft'):
            with self.subTest(preset=preset):
                style = render.load_style({'style': preset}, '.')
                image = Image.new('RGBA', (1320, 1500))
                words = []
                draw = render.draw_word

                def record(canvas, *args):
                    layer = Image.new('RGBA', canvas.size)
                    draw(layer, *args)
                    box = layer.getbbox()
                    self.assertIsNotNone(box)
                    left, top, right, bottom = box
                    self.assertTrue(0 < left < right < canvas.width)
                    for x0, y0, x1, y1 in words:
                        self.assertTrue(right < x0 or left > x1 or bottom < y0 or top > y1,
                                        (preset, box, (x0, y0, x1, y1)))
                    words.append(box)

                headline = 'Gửi nhau *một tấm ảnh*\nĐặt *giờ nhắc*'
                with patch.object(render, 'draw_word', record):
                    end = render.draw_text(image, headline, style, 1320, 120, 'headline')
                self.assertEqual(len(words), 8)
                self.assertAlmostEqual(end, 120 + render.text_height(headline, style, 1320, 'headline'))
                self.assertLess(max(b[3] for b in words), end + 30)

    def test_adaptive_color_and_override(self):
        with tempfile.TemporaryDirectory() as base:
            cfg = dict(shots='{id}.png', screens=[dict(id='a', topic='voice')])
            palettes = []
            for color in ('#1e3a5f', '#ff4d6d'):
                Image.new('RGB', (128,256), color).save(Path(base)/'a.png')
                detected = adapt.infer(render,cfg,base,['vi'],['6.9'])
                self.assertEqual(detected['style'], 'signal')
                self.assertEqual(detected['brand']['primary'], color)
                palettes.append(render.load_style(detected,base)['background']['colors'])
            self.assertNotEqual(*palettes)
            cfg['brand'] = {'primary':'#137446'}
            explicit = adapt.infer(render,cfg,base,['vi'],['6.9'])
            self.assertEqual(explicit['brand']['primary'], '#137446')
            self.assertEqual(adapt.topic('Đếm ngược đến ngày hẹn'), 'calendar')
            self.assertEqual(adapt.topic('Ghi chú buổi học'), 'notebook')

    def test_five_slide_panorama(self):
        import spread
        from PIL import ImageChops
        scenes = [dict(id=str(i),text={'vi': {'headline':'Ôn *mỗi ngày*'}}) for i in range(5)]
        cfg = dict(style='spread',shots='{id}.png',screens=scenes,langs=['vi'],sizes=['test'])
        original = spread.compose
        snapshots = []

        def capture(*args):
            panorama = original(*args)
            snapshots.append(panorama)
            return panorama

        with tempfile.TemporaryDirectory() as base, patch.dict(render.SIZES, test=(320,696,'iphone')), patch.object(spread,'compose',capture):
            for i in range(5):
                Image.new('RGB',(320,696),'#fcfcfc').save(Path(base)/f'{i}.png')
            files,errors = render.render_all(cfg,base,only={'2'},quiet=True)
            self.assertEqual(errors,[])
            self.assertEqual(len(files),5)
            self.assertEqual(len(snapshots),1)
            joined = Image.new('RGB',(1600,696))
            for i,path in enumerate(files):
                with Image.open(path) as panel:
                    self.assertEqual(panel.size,(320,696))
                    joined.paste(panel,(i*320,0))
            self.assertIsNone(ImageChops.difference(joined,snapshots[0]).getbbox())

    def test_pair_boundaries(self):
        import spread
        w,h = 320,696
        entries = [(Image.new('RGB',(w,h)), {}, {'device':{},'spread':{}})]*5
        for paired in (True,False):
            with patch.object(render,'place_device') as place:
                spread.place_series(render,None,entries,(w,h),'iphone',paired)
            self.assertEqual(place.call_count,5)
            last = 0
            for i,call in enumerate(place.call_args_list):
                _,phone,x,y,_ = call.args
                left,top,right,bottom = phone.getchannel('A').getbbox()
                self.assertGreaterEqual(x+left,max(last,i*w))
                last = x+right
                if paired and i in (0,2):
                    self.assertGreater(last,(i+1.1)*w)
                    self.assertLess(last,(i+1.2)*w)
                else:
                    self.assertLessEqual(last,(i+1)*w)
                    self.assertGreater(phone.height,phone.width*1.95)

    def test_parallel_spacing(self):
        import spread
        w,h = 320,696
        entries = [(Image.new('RGB',(w,h)), {}, {'device':{},'spread':{'variant':'parallel'}})]*5
        with patch.object(render,'place_device') as place:
            spread.place_series(render,None,entries,(w,h),'iphone',False)
        self.assertEqual(place.call_count,5)
        previous = None
        for i,call in enumerate(place.call_args_list):
            _,phone,x,y,_ = call.args
            alpha = phone.getchannel('A')
            left,top,right,bottom = alpha.getbbox()
            self.assertGreater(x+right,(i+1.05)*w)
            self.assertLess(x+left,(i-.05)*w)
            self.assertGreater(y+top,.55*w)
            if previous:
                self.assertEqual((alpha.size,y),previous)
            previous = (alpha.size,y)
            for row in range(top,bottom):
                bounds = alpha.crop((0,row,alpha.width,row+1)).getbbox()
                if bounds:
                    self.assertLess(bounds[2]-bounds[0],.85*w)

    def test_split_centres(self):
        import spread
        w,h = 320,696
        entries = [(Image.new('RGB',(w,h)), {}, {'device':{},'spread':{'variant':'split'}})]*5
        with patch.object(render,'place_device') as place:
            spread.place_series(render,None,entries,(w,h),'iphone',False)
        self.assertEqual(place.call_count,5)
        for i,call in enumerate(place.call_args_list[:4]):
            _,phone,x,y,_ = call.args
            self.assertEqual(x+phone.width/2,(i+1)*w)
            self.assertGreater(y+phone.getchannel('A').getbbox()[1],.5*w)

        # Check every device including the closing one against the title
        # band and against the preceding device at each visible row.
        previous = None
        for call in place.call_args_list:
            _,phone,x,y,_ = call.args
            mask = Image.new('L',(5*w,h))
            mask.paste(phone.getchannel('A'),(round(x),round(y)))
            self.assertGreater(mask.getbbox()[1],.50*w)
            if previous is not None:
                for row in range(h):
                    box = (0,row,5*w,row+1)
                    left = previous.crop(box).getbbox()
                    right = mask.crop(box).getbbox()
                    if left and right:
                        self.assertGreater(right[0]-left[2],.075*w)
            previous = mask

    def test_duet_example(self):
        import json
        import spread
        cfg = json.loads((Path(__file__).resolve().parents[1]/'examples/duet.example.json').read_text())
        with tempfile.TemporaryDirectory() as base, patch.dict(render.SIZES, {'6.9':(320,696,'iphone')}):
            shots = Path(base)/'shots/iphone/vi'
            shots.mkdir(parents=True)
            for name in ('home','photo','map'):
                Image.new('RGB',(320,696),'white').save(shots/(name+'.png'))
            with patch.object(render,'place_device',wraps=render.place_device) as place:
                files,errors = render.render_all(cfg,base,quiet=True)
            self.assertEqual(errors,[])
            self.assertEqual(len(files),5)
            self.assertEqual(place.call_count,3)
            for f in files:
                with Image.open(f) as panel:
                    self.assertEqual((panel.size,panel.mode),((320,696),'RGB'))
            with self.assertRaises(ValueError):
                spread.duet(render,[],(320,696),'iphone')

    def test_asset_library(self):
        import props
        names = [pack+'.'+key for pack,spec in props.CATALOG.items() for key in spec['items']]
        self.assertEqual(len(set(names)),56)
        self.assertEqual(len(props.INDUSTRIES),20)
        for key,name in props.INDUSTRIES.items():
            self.assertEqual(props.select(None,key,0),name)
            self.assertIsNone(props.select(None,key,2))
        self.assertTrue(set(props.TOPICS.values()).issubset(names))
        for name in names:
            with self.subTest(asset=name):
                im = props.load(name,180)
                self.assertEqual(im.mode,'RGBA')
                self.assertEqual(max(im.size),180)
                self.assertEqual(im.getchannel('A').getextrema()[0],0)
                native = props.load(name,4096).getchannel('A')
                left,top,right,bottom = native.getbbox()
                self.assertGreater(min(left,top,native.width-right,native.height-bottom),0)
                self.assertGreaterEqual(native.getextrema()[1],245)
        with self.assertRaises(ValueError):
            props.load('unknown.item',180)

    def test_line_grouping(self):
        import import_lines
        svg = ('<svg><path d="M0 0 C10 10 20 0 30 0"/>'
               '<path d="M33 2 C40 3 43 10 50 9"/>'
               '<path d="M300 3 C320 0 340 5 350 7"/></svg>')
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp)/'strokes.svg'
            f.write_text(svg)
            motifs = import_lines.split(f, 10)
            self.assertEqual(len(motifs), 2)
            self.assertEqual(len(motifs[0][2]), 2)
            self.assertEqual(import_lines.render(motifs[0]).mode, 'RGBA')

    def test_long_word(self):
        style = render.load_style({}, '.')
        with self.assertRaises(ValueError):
            render.text_block('W' * 100, style, 1320, 'headline')

    def test_no_cross_platform_fallback(self):
        self.assertIsNone(render.shot_path({'shots': {'iphone': 'a.png'}}, {}, '.', 'vi', 'android'))


if __name__ == '__main__':
    unittest.main()
