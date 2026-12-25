#!/usr/bin/env python3
"""Full-page pictures of the built site, for looking at a change before it goes anywhere.

Run:  python3 tools/tests/render.py <out-dir> <path>:<width> [<path>:<width> ...]
      python3 tools/tests/render.py /tmp/shots /:1440 /weddings:390

Pages are served by tools/tests/serve.py. Outside hosts (Google, OpenAI, Meta) are blocked, so nothing is sent.
Motion is set to "reduce" so content that fades in on scroll is in the picture. Prints, per page: height, any image
that failed, sideways overflow, script errors and (with --images) where each photo sits and how wide it is drawn.
"""
import asyncio
import json
import os
import sys

from playwright.async_api import async_playwright

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import serve

CHROME = '/usr/bin/google-chrome' if os.path.exists('/usr/bin/google-chrome') else None


async def shoot(browser, base, out, path, width, images=False, picture=True):
    ctx = await browser.new_context(viewport={'width': width, 'height': 900 if width > 600 else 780},
                                    device_scale_factor=1, reduced_motion='reduce')
    await ctx.route(lambda u: not u.startswith(base), lambda r: r.abort())
    pg = await ctx.new_page()
    errors, missing, assets = [], [], set()
    pg.on('pageerror', lambda e: errors.append(str(e)[:300]))
    pg.on('request', lambda r: '/assets/' in r.url and assets.add(r.url.split('/assets/')[1].split('?')[0]))
    pg.on('response', lambda r: r.status >= 400 and missing.append('%d %s' % (r.status, r.url.replace(base, ''))))
    await pg.goto(base + path, wait_until='load')
    info = {}
    if images:   # before anything is forced: what a visitor's browser does on arrival
        info['images'] = await pg.evaluate("""() => [...document.querySelectorAll('main img')].map(i => {
            const r = i.getBoundingClientRect();
            return {file: (i.getAttribute('src') || '').split('/').pop().split('?')[0], w: Math.round(r.width), h: Math.round(r.height),
                    top: Math.round(r.top + scrollY), shown: r.width > 0 && getComputedStyle(i).visibility !== 'hidden'}; })""")
    await pg.add_style_tag(content='.sticky-wrap{display:none!important}')
    await pg.evaluate("document.querySelectorAll('img').forEach(i => { i.loading = 'eager'; })")
    await pg.evaluate("(async () => { for (let y = 0; y < document.documentElement.scrollHeight; y += 500) { scrollTo(0, y); await new Promise(r => setTimeout(r, 50)); } scrollTo(0, 0); })()")
    await pg.evaluate("Promise.all([...document.images].map(i => i.complete ? 1 : new Promise(r => { i.onload = i.onerror = r; })))")
    await pg.evaluate('document.fonts.ready')
    await pg.wait_for_timeout(350)
    info.update(await pg.evaluate("""() => ({height: document.documentElement.scrollHeight,
        overflowX: document.documentElement.scrollWidth - innerWidth,
        broken: [...document.images].filter(i => !i.naturalWidth).map(i => i.getAttribute('src')),
        hidden: document.querySelectorAll('.reveal.pre').length})"""))
    info['errors'], info['missing'] = errors, missing
    if images:
        info['assets'] = sorted(assets)
        # photos an element really uses as its background at this width (a rule further down can override another)
        info['css_photos'] = await pg.evaluate("""() => { const out = new Set();
            for (const el of document.querySelectorAll('body, body *')) for (const pseudo of [null, '::before', '::after']) {
                const bg = getComputedStyle(el, pseudo).backgroundImage || '';
                for (const m of bg.matchAll(/\\/assets\\/([\\w.-]+)/g)) out.add(m[1]); }
            return [...out]; }""")
    if picture:
        name = (path.strip('/') or 'home').replace('/', '_')
        await pg.screenshot(path=os.path.join(out, '%s-%d.png' % (name, width)), full_page=True)
    await ctx.close()
    return info


async def main(out, jobs, images):
    os.makedirs(out, exist_ok=True)
    srv, port = serve.start()
    base = 'http://127.0.0.1:%d' % port
    res = {}
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=CHROME, args=['--no-sandbox', '--force-color-profile=srgb'])
        for job in jobs:
            path, width = job.rsplit(':', 1)
            res[job] = await shoot(b, base, out, path, int(width), images)
        await b.close()
    srv.shutdown()
    print(json.dumps(res, indent=1))


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if a != '--images']
    asyncio.run(main(args[0], args[1:], '--images' in sys.argv))
