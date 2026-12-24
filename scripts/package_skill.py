"""Build clean local archives. Never include source shots, outputs or Git history."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import json

ROOT = Path(__file__).resolve().parents[1]
NAME = 'appstore-screenshots'
MANIFEST = {
    '$schema': 'https://agent-plugins.org/schemas/1.0.0/plugin.schema.json',
    'name': NAME,
    'version': '1.2.0',
    'description': 'Design localized App Store and Google Play screenshots from real app captures.'
}


def main():
    dist = ROOT/'dist'
    dist.mkdir(exist_ok=True)
    files = ['README.md', 'SKILL.md', '.gitignore', 'requirements.txt', 'requirements-import.txt',
             'examples/screens.example.json', 'examples/spread.example.json',
             'examples/duet.example.json', 'examples/assets.example.json', 'docs/props.png', 'README.en.md',
             'assets/props/catalog.json','assets/icons/LICENSE-lucide.txt', 'assets/icons/lucide.ttf', 'assets/icons/codepoints.json']
    files += ['scripts/' + name for name in (
        'props.py', 'import_lines.py', 'adapt.py', 'custom_frame.py', 'gallery.py', 'import_templates.py', 'patterns.py',
        'render.py', 'selftest.py', 'setup.sh', 'sim.sh', 'spread.py', 'test_layout.py', 'package_skill.py')]
    files += ['assets/props/'+p+'.png' for p in ('clay', 'trip', 'work', 'life', 'play', 'shop', 'market', 'care', 'studio', 'city', 'digital')]
    files += sorted(str(p.relative_to(ROOT)) for p in (ROOT/'styles').glob('*.json'))
    for path in files:
        src = ROOT/path
        if src.is_symlink() or not src.is_file():
            raise ValueError(path)
        if src.suffix == '.json':
            json.loads(src.read_text(encoding='utf-8'))
    for suffix, prefix in [('', ''), ('-plugin', 'skills/')]:
        archive = dist/(NAME+suffix+'.zip')
        with ZipFile(archive, 'w', ZIP_DEFLATED) as z:
            if prefix:
                z.writestr('plugin.json', json.dumps(MANIFEST, indent=2))
            for path in files:
                z.write(ROOT/path, prefix+NAME+'/'+path)
        with ZipFile(archive) as z:
            assert z.testzip() is None
        print(archive)


if __name__ == '__main__':
    main()
