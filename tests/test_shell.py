"""
The shell of the site: the honest headline and fairness tables against docs/model/headline.json, the Content-Security-Policy
across every flow, the privacy wording, labels on stacked tables and the phone layout of "How it works".

    NO_PROXY=localhost python3 tests/test_shell.py http://localhost:8765/

No page here is opened with bypass_csp: this is the file that tests the policy as visitors get it.

Prints "ok name" or "FAIL name" for every check and exits non-zero when one fails.
"""
import glob
import json
import os
import re
import sys
import urllib.request

from playwright.sync_api import sync_playwright

from common import finish, launch

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765/'
PHOTOS = sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures', '*.jpg')))
TABS = ['home', 'doctor', 'sponsor', 'quest', 'impact', 'about']
# Reports every violation the browser raises, including those of scripts, styles and images that were blocked.
WATCH = "window.cspViolations = []; document.addEventListener('securitypolicyviolation', e => cspViolations.push(`${e.effectiveDirective}: ${e.blockedURI} in ${e.sourceFile.split('/').pop()}`));"
results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print(f"{'ok  ' if ok else 'FAIL'} {name}{'' if ok or not detail else f'  [{str(detail)[:400]}]'}")


def open_page(browser, width=1280, height=900, theme=None, missing=None, **context):
    """A fresh visit that records script errors, console messages, CSP violations and every request."""
    page = browser.new_context(viewport={'width': width, 'height': height}, has_touch=width < 700, reduced_motion='reduce',
                               color_scheme=theme or 'light', accept_downloads=True, **context).new_page()
    page.errors, page.console, page.requests = [], [], []
    page.on('pageerror', lambda e: page.errors.append(str(e)))
    page.on('console', lambda m: page.console.append(m.text))
    page.on('request', lambda r: page.requests.append(r.url))
    page.add_init_script(WATCH)
    if missing:
        page.route(f'**/model/{missing}.json', lambda route: route.fulfill(status=404, body='gone'))
    page.goto(URL)
    page.wait_for_selector('#home-kpi .stat', state='attached')
    return page


def show(page, tab):
    page.click(f'nav button[data-tab={tab}]')
    page.wait_for_selector(f'#{tab}.on')


def violations(page):
    """CSP violations seen by the page itself and those the browser wrote to the console."""
    return page.evaluate('cspViolations') + [m for m in page.console if 'Content Security Policy' in m or 'Content-Security-Policy' in m]


def rows_of(page, table):
    return page.eval_on_selector_all(f'#{table} tr', 'rows => rows.map(row => [...row.cells].map(cell => cell.textContent))')


with urllib.request.urlopen(URL + 'model/headline.json') as response:
    head = json.load(response)
with urllib.request.urlopen(URL) as response:
    html = response.read().decode()

auc = lambda v: f'{v:.3f}'
times = lambda v: f'{v:.2f}×'
pct = lambda v: f'{int(v * 100 + 0.5)}%'
between = lambda m, f: f"{f(m['value'])} ({f(m['ci95'][0])} to {f(m['ci95'][1])})"
count = lambda n: f'{n:,}'

with sync_playwright() as p:
    browser = launch(p)

    # The headline table and its note.
    page = open_page(browser)
    show(page, 'about')
    page.wait_for_selector('#fair caption', state='attached')
    rows, note = rows_of(page, 'headline'), page.text_content('#headline-note')
    cv, lock = head['cross_validated'], head['locked']
    tested = lambda r: [between(r['auc'], auc), between(r['same_shelter_auc'], auc), between(r['brier'], auc), between(r['reach20_x'], times)]
    check('headline: the cross-validated row equals the file, with its intervals',
          rows[2][0] == '5-fold, linked rescuers kept together' and rows[2][1:5] == tested(cv), rows[2])
    check('headline: the locked-rescuers row equals the file, with its intervals',
          rows[3][0] == 'One rescuer in five set aside before the final figures' and rows[3][1:5] == tested(lock), rows[3])
    simpler = head['baselines'][:-1]
    expected = [[b['model'], auc(b['auc']), auc(b['same_shelter_auc']), auc(b['brier']), times(b['reach20_x']),
                 between(b['app_minus_this_auc'], auc) if 'app_minus_this_auc' in b else 'cannot rank'] for b in simpler]
    check('headline: one row per simpler model with the figures and the gap of the file', rows[5:5 + len(expected)] == expected, rows[5:5 + len(expected)])
    check('headline: the paired comparison with the one-hot logistic regression on the rescuers set aside says which gaps include zero',
          rows[-1][0] == 'On the rescuers set aside' and 'Clear of zero: AUC' in rows[-1][5] and 'Interval includes zero' in rows[-1][5], rows[-1])
    names = ' | '.join(row[0] for row in rows[5:5 + len(expected)])
    check('headline: base rate, age alone, rescuer count alone, logistic regression and LightGBM on the form are all there',
          all(word in names for word in ('Base rate', 'Age alone', 'Rescuer listing count alone', 'Logistic regression', 'LightGBM on the 29 form inputs')), names)
    check('headline: sits in its own section before the ladder',
          page.evaluate("document.querySelector('#headline').compareDocumentPosition(document.querySelector('#ladder')) & Node.DOCUMENT_POSITION_FOLLOWING") != 0
          and page.is_visible('#how-headline') and page.locator('#how-contents a[href="#how-headline"]').count() == 1)
    logistic = next(b for b in head['baselines'] if 'one-hot' in b['model'])
    check('note: says the model is weaker on the locked rescuers, with the numbers of the file',
          f"On the locked rescuers the model is weaker: AUC {auc(lock['auc']['value'])} (95% interval {auc(lock['auc']['ci95'][0])} to {auc(lock['auc']['ci95'][1])}) against {auc(cv['auc']['value'])} cross-validated" in note
          and f"same-shelter AUC {between(lock['same_shelter_auc'], auc)} against {auc(cv['same_shelter_auc']['value'])}" in note, note)
    check('note: says why the same-shelter figure is uncertain',
          f"uncertain because only {lock['shelters_10plus']} shelters of 10+ listings" in note and lock['shelters_10plus'] == 37, note)
    check('note: a plain logistic regression gets most of the way, with the gap and its interval',
          f"A plain logistic regression on the 29 form inputs gets most of the way: AUC {auc(logistic['auc'])}, so the app model adds {between(logistic['app_minus_this_auc'], auc)}" in note, note)
    first = head['published_check']['model_meta_json']
    old, hidden = head['cv_rescuer_folds_as_first_published'], next(b for b in head['baselines'] if 'photo hidden' in b['model'])
    check('note: the first published figures are named as such, with why they were replaced, and the lock is a check, not a pre-registration',
          f"The first published run gave AUC {auc(first['auc'])}, same-shelter AUC {auc(first['same_shelter_auc'])} and a reach of {times(first['reach20_x'])}. Its folds were grouped by rescuer only, "
          f"so {count(old['listings_in_linked_groups_that_straddle_folds'])} listings sat in {old['linked_groups_that_straddle_folds']} groups of linked accounts that fell on both sides of a fold, and it set no seed." in note
          and auc(first['auc']) == '0.784' and 'not a pre-registration' in note
          and page.text_content('#auc') == auc(cv['auc']['value']) == '0.779' and page.text_content('#auc-np') == auc(hidden['auc']), note)

    # The fairness table and its note.
    rows, note, fair = rows_of(page, 'fair'), page.text_content('#fair-note'), head['fairness']
    states = dict(page.eval_on_selector_all('select[name=State] option', 'options => options.map(o => [`State ${o.value}`, o.textContent])'))
    reached = lambda g, key: f"{pct(g[key])} ({pct(g[key + '_ci95'][0])} to {pct(g[key + '_ci95'][1])})"
    expected = [[states.get(g['group'], g['group']), reached(g, 'reached_one_budget'), reached(g, 'reached_inside_shelter'),
                 f"{count(g['long_stayers'])} ({count(g['long_stayers_in_shelters_10plus'])})"] for g in fair['subgroups']]
    check('fairness: one row per subgroup of the file with both shares and their intervals', [row for row in rows[2:] if len(row) == 4] == expected, rows[2:6])
    check('fairness: the first row is all listings', rows[1][:3] == ['All listings', pct(fair['overall']['reached_one_budget']), pct(fair['overall']['reached_inside_shelter'])]
          and rows[1][3].startswith(count(head['target']['class_4_listings'])), rows[1])
    group = lambda name: pct(next(g for g in fair['subgroups'] if g['group'].startswith(name))['reached_one_budget'])
    check('fairness: the note names who is under-served and why it matters',
          f"under-serves animals under 3 months ({group('Under 3 months')} reached, against {pct(fair['overall']['reached_one_budget'])} overall), cats ({group('Cats')}, dogs {group('Dogs')}) "
          f"and non-mixed breeds ({group('Not mixed')}, mixed {group('Mixed breed')})" in note and 'would pass over most of their long-stayers' in note, note)
    overall, flagged = head['calibration']['overall'], [c for c in head['calibration']['subgroups'] if c['flag']]
    # The file decides how many subgroups are flagged (one, "age 1 to 2 years", when this was written; three after the next rerun of train/headline.py).
    slope = lambda c: f"{c['slope']:.2f} ({c['slope_ci95'][0]:.2f} to {c['slope_ci95'][1]:.2f})"
    marker = '; flagged for a slope outside 0.85 to 1.15: '
    listed = note.split(marker)[1].rstrip('.').split('; ') if marker in note else []
    check('fairness: the note gives the calibration slope overall and for every flagged subgroup of the file, in its order, and no other',
          f"Calibration slope (1 is ideal): {slope(overall)} overall" in note and note.count(marker) == (1 if flagged else 0) and (bool(flagged) or 'overall; no subgroup is flagged.' in note)
          and len(listed) == len(flagged) and all(re.sub(r' \(breed1 = \d+\)', '', c['group'].lower()) in entry and 'state state' not in entry and 'breed mixed breed' not in entry and entry.endswith(
              f"{slope(c)}{'' if c['slope_interval_excludes_1'] else ', an interval that still includes 1'}") for entry, c in zip(listed, flagged))
          and all(not c['flag'] or abs(c['slope'] - 1) > 0.15 for c in head['calibration']['subgroups'])
          and (not any(c['group'] == '1 to 2 years' for c in flagged) or f"age 1 to 2 years, {slope(next(c for c in flagged if c['group'] == '1 to 2 years'))}" in note), note[-500:])
    tables = page.evaluate("""['headline', 'fair'].map(id => { const t = document.getElementById(id);
        return t.caption.textContent.length > 20 && [...t.querySelectorAll('th')].every(th => th.scope) && [...t.querySelectorAll('td')].every(td => td.dataset.label); })""")
    check('both tables have a caption, a scope on every header cell and a label on every cell', tables == [True, True], tables)
    chart = page.evaluate("""['#cal-chart', '#imp-chart'].map(id => { const t = document.querySelector(`${id} table`);
        return !!t.caption && t.caption.textContent.length > 20 && [...t.querySelectorAll('th')].every(th => th.scope === 'col'); })""")
    check('the tables under both charts have a caption and scoped headers', chart == [True, True], chart)
    check('no script error on How it works', not page.errors, page.errors)

    # Wording and markup of the page itself.
    private = page.text_content('#how-private').replace('\n', ' ') + page.evaluate("document.querySelector('#how-private').parentElement.textContent")
    check('privacy: the card says what stays in the browser and what Copy and Share do',
          'Nothing you type or upload is sent anywhere. Saved listings, demo gifts and Paw Quest activity stay in this browser until you press Reset demo; '
          'Copy and Share hand text to your clipboard or the app you choose.' in private and 'No app server: static files only.' in private, private)
    check('privacy: the header says who the tool is for and where it runs, and the old claims are gone',
          page.text_content('.tagline') == 'Free tool for shelters and sponsors. Runs in your browser.' and 'leaves the page' not in html and 'No server, no tracking' not in html)
    sponsor, quest = page.text_content('#sponsor .lede'), page.text_content('#quest .lede')
    check('sponsor intro: when the fee is charged and where unspent money goes',
          'charged 14 days after adoption, if the pet is not returned' in sponsor and 'charged only after the pet is adopted' not in sponsor
          and "unspent money moves to the next animal, up to that animal's goal, or to the shelter's care fund, as the sponsor chose" in sponsor, sponsor)
    first = page.text_content('#quest .lede p')
    check('Paw Quest intro: the first sentence lists the five tasks and promises no three layers',
          all(task in first for task in ('share a listing', 'write a fuller description', 'offer to foster', 'sign up for a photo day', 'choose a cover'))
          and 'Three layers' not in quest and 'behaviour check' not in quest, first)
    live = page.evaluate("""['sl', 'ph'].map(k => { const out = document.getElementById(`${k}-out`), status = document.getElementById(`${k}-status`);
        return !out.hasAttribute('aria-live') && status.getAttribute('role') === 'status' && status.parentElement === out.parentElement && status.classList.contains('sr'); })""")
    check('the shelter list and the photo picker are no live regions and each has a hidden status line beside it', live == [True, True], live)
    summaries = page.eval_on_selector_all('#about details.fold > summary', 'all => all.map(s => s.textContent)')
    check('every folded section has its own summary name', len(summaries) >= 7 and len(set(summaries)) == len(summaries) and 'Table and notes' not in summaries, summaries)
    rels = page.eval_on_selector_all('a[href^="http"]', "links => links.filter(a => new URL(a.href).origin !== location.origin).map(a => a.rel)")
    check('every external link has rel="noopener noreferrer"', len(rels) >= 8 and all(rel == 'noopener noreferrer' for rel in rels), rels)
    policy = page.evaluate("(m => m && m.httpEquiv === 'Content-Security-Policy' && m === document.querySelector('meta') ? m.content : '')(document.head.firstElementChild)")
    check('the Content-Security-Policy is the first meta of the head, with no inline script allowed',
          policy.startswith("default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self';") and "base-uri 'none'" in policy and "form-action 'none'" in policy
          and all(f"{directive} 'none'" in policy.split('; ') for directive in ('script-src-attr', 'object-src', 'worker-src', 'frame-src'))
          and "'unsafe-inline'" not in policy.split('script-src')[1].split(';')[0] and not re.search(r'<script(?![^>]*\bsrc=)', html), policy)
    page.context.close()

    # Zero CSP violations: every tab, both themes, a saved theme, the photo model, the CSV, Copy and Share.
    for theme in ('light', 'dark'):
        page = open_page(browser, theme=theme, permissions=['clipboard-read', 'clipboard-write'])
        for tab in TABS:
            show(page, tab)
            page.wait_for_timeout(150)
        page.click('#theme')
        chosen = page.evaluate('document.documentElement.dataset.theme')
        page.reload()
        page.wait_for_selector('#home-kpi .stat', state='attached')
        early = page.evaluate("({theme: document.documentElement.dataset.theme, first: document.head.querySelector('script, link[rel=stylesheet]').getAttribute('src')})")
        check(f'{theme}: the saved theme is applied by a script that runs before the style sheets', early == {'theme': chosen, 'first': 'js/theme.js'} and chosen != theme, early)
        show(page, 'doctor')
        page.click('#examples button >> nth=0')
        page.click('#save-listing')
        with page.expect_download() as download:
            page.click('#sl-csv')
        with open(download.value.path(), encoding='utf-8') as f:
            csv = f.read()
        check(f'{theme}: the CSV of the shelter list downloads under the policy', download.value.suggested_filename.endswith('.csv') and csv.count('\n') >= 1 and 'Unnamed dog' in csv, csv[:120])
        page.click('#copy-btn')
        page.wait_for_function("() => document.querySelector('#copy-msg').textContent !== ''")
        check(f'{theme}: Copy reaches the clipboard under the policy', page.evaluate('navigator.clipboard.readText()') == page.input_value('#copy-text'), page.inner_text('#copy-msg'))
        if theme == 'light':
            page.set_input_files('#ph-in', PHOTOS)
            page.wait_for_selector('#ph-out .ph', timeout=120000)
            scored = page.inner_text('#ph-out')
            check('photos: the model downloads, compiles and scores under the policy, and is kept in Cache storage',
                  len(PHOTOS) == 3 and page.locator('#ph-out .ph').count() == len(PHOTOS) and 'Lead with this one' in scored and page.evaluate('caches.keys().then(keys => keys.length)') >= 1
                  and page.evaluate("[...document.querySelectorAll('#ph-out img')].every(img => img.src.startsWith('blob:') && img.naturalWidth > 0)"), scored[:200])
        show(page, 'quest')
        page.wait_for_selector('[data-mission=share]')
        page.click('[data-mission=share]')
        page.wait_for_timeout(600)
        shared = page.evaluate('navigator.clipboard.readText()')
        check(f'{theme}: Share hands its message and link to the clipboard under the policy', shared.strip() == page.inner_text('#q-share-text').strip() and URL in shared, shared)
        show(page, 'sponsor')
        page.click('#sp-list .pet button >> nth=0')
        page.wait_for_selector('#modal .dialog')
        page.keyboard.press('Escape')
        for tab in TABS:
            show(page, tab)
        page.wait_for_timeout(300)
        # The vendored runtime (protobuf.js inside vendor/ort.min.js) probes for Node's require with eval inside a try block.
        # The policy blocks the probe, the runtime carries on, and nothing else on the site may be blocked.
        probe = 'script-src: eval in ort.min.js'
        found = [v for v in violations(page) if v != probe and "'unsafe-eval'" not in v]
        if theme == 'light':
            probes = page.evaluate('cspViolations').count(probe)
            check('photos: the only thing the policy blocks is the runtime\'s optional eval probe, which it survives', probes <= 2, probes)
        check(f'{theme}: zero CSP violations over six tabs, the theme switch, the CSV, Copy, Share{", photo scoring" if theme == "light" else ""} and a dialog', not found, found)
        check(f'{theme}: no script error and no failed section', not page.errors and page.locator('.screen-error').count() == 0 and page.is_hidden('#load-error'), page.errors)
        outside = sorted({url for url in page.requests if not url.startswith((URL, 'blob:', 'data:'))})
        check(f'{theme}: no request leaves this site', not outside and len(page.requests) > 30, outside)
        page.context.close()

    # Phones: stacked tables keep their column names for assistive technology, and How it works fits.
    page = open_page(browser, 360, 740)
    show(page, 'doctor')
    for i in (0, 1):
        page.click(f'#examples button >> nth={i}')
        page.click('#save-listing')
    page.wait_for_function("() => document.querySelectorAll('#sl-out td[data-label]').length > 0")
    stack = page.evaluate("""() => { const table = document.querySelector('#sl-out table.stack'), heads = [...table.rows[0].cells].map(th => th.textContent.trim());
        const cells = [...table.querySelectorAll('td')].filter(td => heads[td.cellIndex]);
        return {cells: cells.length, labelled: cells.every(td => td.dataset.label === heads[td.cellIndex] && (getComputedStyle(td, '::before').content.includes(td.dataset.label) || td.querySelector('button').textContent.trim().length > 2)),
                header: getComputedStyle(table.rows[0]).display !== 'none' && getComputedStyle(table.rows[0].cells[0]).display !== 'none', headerWidth: table.rows[0].getBoundingClientRect().width,
                over: document.documentElement.scrollWidth - innerWidth}; }""")
    check('360 px: every cell of the stacked shelter list carries its column name and the header row stays in the accessibility tree',
          stack['cells'] >= 6 and stack['labelled'] and stack['header'] and stack['headerWidth'] <= 1 and stack['over'] <= 0, stack)
    tree = page.locator('#sl-out table').aria_snapshot()
    check('360 px: the accessibility tree of the shelter list has the header row and names the column in every row',
          'columnheader "Long-wait risk"' in tree and tree.count('Long-wait risk') >= 3 and tree.count('Pet') >= 3, tree[:300])
    show(page, 'about')
    page.wait_for_selector('#fair caption', state='attached')
    page.eval_on_selector_all('#about details.fold', 'folds => folds.forEach(fold => { fold.open = true; })')
    cards = page.evaluate("""['headline', 'fair'].map(id => { const t = document.getElementById(id), cells = [...t.querySelectorAll('td')];
        return cells.every(td => getComputedStyle(td).display !== 'table-cell' && td.dataset.label && (td.cellIndex === 0 || getComputedStyle(td, '::before').content.includes(td.dataset.label.slice(0, 12))))
            && t.rows[0].getBoundingClientRect().width <= 1 && t.scrollWidth <= t.parentElement.clientWidth; })""")
    check('360 px: the headline and fairness tables stack with a visible label on every value', cards == [True, True], cards)
    page.context.close()
    for width in (320, 360):
        page = open_page(browser, width, 740)
        show(page, 'about')
        page.wait_for_selector('#fair caption', state='attached')
        page.eval_on_selector_all('#about details.fold', 'folds => folds.forEach(fold => { fold.open = true; })')
        over = page.evaluate("""() => ({page: document.documentElement.scrollWidth - innerWidth,
            wide: [...document.querySelectorAll('#about *')].filter(el => el.getBoundingClientRect().right > innerWidth + 1 && !el.closest('.scroll, .sr, svg') && !el.matches('.sr')).map(el => el.id || el.tagName).slice(0, 5),
            regions: [...document.querySelectorAll('#about .scroll')].filter(box => box.querySelector('table.cards') && box.scrollWidth > box.clientWidth).map(box => box.querySelector('table').id)})""")
        check(f'{width} px: nothing on How it works overflows sideways', over == {'page': 0, 'wide': [], 'regions': []} or (over['page'] <= 0 and not over['wide'] and not over['regions']), over)
        page.context.close()

    # The file behind the two tables is missing.
    page = open_page(browser, missing='headline')
    show(page, 'about')
    page.wait_for_selector('#ladder caption', state='attached')
    check('headline.json missing: the note says so and both tables stay empty',
          'could not be loaded' in page.text_content('#headline-note') and page.locator('#headline tr').count() == 0 and page.locator('#fair tr').count() == 0)
    check('headline.json missing: the app starts and every other part fills',
          page.is_hidden('#load-error') and page.locator('.screen-error').count() == 0 and not page.errors and page.locator('#ladder tr').count() == 5
          and page.locator('#levers tr').count() > 1 and page.locator('#home-kpi .stat').count() == 4 and page.text_content('#auc') == '0.784 (first published run)'
          and page.text_content('#home-kpi').lower().count('first published run') == 2, page.errors)
    page.context.close()
    browser.close()

finish(results)
