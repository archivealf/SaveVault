#!/usr/bin/env python3
"""Save Garage's Windows installer art, made from the app's own art and design tokens.

  installer/make_installer_art.py --app <app folder> --icon <icon PNG> --out <folder> [--preview]

--app is the app folder the installer ships (build/<version>/Save Garage/app): its ui/tokens.css gives the colours,
ui/art/wordmark.svg the logo, ui/art/texture-sunset-palms-1600.webp the sunset, and ui/fonts/archivo-display.woff2
the titles' typeface. So the installer always looks like the version it installs. --icon is the desktop app's icon
(src/SaveGarage.Desktop/Assets/icon-256.png, which build.sh copies from save-garage/assets).

Writes into --out:
  sidebar-<pct>.bmp   the full-height sidebar of the welcome and finish pages (and the uninstaller's)
  header-<pct>.bmp    the right end of the header strip on the progress page
  horizon.bmp         the sunset line under that header; the installer stretches it to the window's width
  ArchivoSG.ttf       Archivo at the UI's heading weight and width, renamed so it can't clash with an installed Archivo
  art.nsh             the colours and the bitmap sizes, for SaveGarage.nsi
--preview also writes preview-*.png (the 100% and 200% art, and a mock of the welcome page) for a quick look.

Why one bitmap per display scale (<pct> = 100, 125, 150, 175, 200, 250 and 300): Windows can't scale a BMP well
(LoadImage drops rows and columns when it shrinks one and repeats them when it enlarges one), and an installer that is
DPI-aware draws its pages bigger on a 150% screen. So every size is drawn here from the vector logo and the full-size
texture, and the installer picks the smallest one that covers the control and centres it (SS_CENTERIMAGE): a few
pixels of the edge may be cut, never stretched. That is why the layout keeps the logo away from the edges.

The BMPs are 24-bit with the 40-byte BITMAPINFOHEADER (what Pillow writes for RGB), the only kind LoadImage reads
reliably. Nothing here needs the network; only Pillow and fontTools (with brotli, for the woff2 font).
"""
import argparse, math, re, sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

SCALES = (100, 125, 150, 175, 200, 250, 300)
SS = 4                                    # supersampling for the vector parts

# Sizes at 100% (96 dpi), in pixels. The pages use Segoe UI 9 pt, whose dialog units are 7 x 16 px at 96 dpi, so a
# 112 x 193 DLU sidebar is 196 x 386 px and the 100 x 35 DLU header image is 175 x 70 px. Each is drawn bigger: a
# little in height, so it still covers its control when Windows rounds the other way, and a lot in width, because
# another UI font (Wine's stand-in for Segoe UI, say) makes dialog units wider for their height. Then the height
# picks the size, and the centred crop takes the rest off the sides, where there is only sky.
SIDEBAR = (236, 392)
HEADER = (200, 72)
HORIZON = (320, 2)                        # always enlarged at run time (only ever repeats columns, never drops them)

TOKENS = ['night-950', 'night-900', 'night-850', 'night-800', 'night-750', 'night-700', 'shell', 'haze', 'smoke',
          'vice-magenta', 'coral', 'tangerine', 'sun-gold', 'flamingo', 'sign-yellow-text', 'sign-red-text']


def tokens(css):
    """The colour primitives from ui/tokens.css (--sg-<name>: #rrggbb), as RGB tuples."""
    found = dict(re.findall(r'--sg-([a-z0-9-]+):\s*#([0-9a-fA-F]{6})\b', css))
    missing = [t for t in TOKENS if t not in found]
    if missing:
        raise SystemExit('ui/tokens.css has no --sg-%s: the art needs it' % ', --sg-'.join(missing))
    return {t: tuple(int(found[t][i:i + 2], 16) for i in (0, 2, 4)) for t in TOKENS}


def css_number(css, name):
    m = re.search(r'--sg-%s:\s*([0-9.]+)' % re.escape(name), css)
    if not m:
        raise SystemExit('ui/tokens.css has no --sg-%s' % name)
    return float(m.group(1))


def lerp(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def ramp(stops, t):
    t = min(1.0, max(0.0, t))
    for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
        if t <= t1:
            return lerp(c0, c1, (t - t0) / ((t1 - t0) or 1))
    return stops[-1][1]


def vertical(size, stops):
    """An RGB image with a top-to-bottom gradient through (position, colour) stops."""
    w, h = size
    col = Image.new('RGB', (1, h))
    for y in range(h):
        col.putpixel((0, y), ramp(stops, y / max(1, h - 1)))
    return col.resize((w, h), Image.NEAREST)


def horizontal(size, stops):
    w, h = size
    row = Image.new('RGB', (w, 1))
    for x in range(w):
        row.putpixel((x, 0), ramp(stops, x / max(1, w - 1)))
    return row.resize((w, h), Image.NEAREST)


def alpha_ramp(size, stops, axis='y'):
    """An L (alpha) image ramped along one axis through (position, 0..1) stops."""
    w, h = size
    n = h if axis == 'y' else w
    line = Image.new('L', (1, n) if axis == 'y' else (n, 1))
    for i in range(n):
        t = i / max(1, n - 1)
        v = 0.0
        for (t0, a0), (t1, a1) in zip(stops, stops[1:]):
            if t <= t1:
                v = a0 + (a1 - a0) * (t - t0) / ((t1 - t0) or 1)
                break
        else:
            v = stops[-1][1]
        line.putpixel((0, i) if axis == 'y' else (i, 0), round(255 * min(1, max(0, v))))
    return line.resize((w, h), Image.BILINEAR)


def glow(size, centre, radius, colour, strength):
    """A soft round light (RGBA): colour at the centre fading to nothing at radius."""
    w, h = size
    layer = Image.new('L', (w, h), 0)
    small = max(1, int(radius / 8))
    d = ImageDraw.Draw(layer)
    cx, cy = centre
    for i in range(24, 0, -1):
        r = radius * i / 24
        a = strength * (1 - i / 24) ** 1.6
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=round(255 * a))
    layer = layer.filter(ImageFilter.GaussianBlur(small))
    out = Image.new('RGBA', (w, h), colour + (0,))
    out.putalpha(layer)
    return out


# ---------------------------------------------------------------- the logo
def wordmark_paths(svg):
    """wordmark.svg: one stroked path of straight segments (M/L only), its viewBox, stroke width and gradient."""
    vb = [float(v) for v in re.search(r'viewBox="([^"]+)"', svg).group(1).split()]
    d = re.search(r'<path[^>]* d="([^"]+)"', svg).group(1)
    if set(re.findall(r'[A-Za-z]', d)) - {'M', 'L'}:
        raise SystemExit('wordmark.svg uses path commands other than M and L; teach wordmark_paths() about them')
    width = float(re.search(r'stroke-width="([0-9.]+)"', svg).group(1))
    grad = re.search(r'<linearGradient[^>]*x1="([-0-9.]+)"[^>]*x2="([-0-9.]+)"', svg)
    stops = [(float(o), tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)))
             for o, c in re.findall(r'<stop offset="([0-9.]+)" stop-color="#([0-9a-fA-F]{6})"', svg)]
    polylines = []
    for sub in re.split(r'(?=M)', d):
        pts = [(float(x), float(y)) for x, y in re.findall(r'(-?[0-9.]+)[ ,](-?[0-9.]+)', sub)]
        if pts:
            polylines.append(pts)
    return vb, polylines, width, (float(grad.group(1)), float(grad.group(2))), stops


def render_wordmark(svg, width_px):
    """The wordmark, width_px wide, RGBA: round-capped strokes filled with its own sunset gradient."""
    (vx, vy, vw, vh), polylines, stroke, (gx0, gx1), stops = wordmark_paths(svg)
    scale = width_px * SS / vw
    W, H = round(vw * scale), round(vh * scale)
    mask = Image.new('L', (W, H), 0)
    pen = ImageDraw.Draw(mask)
    sw = stroke * scale
    for pts in polylines:
        p = [((x - vx) * scale, (y - vy) * scale) for x, y in pts]
        if len(p) > 1:
            pen.line(p, fill=255, width=max(1, round(sw)), joint='curve')
        for x, y in (p[0], p[-1]):            # round caps
            pen.ellipse([x - sw / 2, y - sw / 2, x + sw / 2, y + sw / 2], fill=255)
    # the gradient runs along x in the SVG's user space (gradientUnits="userSpaceOnUse")
    row = Image.new('RGB', (W, 1))
    for X in range(W):
        ux = X / scale + vx
        row.putpixel((X, 0), ramp(stops, (ux - gx0) / (gx1 - gx0)))
    fill = row.resize((W, H), Image.NEAREST)
    out = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    out.paste(fill, (0, 0), mask)
    return out.resize((round(W / SS), round(H / SS)), Image.LANCZOS)


# ---------------------------------------------------------------- the pieces
def dither(img, amount=1.6, seed=7):
    """A little fixed noise, so long dark gradients don't band on 8-bit screens (same output on every build)."""
    import random
    rnd = random.Random(seed)
    w, h = img.size
    tile = Image.new('L', (64, 64))
    tile.putdata([max(0, min(255, round(128 + rnd.gauss(0, amount)))) for _ in range(64 * 64)])
    noise = Image.new('L', (w, h))
    for y in range(0, h, 64):
        for x in range(0, w, 64):
            noise.paste(tile, (x, y))
    rgb = img.convert('RGB')
    up = ImageChops.add(rgb, Image.merge('RGB', [noise] * 3), offset=-128)
    return up


def step(lo, hi):
    """A point() table: 255 at or below lo, 0 at or above hi, a straight ramp between."""
    return [255 if v <= lo else 0 if v >= hi else round(255 * (hi - v) / (hi - lo)) for v in range(256)]


def palms(art, box, size):
    """The palm silhouettes of texture-sunset-palms as a mask (L). That is all that's taken from it: the colours are
    the UI's. Its palms are purple and its sky is pink and peach, so red minus blue tells them apart (palms 30 to 45,
    sky 70 to 105); the sun is excluded by its brightness. The mask is made at the texture's own resolution, then
    scaled, then sharpened again, so the edges stay clean on a 300% screen too."""
    crop = art.crop(box)
    r, g, b = crop.split()
    purple = ImageChops.subtract(r, b).point(step(50, 60))
    dark = crop.convert('L').point(step(170, 180))
    mask = ImageChops.multiply(purple, dark)
    # the faint frond tips sit on the threshold, where the WebP's 8x8 blocks show: smooth the outline (blur, then
    # threshold again), which also drops specks smaller than the blur
    mask = mask.filter(ImageFilter.GaussianBlur(1.6)).point([0 if v < 118 else 255 if v > 138 else round(255 * (v - 118) / 20)
                                                             for v in range(256)])
    mask = mask.filter(ImageFilter.GaussianBlur(0.5)).resize(size, Image.LANCZOS)
    return mask.point([0 if v < 72 else 255 if v > 184 else round(255 * (v - 72) / 112) for v in range(256)])


def sidebar(c, size, s, art, wordmark_svg, icon):
    """The welcome and finish pages' sidebar, in the icon's style: blue hour over a low sun behind palms, with the
    icon and the wordmark on the night sky."""
    w, h = size
    night, canvas = c['night-950'], c['night-900']
    # the sky: --sg-sky-dusk's stops (ui/tokens.css), pulled down so the top third is the canvas colour
    sky = vertical((w, h), [(0, night), (0.36, canvas), (0.55, (0x33, 0x18, 0x5a)), (0.70, (0x7d, 0x25, 0x69)),
                            (0.82, (0xd6, 0x3f, 0x6b)), (0.92, (0xff, 0x7f, 0x4a)), (1, (0xff, 0xa9, 0x5e))])
    out = sky.convert('RGBA')
    # the sun, low and to the left, behind the palms: --sg-sun-gold at the core
    sun_c = (w * 0.34, h * 0.80)
    out.alpha_composite(glow((w, h), sun_c, 120 * s, c['tangerine'], 0.55))
    out.alpha_composite(glow((w, h), sun_c, 60 * s, c['sun-gold'], 0.55))
    disc = Image.new('L', (w * SS, h * SS), 0)
    r = 25 * s * SS
    ImageDraw.Draw(disc).ellipse([sun_c[0] * SS - r, sun_c[1] * SS - r, sun_c[0] * SS + r, sun_c[1] * SS + r], fill=255)
    disc = disc.resize((w, h), Image.LANCZOS)
    sun = vertical((w, h), [(0, c['sun-gold']), (0.80 - 25 * s / h, (0xff, 0xe9, 0xa8)),
                            (0.80 + 25 * s / h, c['tangerine']), (1, c['tangerine'])]).convert('RGBA')
    sun.putalpha(disc)
    out.alpha_composite(sun)
    # the palms: the texture's small palms (its bottom rows, 470-800, from the left edge), as night silhouettes along
    # the bottom, 41% of the height; as wide a slice as the sidebar needs at that scale
    band_h = round(h * 0.41)
    src_w = min(art.width, round(330 * w / band_h))
    mask = palms(art, (0, 470, src_w, 800), (w, band_h))
    full = Image.new('L', (w, h), 0)
    full.paste(mask, (0, h - band_h))
    shade = vertical((w, h), [(0, (0x1b, 0x10, 0x3a)), (0.7, (0x1d, 0x0f, 0x36)), (1, (0x12, 0x0a, 0x26))]).convert('RGBA')
    shade.putalpha(full.point(lambda v: round(v * 0.94)))
    out.alpha_composite(shade)
    out = dither(out).convert('RGBA')
    # the icon, with the sunset's light under it, and the wordmark
    cx = w / 2
    isz = round(76 * s)
    iy = 0.25 * h
    out.alpha_composite(glow((w, h), (cx, iy + isz * 0.40), 80 * s, c['vice-magenta'], 0.26))
    ic = icon.resize((isz, isz), Image.LANCZOS)
    out.alpha_composite(ic, (round(cx - isz / 2), round(iy - isz / 2)))
    wm = render_wordmark(wordmark_svg, 148 * s)
    out.alpha_composite(wm, (round(cx - wm.width / 2), round(iy + isz / 2 + 16 * s)))
    return out.convert('RGB')


def header(c, size, s, wordmark_svg, icon):
    """The right end of the progress page's header: the icon in a low sunset glow, fading into the canvas."""
    w, h = size
    canvas = c['night-900']
    out = Image.new('RGBA', (w, h), canvas + (255,))
    out.alpha_composite(glow((w, h), (w * 0.62, h * 1.05), 70 * s, c['vice-magenta'], 0.42))
    out.alpha_composite(glow((w, h), (w * 0.62, h * 1.15), 44 * s, c['tangerine'], 0.30))
    isz = round(44 * s)
    ic = icon.resize((isz, isz), Image.LANCZOS)
    out.alpha_composite(ic, (round(w * 0.62 - isz / 2), round(h / 2 - isz / 2)))
    # fade the left end into the header's own colour, so the strip and the image are one surface
    fade = alpha_ramp((w, h), [(0, 1), (0.25, 0.0), (1, 0)], axis='x')
    flat = Image.new('RGBA', (w, h), canvas + (255,))
    out = Image.composite(flat, out, fade)
    return out.convert('RGB')


def horizon(c, size):
    """--sg-horizon: transparent, magenta, coral, tangerine, transparent (on the canvas colour)."""
    canvas = c['night-900']
    stops = [(0, canvas), (0.12, c['vice-magenta']), (0.50, c['coral']), (0.88, c['tangerine']), (1, canvas)]
    return horizontal(size, stops)


def display_font(app, out, weight, width):
    """Archivo at the UI's heading weight and width (--sg-display-weight, --sg-display-stretch) as a static TTF,
    renamed "Archivo SG" (the name the UI's CSS uses too). Licence: SIL OFL 1.1, no reserved names; the copyright and
    licence stay in the font's name table, and ui/fonts/Archivo-OFL.txt ships with the app."""
    from fontTools.ttLib import TTFont
    from fontTools.varLib import instancer
    f = TTFont(app / 'ui' / 'fonts' / 'archivo-display.woff2')
    f.flavor = None
    axes = {a.axisTag: (a.minValue, a.maxValue) for a in f['fvar'].axes}
    loc = {'wght': min(max(weight, axes['wght'][0]), axes['wght'][1]), 'wdth': min(max(width, axes['wdth'][0]), axes['wdth'][1])}
    f = instancer.instantiateVariableFont(f, loc)
    name = f['name']
    keep = {0, 13, 14}
    name.names = [n for n in name.names if n.nameID in keep]
    for nid, text in ((1, 'Archivo SG'), (2, 'Regular'), (3, 'Archivo SG Regular (Save Garage installer)'),
                      (4, 'Archivo SG'), (6, 'ArchivoSG-Regular')):
        name.setName(text, nid, 3, 1, 0x409)
        name.setName(text, nid, 1, 0, 0)
    os2 = f['OS/2']
    os2.usWeightClass = 400                # one face, picked as "regular": GDI must not embolden it
    os2.fsSelection = (os2.fsSelection & ~0b1100001) | 0b1000000
    f['head'].macStyle = 0
    if 'STAT' in f:
        del f['STAT']
    path = out / 'ArchivoSG.ttf'
    f.save(path)
    return path, loc


def save_bmp(img, path):
    img.convert('RGB').save(path, format='BMP')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--app', required=True, type=Path, help='the app folder (build/<version>/Save Garage/app)')
    ap.add_argument('--icon', required=True, type=Path, help='the app icon as a PNG, 256 px')
    ap.add_argument('--out', required=True, type=Path)
    ap.add_argument('--preview', action='store_true')
    a = ap.parse_args()
    ui = a.app / 'ui'
    css = (ui / 'tokens.css').read_text('utf-8')
    c = tokens(css)
    wordmark_svg = (ui / 'art' / 'wordmark.svg').read_text('utf-8')
    art = Image.open(ui / 'art' / 'texture-sunset-palms-1600.webp').convert('RGB')
    icon = Image.open(a.icon).convert('RGBA')
    a.out.mkdir(parents=True, exist_ok=True)

    sizes = {}
    for pct in SCALES:
        s = pct / 100
        sw, sh = round(SIDEBAR[0] * s), round(SIDEBAR[1] * s)
        hw, hh = round(HEADER[0] * s), round(HEADER[1] * s)
        side = sidebar(c, (sw, sh), s, art, wordmark_svg, icon)
        head = header(c, (hw, hh), s, wordmark_svg, icon)
        save_bmp(side, a.out / ('sidebar-%d.bmp' % pct))
        save_bmp(head, a.out / ('header-%d.bmp' % pct))
        sizes[pct] = (sw, sh, hw, hh)
        if a.preview and pct in (100, 200):
            side.save(a.out / ('preview-sidebar-%d.png' % pct))
            head.save(a.out / ('preview-header-%d.png' % pct))
    save_bmp(horizon(c, HORIZON), a.out / 'horizon.bmp')
    font, loc = display_font(a.app, a.out, css_number(css, 'display-weight'), css_number(css, 'display-stretch'))

    colours = dict(c)
    # line-1 and line-2 (white at 8% and 14%) over the canvas, flattened: GDI has no alpha for a static's colour
    colours['line-1'] = lerp(c['night-900'], (255, 255, 255), 0.08)
    colours['line-2'] = lerp(c['night-900'], (255, 255, 255), 0.14)
    lines = ['; Generated by installer/make_installer_art.py from the app\'s ui/tokens.css and art: do not edit.',
             '; SG_<token> is RRGGBB (for SetCtlColors), SG_REF_<token> the same colour as a COLORREF (0x00BBGGRR).']
    for k, (r, g, b) in colours.items():
        name = k.upper().replace('-', '_')
        lines.append('!define SG_%s "%02X%02X%02X"' % (name, r, g, b))
        lines.append('!define SG_REF_%s 0x00%02X%02X%02X' % (name, b, g, r))
    lines.append('!define SG_DISPLAY_FONT "Archivo SG"  ; ArchivoSG.ttf: wght %g, wdth %g' % (loc['wght'], loc['wdth']))
    lines.append('!define SG_ART_FILES "%s"' % ' '.join(sorted(p.name for p in a.out.glob('*.bmp'))))
    # SG_PICK_<KIND> W H OUT: the smallest bitmap that covers a W x H control (the largest when none does), as its
    # file name without .bmp. Largest first, so the last one that still covers wins.
    for kind, idx in (('sidebar', (0, 1)), ('header', (2, 3))):
        order = sorted(sizes.items(), key=lambda kv: -kv[0])
        lines.append('!macro SG_PICK_%s _W _H _OUT' % kind.upper())
        lines.append('  StrCpy ${_OUT} "%s-%d"' % (kind, order[0][0]))
        for pct, v in order[1:]:
            lines.append('  ${If} ${_W} <= %d' % v[idx[0]])
            lines.append('  ${AndIf} ${_H} <= %d' % v[idx[1]])
            lines.append('    StrCpy ${_OUT} "%s-%d"' % (kind, pct))
            lines.append('  ${EndIf}')
        lines.append('!macroend')
    (a.out / 'art.nsh').write_text('\r\n'.join(lines) + '\r\n', 'utf-8')

    total = sum(p.stat().st_size for p in a.out.glob('*.bmp'))
    print('installer art in %s: %d bitmaps (%.1f MB), %s (%d KB), art.nsh' % (
        a.out, len(list(a.out.glob('*.bmp'))), total / 1e6, font.name, font.stat().st_size // 1024))


if __name__ == '__main__':
    main()
