# App Store screenshots

[Tiếng Việt](README.md) · [Download ZIPs](https://github.com/thangdevalone/appstore-screenshots/releases/latest) · [Example config](examples/assets.example.json)

Create portrait App Store and Google Play marketing images from **real app screenshots**. Run locally with Python or install as an agent skill. The renderer includes 30 layouts, 56 transparent PNG assets and a panorama mode that exports individual RGB PNG files. No API keys are needed to render.

[Five-panel example](examples/duet.example.json) · [Browse assets](docs/props.png)

## Install

For Codex and Gemini CLI, install in your personal skills directory.

```bash
git clone https://github.com/thangdevalone/appstore-screenshots.git "$HOME/.agents/skills/appstore-screenshots"
```

For Claude Code, use `~/.claude/skills/appstore-screenshots`. For Antigravity, install under `.agents/skills/appstore-screenshots` in your project. Alternatively, extract the skill ZIP into the relevant skills directory. Keep the top-level folder containing SKILL.md. For ChatGPT accounts with plugin ZIP import, use the separate plugin archive. The session needs Python execution and access to your files. A remote chat cannot directly access your simulator.

Example request for an agent

> Use appstore-screenshots on the real captures in shots. Choose a palette from the app, use one consistent panorama, and export five individual iPhone screenshots with English copy. Show me both the strip and the separate panels.

## Run without an agent

From the repository root, use Bash and Python 3.9+ with venv. The first setup may need network access for Pillow and NumPy. On Linux install DejaVu Sans if needed. Typography varies with available fonts. iOS capture requires macOS and Xcode. Android capture requires adb. Neither is needed if you already have images.

```bash
PY=$(bash scripts/setup.sh)
"$PY" scripts/props.py --list
"$PY" scripts/test_layout.py
cp -n examples/assets.example.json screens.json
```

Place two portrait captures in `shots/iphone/vi/01-home.png` and `shots/iphone/vi/02-reminder.png`. Edit screens.json to match the app and actual content. Paths are relative to the config. For English, change the language list to `["en"]`, use `text.en` on each screen and put the captures in the matching en folder.

```bash
"$PY" scripts/render.py screens.json
"$PY" scripts/gallery.py screens.json --styles clean,signal,spread
```

For the unmodified example, review `out-assets/preview-vi-6.9.png`. The separate iPhone images are in `out-assets/vi/6.9/`. Upload individual PNGs in screen order. Keep the preview outside the upload. If a caption is too tall, shorten it. If a shot is rejected, check the device and aspect ratio. Use a new output folder when changing the set.

## Three captures across five panels

Use [duet](examples/duet.example.json) for two shared phones on panels 1–2 and 4–5, with a third phone above the caption on panel 3. Put portrait captures named `home.png`, `photo.png` and `map.png` in `shots/iphone/vi/`. From the repository root, run the following commands.

```bash
PY=$(bash scripts/setup.sh)
cp -n examples/duet.example.json duet.json
"$PY" scripts/render.py duet.json
```

Keep five screen entries. Entries 1 and 2 share the first file, entries 4 and 5 share the last. The renderer draws captures from entries 1, 3 and 5. Edit captions and colours to match your app. Review `out-duet/preview-vi-6.9.png` and each file under `out-duet/vi/6.9/` for cuts through faces, controls or text. Top-level `"previewGaps": true` adds spacing only to the preview.

| Spread variant | Composition |
|---|---|
| `upright` | Aligned phones with generous margins |
| `parallel` | Same tilt with slight edge spill |
| `split` | Phones centred on cuts with a smaller closing device |
| `bridge` | A tilted phone followed by an upright one |
| `skyline` | Paired phones over a panoramic backdrop |
| `duet` | Exactly five panels sharing three captures |

![36 clay objects and 20 industry scenes](docs/props.png)

## Design controls

- Use `"style": "auto"` for topic and colour heuristics. Provide an English or Vietnamese topic, e.g. `voice`, `finance` or `travel`. Set `brand.primary` and `brand.secondary` to actual theme colours for reliable branding.
- Use `spread` for a continuous canvas on tall phones. At aspect ratios below 2.12 and on tablets it uses a conventional layout. Set `styleOverrides.spread.variant` to `upright` for aligned phones with generous margins, `bridge` for paired panels or `skyline` for pairs with a scenic background. The first phone crosses the seam, the second stays upright. Standalone devices are upright by default. Optional `styleOverrides.spread.backdrop` takes a local panorama path.
- Set `asset` on a screen, e.g. `"asset": "clay.wallet"`. Spread uses matte clay assets when the topic matches, on alternate panels only. Extra ornaments are off by default. Use `"asset": false` to disable library selection. For custom placement in a conventional layout, use a decor item such as `{"type":"asset","name":"trip.camera","x":0.09,"y":0.52,"size":0.15}`.
- Run `python scripts/props.py --export out/png` to export individual transparent PNGs. Add `--family scene` for the 20 industry illustrations or `--family clay` for 36 matte objects. These AI-generated cutouts are indexed in [the catalog](assets/props/catalog.json).
- In spread mode, set top-level `"industry": "shopping"` to place `market.shopping` on the first panel only. Other layouts also require `"asset": "auto"`. Use the part after the dot of any scene name as the industry. Per-screen `asset` overrides this choice. Use real screenshots for the interface.
- Run `"$PY" scripts/selftest.py` to check all presets on five sizes using synthetic test fixtures. Review actual exports manually. Store approval is not guaranteed.

## Import local hand-drawn strokes

Run `"$PY" scripts/import_lines.py /path/to/Lines.svg` for a flat sheet containing absolute M and C paths without transforms. Use `--gap` to control grouping. Review `assets/local-lines/preview.png` and put `"line":"line-01"` on a standard spread screen. Imported artwork stays local and is excluded from release archives.

## Distribution

Lucide and Feather notices are bundled [here](assets/icons/LICENSE-lucide.txt). They cover the icon library only. No separate open-source license is granted for the project's own code or decorative artwork. Supply only screenshots, fonts and other materials you have permission to use. The public archives exclude app captures, private templates and Git history.
