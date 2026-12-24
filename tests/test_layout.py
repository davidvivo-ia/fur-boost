"""
Layout, copy and loading checks for Fur Boost on phones, tablets and with enlarged text.

    NO_PROXY=localhost python3 tests/test_layout.py http://localhost:8765/

The pages are opened with bypass_csp (Playwright's string predicates are evaluated as scripts); the policy itself is tested in tests/test_shell.py.
Prints "ok name" or "FAIL name" for every check and exits non-zero when one fails.
"""
import re
import sys

from playwright.sync_api import sync_playwright

from common import finish, launch

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765/'
TABS = ['home', 'doctor', 'sponsor', 'quest', 'impact', 'about']
STACKED = ['within', 'cover-check', 'levers']
results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print(f"{'ok  ' if ok else 'FAIL'} {name}{'' if ok or not detail else f'  [{detail}]'}")


def open_page(browser, width, height, scheme='light', text=100, path='', routes=None):
    """A fresh page with the app started. `text` is the reader's font size in percent; `routes` maps a URL glob to an HTTP status."""
    page = browser.new_page(bypass_csp=True, viewport={'width': width, 'height': height}, color_scheme=scheme, has_touch=width < 700, reduced_motion='reduce')
    page.problems, page.fetched = [], []
    page.on('pageerror', lambda e: page.problems.append(str(e)))
    page.on('console', lambda m: page.problems.append(m.text) if m.type in ('error', 'warning') else None)
    page.on('request', lambda r: page.fetched.append(r.url))
    if text != 100:
        page.add_init_script(f"document.documentElement.style.fontSize = '{text}%'")
    for glob, status in (routes or {}).items():
        page.route(glob, (lambda code: lambda route: route.fulfill(status=code, body='gone'))(status))
    page.goto(URL + path)
    page.wait_for_selector('#home-kpi .stat, #load-error:not([hidden])', state='attached')
    return page


def show(page, tab):
    page.click(f'nav button[data-tab={tab}]')
    page.wait_for_selector(f'#{tab}.on')
    page.wait_for_timeout(250)   # the layout of the tab settles (fonts, charts) before it is measured


def luminance(rgb):
    channel = lambda v: v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = [channel(int(v) / 255) for v in re.findall(r'\d+', rgb)[:3]]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    high, low = sorted([luminance(a), luminance(b)], reverse=True)
    return (high + 0.05) / (low + 0.05)


IN_VIEW = """sel => { const box = document.querySelector(sel).getBoundingClientRect();
    return box.height > 0 && box.top >= document.querySelector('nav').getBoundingClientRect().bottom - 1 && box.top < innerHeight; }"""

SMALL_TARGETS = """sels => sels.flatMap(sel => [...document.querySelectorAll(sel)].filter(el => el.offsetParent).map(el => {
    const box = el.getBoundingClientRect();
    return box.height < 43.5 || box.width < 43.5 ? `${sel} ${Math.round(box.width)}x${Math.round(box.height)}` : null; }).filter(Boolean))"""

SMALL_TEXT = """root => [...document.querySelectorAll(root + ' *')].filter(el => el.offsetParent && !el.closest('svg') &&
    [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) && parseFloat(getComputedStyle(el).fontSize) < 12)
    .map(el => `${el.tagName.toLowerCase()}.${el.className} ${getComputedStyle(el).fontSize}`)"""

LONG_SENTENCES = """roots => roots.flatMap(root => [...document.querySelectorAll(`${root} p, ${root} li`)]).flatMap(el =>
    el.textContent.replace(/\\s+/g, ' ').trim().split(/(?<=[.!?])\\s+(?=[A-Z])/).filter(s => s.split(' ').length > 35))"""


def overflow_checks(browser):
    """No sideways scroll on any tab, at four widths, at the default text size and with text enlarged to 130%."""
    for width in (320, 360, 412, 768):
        for text in (100, 130):
            page = open_page(browser, width, 800, text=text)
            wide = []
            for tab in TABS:
                show(page, tab)
                if tab == 'about':   # also with every folded section open
                    page.evaluate("document.querySelectorAll('#about details').forEach(d => { d.open = true; })")
                over = page.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth')
                if over > 0:
                    wide.append(f'{tab} +{over}px')
            check(f'no sideways scroll on the six tabs at {width} px, text {text}%', not wide, ', '.join(wide))
            page.close()


def first_screen_checks(browser):
    for width, height in ((360, 780), (320, 568)):
        page = open_page(browser, width, height)
        page.wait_for_selector('#home-meet svg.portrait')
        fold = page.evaluate("""() => { const box = sel => document.querySelector(sel).getBoundingClientRect(), [a, b] = [...document.querySelectorAll('.hero .cta button')].map(el => el.getBoundingClientRect());
            return {header: box('header').height, title: box('.hero h2').bottom, demo: box('.hero-demo').bottom, banner: box('#home-meet svg.portrait').bottom,
                    sameRow: Math.abs(a.top - b.top) < 2 && a.right <= b.left, buttons: Math.max(a.bottom, b.bottom), low: Math.min(a.height, b.height)}; }""")
        check(f'{width}x{height}: headline, both buttons, the demo line and the Coco banner are above the fold',
              max(fold['title'], fold['buttons'], fold['demo'], fold['banner']) <= height, str(fold))
        check(f'{width}x{height}: the two main buttons sit side by side and are 44 px tall', fold['sameRow'] and fold['low'] >= 44, str(fold))
        check(f'{width}x{height}: the header takes at most 92 px', fold['header'] <= 92, str(fold['header']))
        page.close()


def copy_checks(browser):
    page = open_page(browser, 1366, 768)
    hero = page.inner_text('.hero')
    check('hero says what the tool does in plain words', 'See which pets may wait longest. Help them first.' in page.inner_text('.hero h2')
          and re.search(r'About \d+% of listed pets still wait after 100 days\. Fur Boost estimates each pet\'s chance and suggests what to try\.', hero) is not None, hero[:200])
    check('hero says it is a demo and names the hackathon', 'Demo with made-up animals. No real money moves.' in hero
          and 'BUILT FOR THE PETFINDER.MY AI FUR GOOD HACKATHON' in hero.upper() and 'For PetFinder.my shelters' not in hero, hero[:200])
    static = page.evaluate("['home', 'sponsor', 'quest', 'impact', 'about'].map(id => document.getElementById(id).textContent).join(' ')")
    gone = [old for old in ('A/B', 'sandboxed', 'public ledger', 'so a worse listing cannot ask for more', 'Hosting cost: $0', '0.4 MB', '0.6 MB', 'kept by your browser') if old in static]
    gone += [old for old in ('23 MB',) if old in page.evaluate("document.getElementById('about').textContent")]
    kept = ['Save each animal and record whether it was adopted, so you can see what worked for you.', 'Payments are simulated: no real money moves.',
            'not from how the listing is written', 'A boost starts with a cover photo check. A sponsor can also pay the adoption fee, charged 14 days after adoption, if the pet is not returned.',
            'Hosting cost: RM 0', 'See every gift in the ledger (kept on this device in the demo)', '0.3 MB', '0.8 MB', 'about 26 MB', "kept in the browser's cache"]
    check('claims that no longer hold are gone and their replacements are in', not gone and all(new in static for new in kept), f'still there: {gone}; missing: {[new for new in kept if new not in static]}')
    for tab in ('sponsor', 'quest', 'impact'):
        show(page, tab)
        lede = page.evaluate("""tab => { const lede = document.querySelector(`#${tab} .lede`), first = lede.querySelector('p');
            return {sentences: first.textContent.split(/(?<=[.!?])\\s+/).length, words: first.textContent.split(/\\s+/).length, summary: lede.querySelector('summary').textContent,
                    closed: !lede.querySelector('details').open, rest: lede.querySelector('details p').textContent.length}; }""", tab)
        page.click(f'#{tab} .lede summary')
        check(f'{tab}: the intro is two short sentences and "Read more" opens the rest', lede['sentences'] == 2 and lede['words'] <= 30 and lede['summary'] == 'Read more'
              and lede['closed'] and lede['rest'] > 80 and page.is_visible(f'#{tab} .lede details p'), str(lede))
    show(page, 'impact')
    long = page.evaluate(LONG_SENTENCES, ['#home', '#doctor', '#sponsor .lede', '#quest .lede', '#impact'])
    check('no sentence over 35 words in the product tabs', not long, ' | '.join(s[:60] for s in long))
    page.close()


def about_checks(browser):
    page = open_page(browser, 360, 780)
    show(page, 'about')
    page.wait_for_selector('#cover-check caption', state='attached')
    ids = page.evaluate("[...document.querySelectorAll('#about h3')].map(h => h.id)")
    links = page.evaluate("[...document.querySelectorAll('#how-contents a')].map(a => a.getAttribute('href').slice(1))")
    sections = page.evaluate("[...document.querySelectorAll('#about h3.section')].map(h => h.id)")
    check('every h3 of How it works has an id and every section has a chip in the contents list', len(ids) == 18 and all(ids) and len(set(ids)) == 18 and sections == ids[6:]
          and set(ids[6:]) <= set(links) and all(link in ids for link in links), f'{ids} {links}')
    folds = page.evaluate("[...document.querySelectorAll('#about details.fold')].map(d => d.open)")
    check('the long sections are folded on a phone', len(folds) >= 5 and not any(folds), str(folds))
    short = page.evaluate('document.body.scrollHeight / innerHeight')
    check('How it works is at most 16 screens long on a phone', short <= 16, f'{short:.1f} screens')
    page.click('#how-contents a[href="#how-levers"]')
    page.wait_for_timeout(900)
    state = page.evaluate("({open: document.querySelector('#levers').closest('details').open, focus: document.activeElement.id, hash: location.hash})")
    check('a contents chip opens its folded section, scrolls to the heading and keeps the address on the tab',
          state == {'open': True, 'focus': 'how-levers', 'hash': '#about'} and page.evaluate(IN_VIEW, '#how-levers') and page.is_visible('#levers'), str(state))
    page.click('#how-levers + .card .back a')
    page.wait_for_timeout(900)
    check('"Back to contents" returns to the contents list', page.evaluate(IN_VIEW, '#how-contents') and page.evaluate('document.activeElement.id') == 'how-contents')
    backs = page.evaluate("document.querySelectorAll('#about .back a').length")
    check('every section has a "Back to contents" link', backs == 12 == len(sections), str(backs))

    page.evaluate("document.querySelectorAll('#about details.fold').forEach(d => { d.open = true; })")
    stacked = page.evaluate("""ids => ids.map(id => { const table = document.getElementById(id), cell = table.querySelector('td:nth-child(2)');
        return {id, display: getComputedStyle(table).display, cell: getComputedStyle(cell).display, label: getComputedStyle(cell, '::before').content,
                head: table.rows[0].cells[1].textContent, fits: table.scrollWidth <= table.parentElement.clientWidth, headerHidden: table.rows[0].getBoundingClientRect().width <= 1}; })""", STACKED)
    check('the widest tables are stacked rows under 640 px, each value after its column name',
          all(t['display'] == 'block' and t['cell'] != 'table-cell' and t['label'].strip('"') == t['head'] and t['fits'] and t['headerHidden'] for t in stacked), str(stacked))
    tables = page.evaluate("""[...document.querySelectorAll('#about table[id], #impact table')].filter(t => !t.closest('.chart')).map(t => ({id: t.id || t.closest('[id]').id, caption: !!t.caption && t.caption.textContent.length > 5,
        scoped: [...t.querySelectorAll('th')].every(th => th.hasAttribute('scope')), labelled: !t.classList.contains('cards') || [...t.querySelectorAll('td')].every(td => td.dataset.label)}))""")
    bad = [t['id'] for t in tables if not (t['caption'] and t['scoped'] and t['labelled'])]
    check('every table built by How it works and Impact has a caption and a scope on its header cells', len(tables) >= 15 and not bad, f'{len(tables)} tables, bad: {bad}')
    fade = page.evaluate("""(() => { const wrap = document.querySelector('#subgroups').parentElement, image = getComputedStyle(wrap).backgroundImage;
        return {gradients: image.split('linear-gradient').length - 1, attachment: getComputedStyle(wrap).backgroundAttachment}; })()""")
    check('a scrolling table has an edge shadow on the side where more is waiting', fade['gradients'] == 4 and fade['attachment'] == 'local, local, scroll, scroll', str(fade))
    small = page.evaluate(SMALL_TEXT, '#about')
    check('no text under 12 px in How it works on a phone', not small, ', '.join(small[:6]))
    check('How it works raises no errors on a phone', not page.problems, '; '.join(page.problems)[:300])
    page.close()

    page = open_page(browser, 768, 1024)
    show(page, 'about')
    page.wait_for_selector('#within caption', state='attached')
    wide = page.evaluate("""ids => ({open: [...document.querySelectorAll('#about details.fold')].every(d => d.open), summaries: [...document.querySelectorAll('#about .fold > summary')].filter(s => s.offsetParent).length,
        tables: ids.map(id => getComputedStyle(document.getElementById(id)).display),
        scrolls: [...document.querySelectorAll('#about .scroll')].filter(w => w.scrollWidth > w.clientWidth).map(w => w.firstElementChild.id)})""", STACKED)
    check('on a tablet the long sections are open, tables stay tables and none needs a sideways scroll',
          wide == {'open': True, 'summaries': 0, 'tables': ['table'] * 3, 'scrolls': []}, str(wide))
    page.close()


def control_checks(browser):
    page = open_page(browser, 360, 780, scheme='dark')
    small = []
    for tab, selectors in [('home', ['#theme', '.toplinks a', 'nav button', '.hero .cta button', 'footer .reset button']), ('doctor', ['#examples button', '#doctor summary']),
                           ('sponsor', ['#sponsor .lede summary']), ('quest', ['#quest .lede summary']), ('impact', ['#impact summary']),
                           ('about', ['#how-contents a', '#about summary', '#about .back a'])]:
        show(page, tab)
        small += [f'{tab}: {s}' for s in page.evaluate(SMALL_TARGETS, selectors)]
    check('theme button, Video link, tabs, example chips, summaries, contents chips and Reset demo are at least 44 px', not small, ', '.join(small[:8]))
    tiny = []
    for tab in TABS:
        show(page, tab)
        tiny += page.evaluate(SMALL_TEXT, f'#{tab} .pill, #{tab} .tag, #{tab} th, #{tab} .eyebrow')
    tiny += page.evaluate("""[...document.querySelectorAll('.pill, .tag, #ladder th, #subgroups th')].filter(el => parseFloat(getComputedStyle(el).fontSize) < 12).map(el => el.className + ' ' + getComputedStyle(el).fontSize)""")
    check('pills, tags and table headers are at least 12 px', not tiny, ', '.join(tiny[:6]))
    show(page, 'doctor')
    for scheme in ('dark', 'light'):
        page.emulate_media(color_scheme=scheme)
        colours = page.evaluate("""(() => { const field = document.querySelector('#pf [name=desc]');
            return [getComputedStyle(field, '::placeholder').color, getComputedStyle(field).backgroundColor, getComputedStyle(field, '::placeholder').opacity]; })()""")
        ratio = contrast(colours[0], colours[1])
        check(f'placeholder text has a contrast of at least 4.5:1 in the {scheme} theme', ratio >= 4.5 and colours[2] == '1', f'{ratio:.2f}:1 {colours}')
    breed = page.evaluate("""(() => { const label = document.querySelector('label:has([name=Breed1])'), style = getComputedStyle(label);
        return [style.gridColumnStart, style.gridColumnEnd, getComputedStyle(document.documentElement).scrollPaddingBottom]; })()""")
    check('the breed field spans both columns on a phone and a focused field stays clear of the risk dock', breed[:2] == ['1', '-1'] and float(breed[2].rstrip('px')) >= 80, str(breed))
    show(page, 'impact')
    key = page.evaluate("""(() => { const boxes = [...document.querySelectorAll('#fun-out .range-key span')].map(s => s.getBoundingClientRect()), card = document.querySelector('#fun-out').getBoundingClientRect();
        const apart = boxes.every((a, i) => boxes.every((b, j) => i >= j || a.bottom <= b.top || b.bottom <= a.top || a.right <= b.left || b.right <= a.left));
        return {count: boxes.length, apart, inside: boxes.every(b => b.left >= card.left && b.right <= card.right), onBar: document.querySelectorAll('#fun-out .range span').length,
                text: document.querySelector('#fun-out .range-key').textContent}; })()""")
    check('the range figures of the funds calculator do not collide', key['count'] == 3 and key['apart'] and key['inside'] and key['onBar'] == 0 and 'Median: RM 485' in key['text'], str(key))
    page.close()

    page = open_page(browser, 320, 568)
    strip = lambda: page.evaluate("(() => { const nav = document.querySelector('nav'); return [nav.classList.contains('more-left'), nav.classList.contains('more-right'), getComputedStyle(nav).maskImage.includes('gradient')]; })()")
    start = strip()
    page.focus('nav button[data-tab=home]')
    page.keyboard.press('End')
    page.wait_for_timeout(700)
    end = page.evaluate("[document.activeElement.dataset.tab, document.querySelector('.tab.on').id, location.hash]")
    after = strip()
    check('End moves to the last tab', end == ['about', 'about', '#about'], str(end))
    page.keyboard.press('Home')
    page.wait_for_timeout(300)
    home = page.evaluate("[document.activeElement.dataset.tab, document.querySelector('.tab.on').id]")
    page.keyboard.press('ArrowLeft')
    wrap = page.evaluate("document.activeElement.dataset.tab")
    page.keyboard.press('ArrowRight')
    check('Home moves to the first tab and the arrow keys still wrap around', home == ['home', 'home'] and wrap == 'about' and page.evaluate("document.activeElement.dataset.tab") == 'home', f'{home} {wrap}')
    check('the tab strip fades on the side where more tabs wait', start == [False, True, True] and after == [True, False, True], f'{start} {after}')
    page.close()

    page = open_page(browser, 768, 1024)
    last = page.evaluate("(() => { const nav = document.querySelector('nav'), tab = nav.lastElementChild.getBoundingClientRect(); return [tab.right <= innerWidth, nav.scrollWidth <= nav.clientWidth, nav.className]; })()")
    # With a wider system font the six tabs do not fit; then the strip must scroll and show the fade on the right.
    check('at 768 px the last tab is in view, or the strip says more tabs wait on the right', last == [True, True, ''] or (last[1] is False and 'more-right' in last[2]), str(last))
    page.close()


def loading_checks(browser):
    page = open_page(browser, 1366, 768)
    page.wait_for_timeout(4500)   # Chrome warns about an unused preload a few seconds after the load event
    first = ['model_meta', 'longstay_trees', 'text_model', 'home_week_trees', 'home_month_trees']
    links = page.evaluate("[...document.querySelectorAll('link[rel=preload][as=fetch]')].map(l => [l.getAttribute('href'), l.crossOrigin])")
    counts = {name: sum(url.endswith(f'model/{name}.json') for url in page.fetched) for name in first}
    check('the five files of the first screen are preloaded, each fetched once, with no console warning',
          sorted(links) == sorted([f'model/{name}.json', 'anonymous'] for name in first) and set(counts.values()) == {1} and not page.problems, f'{links} {counts} {page.problems}'[:400])
    page.close()

    page = open_page(browser, 360, 780, routes={'**/model/tried.json': 404})
    state = page.evaluate("""({error: !document.querySelector('#load-error').hidden, failed: document.querySelectorAll('.screen-error').length, kpi: document.querySelectorAll('#home-kpi .stat').length,
        pets: document.querySelectorAll('#sp-list .pet').length, risk: document.querySelectorAll('#doc-out .risk').length, empty: document.querySelectorAll('#doc-out #doc-empty').length, tried: document.querySelectorAll('#tried tr').length,
        note: document.querySelector('#tried-note').textContent, ladder: document.querySelectorAll('#ladder tr').length, levers: document.querySelectorAll('#levers tr').length,
        chart: document.querySelectorAll('#cal-chart svg').length, handle: typeof window.furBoost})""")
    check('with one optional file missing (404) the app starts and only that table says so',
          state == {'error': False, 'failed': 0, 'kpi': 4, 'pets': state['pets'], 'risk': 0, 'empty': 1, 'tried': 0, 'note': 'This check could not be loaded. Reload the page to see it.',
                    'ladder': 5, 'levers': 11, 'chart': 1, 'handle': 'object'} and state['pets'] > 0, str(state))
    show(page, 'doctor')
    page.fill('[name=photos]', '3')
    page.wait_for_selector('#doc-out .risk')
    check('with one optional file missing (404) Profile Doctor still gives an estimate once the form is touched', re.fullmatch(r'\d+%', page.inner_text('#doc-out .risk').strip()) is not None, page.inner_text('#doc-out .risk'))
    page.close()

    page = open_page(browser, 360, 780, routes={'**/model/longstay_trees.json': 404})
    check('with a model file missing the page says the model could not be loaded', page.is_visible('#load-error'))
    page.close()


def main():
    with sync_playwright() as p:
        browser = launch(p)
        overflow_checks(browser)
        first_screen_checks(browser)
        copy_checks(browser)
        about_checks(browser)
        control_checks(browser)
        loading_checks(browser)
        browser.close()
    finish(results)


main()
