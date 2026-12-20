# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The Missions tab's mission pictures: GTABase.com's mission images (credited on the tab and in Credits; the owner's
decision of 13 Dec 2026), for the assets host (not the repo).

    python3 -I tools/gen_missionimages.py map  <list.html> [<mapping.json>]
    python3 -I tools/gen_missionimages.py make <raw dir> <staging dir> [<mapping.json>]

map:  reads a saved copy of https://www.gtabase.com/gta-6/missions/ (data only, never run) and matches each of
      engine/missions.py's missions to a GTABase mission by its normalised title in the same chapter, plus the renames
      in RENAMES (each backed by dev_scratch/missions_findings.md). Writes the mapping (default
      tools/missionimages_gtabase.json): {"missions": {our id: {"slug", "image", "title"}}, "unmatched": [our ids],
      "noImage": {our id: why}, "theirsNotListed": [[slug, title, chapter, optional]]}. A match on weak evidence is
      left out, never guessed: a title in another chapter isn't matched (Dubious Provenance's chapter 4 recovery). Where
      the list's picture isn't a mission picture (a trailer screenshot or a character portrait), the first walkthrough
      picture on the mission's own GTABase page is used (FIRST_STEP); a mission with neither gets no picture.
make: <raw dir> holds the downloaded images, named <image>.jpg as GTABase names them
      (https://www.gtabase.com/images/gta-6/missions/<image>.jpg, 1920 x 1080). Each is treated as untrusted: opened
      with Pillow, fully decoded, size checked, black letterbox bars trimmed and cut to 16:9, then written again as WebP
      without its metadata, at most 640 px wide (640 x 360), quality 80, to <staging dir>/missions/m/<our id>.webp; <staging dir>/missions/manifest.json gets a "missions" key
      ({our id: {"file", "w", "h"}}) beside its "chapters" and a "credit" naming GTABase.com.
Publish with the chapter pictures (gamefiles/web3d/tools/missions162/publish.py). The page shows a mission's picture
on its card and keeps the drawn band with its number where a picture is missing or doesn't load.
"""
import html
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'engine'))

MAPPING = ROOT / 'tools' / 'missionimages_gtabase.json'
CREDIT = {'name': 'GTABase.com', 'url': 'https://www.gtabase.com/gta-6/missions/'}
MAX_W, QUALITY = 640, 80
# our id -> GTABase slug where the titles differ (dev_scratch/missions_findings.md: the guides' "Clean Up After
# Donnie" is the game's Donnie's Drop, cti_pil_rd_bc_parent, "Jason retrieves a package Donnie mistakenly dropped out in
# the Grassrivers"; GTABase: "A lost package from Donnie's botched delivery is sending a signal...", chapter 1 between
# Coming Home and Buck Me)
RENAMES = {'cti_pil_rd_bc_parent': 'clean-up-after-donnie'}
# Missions whose picture on GTABase's list isn't a mission picture (a trailer screenshot or a character portrait): the
# first walkthrough picture on the mission's own GTABase page (its opening step, so it gives the least away), read from
# saved copies of those pages on 13 Dec 2026
FIRST_STEP = {'int_prolo': 'gta-vi-prologue', 'int_chase': 'gone-fishing-boat', 'com_kbos_neighb': 'pipework-meet-mandy-',
              'rob_veh': 'meet-heders-2', 'com_deal_intr': 'tyrone-1', 'mny_party': 'party-hard-1',
              'bil_preci': 'protective-custody-1', 'bil_pent': 'end-of-the-road-1'}


def norm(t):
    t = unicodedata.normalize('NFKC', t).lower().replace('’', "'").replace('&', ' and ')
    t = re.sub(r"[^a-z0-9 ]+", '', t.replace("'", ''))
    return ' '.join(t.split())


def parse_list(h):
    """GTABase's missions list -> [{slug, title, chapter, optional, image}] (image: the mission picture's name, or None
    when the list shows another kind of picture for it)."""
    h = h[:h.find('<h2>GTA 6 Endings</h2>')] if '<h2>GTA 6 Endings</h2>' in h else h
    heads = [(m.start(), re.sub(r'<[^>]+>', '', m.group(1)).strip()) for m in re.finditer(r'<h2[^>]*>(.*?)</h2>', h, re.S)]
    rows = list(re.finditer(r'<a href="(/[a-z0-9/-]+)" class="items-row( items-row--opt)?">', h))
    out = []
    for k, m in enumerate(rows):
        body = h[m.end(): rows[k + 1].start() if k + 1 < len(rows) else len(h)]
        img = re.search(r'<img src="([^"]+)"', body)
        t = re.search(r'<h3 class="contentheading">(.*?)</h3>', body, re.S)
        if not t:
            continue
        title = re.search(r'gtm-title">([^<]*)<', t.group(1))
        tt = title.group(1) if title else re.sub(r'^\s*\d+\.\s*', '', re.sub(r'<[^>]+>', '', t.group(1)).strip())
        tt = re.sub(r'\s*CHAPTER \d POINT OF NO RETURN\s*$', '', html.unescape(tt).strip())
        mi = re.search(r'^/images/gta-6/missions/resized/([a-z0-9-]+)_320x180\.jpg$', img.group(1) if img else '')
        sec = next((s for p, s in reversed(heads) if p < m.start()), '') or ''
        ch = re.match(r'Chapter (\d)$', sec)       # their Prologue section is the start of our chapter 1
        out.append({'slug': m.group(1).rstrip('/').split('/')[-1], 'title': tt,
                    'chapter': int(ch.group(1)) if ch else 1 if sec == 'Prologue' else 0,
                    'optional': bool(m.group(2)), 'image': mi.group(1) if mi else None,
                    'thumb': img.group(1) if img else None})
    return out


def match(theirs):
    import missions
    by_slug = {t['slug']: t for t in theirs}
    used, out, unmatched, no_image = set(), {}, [], {}
    for m in missions.MISSIONS:
        t = by_slug.get(RENAMES.get(m['id'], ''))
        if t is None:
            hits = [x for x in theirs if norm(x['title']) == norm(m['title']) and x['chapter'] == m['chapter']]
            t = hits[0] if len(hits) == 1 else None
        if t is None or t['slug'] in used:
            unmatched.append(m['id'])
            continue
        used.add(t['slug'])
        img, how = t['image'], 'list'
        if not img and m['id'] in FIRST_STEP:
            img, how = FIRST_STEP[m['id']], 'first walkthrough picture on its page'
        if not img:
            no_image[m['id']] = f"GTABase's {t['title']} shows {t['thumb']} on its list, not a mission picture"
            continue
        out[m['id']] = {'slug': t['slug'], 'image': img, 'title': m['title'], **({'from': how} if how != 'list' else {})}
    rest = [[t['slug'], t['title'], t['chapter'], t['optional']] for t in theirs if t['slug'] not in used]
    return {'source': CREDIT, 'missions': out, 'unmatched': unmatched, 'noImage': no_image, 'theirsNotListed': rest}


def trim_16x9(im):
    """im without black letterbox bars at the top and bottom (some walkthrough pictures have them), cut to 16:9 around
    its centre."""
    from PIL import Image
    rows = list(im.convert('L').resize((1, im.height), Image.BOX).getdata())
    top = next((i for i, v in enumerate(rows) if v > 12), 0)
    bot = next((i for i, v in enumerate(reversed(rows)) if v > 12), 0)
    if top + bot < im.height // 3:                     # never more than a third: a dark scene isn't a letterbox
        im = im.crop((0, top, im.width, im.height - bot))
    w, h = im.size
    if w * 9 > h * 16:                                 # too wide: trim the sides
        nw = h * 16 // 9
        return im.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
    nh = w * 9 // 16
    return im.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))


def make(raw, staging, mapping):
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = 4096 * 4096
    mp = json.loads(Path(mapping).read_text(encoding='utf-8'))
    dst = Path(staging) / 'missions'
    (dst / 'm').mkdir(parents=True, exist_ok=True)
    man_p = dst / 'manifest.json'
    man = json.loads(man_p.read_text(encoding='utf-8')) if man_p.exists() else {'format': 'save-garage-missions-art/1'}
    got, bad = {}, []
    for mid, x in sorted(mp['missions'].items()):
        if not re.fullmatch(r'[a-z0-9_]+', mid) or not re.fullmatch(r'[a-z0-9-]+', x['image']):
            raise SystemExit(f'bad name in the mapping: {mid} {x["image"]}')
        src = Path(raw) / (x['image'] + '.jpg')
        try:
            with Image.open(src) as im:
                if im.format != 'JPEG' or not (320 <= im.width <= 4096 and 180 <= im.height <= 4096):
                    raise ValueError(f'{im.format} {im.size}')
                im.load()
                rgb = im.convert('RGB')
        except Exception as e:          # missing, not a JPEG, truncated: no picture, the card keeps its band
            bad.append((mid, str(e)[:80]))
            continue
        rgb = trim_16x9(rgb)
        w = min(MAX_W, rgb.width)
        h = round(w * 9 / 16)
        small = rgb.resize((w, h), Image.LANCZOS)          # a fresh image: no EXIF, ICC or XMP carried over
        out = dst / 'm' / f'{mid}.webp'
        small.save(out, 'WEBP', quality=QUALITY, method=6)
        got[mid] = {'file': f'missions/m/{mid}.webp', 'w': w, 'h': h}
    man['missions'] = got
    man['credit'] = CREDIT
    man_p.write_text(json.dumps(man, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    print(len(got), 'pictures written to', dst / 'm', ';', len(bad), 'failed', bad)


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'map' and len(sys.argv) >= 3:
        theirs = parse_list(Path(sys.argv[2]).read_text(encoding='utf-8'))
        r = match(theirs)
        p = Path(sys.argv[3]) if len(sys.argv) > 3 else MAPPING
        p.write_text(json.dumps(r, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
        print(len(theirs), 'GTABase missions;', len(r['missions']), 'matched with a picture;', 'unmatched', r['unmatched'],
              '; matched, no picture', sorted(r['noImage']))
    elif cmd == 'make' and len(sys.argv) >= 4:
        make(sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else MAPPING)
    else:
        sys.exit(__doc__)
