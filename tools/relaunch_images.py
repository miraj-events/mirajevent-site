#!/usr/bin/env python3
"""Photos for the relaunch pages (Home, Weddings, Corporate & Galas, Contact).

Makes the WebP files those pages use (tools/assets/static/assets__ph-*.webp) from the JPEG sources in
tools/source/relaunch/photos, each in the widths the pages draw it at, and writes tools/source/relaunch/images.json:
the widths on disk, the sizes attribute for each page, which photos are on the first screen (those load at once;
the rest load as the visitor scrolls) and each page's lead photo (preloaded, so the first screen paints fast).

Run after changing a photo or the layout of one of these pages:
    python3 tools/relaunch_images.py

It builds the site with full-size photos, measures the four pages in Chrome at phone, tablet and desktop widths
(tools/tests/render.py), writes the files and the table, and builds again. Needs Pillow and Playwright.
"""
import asyncio
import json
import os
import subprocess
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'source', 'relaunch')
STATIC = os.path.join(HERE, 'assets', 'static')
sys.path.insert(0, os.path.join(HERE, 'tests'))

PAGES = {'home': '/', 'weddings': '/weddings', 'corporate-galas': '/corporate-galas', 'contact': '/contact'}
WIDTHS = [390, 768, 1440, 1920]
QUALITY = 80


def build():
    subprocess.run([sys.executable, os.path.join(HERE, 'build.py')], check=True, stdout=subprocess.DEVNULL)


def webp(src, dst, width):
    im = Image.open(src).convert('RGB')
    if width < im.size[0]:
        im = im.resize((width, round(im.size[1] * width / im.size[0])), Image.LANCZOS)
    im.save(dst, 'WEBP', quality=QUALITY, method=6)


async def measure():
    import render
    import serve
    from playwright.async_api import async_playwright
    srv, port = serve.start()
    base = 'http://127.0.0.1:%d' % port
    out = {}
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=render.CHROME, args=['--no-sandbox'])
        for name, path in PAGES.items():
            for w in WIDTHS:
                out[(name, w)] = await render.shoot(b, base, '/tmp', path, w, images=True, picture=False)
        await b.close()
    srv.shutdown()
    return out


def main():
    photos = json.load(open(os.path.join(SRC, 'photos.json')))
    names = sorted(set(photos.values()))
    source = {n: os.path.join(SRC, 'photos', n[3:-5] + '.jpg') for n in names}
    # 1. full-size files and a flat table, so the pages can be measured
    for f in os.listdir(STATIC):
        if f.startswith('assets__ph-'):
            os.remove(os.path.join(STATIC, f))
    full = {}
    for n in names:
        if os.path.exists(source[n]):
            full[n] = Image.open(source[n]).size[0]
            webp(source[n], os.path.join(STATIC, 'assets__' + n), full[n])
    flat = {'files': {n: [w] for n, w in full.items()},
            'pages': {p: {n: {'sizes': '100vw', 'first_screen': True} for n in full} for p in PAGES}, 'backgrounds': {}}
    json.dump(flat, open(os.path.join(SRC, 'images.json'), 'w'), indent=1, sort_keys=True)
    build()
    seen = asyncio.run(measure())

    # 2. what each page draws, and how wide
    used, table, backgrounds = set(), {p: {} for p in PAGES}, {p: {} for p in PAGES}
    need = {}
    for (page, w), info in seen.items():
        assert not info['errors'] and not info['broken'], (page, w, info['errors'], info['broken'])
        drawn = {i['file'] for i in info['images'] if i['shown']}
        for a in info['assets']:
            if (a.startswith('ph-') or a.startswith('img-')) and a not in drawn and a in info['css_photos']:
                used.add(a)                # a photo set from the stylesheet (a cover) and in use at this width
                backgrounds[page].setdefault(a, []).append(w)
        fold = 780 if w <= 600 else 900
        for i in info['images']:
            if not i['shown'] or not i['file'].startswith('ph-'):
                continue
            used.add(i['file'])
            row = table[page].setdefault(i['file'], {'w': {}, 'first': False, 'area': 0})
            row['w'][w] = max(row['w'].get(w, 0), i['w'])
            if w in (390, 1440) and i['top'] < fold:
                row['first'] = True
                if w == 390:
                    row['area'] = max(row['area'], i['w'] * i['h'])
            need.setdefault(i['file'], {})[w] = max(need.get(i['file'], {}).get(w, 0), i['w'])
    for page in PAGES:
        for a, ws in backgrounds[page].items():
            for w in ws:
                need.setdefault(a, {})[w] = max(need.get(a, {}).get(w, 0), w)   # a cover runs the width of the screen

    # 3. the files. A browser takes the smallest file that covers the photo's slot times the screen's pixel density,
    #    so each photo gets a short ladder of widths: what a phone needs at 2 and 3 pixels per CSS pixel, a tablet at 2,
    #    a laptop at 1 and 2. Widths within 18% of a larger one are dropped; nothing is made larger than its source.
    files = {}
    for n in names:
        if n not in used or n not in full:
            dst = os.path.join(STATIC, 'assets__' + n)
            if os.path.exists(dst):
                os.remove(dst)       # no page draws it: it is not published
            continue
        w = need[n]
        raw = [w.get(390, 0) * 2, w.get(390, 0) * 3, w.get(768, 0) * 2, w.get(1440, 0), w.get(1440, 0) * 2, w.get(1920, 0), w.get(1920, 0) * 2]
        wants = sorted({min(full[n], int(-(-v // 40) * 40)) for v in raw if v > 0}) or [full[n]]
        ws = []
        for v in reversed(wants):
            if not ws or ws[-1] / v > 1.18:
                ws.append(v)
        ws = sorted(ws)
        files[n] = ws
        stem = n[:-5]
        for v in ws:
            webp(source[n], os.path.join(STATIC, 'assets__' + (n if v == max(ws) else '%s-%d.webp' % (stem, v))), v)

    # 4. the table the build reads
    pages = {}
    for page, rows in table.items():
        lead = max((r['area'], f) for f, r in rows.items())[1] if any(r['area'] for r in rows.values()) else None
        pages[page] = {}
        for f, r in sorted(rows.items()):
            w = r['w']
            sizes = '(max-width:700px) %dvw, (max-width:1100px) %dvw, ' % (round(100 * w.get(390, 390) / 390 + .5), round(100 * w.get(768, 768) / 768 + .5))
            sizes += '%dpx' % w[1440] if w.get(1920) == w.get(1440) else '%dvw' % round(100 * w.get(1440, 1440) / 1440 + .5)
            pages[page][f] = {'sizes': sizes, 'first_screen': r['first']}
            if f == lead:
                pages[page][f]['lead'] = True
    json.dump({'files': files, 'pages': pages, 'backgrounds': {p: {a: sorted(set(ws)) for a, ws in b.items()} for p, b in backgrounds.items()}},
              open(os.path.join(SRC, 'images.json'), 'w'), indent=1, sort_keys=True)
    build()
    kb = sum(os.path.getsize(os.path.join(STATIC, f)) for f in os.listdir(STATIC) if f.startswith('assets__ph-')) // 1024
    print('photos published: %d in %d files, %d KB; not drawn on any page (left out): %s'
          % (len(files), sum(len(v) for v in files.values()), kb, sorted(n for n in names if n not in files)))


if __name__ == '__main__':
    main()
