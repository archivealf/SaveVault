# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The Missions tab's chapter pictures, made from the game's own loading screens, for the assets host (not the repo).

    python3 -I tools/gen_missionart.py <loading screens dir> <out dir>

<loading screens dir>: data.rpf/data/ui/scaleform/scaleform_loading_screens.rpf as vicerpf's `convert` writes it from
the owner's copy of the game: one folder per loading screen (loading_screen_NN.ztd/) with its layers as PNG
(loading_screen_NN_i<k>.png). Nothing in it is run.
<out dir>: gets missions/chapter-<n>.webp (1600 x 800) and missions/chapter-<n>-sm.webp (800 x 400) and
missions/manifest.json ({"format": "save-garage-missions-art/1", "chapters": {"1": {"file", "sm", "w", "h", "source"}}}).
Publish <out dir>/missions/ to the assets host beside thumbs/ (savegarage.dev/assets3d/missions/); the page reads the
manifest and shows a drawn sky with the chapter's number where a picture or the manifest is missing.

WHAT A PICTURE IS
  A loading screen is a parallax scene in layers. The layers that fill the whole 2048 x 1024 frame (sky, scenery, a
  character on a set piece) are stacked in the order of their texture index, which puts the sky first; the free-standing
  cut-outs (characters, props, whose place on screen the Scaleform movie sets) are left out, so nothing is placed by
  guesswork. The game doesn't tie a loading screen to a chapter: the screen for each chapter is picked here for where
  the chapter is set (CHAPTERS). GTA VI (c) Rockstar Games.
"""
import json
import re
import sys
from pathlib import Path

from PIL import Image

# chapter -> (loading screen, what it shows): picked by setting, not by the game
CHAPTERS = {
    1: (3, 'the Leonida Keys: a boat under the Overseas Highway bridge'),
    2: (10, 'a motel pool in Port Gellhorn'),
    3: (16, 'the Jack of Hearts club in Vice City at night'),
    4: (27, 'a plane at the airport hangars'),
    5: (30, 'a waterfront mansion under the palms'),
}
FRAME = (2048, 1024)


def compose(src, n):
    d = Path(src) / ('loading_screen_%02d.ztd' % n)
    layers = []
    for f in d.glob('loading_screen_%02d_i*.png' % n):
        m = re.search(r'_i([0-9a-f]+)\.png$', f.name)
        if m:
            layers.append((int(m.group(1), 16), f))
    canvas = Image.new('RGBA', FRAME, (16, 15, 39, 255))           # the page's night under any gap
    used = 0
    for _, f in sorted(layers):
        im = Image.open(f)
        if im.size == FRAME:
            canvas.alpha_composite(im.convert('RGBA'))
            used += 1
    if not used:
        raise SystemExit('no full-frame layers in %s' % d)
    return canvas.convert('RGB')


def main(argv):
    if len(argv) != 2:
        raise SystemExit(__doc__)
    src, out = argv
    o = Path(out) / 'missions'
    o.mkdir(parents=True, exist_ok=True)
    man = {'format': 'save-garage-missions-art/1', 'chapters': {}}
    if (o / 'manifest.json').exists():      # keep what gen_missionimages.py added (the missions' pictures, their credit)
        old = json.loads((o / 'manifest.json').read_text(encoding='utf-8'))
        man.update({k: v for k, v in old.items() if k not in man})
    for c, (n, what) in CHAPTERS.items():
        im = compose(src, n)
        big = im.resize((1600, 800), Image.LANCZOS)
        big.save(o / ('chapter-%d.webp' % c), 'WEBP', quality=80, method=6)
        im.resize((800, 400), Image.LANCZOS).save(o / ('chapter-%d-sm.webp' % c), 'WEBP', quality=78, method=6)
        man['chapters'][str(c)] = {'file': 'missions/chapter-%d.webp' % c, 'sm': 'missions/chapter-%d-sm.webp' % c,
                                   'w': 1600, 'h': 800, 'source': 'loading_screen_%02d' % n, 'shows': what}
    (o / 'manifest.json').write_text(json.dumps(man, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    print('wrote', o)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
