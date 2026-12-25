"""Relaunch, December 2026: Home as the front door, a Weddings page, a Corporate & Galas page and one Contact page.

The four pages are built from the design boards Tariq approved (tools/source/relaunch/*.dc.html, saved from the
Design canvas as they stood on Dec 24, 2026). A board is a drawing: its forms have no wiring, its review carousel
holds one review and its tradition picker holds one list. This module takes each board's layout, wording, photos and
styles, and puts the live parts back in from the pages build.py has just generated:

  - the inquiry form (form name, hidden source / click ID / landing page / Lead ID fields, the two steps, the POST
    that ends on /thank-you, where the Google Ads, GA4, OpenAI and Meta conversions fire);
  - the Google reviews carousel (all six reviews) and the five tradition lists;
  - the header, the footer, the tags in <head> and the phone "Check availability" bar, all from build.py.

Nothing here writes a tag or a conversion: those stay in build.py (head, conv_js) and tools/assets/site.js.

build.py calls apply(globals()) after it has written every page and before it stamps the asset URLs.
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'source', 'relaunch')

# file, address, view (body[data-view] and the menu's active link), title, description
PAGES = {
    'home': ('index.html', '/', 'home', 'Miraj Events | Detroit Wedding & Event Planning',
             'Detroit wedding and event planner. Full planning or day-of coordination for weddings, corporate events, '
             'grand openings, galas and fundraisers.'),
    'weddings': ('weddings.html', '/weddings', 'weddings', 'Detroit Wedding Planner | Miraj Events',
                 'Detroit wedding planner for multicultural, multi-event weddings. Day-of coordination to full-service '
                 'planning across Metro Detroit, Toledo and Chicago.'),
    'corporate-galas': ('corporate-galas.html', '/corporate-galas', 'galas',
                        'Corporate Event & Gala Planning in Detroit | Miraj Events',
                        'Corporate event planning in Metro Detroit: grand openings, team events, conferences, galas and '
                        'fundraisers, planned and managed by one team.'),
    'contact': ('contact.html', '/contact', 'contact', 'Contact Miraj Events | Weddings, Corporate Events & Galas',
                'Contact Miraj Events about a wedding, corporate event, grand opening, gala or fundraiser in Metro '
                'Detroit. Send the form and we reply within hours.'),
}
# pages the relaunch retires; netlify.toml sends their addresses to /weddings
RETIRED = ['services.html', 'design.html']

BOARD_LINKS = {'HomePeople.dc.html': '/', 'WeddingsPeople.dc.html': '/weddings',
               'GalasPeople.dc.html': '/corporate-galas', 'ContactPeople.dc.html': '/contact'}

# Rules that exist only so a board draws correctly inside the canvas frame. They never go to the site.
CANVAS_ONLY = [
    'body{margin:0}',
    '/* the live hero is sized from the browser window; a mockup frame has none */',
    '.hero{min-height:740px}',
    '@media (max-width:700px){.hero{min-height:640px}}',
    '.wk li{animation:none}',
    '/* any slack between the page and its frame goes to the footer, so no strip shows under it */',
    '.mk-root{min-height:100vh;display:flex;flex-direction:column}',
    '.mk-root>footer{flex:1 0 auto}',
]

NEWTAB = ' (opens in a new tab)'

# Accessibility fixes the boards need before they are a page (found with axe, Dec 24): (page, on the board, on the site, how many)
A11Y = [
    # each door's photo repeats the link in its card and is hidden from screen readers: keep it out of the tab order too
    ('home', '<a aria-hidden="true" class="door-pic" href=', '<a aria-hidden="true" tabindex="-1" class="door-pic" href=', 3),
    # on a phone the three photos scroll sideways: the strip must be reachable from the keyboard
    ('weddings', '<div class="photo-strip has-desc reveal">',
     '<div class="photo-strip has-desc reveal" role="group" aria-label="What we specialize in" tabindex="0">', 1),
    # the link's name for screen readers has to contain the words it shows ("4.9 on Google")
    ('contact', 'aria-label="Rated 4.9 out of 5 on Google. Read our reviews (opens in a new tab)"',
     'aria-label="4.9 on Google. Read our reviews (opens in a new tab)"', 1),
    # ... read as words: a space between its parts (it is a flex row, so the spaces change nothing on screen)
    ('contact', '</span><span aria-hidden="true" class="ct6-score">4.9</span><span aria-hidden="true" class="ct6-t">',
     '</span> <span aria-hidden="true" class="ct6-score">4.9</span> <span aria-hidden="true" class="ct6-t">', 1),
]


def _read(name):
    return open(os.path.join(SRC, name), encoding='utf-8').read()


def _board(name):
    t = _read(name + '.dc.html')
    head, root = t[:t.index('<div class="mk-root')], t[t.index('<div class="mk-root'):]
    blocks = re.findall(r'<style>(.*?)</style>', head, flags=re.S)   # a board can carry more than one style block
    assert blocks and head.count('<style') == len(blocks) and '<style' not in root, name
    css = '\n'.join(blocks)
    main = root[root.index('<main id="main">') + len('<main id="main">'):root.index('</main>')]
    return css, main


def _norm(s):
    """Markup with attributes sorted and spacing collapsed, to compare a board's drawing with the live markup."""
    def tag(m):
        attrs = sorted(a.replace('=""', '') for a in re.findall(r'[\w:-]+(?:="[^"]*")?', m.group(2).replace('/', ' ')))
        return '<%s %s>' % (m.group(1), ' '.join(attrs))
    s = re.sub(r'<(\w+)([^>]*)>', tag, s)
    s = s.replace('&nbsp;', ' ').replace('\u00a0', ' ')
    return re.sub(r'\s+', ' ', re.sub(r'>\s+<', '><', s)).strip()


def _section(h, cls):
    m = re.search(r'<section\b[^>]*\bclass="%s"' % re.escape(cls), h)
    assert m, 'no <section class="%s">' % cls
    return h[m.start():h.index('</section>', m.start()) + 10]


# ------------------------------------------------------------------ photos
PHOTOS = json.loads(_read('photos.json'))    # canvas upload id -> file in /assets
IMAGES = json.loads(_read('images.json'))    # written by tools/relaunch_images.py: widths on disk; per page, sizes and first screen
# canvas upload ids that are the live site's own files (the Contact cover is the ballroom photo Services used)
SITE_FILES = {'665a59363d41cc6111dde65a58248b07': 'img-svc-md.webp'}


def _asset(blob_id):
    if blob_id in SITE_FILES:
        return SITE_FILES[blob_id]
    name = PHOTOS.get(blob_id)
    assert name, 'board uses an upload the build has no photo for: %s' % blob_id
    return name


def _srcset(name):
    widths = IMAGES['files'][name]
    full = max(widths)
    return ', '.join('/assets/%s %dw' % (name if w == full else '%s-%d.webp' % (name[:-5], w), w) for w in widths)


def _photos(h, page):
    table = IMAGES['pages'][page]

    def img(m):
        tag = m.group(0)
        b = re.search(r'src="/_blob/([0-9a-f]{32})"', tag)
        if not b:
            return tag
        name = _asset(b.group(1))
        info = table.get(name)
        assert info and name in IMAGES['files'], 'images.json has no entry for %s on %s: run tools/relaunch_images.py' % (name, page)
        tag = re.sub(r'\s(?:loading|decoding|fetchpriority|srcset|sizes)="[^"]*"', '', tag)
        src = 'src="/assets/%s"' % name
        if len(IMAGES['files'][name]) > 1:
            src += ' srcset="%s" sizes="%s"' % (_srcset(name), info['sizes'])
        src += (' fetchpriority="high"' if info.get('lead') else ' decoding="async"' if info['first_screen']
                else ' loading="lazy" decoding="async"')
        return tag.replace(b.group(0), src)
    h = re.sub(r'<img\b[^>]*>', img, h)
    assert '/_blob/' not in h
    return h


def _preload(page):
    """Start the first screen's main photo with the stylesheet instead of after it (same idea as build.py hero_preload)."""
    out = ''
    for name, info in IMAGES['pages'][page].items():
        if info.get('lead'):
            many = len(IMAGES['files'][name]) > 1
            out += '<link rel="preload" as="image" href="/assets/%s"%s fetchpriority="high">\n' % (
                name, ' imagesrcset="%s" imagesizes="%s"' % (_srcset(name), info['sizes']) if many else '')
    for name, widths in IMAGES['backgrounds'].get(page, {}).items():     # a cover set from the stylesheet
        phone, wide = min(widths) < 900, max(widths) >= 900
        if phone and not wide and _phone_file(name):     # the phone-sized file on phones (see _page_css)
            out += '<link rel="preload" as="image" href="/assets/%s" media="(max-width:520px)" fetchpriority="high">\n' % _phone_file(name)
            continue
        media = '' if phone and wide else ' media="(max-width:899px)"' if phone else ' media="(min-width:900px)"'
        out += '<link rel="preload" as="image" href="/assets/%s"%s fetchpriority="high">\n' % (name, media)
    return out


# A cover photo set from a board's stylesheet for screens under 900 px: phones get the phone-sized file.
PHONE_COVERS = {'ph-t-crew2.webp': '.ct5 .ct4-head'}


def _phone_file(name):
    """The smallest file of a cover photo that still gives a phone two pixels per CSS pixel (None: only the full size fits)."""
    widths = IMAGES['files'].get(name, [])
    fit = [w for w in widths if w >= 780 and w < max(widths)]
    return '%s-%d.webp' % (name[:-5], min(fit)) if name in PHONE_COVERS and fit else None


def _css_photos(css):
    def url(m):
        name = _asset(m.group(1))
        # a photo no page shows any more: the rule that named it is overridden further down the same stylesheet
        return '/assets/' + name if name in IMAGES['files'] or name in SITE_FILES.values() else 'data:,'
    return re.sub(r'/_blob/([0-9a-f]{32})', url, css)


# ------------------------------------------------------------------ links
def _links(h):
    h = re.sub(r'href="(\w+\.dc\.html)(#[\w-]+)?"', lambda m: 'href="%s%s"' % (BOARD_LINKS[m.group(1)], m.group(2) or ''), h)
    h = h.replace('href="https://www.mirajevent.com/', 'href="/')
    assert '.dc.html' not in h and 'mirajevent.com/' not in h.replace('admin@mirajevent.com', ''), 'a board link was not mapped'

    def tab(m):   # links that open a new tab say so to screen readers (same rule as build.py newtab, applied once)
        a = m.group(0)
        if 'opens in a new tab' in a:
            return a
        return a[:-4] + '<span class="sr-only">%s</span></a>' % NEWTAB
    return re.sub(r'<a\b[^>]*\btarget="_blank"[^>]*>.*?</a>', tab, h, flags=re.S)


# ------------------------------------------------------------------ live parts
def _short_form(main, live_form, name):
    """Home, Weddings and Corporate & Galas draw step 1 of the live two-step form. Put the live form in its place and
    keep what the board changed: the order of the event types and the colour of the buttons."""
    boards = re.findall(r'<form\b.*?</form>', main, flags=re.S)
    assert len(boards) == 1, '%s: expected one form on the board' % name
    drawn = boards[0]
    form = live_form
    sel = re.search(r'(<select id="h-type"[^>]*>)(.*?)(</select>)', drawn, flags=re.S)
    form, n = re.subn(r'(<select id="h-type"[^>]*>).*?(</select>)',
                      lambda m: m.group(1) + re.sub(r'>\s+<', '><', sel.group(2).strip()) + m.group(2), form, count=1, flags=re.S)
    assert n == 1
    if 'btn btn-gold btn-block' in drawn:
        form = form.replace('class="btn btn-block"', 'class="btn btn-gold btn-block"')
    # the board must still be step 1 of this form and nothing else; if someone redraws it, stop the build
    step1 = form[form.index('<div class="fstep" data-fstep="1">'):form.index('<div class="fstep" data-fstep="2"')]
    step1 = re.sub(r'<(?:input|select|textarea)\b[^>]*>',
                   lambda m: re.sub(r'\s(?:autocomplete="[^"]*"|required)', '', m.group(0)), step1)
    drawn1 = drawn[drawn.index('<div class="fstep"'):drawn.rindex('</form>')]
    assert _norm(step1) == _norm(drawn1), '%s: the form drawn on the board is no longer step 1 of the live form' % name
    return main.replace(drawn, form)


def _reviews(main, live_pages, name):
    """A board holds the first review only. Use the live carousel of the same kind, with all six."""
    for cls in re.findall(r'<section\b[^>]*\bclass="(rv[^"]*)"', main):
        drawn = _section(main, cls)
        live = _section(live_pages['contact.html' if ' ct' in cls else 'index.html'], cls)
        parts = re.split(r'(?=<div class="rv-slide)', live)
        assert len(parts) == 7, '%s: expected six reviews in the live carousel' % name
        tail = parts[6][parts[6].index('</div><p class="sr-only rv-status"'):]
        one = re.sub(r' aria-controls="rvt-[\w-]+"', '', parts[0] + parts[1] + tail)
        assert _norm(one) == _norm(drawn), '%s: the reviews block "%s" on the board has changed' % (name, cls)
        main = main.replace(drawn, live)
    return main


def _weekend(main, live_home):
    """The Weddings board draws the first tradition list. Put in the live picker and all five lists."""
    live = live_home[live_home.index('<div class="weekend'):]
    chips = re.search(r'<div class="chips".*?</div>', live, flags=re.S).group(0)
    lists = re.findall(r'<ol class="wk".*?</ol>', live, flags=re.S)
    assert len(lists) == 5
    drawn_chips = re.search(r'<div aria-label="Choose a tradition" class="chips".*?</div>', main, flags=re.S).group(0)
    drawn_list = re.search(r'<ol class="wk".*?</ol>', main, flags=re.S).group(0)
    assert _norm(re.sub(r' aria-controls="wk-\d"', '', chips)) == _norm(drawn_chips), 'weddings: the tradition buttons changed'
    assert _norm(lists[0]) == _norm(drawn_list), 'weddings: the first tradition list changed'
    return main.replace(drawn_chips, chips).replace(drawn_list, '\n'.join(lists))


def _contact_form(main, hidden_fields):
    """Contact is one short form (Tariq, Dec 24): what, who, email, phone, date, guests, how they heard, a note.
    Same form name and hidden fields as every inquiry form, so the lead, its Lead ID and the conversion work as before.
    It has no first step, so there is no "unfinished inquiry" save from this page."""
    drawn = re.search(r'<form aria-label="Inquiry" class="card form" id="contactForm">.*?</form>', main, flags=re.S).group(0)
    f = drawn.replace('<form aria-label="Inquiry" class="card form" id="contactForm">',
                      '<form aria-label="Inquiry" class="card form js-inquiry" id="contactForm" method="POST" '
                      'action="/thank-you" data-form="inquiry" novalidate>' + hidden_fields('inquiry'))
    f, n = re.subn(r'<button hidden(?:="")? type="button">.*?</button>', '', f, flags=re.S)   # a leftover of the two-step drawing
    assert n == 1
    f, n = re.subn(r'<button class="btn btn-block" type="button">Send inquiry</button>',
                   '<button class="btn btn-block" type="submit">Send inquiry</button>', f)
    assert n == 1
    f, n = re.subn(r'<label class="nodate">\s*<input type="checkbox"/?>', '<label class="nodate"><input type="checkbox" data-nodate>', f)
    assert n == 1
    # every field whose label carries * is required
    starred = re.findall(r'<label for="([\w-]+)">[^<]*\*</label>', f)
    assert starred == ['c-type', 'c-name', 'c-email', 'c-phone', 'c-date'], starred
    for fid in starred:
        f, n = re.subn(r'(<(?:input|select|textarea) id="%s"[^>]*?)(/?>)' % fid, r'\1 required\2', f, count=1)
        assert n == 1
    for fid, ac in (('c-name', 'name'), ('c-email', 'email'), ('c-phone', 'tel')):
        f, n = re.subn(r'(<input id="%s")' % fid, r'\1 autocomplete="%s"' % ac, f, count=1)
        assert n == 1
    names = re.findall(r'<(?:input|select|textarea) id="c-[\w-]+"[^>]*\bname="([\w-]+)"', f)
    assert names == ['celebration', 'name', 'email', 'phone', 'event_date', 'guests', 'heard', 'message'], names
    return main.replace(drawn, f)


def _strip_block(h, opening, name):
    """Remove one <div ...>...</div> that starts with `opening` (balanced)."""
    i = h.find(opening)
    assert i > -1, '%s: block not found: %s' % (name, opening[:60])
    depth, j = 0, i
    for m in re.finditer(r'<(/?)div\b', h[i:]):
        depth += -1 if m.group(1) else 1
        if depth == 0:
            j = i + m.start() + len('</div>')
            break
    assert h[j - 6:j] == '</div>'
    return h[:i] + h[j:]


# ------------------------------------------------------------------ styles
def top_level(css):
    """Split a stylesheet into its top-level comments and rules, in order."""
    out, i, n = [], 0, len(css)
    while i < n:
        if css[i].isspace():
            i += 1
        elif css.startswith('/*', i):
            j = css.index('*/', i) + 2
            out.append(css[i:j])
            i = j
        else:
            j, depth = i, 0
            while j < n:
                if css.startswith('/*', j):
                    j = css.index('*/', j) + 2
                    continue
                if css[j] == '{':
                    depth += 1
                elif css[j] == '}':
                    depth -= 1
                    if depth == 0:
                        j += 1
                        break
                j += 1
            assert depth == 0, css[i:i + 80]
            out.append(css[i:j])
            i = j
    return out


def _page_css(css, name):
    rules = top_level(css)
    for r in CANVAS_ONLY:
        assert r in rules, '%s: canvas-only rule not found: %s' % (name, r)
    rules = [r for r in rules if r not in CANVAS_ONLY]
    extra = os.path.join(SRC, name + '.extra.css')
    if os.path.exists(extra):
        rules.append(open(extra, encoding='utf-8').read().strip())
    out = '\n'.join(rules) + '\n'
    for photo, selector in PHONE_COVERS.items():
        rule = '%s{background-image:url(/_blob/%s)' % (selector, next(k for k, v in PHOTOS.items() if v == photo))
        if rule in out and _phone_file(photo):
            out += '@media (max-width:520px){%s{background-image:url(/assets/%s)}}\n' % (selector, _phone_file(photo))
    assert not re.search(r'(^|[},])\s*(body|html|\.mk-root)\s*\{', out), '%s: a page-level rule is left in the styles' % name
    return ('/* Miraj Events, %s page (relaunch, Dec 2026). Generated by tools/relaunch.py from the page\'s '
            'design board: edit the source, not this file. */\n' % name) + _css_photos(out)


def _chrome_css(home_css):
    """The menu and footer styles every page shares, for the pages that are not built from a board
    (About, Privacy, Accessibility, Thank you, 404)."""
    rules = top_level(home_css)

    def block(start, end):
        i = next(k for k, r in enumerate(rules) if r.startswith(start))
        j = next(k for k, r in enumerate(rules) if k >= i and r.strip() == end)
        return rules[i:j + 1]
    menu = block('/* ===== Menu type (Dec 24)', '@media (prefers-reduced-motion:reduce){.site-header .navlinks a{transition:none}}')
    foot = block('/* slimmer footer (Dec 24)', '.mk-root .f3-legal{margin-top:4px;padding-top:12px}')
    tag = [r for r in rules if r.startswith('.mk-root .tagline>span') or r.startswith('.mk-root .f3-tag.tagline>span')]
    assert len(tag) == 2
    return ('/* Miraj Events: menu and footer styles shared by every page (relaunch, Dec 2026). Generated by '
            'tools/relaunch.py from the Home design board. */\n' + '\n'.join(menu + foot + tag) + '\n')


# ------------------------------------------------------------------ build
def apply(g):
    out_dir = g['OUT']
    assets = os.path.join(out_dir, 'assets')
    live = {f: open(os.path.join(out_dir, f), encoding='utf-8').read() for f in ('index.html', 'contact.html')}
    live_form = re.search(r'<form id="homeForm".*?</form>', live['index.html'], flags=re.S).group(0)
    # the boards print the Google rating as text; build.py's other pages read it from tools/data/reviews.json
    assert '%.1f' % g['reviews']['rating'] == '4.9', 'the Google rating changed: update "4.9" on the four boards, then this line'

    home_css, _ = _board('home')
    open(os.path.join(assets, 'chrome.css'), 'w', encoding='utf-8').write(_chrome_css(home_css))

    written = {}
    for name, (fname, path, view, title, desc) in PAGES.items():
        css, main = _board(name)
        if name == 'home':
            # the line under "Events by Miraj Events", as Tariq left it mid-edit on the board (Dec 24)
            main = main.replace('<p class="lead">planning, or day-of coordination .</p>',
                                '<p class="lead">Planning, or day-of coordination.</p>')
        if name == 'contact':
            main = _strip_block(main, '<div class="ct4-quick">', name)   # call / text / WhatsApp buttons: hidden on the board (form only)
            main = _strip_block(main, '<div class="ct7-pics">', name)    # the three-photo cover: hidden on the board since the ballroom cover
            main = _strip_block(main, '<div style="box-sizing: border-box; display: flex; flex-direction: column; width: 120px; height: 120px;', name)  # a stray shape
            main = _contact_form(main, g['hidden_fields'])
        else:
            main = _short_form(main, live_form, name)
        for page, drawn, fixed, count in A11Y:
            if page == name:
                assert main.count(drawn) == count, '%s: accessibility fix no longer matches the board: %s' % (name, drawn[:50])
                main = main.replace(drawn, fixed)
        main = _reviews(main, live, name)
        if name == 'weddings':
            main = _weekend(main, live['index.html'])
        main = _photos(_links(main), name)
        assert 'type="button">Send' not in main

        open(os.path.join(assets, 'page-%s.css' % name), 'w', encoding='utf-8').write(_page_css(css, name))
        schema = [g['org_schema']()]
        schema.append({"@context": "https://schema.org", "@type": "WebSite", "name": "Miraj Events", "url": g['SITE'] + "/"}
                      if path == '/' else g['breadcrumbs'](path))
        top = g['a11y_markup'](g['newtab'](g['head'](title, desc, path, view, schema) + g['header']()))
        top, n = re.subn(r'(<link rel="stylesheet" href="/assets/site\.css)', lambda m: _preload(name) + m.group(1), top, count=1)
        assert n == 1
        bottom = g['a11y_markup'](g['newtab'](g['footer'](view)))
        page = top + '<main id="main">\n' + main.strip() + '\n</main>\n' + bottom
        open(os.path.join(out_dir, fname), 'w', encoding='utf-8').write(page)
        written[fname] = page

    for fname in RETIRED:
        os.remove(os.path.join(out_dir, fname))
    return written
