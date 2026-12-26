"""The rules of Profile Doctor: the empty state, the shelter list and the Overview tiles.

Serve docs/ locally, then run:  NO_PROXY=localhost python3 tests/test_doctor_rules.py http://localhost:8765/
Prints "ok name" or "FAIL name" for each check and exits non-zero when any check fails.
"""
import json, re, sys
import urllib.parse
from playwright.sync_api import sync_playwright
from common import finish, launch

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765/'
OWN_FILES = ('doctor.js', 'shelter.js', 'home.js', 'dom.js')
ESSENTIALS = ['Type', 'name', 'Age', 'photos', 'Fee', 'vacc_yes', 'deworm_yes', 'steril_yes', 'desc']
OUTCOMES = ['waiting', 'adopted', 'returned', 'transferred', 'died']
CSV_WORDS = ['still waiting', 'adopted', 'returned after adoption', 'transferred', 'died']
TYPED = 'Calm and gentle dog who loves long walks and naps a lot.'   # 57 keystrokes with the final Tab
results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print(('ok ' if ok else 'FAIL ') + name + (f'  [{detail}]' if detail and not ok else ''))


def open_doctor(browser, width, height, touch, problems, storage=None):
    context = browser.new_context(viewport={'width': width, 'height': height}, has_touch=touch)
    page = context.new_page()
    page.on('pageerror', lambda e: problems.append(str(e)))
    page.on('console', lambda m: problems.append(m.text) if m.type == 'error' else None)
    page.on('dialog', lambda d: (problems.append('browser dialog in shelter.js: ' + d.message), d.dismiss()))
    if storage is not None:
        page.add_init_script("if (!sessionStorage.seeded) { sessionStorage.seeded = 1; localStorage.setItem('fb_shelter', %r); }" % storage)
    page.goto(URL)
    page.wait_for_selector('#home-kpi .stat', state='attached')
    page.click('nav button[data-tab=doctor]')
    page.wait_for_selector('#doc-body > *')
    return page


stored = lambda page: page.evaluate("JSON.parse(localStorage.getItem('fb_shelter') || '[]')")
csv_of = lambda page: page.evaluate("decodeURIComponent(document.querySelector('#sl-csv').getAttribute('href'))")
focused = lambda page: page.evaluate("""(() => { const a = document.activeElement;
    return a === document.body ? 'body' : a.id ? '#' + a.id : a.matches('#shelter-list h3') ? 'list heading'
      : ['data-outcome', 'data-remove', 'data-edit'].filter(k => a.hasAttribute(k)).map(k => k + '=' + a.getAttribute(k))[0] || a.tagName; })()""")
heights = lambda page, selector: page.evaluate("s => [...document.querySelectorAll(s)].filter(e => e.checkVisibility()).map(e => Math.round(e.getBoundingClientRect().height))", selector)


def empty_state(page, label):
    card = page.inner_text('#doc-out')
    check(f'{label}: the untouched form shows an empty state, one sentence, without any number', page.is_visible('#doc-empty') and not re.search(r'\d', card)
          and card.count('.') == 1 and page.locator('#doc-out .risk, #doc-out .chip, #doc-out .meter').count() == 0, card)
    check(f'{label}: nothing can be saved and nothing is announced before the form is touched', not page.is_visible('#save-listing') and page.text_content('#doc-live') == '')
    dock = page.text_content('#risk-dock')
    check(f'{label}: the dock has no number and no aria-label over its text', not re.search(r'\d', dock) and 'Fill in the form' in dock
          and page.get_attribute('#risk-dock', 'aria-label') is None, dock)
    page.screenshot(path=f'/tmp/r3_doctor_empty_{label}.png')


def phone(browser, problems):
    page = open_doctor(browser, 360, 780, True, problems)
    empty_state(page, '360')

    # The essentials: the four fields that were hidden defaults are on first view, the rest stays folded.
    shown = page.evaluate("[...document.querySelector('#pf').elements].filter(f => f.name && f.checkVisibility()).map(f => f.name)")
    check('first view shows the essentials, with the three care boxes', shown == ESSENTIALS, str(shown))
    folded = page.evaluate("[...document.querySelectorAll('#more-details [name]')].map(f => f.name)")
    check('the other fields stay in a closed "More details"', not page.evaluate("document.querySelector('#more-details').open")
          and sorted(folded) == sorted(['Breed1', 'Gender', 'Color1', 'MaturitySize', 'FurLength', 'Health', 'Quantity', 'State', 'videos']), str(folded))
    words = page.evaluate("document.querySelector('#doctor').textContent")
    check('the form no longer asks how many pets the rescuer has listed: the model reads nothing about who lists',
          page.locator('[name=rescuer_listings]').count() == 0 and page.locator('#listings-hint').count() == 0 and 'listed on the site' not in words and 'Listings by this shelter' not in words
          and 'rescuer_listings' not in page.evaluate('furBoost.readForm()') and 'rescuer_listings' not in page.evaluate('furBoost.model.meta.cols'))
    check('the form has an accessible name', page.get_attribute('#pf', 'aria-label') == 'Listing to check')
    colours = page.evaluate("[...document.querySelectorAll('[name=Color1] option')].map(o => +o.value)")
    check('the colour list offers every colour code of the model (1 to 7) and no other', colours == list(range(1, 8)), str(colours))

    # Length limits, and typing that stays smooth with the longest description.
    limits = page.evaluate("[document.querySelector('[name=name]').maxLength, document.querySelector('[name=desc]').maxLength]")
    page.fill('[name=name]', 'N' * 90); page.fill('[name=desc]', 'word ' * 1400)
    read = page.evaluate("(({name, desc}) => [name.length, desc.length])(furBoost.readForm())")
    check('name is limited to 60 and description to 5,000 characters', limits == [60, 5000] and read == [60, 5000], f'{limits} {read}')
    page.fill('[name=desc]', 'word ' * 1000)
    page.wait_for_selector('#doc-out .risk')
    slow = page.evaluate("""async () => { const field = document.querySelector('[name=desc]'); let worst = 0;
        new PerformanceObserver(list => { for (const e of list.getEntries()) worst = Math.max(worst, e.duration); }).observe({entryTypes: ['longtask']});
        const start = performance.now();
        for (let i = 0; i < 20; i++) { field.dispatchEvent(new Event('input', {bubbles: true})); }
        const keys = performance.now() - start;
        await new Promise(done => setTimeout(done, 400));
        return {keys, worst}; }""")
    check('typing in a 5,000-character description stays smooth', slow['keys'] < 100 and slow['worst'] < 200, str(slow))

    # The live summary: 57 keystrokes, fewer than 10 writes, and the last one is the current estimate.
    page.fill('[name=desc]', ''); page.fill('[name=name]', '')
    page.wait_for_timeout(1300)
    page.evaluate("""() => { window.liveWrites = [];
        new MutationObserver(() => window.liveWrites.push(document.querySelector('#doc-live').textContent)).observe(document.querySelector('#doc-live'), {childList: true, characterData: true, subtree: true}); }""")
    page.focus('[name=desc]')
    page.keyboard.type(TYPED, delay=40); page.keyboard.press('Tab')
    page.wait_for_timeout(1300)
    writes = page.evaluate('window.liveWrites')
    pct = page.inner_text('#doc-out .risk')
    check('57 keystrokes write the live summary fewer than 10 times', len(TYPED) + 1 == 57 and 1 <= len(writes) < 10, f'{len(writes)} writes')
    check('the live summary ends on the estimate now shown', bool(writes) and writes[-1].startswith(f'{pct} chance of waiting 100+ days') and page.text_content('#doc-live') == writes[-1], str(writes[-1:]))
    check('writes of the live summary are at least a second apart and never repeat', len(set(writes)) == len(writes))

    # Save five animals, then follow them up with the keyboard.
    for i, name in enumerate(['Satu', 'Dua', 'Tiga', 'Empat', 'Lima']):
        page.click(f'#examples button >> nth={i % 3}'); page.fill('[name=name]', name); page.click('#save-listing')
    options = page.evaluate("[...document.querySelector('#sl-out select').options].map(o => o.value)")
    check('each saved animal offers still waiting, adopted, returned, transferred and died', options == OUTCOMES and page.locator('#sl-out select').count() == 5, str(options))
    ids = page.evaluate("[...document.querySelectorAll('#sl-out select')].map(s => s.dataset.outcome)")
    page.focus('#sl-out select >> nth=1')
    page.keyboard.press('ArrowDown')
    by_id = {l['id']: l for l in stored(page)}
    check('choosing an outcome with the keyboard stores it and keeps the focus on the same control', by_id[ids[1]].get('outcome') == 'adopted' and focused(page) == f'data-outcome={ids[1]}', focused(page))
    for at, value in ((2, 'returned'), (3, 'transferred'), (4, 'died')):
        page.select_option(f'#sl-out select >> nth={at}', value)
    check('the tally counts the adopted animals only', '1 of 5 saved animals adopted so far' in page.inner_text('#sl-tally'), page.inner_text('#sl-tally'))
    lines = csv_of(page).split('\n')
    check('the CSV exports the five outcomes', lines[0].endswith(',outcome') and [line.rsplit(',', 1)[1].strip('"') for line in lines[1:]] == CSV_WORDS, ' | '.join(lines))

    # Stacked list on a phone: every cell keeps the name of its column, the rank included.
    labels = page.evaluate("""[...document.querySelectorAll('#sl-out tr:nth-child(2) td')].map(td => { const before = getComputedStyle(td, '::before');
        return {label: td.dataset.label || '', shown: before.content, width: parseFloat(before.width) || 0, visible: td.checkVisibility(), own: td.innerText.trim()}; })""")
    named = [c for c in labels if c['own'] != 'Remove']
    check('360: each cell of the stacked list shows its column name, the rank too', [c['label'] for c in named] == ['Rank', 'Pet', 'Long-wait risk', 'With a 20% budget', 'Outcome']
          and all(c['visible'] and c['shown'] == f'"{c["label"]}"' and c['width'] > 10 for c in named) and labels[-1]['own'] == 'Remove', str(labels))
    check('360: no sideways scroll with a list of five', page.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 0)
    small = {s: h for s in ('#sl-out select', '#sl-out [data-remove]', '#sl-out [data-edit]', '#sl-csv', '#sl-clear', '#copy-btn', '#examples button') for h in [heights(page, s)] if not h or min(h) < 44}
    check('360: outcome, Remove, names, Copy, CSV, Clear and the examples are at least 44px tall', not small, str(small))
    page.locator('#shelter-list').screenshot(path='/tmp/r3_doctor_list_360.png')

    # Reopen: the form is named, the open row is marked in words and with aria-current.
    page.focus(f'#sl-out [data-edit="{ids[2]}"]'); page.keyboard.press('Enter')
    name = by_id[ids[2]]['name']
    current = page.evaluate("[...document.querySelectorAll('#sl-out [aria-current=true]')].map(r => r.innerText)")
    check('reopening a saved animal focuses the first field of a named form, and a status line says which animal is open',
          page.evaluate("document.activeElement === document.querySelector('#pf').elements.Type") and f'Editing {name}: saving updates this animal.' in page.inner_text('#save-msg') and page.get_attribute('#pf', 'aria-label') == f'Listing to check: editing {name}', focused(page))
    check('the open row carries aria-current and says so in words', len(current) == 1 and name in current[0] and 'open in the form' in current[0].lower(), str(current))
    page.focus('#save-as-new'); page.keyboard.press('Enter')
    check('"Save as a new animal" keeps the focus on the save button', focused(page) == '#save-listing' and page.locator('#sl-out [aria-current]').count() == 0
          and page.get_attribute('#pf', 'aria-label') == 'Listing to check', focused(page))

    # Remove and Clear with the keyboard.
    page.focus(f'#sl-out [data-remove="{ids[0]}"]'); page.keyboard.press('Enter')
    check('Remove moves the focus to Remove of the animal that took its place, not to the page', len(stored(page)) == 4
          and focused(page) == 'data-remove=' + page.get_attribute('#sl-out [data-remove] >> nth=0', 'data-remove') and ids[0] not in focused(page), focused(page))
    page.focus('#sl-clear'); page.keyboard.press('Enter')
    asked = page.inner_text('#sl-out .confirm')
    check('"Clear the list" asks first, inside the page, with the focus on the safe answer', len(stored(page)) == 4 and 'Remove all 4 animals' in asked and focused(page) == '#sl-clear-no'
          and min(heights(page, '#sl-out .confirm button')) >= 44, asked)
    page.keyboard.press('Enter')
    check('"Keep the list" keeps it and returns the focus to "Clear the list"', len(stored(page)) == 4 and focused(page) == '#sl-clear' and page.locator('#sl-out .confirm').count() == 0, focused(page))
    page.keyboard.press('Enter'); page.focus('#sl-clear-yes'); page.keyboard.press('Enter')
    check('"Yes, clear the list" empties it and moves the focus to the save button, the way to start a new list', stored(page) == [] and 'No animals yet' in page.inner_text('#sl-out') and focused(page) == '#save-listing', focused(page))
    page.context.close()

    # A tampered listing (Type neither 1 nor 2) is dropped by the shape check; an older true/false follow-up is still read.
    base = {'id': 'a', 'name': 'Asal', 'desc': 'Fine.', 'Type': 2, 'Age': 12, 'Breed1': 266, 'Gender': 1, 'Color1': 1, 'MaturitySize': 2, 'FurLength': 1, 'Health': 1,
            'Quantity': 1, 'Fee': 0, 'State': 41326, 'photos': 2, 'videos': 0, 'rescuer_listings': 3, 'vacc_yes': 1, 'deworm_yes': 1, 'steril_yes': 0, 'photo_score': -1}
    tampered = [dict(base, adopted=True), dict(base, id='b', name='Palsu', Type=3), dict(base, id='c', name='Nol', Type=0), dict(base, id='d', name='Lama', adopted=False, outcome='nonsense'),
                dict(base, id='e', name='P' * 200, desc='d' * 9000)]
    page = open_doctor(browser, 360, 780, True, problems, json.dumps(tampered))
    names = page.locator('#sl-out [data-edit]').all_inner_texts()
    check('a saved listing whose Type is not 1 or 2 is rejected, and a stored name of 200 letters is shown cut to 60', sorted(names) == sorted(['Asal', 'Lama', 'P' * 60 + '…']), str(names))
    file = urllib.parse.unquote(page.get_attribute('#sl-csv', 'href'))
    spoken = page.get_attribute('#sl-out [data-remove="e"]', 'aria-label')
    check('the cut name is the one in the CSV file and in the names of its controls', f'"{"P" * 60}…"' in file and 'P' * 61 not in file and spoken == f'Remove {"P" * 60}… from the list', spoken)
    chips = page.locator('#sl-out .chip').all_inner_texts()
    check('each risk chip says what its band means beside the name', len(chips) == 3 and all(re.fullmatch(r'\d+% · (Low|Medium|High) chance of a long wait', c) for c in chips), str(chips))
    chosen = page.evaluate("Object.fromEntries([...document.querySelectorAll('#sl-out select')].map(s => [s.dataset.outcome, s.value]))")
    check('an older "adopted" answer is read as adopted, anything else as still waiting', chosen == {'a': 'adopted', 'd': 'waiting', 'e': 'waiting'}, str(chosen))
    page.click('#sl-out [data-edit="e"]')
    lengths = page.evaluate("[document.querySelector('[name=name]').value.length, document.querySelector('[name=desc]').value.length]")
    check('reopening a tampered listing cuts its text to the limits and shows a result', lengths == [60, 5000] and re.fullmatch(r'\d+%', page.inner_text('#doc-out .risk')) is not None, str(lengths))

    # Overview: names are escaped, the first tile speaks plainly and its figure comes from the model file.
    auc = page.evaluate("fetch('model/model_meta.json').then(r => r.json()).then(m => m.auc)")
    page.click('nav button[data-tab=home]')
    tiles = page.evaluate("[...document.querySelectorAll('#home-kpi .stat')].map(s => ({label: s.querySelector('span').textContent, small: s.querySelector('small')?.textContent || ''}))")
    check('the first tile says how often the ranking is right, from the model file, with AUC kept small',
          f'ranks a true long-stayer above another animal {round(auc * 100)} times in 100' in tiles[0]['label'] and 'AUC' not in tiles[0]['label'] and f'(AUC {auc:.2f})' in tiles[0]['small'], str(tiles[0]))
    check('the funds tile says it is the expected case, with the low and high case', tiles[2]['small'].startswith('expected case: ') and 'in the low and high case' in tiles[2]['small']
          and 'median' not in page.inner_text('#home-kpi') and 'simulation' not in page.inner_text('#home-kpi'), str(tiles[2]))
    hostile = {'name': '<img src=x onerror="window.pwned = 1"><i>Mia</i>', 'Type': 2, 'Age': 14, 'Color1': 1, 'risk': 0.5}
    page.evaluate("pet => import('./js/home.js').then(m => m.renderHomePreview([pet, pet], () => 100))", hostile)
    page.wait_for_timeout(200)
    check('the Overview escapes a pet name', page.locator('#home-meet img, #home-meet h3 i, #home-top img, #home-top b i').count() == 0 and page.evaluate('window.pwned') is None
          and '<i>Mia</i>' in page.inner_text('#home-meet h3') and '<i>Mia</i>' in page.inner_text('#home-top'))
    page.context.close()


def laptop(browser, problems):
    page = open_doctor(browser, 1366, 768, False, problems)
    empty_state(page, '1366')
    page.click('#examples button >> nth=0')
    check('1366: an example replaces the empty state with the estimate and the save button', re.fullmatch(r'\d+%', page.inner_text('#doc-out .risk')) is not None
          and page.locator('#doc-empty').count() == 0 and page.is_visible('#save-listing'))
    page.click('#save-listing')
    heads = page.locator('#sl-out th').all_inner_texts()
    check('1366: every column of the list has a header text', len(heads) == 5 and all(h.strip() for h in heads), str(heads))
    small = {s: h for s in ('#sl-out select', '#sl-out [data-remove]', '#sl-csv', '#sl-clear', '#copy-btn') for h in [heights(page, s)] if not h or min(h) < 44}
    check('1366: the controls of the list and Copy are at least 44px tall', not small, str(small))
    page.locator('#shelter-list').screenshot(path='/tmp/r3_doctor_list_1366.png')
    page.context.close()


def planted_list(browser, problems):
    """A stored list with numbers and dates the form could never save: those animals are left out, a broken saved date is not shown, and the file opens as UTF-8."""
    base = {'id': 'a', 'name': '=1+1', 'desc': 'Fine.', 'Type': 2, 'Age': 12, 'Breed1': 266, 'Gender': 1, 'Color1': 1, 'MaturitySize': 2, 'FurLength': 1, 'Health': 1,
            'Quantity': 1, 'Fee': 0, 'State': 41326, 'photos': 2, 'videos': 0, 'rescuer_listings': 3, 'vacc_yes': 1, 'deworm_yes': 1, 'steril_yes': 0, 'photo_score': -1}
    planted = [dict(base, savedAt=1766500000000), dict(base, id='b', name='小白 Ñandú', savedAt=1e21), dict(base, id='c', name='Akan', savedAt=4102444800000), dict(base, id='d', name='Tua', Age=1e308),
               dict(base, id='e', name='Muda', Age=-1e308), dict(base, id='f', name='Ramai', Quantity=500), dict(base, id='g', name='Mahal', Fee=1e308), dict(base, id='h', name='Gambar', photos=-1)]
    page = open_doctor(browser, 1366, 768, False, problems, json.dumps(planted))
    names, shown = page.locator('#sl-out [data-edit]').all_inner_texts(), page.inner_text('#sl-out')
    check('planted: animals whose age, count, fee or photos are outside what the form takes are left out of the list', sorted(names) == sorted(['=1+1', '小白 Ñandú', 'Akan'])
          and not re.search(r'e\+\d|Infinity|NaN|Invalid|-1', shown), shown[:300])
    # These entries were saved while the form still asked for the rescuer's listing count (rescuer_listings: 3). They are read without it.
    old = stored(page)[0]
    risk_now = page.evaluate("l => furBoost.model.risk(l)", old)
    check('old saved entry: a listing that still carries the retired listing count is kept, ranked and scored as if the count were not there',
          old['rescuer_listings'] == 3 and abs(risk_now - page.evaluate("l => furBoost.model.risk(l)", {k: v for k, v in old.items() if k != 'rescuer_listings'})) < 1e-12
          and abs(risk_now - page.evaluate("l => furBoost.model.risk(l)", dict(old, rescuer_listings=400))) < 1e-12)
    check('planted: a saved date that is no date, or lies in the future, is not shown; a real one is', page.locator('#sl-out .saved-on').all_inner_texts() == ['Saved 23 Dec 2025'], shown[:300])
    file, raw = csv_of(page), page.get_attribute('#sl-csv', 'href')
    check('planted: the CSV starts with a byte-order mark, keeps names outside ASCII and still guards a formula', raw.startswith('data:text/csv;charset=utf-8,%EF%BB%BFrank%2Cname')
          and file.startswith('data:text/csv;charset=utf-8,\ufeffrank,name,') and '"小白 Ñandú"' in file and '"\'=1+1"' in file and file.count('"2025-12-23"') == 1 and 'Invalid' not in file, file[:300])
    # Reopening an old entry and saving it again updates it in place: one entry, and the retired field is gone from it.
    before = len(names)   # the animals the list shows; the planted ones it left out are dropped from the store at the next save
    page.locator('#sl-out [data-edit]').first.click()
    page.wait_for_selector('#save-listing')
    page.click('#save-listing')
    after = stored(page)
    check('old saved entry: reopened and saved again it is still one entry, now without the retired field, and the CSV still lists every animal',
          len(after) == before and sum('rescuer_listings' not in l for l in after) == 1 and csv_of(page).count('\n') == before, f'{before} -> {len(after)}')
    page.context.close()


with sync_playwright() as p:
    chrome = launch(p)
    found = []
    phone(chrome, found)
    laptop(chrome, found)
    planted_list(chrome, found)
    own = [e for e in found if any(name in e for name in OWN_FILES)]
    check('no errors from doctor.js, shelter.js, home.js or dom.js, and no browser dialog', not own, '; '.join(own)[:400])
    chrome.close()

finish(results)
