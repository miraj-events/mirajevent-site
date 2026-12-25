#!/usr/bin/env python3
"""Checks the built site (../../site) before it goes anywhere: links, redirects, tags, forms and conversions.

Run after python3 tools/build.py:
    python3 tools/tests/check_site.py            # everything (needs Playwright and Chrome)
    python3 tools/tests/check_site.py --static   # files only, no browser

The browser part opens the pages as www.mirajevent.com (mapped to a local server, see serve.py), with Google, OpenAI
and Meta replaced by empty files, so the tags behave as on the live site and nothing is sent anywhere. Every inquiry
it submits goes to the local server only. It prints one line per check and exits 1 if any failed.
"""
import asyncio
import json
import os
import re
import sys
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SITE = os.path.join(ROOT, 'site')
sys.path.insert(0, HERE)
import serve

DOMAIN = 'https://www.mirajevent.com'
GA4, ADS = 'G-PVV95TW26B', 'AW-16694224609'
FORM_FILL = 'AW-16694224609/zLObCLKztNAZEOHNtpg-'
OAI_PIXEL, META_PIXEL = 'DQ1HpbhhjYa76ncDFrtMaF', '1606455301023906'
PAGES = {'/': 'index.html', '/weddings': 'weddings.html', '/corporate-galas': 'corporate-galas.html',
         '/contact': 'contact.html', '/about': 'about.html', '/privacy': 'privacy.html',
         '/accessibility': 'accessibility.html', '/thank-you': 'thank-you.html'}
INDEXED = ['/', '/weddings', '/corporate-galas', '/contact', '/about', '/privacy', '/accessibility']
RETIRED = ['/services', '/design', '/day-of-coordination']
FORM_PAGES = {'/': 'homeForm', '/weddings': 'homeForm', '/corporate-galas': 'homeForm', '/contact': 'contactForm'}
HIDDEN = ['form-name', 'bot-field', 'source', 'click_id', 'landing_page', 'form_page', 'lead_id']

results = []


def check(ok, what, detail=''):
    results.append(bool(ok))
    print(('PASS  ' if ok else 'FAIL  ') + what + ('' if ok or not detail else '   -> ' + str(detail)[:400]))
    return bool(ok)


def read(name):
    return open(os.path.join(SITE, name), encoding='utf-8').read()


# ------------------------------------------------------------------ files
def static_checks():
    print('--- files')
    html = {p: read(f) for p, f in PAGES.items()}
    html['/404'] = read('404.html')
    check(not any(os.path.exists(os.path.join(SITE, f)) for f in ('services.html', 'design.html')), 'Services and Design pages are gone')
    rules = [r for r in tomllib.load(open(os.path.join(ROOT, 'netlify.toml'), 'rb'))['redirects'] if r['from'].startswith('/')]
    red = {r['from']: r['to'] for r in rules}
    ids = {p: set(re.findall(r'\bid="([^"]+)"', h)) for p, h in html.items()}

    # every link inside the site lands on a real page, directly, and its #anchor exists there
    bad = []
    for p, h in html.items():
        for href in set(re.findall(r'<a\b[^>]*\bhref="([^"]+)"', h)):
            if href.startswith(('http', 'mailto:', 'tel:', 'sms:')):
                continue
            path, _, frag = href.partition('#')
            target = path.split('?')[0] or p          # a bare #anchor stays on the page it is on
            if path and target not in PAGES:
                bad.append('%s links to %s (%s)' % (p, href, 'redirected' if target in red else 'no such page'))
            elif frag and frag not in ids[target]:
                bad.append('%s links to %s: no id="%s" there' % (p, href, frag))
    check(not bad, 'every internal link goes straight to a real page and its anchor exists', bad)
    outside = sorted({h for t in html.values() for h in re.findall(r'<a\b[^>]*\bhref="(https?://[^"]+)"', t)})
    check(all(u.startswith('https://') for u in outside), 'outside links use https (%d distinct)' % len(outside),
          [u for u in outside if not u.startswith('https://')])

    # assets
    files = set(os.listdir(os.path.join(SITE, 'assets')))
    css = {f: open(os.path.join(SITE, 'assets', f), encoding='utf-8').read() for f in files if f.endswith('.css')}
    refs = [(p, m) for p, t in list(html.items()) + list(css.items()) for m in re.findall(r'/assets/([A-Za-z0-9_.-]+)(\?v=[0-9a-f]{10})?', t)]
    check(all(n in files for _, (n, _v) in refs), 'every file a page or stylesheet names exists (%d references)' % len(refs),
          sorted({'%s: %s' % (p, n) for p, (n, _v) in refs if n not in files}))
    check(all(v for _, (_n, v) in refs), 'every asset address carries its version stamp', sorted({n for _, (n, v) in refs if not v})[:8])
    leftovers = [p for p, t in list(html.items()) + list(css.items()) if '/_blob/' in t or re.search(r'href="[^"]*\.dc\.html', t) or '<x-dc' in t]
    check(not leftovers, 'no design-canvas addresses left in pages or stylesheets', leftovers)

    # redirects
    check(all(t.split('?')[0] in PAGES for t in red.values()), 'every redirect lands on a real page', {f: t for f, t in red.items() if t not in PAGES})
    check(not [f for f, t in red.items() if t in red], 'no redirect chains', [f for f, t in red.items() if t in red])
    check(all(r in red for r in RETIRED), 'retired addresses are redirected', [r for r in RETIRED if r not in red])
    check(not [f for f in red if '#' in red[f]], 'no #anchor in a redirect target (keeps ?utm and gclid readable)')
    check(not [f for f in red if f in PAGES], 'no redirect hides a real page', [f for f in red if f in PAGES])

    # sitemap, canonical, titles, structured data
    sm = re.findall(r'<loc>([^<]+)</loc>', read('sitemap.xml'))
    check(sm == [DOMAIN + (p if p != '/' else '/') for p in INDEXED], 'sitemap lists the seven public pages and nothing else', sm)
    for p in INDEXED:
        h = html[p]
        canon = re.findall(r'<link rel="canonical" href="([^"]+)"', h)
        check(canon == [DOMAIN + p], '%s: canonical address' % p, canon)
        check(len(re.findall(r'<h1\b', h)) == 1, '%s: one main heading' % p, len(re.findall(r'<h1\b', h)))
        check('noindex' not in h, '%s: open to search engines' % p)
    titles = {p: re.search(r'<title>(.*?)</title>', html[p]).group(1) for p in INDEXED}
    check(len(set(titles.values())) == len(titles) and all(len(t) <= 62 for t in titles.values()), 'page titles are distinct and short', titles)
    check(titles['/'] == 'Miraj Events | Detroit Wedding &amp; Event Planning', 'Home keeps its title word for word', titles['/'])
    check('noindex' in html['/thank-you'] and 'noindex' in html['/404'], 'thank-you and 404 stay out of search')
    for p, h in html.items():
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', h, flags=re.S)
        try:
            [json.loads(b) for b in blocks]
            ok = True
        except ValueError:
            ok = False
        check(ok, '%s: structured data parses (%d blocks)' % (p, len(blocks)))

    # no prices anywhere a visitor, a search engine or an AI assistant reads
    priced = [p for p, t in html.items() if re.search(r'\$\s?\d', t) or 'priceRange' in t]
    check(not priced, 'no price on any page, visible or hidden', priced)
    check(not re.search(r'\$\s?\d', read('llms.txt')), 'no price in llms.txt')
    check('/services' not in read('llms.txt') and '/design' not in read('llms.txt'), 'llms.txt names no retired page')

    # tags
    for p, h in html.items():
        head = h[:h.index('</head>')]
        ok = (head.count('googletagmanager.com/gtag/js?id=' + GA4) == 1 and head.count("gtag('config','%s')" % GA4) == 1
              and head.count("gtag('config','%s'" % ADS) == 1 and head.count(OAI_PIXEL) >= 1 and head.count("fbq('init','%s'" % META_PIXEL) == 1)
        check(ok, '%s: Google tag (GA4 + Ads), OpenAI pixel and Meta pixel in the head, once each' % p)
    with_conv = [p for p, h in html.items() if FORM_FILL in h]
    check(with_conv == ['/thank-you'] and html['/thank-you'].count(FORM_FILL) == 1, 'the Form Fill conversion is on the thank-you page only', with_conv)

    # forms
    declared = dict(re.findall(r'<form name="([\w-]+)"[^>]*>(.*?)</form>', read('netlify-forms.html'), flags=re.S))
    declared = {k: set(re.findall(r'name="([\w\[\]-]+)"', v)) for k, v in declared.items()}
    for p, fid in FORM_PAGES.items():
        forms = re.findall(r'<form\b[^>]*>.*?</form>', html[p], flags=re.S)
        check(len(forms) == 1 and 'id="%s"' % fid in forms[0], '%s: one inquiry form' % p, len(forms))
        f = forms[0]
        tag = f[:f.index('>') + 1]
        check('js-inquiry' in tag and 'method="POST"' in tag and 'action="/thank-you"' in tag and 'data-form="inquiry"' in tag,
              '%s: the form posts as "inquiry" and ends on /thank-you' % p, tag)
        names = re.findall(r'<(?:input|select|textarea)\b[^>]*\bname="([\w\[\]-]+)"', f)
        check(all(n in names for n in HIDDEN) and '<input type="hidden" name="form-name" value="inquiry">' in f,
              '%s: hidden source, click ID, landing page, form page and Lead ID fields are in the form' % p, names)
        posted = {n for n in names if n not in ('form-name',)} | {'subject'}
        check(posted <= declared['inquiry'], '%s: every field the form sends is registered with Netlify' % p, sorted(posted - declared['inquiry']))
        need = {'/contact': ['celebration', 'name', 'email', 'phone', 'event_date']}.get(p, ['phone', 'name', 'email'])
        req = re.findall(r'<(?:input|select|textarea)\b(?=[^>]*\brequired\b)[^>]*\bname="([\w-]+)"', f)
        check(req == need, '%s: required fields are %s' % (p, ', '.join(need)), req)
    check({'inquiry', 'inquiry-start'} <= set(declared), 'Netlify form definitions for inquiry and inquiry-start are published')
    js = read('assets/site.js')
    check("store.set('miraj_lead',lead,true); location.href='/thank-you'" in js, 'site.js still hands the lead to the thank-you page')


# ------------------------------------------------------------------ browser
async def browser_checks():
    from playwright.async_api import async_playwright
    print('--- in the browser, as www.mirajevent.com')
    srv, port = serve.start()
    live = 'http://www.mirajevent.com:%d' % port
    chrome = '/usr/bin/google-chrome' if os.path.exists('/usr/bin/google-chrome') else None

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path=chrome, args=[
            '--no-sandbox', '--no-proxy-server', '--host-resolver-rules=MAP www.mirajevent.com 127.0.0.1'])

        async def visitor(width=1280):
            ctx = await browser.new_context(viewport={'width': width, 'height': 800})
            outside = []

            async def stub(route):
                outside.append(route.request.url)
                await route.fulfill(status=200, content_type='application/javascript', body='')
            await ctx.route(lambda u: 'www.mirajevent.com:%d' % port not in u and '127.0.0.1:%d' % port not in u, stub)
            page = await ctx.new_page()
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)[:200]))
            return ctx, page, outside, errors

        events = "() => (window.dataLayer || []).map(a => Array.from(a)).filter(a => a[0] === 'event' || a[0] === 'config')"

        async def fill(page, path, name='TEST Claude - please ignore'):
            if path == '/contact':
                await page.select_option('#c-type', 'Corporate event')
                await page.fill('#c-name', name)
                await page.fill('#c-email', 'test@example.com')
                await page.fill('#c-phone', '(586) 555-0100')
                await page.fill('#c-date', 'June 2027')
            else:
                await page.fill('#h-date', 'June 2027')
                await page.fill('#h-phone', '(586) 555-0100')
                await page.click('#homeForm [data-next]')
                await page.wait_for_selector('#h-name', state='visible')
                await page.fill('#h-name', name)
                await page.fill('#h-email', 'test@example.com')

        async def send(page, path):
            form = '#contactForm' if path == '/contact' else '#homeForm'
            await page.click(form + ' button[type=submit]')
            await page.wait_for_url('**/thank-you', timeout=10000)
            await page.wait_for_load_state('load')

        # 1. tags on every page
        for path in list(PAGES) + ['/does-not-exist']:
            ctx, page, outside, errors = await visitor()
            await page.goto(live + path)
            ev = await page.evaluate(events)
            configs = sorted(e[1] for e in ev if e[0] == 'config')
            oai = await page.evaluate("() => (window.oaiq && window.oaiq.q || []).map(a => Array.from(a))")
            fb = await page.evaluate("() => (window.fbq && window.fbq.queue || []).map(a => Array.from(a))")
            check(configs == [ADS, GA4] and any('gtag/js?id=' + GA4 in u for u in outside), '%s: Google tag loads and configures GA4 and Google Ads' % path, configs)
            check(any(c[0] == 'init' and c[1].get('pixelId') == OAI_PIXEL for c in oai) and any('oaiq' in u for u in outside), '%s: OpenAI pixel starts' % path, oai)
            check(any(c[0] == 'init' and c[1] == META_PIXEL for c in fb) and any(c[:2] == ['track', 'PageView'] for c in fb), '%s: Meta pixel starts' % path, fb)
            check(not errors, '%s: no script errors' % path, errors)
            if path in FORM_PAGES:
                target = await page.evaluate("() => { const a = document.querySelector('.sticky-cta'); const h = a.getAttribute('href'); return [h, h.startsWith('#') ? !!document.querySelector(h) : true]; }")
                check(target[1], '%s: the phone "Check availability" bar points at a form that exists (%s)' % (path, target[0]))
                active = await page.evaluate("() => [...document.querySelectorAll('.navlinks [aria-current=page], .mn-list [aria-current=page]')].map(a => a.getAttribute('href'))")
                check(set(active) == {path}, '%s: the menu marks this page' % path, active)
            await ctx.close()

        # 2. a full inquiry from each page: one POST, one conversion of each kind, nothing on reload
        for path in FORM_PAGES:
            ctx, page, outside, errors = await visitor()
            serve.Handler.posts.clear()
            await page.goto(live + path + '?utm_source=google&utm_medium=cpc&utm_campaign=wedding_planner&gclid=TEST-GCLID-123')
            await fill(page, path)
            if path != '/contact':
                ev = await page.evaluate(events)
                check(any(e[1] == 'inquiry_step1' for e in ev if e[0] == 'event'), '%s: step 1 is counted in GA4 (inquiry_step1)' % path)
            await send(page, path)
            posts = list(serve.Handler.posts)
            f = posts[0]['fields'] if posts else {}
            check(len(posts) == 1 and f.get('form-name') == 'inquiry', '%s: one inquiry is posted, and no "unfinished" copy' % path, [p['fields'].get('form-name') for p in posts])
            lead_id = f.get('lead_id', '')
            check(re.fullmatch(r'ME-\d{6}-[A-Z0-9]{4}', lead_id), '%s: the inquiry carries a Lead ID (%s)' % (path, lead_id))
            check(f.get('source') == 'Google Ads · wedding_planner' and f.get('click_id') == 'gclid:TEST-GCLID-123'
                  and f.get('landing_page') == path and f.get('form_page') == path,
                  '%s: source, click ID, landing page and form page are recorded' % path, {k: f.get(k) for k in ('source', 'click_id', 'landing_page', 'form_page')})
            check(f.get('phone') and f.get('name', '').startswith('TEST') and f.get('email') == 'test@example.com' and f.get('subject', '').startswith('New inquiry: TEST'),
                  '%s: name, email, phone and the email subject are in the post' % path, f)
            ev = [e for e in await page.evaluate(events) if e[0] == 'event']
            conv = [e for e in ev if e[1] == 'conversion']
            lead = [e for e in ev if e[1] == 'generate_lead']
            check(len(conv) == 1 and conv[0][2].get('send_to') == FORM_FILL and conv[0][2].get('transaction_id') == lead_id
                  and conv[0][2].get('value') == 1975 and conv[0][2].get('currency') == 'USD',
                  '%s: Google Ads Form Fill fires once on /thank-you with the Lead ID and a value' % path, conv)
            check(len(lead) == 1 and lead[0][2].get('form_name') == 'inquiry', '%s: GA4 generate_lead fires once' % path, lead)
            ud = await page.evaluate("() => (window.dataLayer || []).map(a => Array.from(a)).filter(a => a[0] === 'set' && a[1] === 'user_data').map(a => a[2])")
            check(ud == [{'email': 'test@example.com', 'phone_number': '+15865550100'}], '%s: enhanced-conversion data (email, phone) is set' % path, ud)
            oai = await page.evaluate("() => (window.oaiq && window.oaiq.q || []).map(a => Array.from(a))")
            fb = await page.evaluate("() => (window.fbq && window.fbq.queue || []).map(a => Array.from(a))")
            check([c for c in oai if c[:2] == ['measure', 'lead_created']] and [c for c in oai if c[:2] == ['measure', 'lead_created']][0][3].get('event_id') == lead_id,
                  '%s: OpenAI lead_created fires with the Lead ID' % path, oai)
            fbl = [c for c in fb if c[:2] == ['track', 'Lead']]
            check(len(fbl) == 1 and fbl[0][3].get('eventID') == lead_id, '%s: Meta Lead fires once with the Lead ID' % path, fbl)
            await page.reload()
            await page.wait_for_load_state('load')
            ev2 = [e for e in await page.evaluate(events) if e[0] == 'event' and e[1] in ('conversion', 'generate_lead')]
            check(not ev2, '%s: reloading /thank-you counts nothing' % path, ev2)
            check(not errors, '%s: no script errors through the whole inquiry' % path, errors)
            await ctx.close()

        # 3. an inquiry that stops after step 1 is saved once as "unfinished" (the three two-step forms)
        for path in ('/', '/weddings', '/corporate-galas'):
            ctx, page, outside, errors = await visitor()
            serve.Handler.posts.clear()
            await page.goto(live + path)
            await page.fill('#h-phone', '(586) 555-0100')
            await page.click('#homeForm [data-next]')
            await page.wait_for_selector('#h-name', state='visible')
            await page.goto(live + '/about')
            await page.wait_for_timeout(600)
            posts = [p['fields'] for p in serve.Handler.posts]
            check(len(posts) == 1 and posts[0].get('form-name') == 'inquiry-start' and posts[0].get('phone') and posts[0].get('lead_id')
                  and posts[0].get('subject', '').startswith('Unfinished inquiry'), '%s: leaving after step 1 saves one "unfinished inquiry"' % path, posts)
            await ctx.close()

        # 4. an empty Contact form is not sent
        ctx, page, outside, errors = await visitor()
        serve.Handler.posts.clear()
        await page.goto(live + '/contact')
        await page.click('#contactForm button[type=submit]')
        await page.wait_for_timeout(400)
        marked = await page.evaluate("() => [...document.querySelectorAll('#contactForm [aria-invalid=true]')].map(e => e.name)")
        check(not serve.Handler.posts and marked == ['celebration', 'name', 'email', 'phone', 'event_date'] and page.url.endswith('/contact'),
              'an empty Contact form is not sent and shows what is missing', marked)
        await page.check('#contactForm [data-nodate]')
        val = await page.input_value('#c-date')
        check(val == 'No date yet', '"No date yet" fills the date field', val)
        await ctx.close()

        # 5. ads that still point at a retired address land on the new page with their tracking intact
        cases = [('/services?utm_source=chatgpt&utm_medium=paid&utm_campaign=fullservice&utm_content=AD123&oppref=OPP-TEST-1', '/weddings', 'ChatGPT ad · AD123', 'oppref:OPP-TEST-1'),
                 ('/day-of-coordination?utm_source=chatgpt&utm_medium=paid&utm_campaign=dayof&utm_content=AD456&oppref=OPP-TEST-2', '/weddings', 'ChatGPT ad · AD456', 'oppref:OPP-TEST-2'),
                 ('/design?utm_source=google&utm_medium=cpc&utm_campaign=wedding_planner&gclid=TEST-GCLID-9', '/weddings', 'Google Ads · wedding_planner', 'gclid:TEST-GCLID-9'),
                 ('/about/?utm_source=google&utm_medium=cpc&utm_campaign=wedding_planner&gclid=TEST-GCLID-8', '/about', None, None)]
        for start, end, source, click in cases:
            ctx, page, outside, errors = await visitor()
            serve.Handler.posts.clear()
            await page.goto(live + start)
            landed = page.url.replace(live, '')
            check(landed == end + '?' + start.split('?')[1], '%s lands on %s with its query string' % (start.split('?')[0], end), landed)
            if source:
                await fill(page, end)
                await send(page, end)
                f = serve.Handler.posts[0]['fields'] if serve.Handler.posts else {}
                check(f.get('source') == source and click in f.get('click_id', '') and f.get('landing_page') == end,
                      '... and the inquiry is credited to the ad (%s)' % source, {k: f.get(k) for k in ('source', 'click_id', 'landing_page')})
            await ctx.close()

        # 6. the click is remembered from the landing page to another page's form
        ctx, page, outside, errors = await visitor()
        serve.Handler.posts.clear()
        await page.goto(live + '/?utm_source=google&utm_medium=cpc&utm_campaign=wedding_planner&gclid=TEST-GCLID-7')
        await page.click('.navlinks a[href="/corporate-galas"]')
        await page.wait_for_url('**/corporate-galas')
        await fill(page, '/corporate-galas')
        await send(page, '/corporate-galas')
        f = serve.Handler.posts[0]['fields'] if serve.Handler.posts else {}
        check(f.get('click_id') == 'gclid:TEST-GCLID-7' and f.get('landing_page') == '/' and f.get('form_page') == '/corporate-galas'
              and f.get('celebration') == 'Corporate event or grand opening',
              'an ad click on Home is still credited when the form is sent from Corporate & Galas', f)
        await ctx.close()

        # 7. an owner device (?internal=1) and a preview address send nothing
        ctx, page, outside, errors = await visitor()
        serve.Handler.posts.clear()
        await page.goto(live + '/contact?internal=1')
        ev = await page.evaluate(events)
        oai = await page.evaluate("() => !!window.oaiq")
        await fill(page, '/contact')
        await send(page, '/contact')
        ev2 = [e for e in await page.evaluate(events) if e[0] in ('event', 'config')]
        f = serve.Handler.posts[0]['fields'] if serve.Handler.posts else {}
        check(not ev and not oai and not ev2 and f.get('source', '').startswith('Internal device (test)'),
              'an internal device loads no tags, counts no conversion, and its inquiry is labelled a test', [ev, ev2, f.get('source')])
        await ctx.close()
        ctx, page, outside, errors = await visitor()
        await page.goto('http://127.0.0.1:%d/' % port)
        ev = await page.evaluate(events)
        check(not ev, 'a preview address configures no Google tag', ev)
        await ctx.close()

        # 8. phone menu
        ctx, page, outside, errors = await visitor(390)
        await page.goto(live + '/')
        await page.click('#menuBtn')
        items = await page.evaluate("() => [...document.querySelectorAll('#mobnav:not([hidden]) .mn-list a')].map(a => a.getAttribute('href'))")
        check(items == ['/', '/weddings', '/corporate-galas', '/about', '/contact'], 'the phone menu opens with the five pages', items)
        await ctx.close()

        # 9. the four labels on the Home cover take a click (the two middle ones once sat under the headline block)
        for width in (1440, 768):
            ctx, page, outside, errors = await visitor(width)
            await page.goto(live + '/')
            reach = await page.evaluate("""async () => { const out = [];
                for (const a of document.querySelectorAll('.hero-panels .hp-cell figcaption a')) {
                    if (!a.getClientRects().length) { out.push([a.textContent, null]); continue; }      // not shown at this width
                    // bring the label to the upper part of the window, clear of the "Check availability" button at the bottom
                    scrollTo({top: Math.max(0, a.getBoundingClientRect().top + scrollY - 300), behavior: 'instant'});
                    await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
                    const r = a.getBoundingClientRect(), e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
                    out.push([a.textContent, e === a]); }
                return out; }""")
            shown = [r for r in reach if r[1] is not None]
            check(len(shown) == 4 and all(r[1] for r in shown), 'Home cover at %d px: all four photo labels take a click' % width, reach)
            await ctx.close()

        # 10. every address Google, Bing, the ads and the profiles know ends on a real page, with its ?utm and click ID
        import http.client
        import urllib.parse
        known = {'/services': '/weddings', '/design': '/weddings', '/day-of-coordination': '/weddings', '/full-service-planning': '/weddings',
                 '/partial-service-planning': '/weddings', '/services-overview': '/weddings', '/gallery': '/weddings',
                 '/business': '/corporate-galas', '/contact-1': '/contact', '/get-in-touch': '/contact', '/bookings': '/contact',
                 '/about-1': '/about', '/home': '/', '/other': '/', '/celebrations': '/', '/shop/bouquet': '/',
                 '/services.html': '/weddings', '/design.html': '/weddings',
                 '/': '/', '/weddings': '/weddings', '/corporate-galas': '/corporate-galas', '/contact': '/contact', '/about': '/about'}
        lost = []
        for frm, to in known.items():
            cur, hops = frm + '?utm_source=check&gclid=TESTCLICK', 0
            while hops < 4:
                c = http.client.HTTPConnection('127.0.0.1', port)
                c.request('GET', cur)
                r = c.getresponse()
                r.read()
                c.close()
                if r.status not in (301, 302):
                    break
                cur, hops = r.getheader('Location'), hops + 1
            u = urllib.parse.urlsplit(cur)
            if not (r.status == 200 and u.path == to and hops <= 1 and urllib.parse.parse_qs(u.query).get('gclid') == ['TESTCLICK']):
                lost.append('%s -> %s (%s, %d hops)' % (frm, cur, r.status, hops))
        check(not lost, 'the %d addresses search engines, ads and profiles know end on the right page in one step, click ID kept' % len(known), lost)
        await browser.close()
    srv.shutdown()


if __name__ == '__main__':
    static_checks()
    if '--static' not in sys.argv:
        asyncio.run(browser_checks())
    print('\n%d checks, %d failed' % (len(results), results.count(False)))
    sys.exit(1 if False in results else 0)
