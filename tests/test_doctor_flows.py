"""Flows of Profile Doctor, the shelter list, the Overview tiles and the shared helpers in dom.js.

Serve docs/ locally, then run:  NO_PROXY=localhost python3 tests/test_doctor_flows.py http://localhost:8765/
The pages are opened with bypass_csp (Playwright's string predicates are evaluated as scripts); the policy itself is tested in tests/test_shell.py.
Prints "ok name" or "FAIL name" for each check and exits non-zero when any check fails.
"""
import json, re, sys, urllib.request
from playwright.sync_api import sync_playwright
from common import finish, launch

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765/'
OWN_FILES = ('doctor.js', 'shelter.js', 'home.js', 'dom.js')
ESSENTIALS = ['Type', 'name', 'Age', 'photos', 'Fee', 'vacc_yes', 'deworm_yes', 'steril_yes', 'desc']
results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print(('ok ' if ok else 'FAIL ') + name + (f'  [{detail}]' if detail and not ok else ''))


def open_doctor(browser, width, height, touch, errors):
    context = browser.new_context(bypass_csp=True, viewport={'width': width, 'height': height}, has_touch=touch)
    context.grant_permissions(['clipboard-read', 'clipboard-write'])
    page = context.new_page()
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
    page.goto(URL)
    page.wait_for_selector('#home-kpi .stat', state='attached')
    page.click('nav button[data-tab=doctor]')
    page.wait_for_selector('#doc-body > *')
    return page


with urllib.request.urlopen(URL + 'model/model_meta.json') as response:
    AUC = json.load(response)['auc']


overflow = lambda page: page.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth')
stored = lambda page: page.evaluate("JSON.parse(localStorage.getItem('fb_shelter') || '[]')")
csv_of = lambda page: page.evaluate("decodeURIComponent(document.querySelector('#sl-csv').getAttribute('href'))")


def phone(browser):
    errors = []
    page = open_doctor(browser, 360, 780, True, errors)

    # First view: the essentials, the rest folded away, nothing wider than the screen.
    check('360: the doctor tab has no sideways scroll on first view', overflow(page) <= 0, f'{overflow(page)}px')
    shown = page.evaluate("[...document.querySelector('#pf').elements].filter(f => f.name && f.checkVisibility()).map(f => f.name)")
    check('first view shows only the essentials: species, name, age, photos, fee, the three care boxes and the description', sorted(shown) == sorted(ESSENTIALS), str(shown))
    check('first view is the empty state: no estimate, and no Save button until the form is touched',
          page.locator('#doc-out .risk').count() == 0 and page.locator('#doc-empty').count() == 1 and not page.is_visible('#save-listing'))
    more = page.evaluate("(() => { const d = document.querySelector('#more-details'); return {open: d.open, summary: d.querySelector('summary').textContent.trim()}; })()")
    check('the other fields sit in a closed "More details (optional)"', more == {'open': False, 'summary': 'More details (optional)'}, str(more))
    form = page.evaluate('furBoost.readForm()')
    defaults = {'Breed1': 307, 'Gender': 1, 'Color1': 1, 'MaturitySize': 2, 'FurLength': 1, 'Health': 1, 'Quantity': 1, 'State': 41326, 'videos': 0, 'vacc_yes': 0}
    check('the folded fields and the optional essentials keep their defaults', all(form[k] == v for k, v in defaults.items()), str({k: form[k] for k in defaults}))
    words = page.evaluate("document.querySelector('#doctor').textContent")
    check('the form does not ask how many pets the rescuer has listed',
          'listed on the site' not in words and 'Listings by this shelter' not in words and 'Your other listings' not in words and 'rescuer_listings' not in form)
    check('the pill says "Free in this demo", not "Premium for shelters"', 'Free in this demo' in page.inner_text('#doctor h2') and 'Premium for shelters' not in words)
    check('the A/B button is gone', page.locator('#ab').count() == 0 and 'A/B' not in page.inner_text('#doc-out'))
    check('the result card is not a live region; a one-line region stands beside it',
          page.get_attribute('#doc-out', 'aria-live') is None and page.get_attribute('#doc-live', 'role') == 'status' and page.text_content('#doc-live') == '')

    # The dock shows no number before the form was touched.
    page.evaluate('window.scrollTo(0, 1)')
    page.wait_for_function("document.querySelector('#risk-dock').classList.contains('on')")
    dock = page.inner_text('#risk-dock')
    check('the risk dock shows no number before anything is typed', dock.strip() == 'Fill in the form to see the estimate', dock)

    # Typing: the redraw waits about 80 ms, then the dock and the short announcement follow.
    page.fill('[name=photos]', '1'); page.wait_for_selector('#doc-out .risk')   # the untouched form has no estimate
    before = page.inner_text('#doc-out .risk')
    same_tick = page.evaluate("""(() => { const f = document.querySelector('[name=photos]'); f.value = 5;
        f.dispatchEvent(new Event('input', {bubbles: true})); return document.querySelector('#doc-out .risk').textContent; })()""")
    page.wait_for_function("b => document.querySelector('#doc-out .risk').textContent !== b", arg=before)
    check('the result render is debounced', same_tick == before and page.inner_text('#doc-out .risk') != before, f'{before} {same_tick}')
    check('the risk dock shows the estimate once the form is touched', re.match(r'\d+%', page.inner_text('#risk-dock').strip()) is not None, page.inner_text('#risk-dock'))
    live = page.text_content('#doc-live')
    check('the announced text is one short summary line', 0 < len(live) < 160 and re.match(r'\d+% chance of waiting 100\+ days', live) is not None, live)

    # Jargon.
    page.click('#examples button >> nth=0')
    card = page.text_content('#doc-out')
    check('"pts" became "points", glossed once', not re.search(r'\bpts?\b', card) and 'points' in card
          and card.count('Points are percentage points: 70% to 65% is 5 points.') == 1, card[:300])

    # Copy improved description.
    desc = page.input_value('[name=desc]')
    copy = page.input_value('#copy-text')
    tips = page.locator('#doc-out .edits li b').all_text_contents()
    check('the copy block starts with her own text and adds the training prompt in brackets, in the words for a dog: house-trained, not litter trained',
          copy.startswith(desc) and '[House-trained? Say so here.]' in copy and 'Litter trained' not in copy and any('litter' in t.lower() for t in tips), copy)
    page.select_option('[name=Type]', '2')
    page.wait_for_timeout(500)   # the form is read again after a short pause
    as_cat = page.input_value('#copy-text')
    page.select_option('[name=Type]', '1')
    page.wait_for_timeout(500)
    check('the same listing as a cat is asked "Litter trained?"', '[Litter trained? Say so here.]' in as_cat and 'House-trained' not in as_cat, as_cat)
    added = [line for line in copy[len(desc):].splitlines() if line.strip()]
    check('every added line is a bracketed prompt or a fact the form holds, one per description edit shown',
          added and all(re.fullmatch(r'\[.+\]', line) for line in added) and len(added) == sum(any(k in t.lower() for k in ('words', 'litter', 'vaccination', 'children')) for t in tips), f'{added} {tips}')
    page.fill('[name=desc]', 'Calm dog.'); page.wait_for_function("document.querySelector('#copy-text').value.startsWith('Calm dog.')")
    unknown = page.input_value('#copy-text')
    page.evaluate("document.querySelector('[name=vacc_yes]').click()")
    page.wait_for_timeout(250)   # the redraw is debounced (80 ms); the text only changes when the vaccination tip is among those shown, so there is no condition to wait on
    known = page.input_value('#copy-text')
    check('vaccination is a prompt while unknown and a plain sentence once the form says so',
          ('[Vaccinated? Say so here.]' in unknown) == ('\nVaccinated.' in known) and '[Vaccinated?' not in known, f'{unknown} | {known}')
    page.click('#copy-btn'); page.wait_for_function("document.querySelector('#copy-msg').textContent !== ''")
    check('Copy puts the text on the clipboard and confirms it', page.evaluate('navigator.clipboard.readText()') == known
          and 'Copied' in page.inner_text('#copy-msg') and page.is_visible('#copy-msg'), page.inner_text('#copy-msg'))
    page.fill('[name=desc]', 'Calm dog indeed.'); page.wait_for_function("document.querySelector('#copy-text').value.startsWith('Calm dog indeed.')")
    page.evaluate("navigator.clipboard.writeText = () => Promise.reject(new Error('blocked')); document.execCommand = () => false")
    page.click('#copy-btn'); page.wait_for_function("document.querySelector('#copy-msg').textContent !== ''")
    selected = page.evaluate("(() => { const a = document.querySelector('#copy-text'); return document.activeElement === a && a.selectionStart === 0 && a.selectionEnd === a.value.length; })()")
    check('without a clipboard the text is selected and the message says so', selected and 'selected' in page.inner_text('#copy-msg'), page.inner_text('#copy-msg'))

    # An example drops the score of an earlier cover photo.
    page.evaluate("import('./js/doctor.js').then(m => m.setCover({risk: 0.9, name: 'old.jpg'}))")
    page.wait_for_function("document.querySelector('#doc-out .reads').textContent.includes('the cover photo')")
    page.click('#examples button >> nth=1')
    check('loading an example clears the previous cover photo score', page.evaluate('furBoost.getCover()') is None
          and 'no cover photo yet' in page.inner_text('#doc-out .reads').lower() and page.evaluate('furBoost.readForm().photo_score') == -1)

    # Shelter list: date, follow-up, tally, no marker below five animals.
    for i in (2, 0, 1):
        page.click(f'#examples button >> nth={i}'); page.click('#save-listing')
    rows = page.locator('#sl-out tr').all_inner_texts()
    check('each saved animal shows its saved date', len(rows) == 4 and all(re.search(r'Saved \d{1,2} \w{3} \d{4}', r) for r in rows[1:]), ' | '.join(rows))
    check('"Boost first" is hidden with fewer than 5 animals', 'boost first' not in page.inner_text('#sl-out table').lower() and 'With a 20% budget' not in page.text_content('#sl-out'))
    check('nothing writes the dead key fb_ab', page.evaluate("localStorage.getItem('fb_ab')") is None)
    page.select_option('#sl-out tr:has-text("Tompok") select', 'adopted')
    page.select_option('#sl-out tr:has-text("Mochi") select', 'waiting')
    tally = page.inner_text('#sl-tally')
    answers = {l['name']: l.get('outcome') for l in stored(page)}
    check('the outcome select (five states) stores the answer as `outcome` and shows an honest tally', page.eval_on_selector_all('#sl-out tr:has-text("Tompok") select option', 'os => os.map(o => o.value)') == ['waiting', 'adopted', 'returned', 'transferred', 'died'] and answers == {'Mochi': 'waiting', '': None, 'Tompok': 'adopted'}
          and '1 of 3 saved animals adopted so far' in tally and 'your own record, not a test of the model' in tally
          and page.input_value('#sl-out tr:has-text("Tompok") select') == 'adopted', f'{answers} {tally}')
    page.reload(); page.wait_for_selector('#home-kpi .stat', state='attached'); page.click('nav button[data-tab=doctor]')
    check('the follow-up survives a reload', '1 of 3 saved animals adopted so far' in page.inner_text('#sl-tally'))

    # Reopen and edit: the save updates the same animal.
    kept = next(l for l in stored(page) if l['name'] == 'Tompok')
    page.click('#sl-out [data-edit] >> text=Tompok')
    reopened = page.evaluate("({name: document.querySelector('[name=name]').value, age: document.querySelector('[name=Age]').value, state: document.querySelector('[name=State]').value, desc: document.querySelector('[name=desc]').value})")
    check('tapping a saved animal reopens it in the form', reopened == {'name': 'Tompok', 'age': '30', 'state': '41401', 'desc': kept['desc']}
          and 'Update Tompok' in page.inner_text('#save-listing') and 'Editing Tompok' in page.inner_text('#save-msg'), str(reopened)[:200])
    page.fill('[name=name]', 'Tompok Besar'); page.fill('[name=Age]', '31'); page.click('#save-listing')
    after = stored(page)
    edited = next((l for l in after if l['id'] == kept['id']), {})
    check('saving a reopened animal updates it without a duplicate', len(after) == 3 and edited.get('name') == 'Tompok Besar' and edited.get('Age') == 31
          and edited.get('savedAt') == kept['savedAt'] and edited.get('outcome') == 'adopted' and page.locator('#sl-out [data-remove]').count() == 3
          and 'Updated Tompok Besar' in page.inner_text('#save-listing'), json.dumps(after)[:300])
    page.click('#examples button >> nth=0')
    check('an example leaves edit mode', page.inner_text('#save-listing').strip() == 'Save to my shelter list')

    # Five animals: the marker returns; the phone still has no sideways scroll.
    for name in ('Satu', 'Dua'):
        page.fill('[name=name]', name); page.click('#save-listing')
    check('"Boost first" is shown from 5 animals on', page.locator('#sl-out tr').count() == 6 and page.inner_text('#sl-out table').lower().count('boost first') == 1)
    page.evaluate('window.scrollTo(0, document.body.scrollHeight)')
    check('360: no sideways scroll with a result and a list of five', overflow(page) <= 0, f'{overflow(page)}px')
    page.screenshot(path='/tmp/r1_doctor_360.png', full_page=True)

    # Hostile stored values: ids in attributes, formulas in the CSV.
    base = stored(page)[0]
    names = ['=HYPERLINK("http://x")', '+1', '-2', '@SUM(A1)', '\tTab', '\rCR', 'Plain "quoted"']
    hostile = [dict(base, id=f'x{i}" onmouseover="alert(1)', name=name, outcome='adopted' if i == 0 else 'waiting') for i, name in enumerate(names)]
    page.evaluate("list => localStorage.setItem('fb_shelter', JSON.stringify(list))", hostile)
    page.reload(); page.wait_for_selector('#home-kpi .stat', state='attached'); page.click('nav button[data-tab=doctor]')
    attrs = page.evaluate("({ids: [...document.querySelectorAll('#sl-out [data-remove]')].map(b => b.dataset.remove).sort(), handlers: document.querySelectorAll('#sl-out [onmouseover]').length})")
    check('listing ids are escaped in attributes', attrs == {'ids': sorted(l['id'] for l in hostile), 'handlers': 0}, str(attrs)[:300])
    csv = csv_of(page)
    check('CSV cells starting with = + - @ tab or CR get an apostrophe', all(f'''"'{n.replace('"', '""')}"''' in csv for n in names[:4]) and '"Plain ""quoted"""' in csv
          and not re.search(r'(^|,)"[=+\-@\t\r]', csv, re.M), csv[:400])
    header, first = csv.split('\n')[0], next(line for line in csv.split('\n') if 'HYPERLINK' in line)
    check('the CSV has columns for the saved date and the outcome', header.endswith('boost_first,saved_date,outcome') and re.search(r'"\d{4}-\d{2}-\d{2}","adopted"$', first) is not None, f'{header} | {first}')
    page.click('#sl-out [data-remove] >> nth=0')
    check('an animal with a hostile id can still be removed', len(stored(page)) == 6)

    # Storage that refuses to save.
    page.evaluate("void (Storage.prototype.setItem = () => { throw new DOMException('full', 'QuotaExceededError'); })")
    page.click('#examples button >> nth=2'); page.click('#save-listing')
    check('a failed save says so instead of "Saved"', 'Not saved' in page.inner_text('#save-listing') and 'storage is full or blocked' in page.inner_text('#save-msg')
          and page.locator('#sl-out [data-remove]').count() == 6, page.inner_text('#save-listing') + ' | ' + page.inner_text('#save-msg'))
    page.select_option('#sl-out select >> nth=1', 'adopted')
    check('a failed change in the list says so', 'Not saved' in page.inner_text('#sl-out .failed'))
    check('store.set returns false when the browser refuses', page.evaluate("import('./js/dom.js').then(m => m.store.set('fb_x', 1))") is False)
    page.context.close()

    page = open_doctor(browser, 360, 780, True, errors)
    check('store.set returns true when the value is stored', page.evaluate("import('./js/dom.js').then(m => m.store.set('fb_x', 1))") is True)
    page.evaluate("localStorage.removeItem('fb_x')")

    # Overview: ages and tiles.
    phrases = page.evaluate("import('./js/dom.js').then(m => [8, 11, 216, 96, 132, 24, 12, 5, 18, 25].map(m.agedPhrase))")
    check('ages take the right article and hyphens', phrases == ['an 8-month-old', 'an 11-month-old', 'an 18-year-old', 'an 8-year-old', 'an 11-year-old',
          'a 2-year-old', 'a 1-year-old', 'a 5-month-old', 'a 1.5-year-old', 'a 2.1-year-old'], str(phrases))
    page.click('nav button[data-tab=home]')
    meet = page.inner_text('#home-meet')
    check('the Overview writes "2-year-old", never "2 year-old"', re.search(r'\bAn? [\d.]+-(year|month)-old (dog|cat)\b', meet) is not None and not re.search(r'\d (year|month)-old', meet), meet)
    kpi = page.inner_text('#home-kpi')
    check('the AUC tile is glossed in plain words', f'ranks a true long-stayer above another animal {int(AUC * 100 + 0.5)} times in 100' in kpi and '50 is a coin toss' in kpi and f'(AUC {AUC:.2f})' in kpi
          and 'AUC of the long-stay model' not in kpi, kpi[:300])
    check('360: the Overview has no sideways scroll', overflow(page) <= 0, f'{overflow(page)}px')
    page.context.close()
    return errors


def laptop(browser):
    errors = []
    page = open_doctor(browser, 1366, 768, False, errors)
    page.click('#examples button >> nth=0'); page.evaluate('window.scrollTo(0, 0)')
    check('1366: no sideways scroll beside the form', overflow(page) <= 0, f'{overflow(page)}px')
    page.click('#more-details summary')
    check('1366: opening "More details" shows the other fields', page.is_visible('[name=Breed1]') and page.is_visible('[name=videos]') and page.locator('[name=rescuer_listings]').count() == 0 and overflow(page) <= 0)
    page.screenshot(path='/tmp/r1_doctor_1366.png')
    page.context.close()
    return errors


IN_VIEW = "sel => { const b = document.querySelector(sel).getBoundingClientRect(); return b.top >= 0 && b.bottom <= innerHeight && b.height > 0; }"
MOVED = r'(\d+)% → (\d+)% by the model'


def edits(page):
    """The edits listed in the result card, in order: [name, stamp, reading, button text or None, text the button is described by]."""
    return page.eval_on_selector_all('#doc-out .edits li', """rows => rows.map(li => { const button = li.querySelector('button');
        return [li.querySelector('b').textContent, li.querySelector('.stamp').textContent, li.querySelector('p.note').textContent, button ? button.textContent : null,
            button ? document.getElementById(button.getAttribute('aria-describedby')).textContent : null]; })""")


def guided_path(browser):
    """The three steps of the Overview, the edits with their evidence stamps, and Apply / Undo."""
    errors = []
    with urllib.request.urlopen(URL + 'model/levers.json') as response:
        levers = json.load(response)['levers']
    seen = lambda key: levers[key]['points'] < 0 and abs(levers[key]['points']) > 2 * levers[key]['se']
    for width, height in ((1366, 768), (1920, 1080)):
        page = open_doctor(browser, width, height, False, errors)
        page.click('nav button[data-tab=home]')
        steps = [' '.join(t.split()) for t in page.locator('#guide ol button').all_inner_texts()]
        check(f'{width}: the Overview offers three numbered steps on the first screen, and nothing has started by itself',
              steps == ['1 Check a listing', '2 Choose its cover', '3 Sponsor a long-stayer'] and page.evaluate(IN_VIEW, '#guide') and page.is_visible('#home.on')
              and page.evaluate("document.querySelector('#guide').closest('[role=dialog], [aria-modal]') === null"), str(steps))
        page.focus('[data-guide=listing]'); page.keyboard.press('Enter')
        state = page.evaluate("""() => [document.querySelector('#doctor').classList.contains('on'), document.querySelector('[name=desc]').value, document.querySelector('[name=Age]').value,
            document.activeElement.id, document.activeElement.getAttribute('aria-label'), location.hash]""")
        check(f'{width}: step 1, from the keyboard, opens Profile Doctor with the senior dog loaded and the focus on its estimate',
              state == [True, 'Old dog. Owner moved away. Need a home urgently.', '96', 'doc-out', 'Estimate and edits to try', '#doctor'] and re.fullmatch(r'\d+%', page.inner_text('#doc-out .risk')) is not None, str(state))
        boxes = page.evaluate("""() => [...document.querySelectorAll('#doc-out, #doc-out *')].filter(el => /auto|scroll|hidden/.test(getComputedStyle(el).overflowY)
            && el.tagName !== 'TEXTAREA' && !el.closest('svg, .risk-pet, .meter') && !el.classList.contains('sr-only')).map(el => el.id || el.className)""")
        check(f'{width}x{height}: "Edits to try", an edit with its stamp and an Apply button are on screen with no scroll box inside the card',
              page.evaluate(IN_VIEW, '#edits-title') and page.evaluate(IN_VIEW, '#doc-out .edits li .stamp') and page.evaluate(IN_VIEW, '#doc-out [data-apply]') and not boxes
              and page.evaluate("getComputedStyle(document.querySelector('#doc-out')).maxHeight") == 'none', str(boxes))
        page.context.close()

    page = open_doctor(browser, 1366, 768, False, errors)
    page.click('#examples button >> nth=0')
    page.fill('[name=Fee]', '120'); page.wait_for_function("document.querySelector('#doc-out .edits li:nth-child(2) b').textContent === 'Make the adoption free'")
    page.click('#more-edits summary')
    rows = edits(page)
    by_name = {row[0]: row for row in rows}
    lever_of = {'Make the adoption free': 'free', 'Add photos (to 5)': 'lphotos', 'Add a short video': 'video', 'Write 80+ words: personality, habits, health': 'lwords',
                'Give the pet a name': 'named', 'Vaccinate and tick the box': 'vacc', 'Deworm and tick the box': 'deworm'}
    SEEN, MODEL, UNTESTED = 'Seen inside the same rescuer', 'Model only: not seen inside the same rescuer', 'Model only: not tested inside the same rescuer'
    expected = {name: (SEEN if seen(key) else MODEL) for name, key in lever_of.items() if name in by_name}
    check('every edit carries the stamp model/levers.json gives it: the cover and a free listing are seen, photos, text, name and care are model only',
          len(expected) >= 4 and all(by_name[name][1] == stamp for name, stamp in expected.items()) and by_name['Choose the cover photo'][1] == SEEN
          and expected['Make the adoption free'] == SEEN and expected['Add photos (to 5)'] == MODEL and expected['Write 80+ words: personality, habits, health'] == MODEL
          and all(row[1] in (SEEN, MODEL, UNTESTED) for row in rows) and by_name['Mention litter / toilet training'][1] == UNTESTED, str([row[:2] for row in rows]))
    stamps = [row[1] == SEEN for row in rows]
    check('edits with evidence come first', stamps == sorted(stamps, reverse=True) and stamps[:2] == [True, True] and not any(stamps[2:]), str(stamps))
    scored = [row for row in rows if row[0] != 'Choose the cover photo']
    check('the points are a reading of the model, not a promise, and a model-only edit says no difference was found inside the same rescuer',
          all(re.match(r"The model's estimate would read \d+\.\d points? lower\.", row[2]) for row in scored)
          and all(('We found no difference for this when the same rescuer listed similar animals.' in row[2]) == (row[1] == MODEL) for row in scored)
          and all(('a lead, not proof' in row[2]) == (row[1] == SEEN) for row in rows) and '−' not in ''.join(row[2] for row in rows), str([row[2] for row in rows])[:400])
    check('an edit the form can express has an Apply button described by the same stamp; a name and 80 words of her own have none',
          all(row[3] == 'Apply' and row[4] == row[1] for row in scored if row[0] not in ('Give the pet a name', 'Write 80+ words: personality, habits, health'))
          and by_name['Write 80+ words: personality, habits, health'][3] is None and by_name['Choose the cover photo'][3:] == ['Choose a cover', SEEN], str([row[3:] for row in rows]))

    before = int(page.inner_text('#doc-out .risk').rstrip('%'))
    page.click('[data-apply=free]')
    moved = re.search(MOVED, page.inner_text('#doc-moved'))
    after = int(page.inner_text('#doc-out .risk').rstrip('%'))
    check('Apply on "Make the adoption free" sets the fee to 0, the estimate follows and a before/after line shows with Undo, which takes the focus',
          page.input_value('[name=Fee]') == '0' and moved is not None and [int(moved[1]), int(moved[2])] == [before, after] and after < before
          and page.evaluate("document.activeElement.id") == 'undo-edit' and page.locator('[data-apply=free]').count() == 0, f'{before} {after} {page.inner_text("#doc-moved")}')
    page.wait_for_function("document.querySelector('#doc-live').textContent.startsWith('Applied')")
    said = page.text_content('#doc-live')
    check('the change is announced once, in one line, through the status node', said == f"Applied: Make the adoption free. Before: {before}%. The model's estimate now reads {after}%."
          and page.evaluate("[...document.querySelectorAll('[role=status], [aria-live]')].filter(el => el.textContent.includes('Applied')).map(el => el.id)") == ['doc-live'], said)
    page.click('[data-apply=photos]')
    second = re.search(MOVED, page.inner_text('#doc-moved'))
    check('a second Apply sets the photos to 5 and the line still starts from the first estimate', page.input_value('[name=photos]') == '5' and second is not None and int(second[1]) == before
          and int(second[2]) == int(page.inner_text('#doc-out .risk').rstrip('%')), page.inner_text('#doc-moved'))
    page.click('[data-apply=train]')
    check('Apply on a description edit adds its bracketed prompt to the description', page.input_value('[name=desc]').endswith('\n[House-trained? Say so here.]')
          and '[House-trained? Say so here.]' not in page.input_value('#copy-text')[len(page.input_value('[name=desc]')):])
    page.click('#undo-edit'); page.click('#undo-edit')
    check('Undo takes back one edit at a time and returns the focus to its Apply button', page.input_value('[name=photos]') == '1' and '[Litter' not in page.input_value('[name=desc]')
          and page.input_value('[name=Fee]') == '0' and page.evaluate("document.activeElement.dataset.apply") == 'photos' and re.search(MOVED, page.inner_text('#doc-moved'))[2] == str(after))
    page.click('#undo-edit')
    check('the last Undo restores the listing and the estimate, and the before/after line goes', page.input_value('[name=Fee]') == '120' and page.locator('#doc-moved').count() == 0
          and int(page.inner_text('#doc-out .risk').rstrip('%')) == before and page.evaluate("document.activeElement.dataset.apply") == 'free')
    page.click('[data-apply=free]'); page.fill('[name=Age]', '90'); page.wait_for_function("!document.querySelector('#doc-moved')")
    check('typing in the form drops the before/after line: it compared another listing', page.locator('#doc-moved').count() == 0 and page.locator('#undo-edit').count() == 0)

    page.click('#doc-out .next-step button')
    page.wait_for_timeout(900)   # the page scrolls smoothly to the picker
    check('the result offers "Next: choose the cover photo", which moves to the photo picker and its heading takes the focus',
          page.inner_text('#doc-out .next-step button') == 'Next: choose the cover photo' and page.evaluate(IN_VIEW, '#photo-tool h3')
          and page.evaluate("document.activeElement === document.querySelector('#photo-tool h3')"))
    page.click('#photo-tool .next-step button')
    check('the photo picker offers "Next: sponsor a long-stayer", which opens the Sponsor tab', page.is_visible('#sponsor.on') and page.evaluate('location.hash') == '#sponsor')
    page.context.close()

    page = open_doctor(browser, 390, 844, True, errors)
    page.click('nav button[data-tab=home]'); page.click('[data-guide=listing]')
    check('390: step 1 brings the estimate and "Edits to try" on screen', page.evaluate(IN_VIEW, '#doc-out .risk') and page.evaluate(IN_VIEW, '#edits-title')
          and page.evaluate("document.activeElement.id") == 'doc-out')
    page.evaluate('window.scrollTo(0, 0)')
    link = page.evaluate("""() => { const link = document.querySelector('#see-estimate').getBoundingClientRect(), form = document.querySelector('#pf fieldset').getBoundingClientRect();
        return [document.querySelector('#see-estimate').textContent, link.height >= 44, link.top >= form.bottom, link.top - form.bottom < 40]; }""")
    page.click('#see-estimate')
    check('390: one "See the estimate" link sits right under the essentials and moves the page and the focus to the result',
          re.fullmatch(r'See the estimate: \d+%', link[0]) is not None and link[1:] == [True, True, True] and page.evaluate(IN_VIEW, '#doc-out .risk')
          and page.evaluate("document.activeElement.id") == 'doc-out' and page.locator('#see-estimate').count() == 1, str(link))
    sizes = page.evaluate("[...document.querySelectorAll('#pf :is(input:not([type=checkbox]), select, textarea)')].map(el => parseFloat(getComputedStyle(el).fontSize))")
    modes = page.evaluate("[...document.querySelectorAll('#pf input[type=number]')].every(el => el.inputMode === 'numeric')")
    check('390: every field of the form is at least 16 px, so an iPhone does not zoom in, and number fields ask for the number pad', len(sizes) >= 15 and min(sizes) >= 16 and modes, str(sizes))
    check('390: the edits and their buttons cause no sideways scroll and every button is 44 px tall', overflow(page) <= 0
          and page.evaluate("[...document.querySelectorAll('#doc-out .edits button, #doc-out .next-step button')].every(b => b.getBoundingClientRect().height >= 44)"))
    page.context.close()

    context = browser.new_context(bypass_csp=True, viewport={'width': 1366, 'height': 768})
    page = context.new_page()
    page.route('**/model/levers.json', lambda route: route.fulfill(status=404, body='gone'))
    page.goto(URL); page.wait_for_selector('#home-kpi .stat', state='attached')
    page.click('[data-guide=listing]')
    lost = edits(page)
    check('without model/levers.json the estimate still shows and no edit claims evidence it cannot read',
          re.fullmatch(r'\d+%', page.inner_text('#doc-out .risk')) is not None and len(lost) >= 3 and all(row[1] == 'Model only: the evidence file did not load' and 'no difference' not in row[2] for row in lost[1:]), str(lost)[:300])
    context.close()
    return errors


with sync_playwright() as p:
    chrome = launch(p)
    problems = [e for e in phone(chrome) + laptop(chrome) + guided_path(chrome) if any(name in e for name in OWN_FILES)]
    check('no errors from doctor.js, shelter.js, home.js or dom.js', not problems, '; '.join(problems)[:400])
    chrome.close()

finish(results)
