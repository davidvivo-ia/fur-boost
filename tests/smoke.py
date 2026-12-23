"""End-to-end smoke test for the Fur Boost web app.

Serve docs/ locally, then run:  python tests/smoke.py http://localhost:8765/
(The scorer itself also has unit tests that need no browser:  node --test)
Needs Playwright for Python. Set CHROME to a Chrome/Chromium binary if Playwright has no bundled browser,
and AXE to a local axe.min.js to add the accessibility scan.
"""
import asyncio, json, os, re, sys
from pathlib import Path
from playwright.async_api import async_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765/'
PHOTOS = sorted(str(p) for p in (Path(__file__).parent.parent / 'video' / 'photos').glob('*.jpg'))
OTHER = str(Path(__file__).parent / 'fixtures' / 'cat_other.jpg')   # another framing of the same cat: mirrored and cropped
TAIL = str(Path(__file__).parent / 'fixtures' / 'cat_tail.jpg')     # the lower left of the same photo, no face: a clearly weaker cover
RESAVED = str(Path(__file__).parent / 'fixtures' / 'cat_close_resaved.jpg')   # video/photos/cat_close.jpg at 60% size and JPEG quality 70
TEXTS = json.load(open(Path(__file__).parent / 'fixtures' / 'text_scores.json'))   # made-up texts scored by the Python model
results = []


def check(name, ok, detail=''):
    results.append(ok)
    print(('PASS ' if ok else 'FAIL ') + name + (f'  [{detail}]' if detail and not ok else ''))


async def run(browser, width, height, mobile):
    label = 'mobile' if mobile else 'desktop'
    page = await browser.new_page(viewport={'width': width, 'height': height}, has_touch=mobile)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('console', lambda m: errors.append(m.text) if m.type == 'error' and 'VerifyOutputSizes' not in m.text else None)
    await page.goto(URL)
    await page.wait_for_selector('#home-kpi .stat')
    text = lambda sel: page.inner_text(sel)

    # Overview: numbers are filled from the model files.
    # Expected values are worked out here from the same files, so a retrained model does not need a new test.
    meta, impact = [await page.evaluate("f => fetch('model/' + f).then(r => r.json())", f) for f in ('model_meta.json', 'impact.json')]
    reach, frac = impact['within']['20']
    kpi = await text('#home-kpi')
    check(f'{label}: overview shows AUC, reach, funds and cost', all(s in kpi for s in ['%.2f' % meta['auc'], '%.2f×' % (reach / frac), 'RM 485', 'RM 0']), kpi)
    check(f'{label}: overview introduces the top animal and lists 3 more', await page.locator('#home-top .row').count() == 3 and 'Meet ' in await text('#home-meet'))
    check(f'{label}: every pet has a drawn portrait', await page.locator('#home-top svg.portrait').count() == 3)

    # Tabs: click, deep link, no sideways scroll on any tab.
    for tab in ['home', 'doctor', 'sponsor', 'quest', 'impact', 'about']:
        await page.click(f'nav button[data-tab={tab}]')
        over = await page.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth')
        visible = await page.is_visible(f'#{tab}')
        check(f'{label}: tab {tab} opens without sideways scroll', visible and over <= 0, f'overflow {over}px')
    check(f'{label}: address bar follows the tab', page.url.endswith('#about'), page.url)
    await page.click('[data-go=doctor] >> nth=0') if await page.is_visible('[data-go=doctor]') else await page.click('nav button[data-tab=doctor]')

    # Profile Doctor: the risk reacts to the form.
    await page.click('nav button[data-tab=doctor]')
    before = await text('#doc-out .risk')
    await page.fill('[name=photos]', '5')
    await page.wait_for_function("b => document.querySelector('#doc-out .risk').textContent !== b", arg=before)
    after = await text('#doc-out .risk')
    check(f'{label}: more photos lowers the model risk', int(after[:-1]) < int(before[:-1]), f'{before} -> {after}')
    # The description is scored on the device by the text model, which must agree with the Python model it came from.
    gap = await page.evaluate('fx => Math.max(...fx.map(f => Math.abs(furBoost.model.textScore(f.name, f.desc) - f.score)))', TEXTS)
    check(f'{label}: description model matches Python', gap < 1e-4, str(gap))
    check(f'{label}: an empty description is reported as not read', 'no description yet' in (await text('#doc-out .reads')).lower())
    before = await page.evaluate('furBoost.model.vector(furBoost.readForm()).at(-1)')
    await page.fill('[name=desc]', TEXTS[0]['desc'])
    reads = (await text('#doc-out .reads')).lower()
    check(f'{label}: the estimate reads the description', 'the description' in reads and 'no cover photo yet' in reads
          and await page.evaluate('furBoost.model.vector(furBoost.readForm()).at(-1)') != before, reads)
    await page.click('#ab')
    check(f'{label}: A/B test plan is saved', 'saved' in await text('#ab-msg'))
    # My shelter list: saved listings are ranked, the riskiest gets the boost, and the list survives a reload of the card.
    for i in (2, 0, 1):
        await page.click(f'#examples button >> nth={i}'); await page.click('#save-listing')
    rows = await page.locator('#sl-out tr').all_inner_texts()
    csv = await page.evaluate("decodeURIComponent(document.querySelector('#sl-csv').href)")
    check(f'{label}: the shelter list ranks saved listings and flags who to boost first', len(rows) == 4 and 'Unnamed dog' in rows[1] and 'boost first' in rows[1].lower()
          and 'Mochi' in rows[3] and 'boost first' not in rows[2].lower() and '"1","Unnamed dog","dog","96"' in csv, ' | '.join(rows))
    await page.click('#sl-out [data-remove] >> nth=0')
    check(f'{label}: an animal can be removed from the shelter list', await page.locator('#sl-out tr').count() == 3 and 'Unnamed dog' not in await text('#sl-out'))
    await page.click('#sl-clear')
    # One-click examples fill the form; the estimate and its explanation follow.
    await page.click('#examples button >> nth=0'); thin = int((await text('#doc-out .risk'))[:-1])
    drivers = await page.locator('#doc-out .drivers .row').all_inner_texts()
    check(f'{label}: the explanation names what moves the estimate', len(drivers) >= 2 and 'Age' in ' '.join(drivers) and 'typical dog listing' in await text('#doc-out'), ' | '.join(drivers))
    await page.click('#examples button >> nth=2'); full = int((await text('#doc-out .risk'))[:-1])
    check(f'{label}: examples fill the form and move the estimate', thin > 50 > full and await page.input_value('[name=name]') == 'Mochi'
          and await page.input_value('[name=Breed1]') == '266', f'{thin}% -> {full}%')
    if mobile:
        await page.evaluate('window.scrollTo(0, 0)'); await page.wait_for_timeout(300)
        check('mobile: live risk dock is visible while editing', await page.is_visible('#risk-dock'))

    # Cover photo picker.
    if PHOTOS:
        await page.set_input_files('#ph-in', PHOTOS)
        await page.wait_for_selector('#ph-out .ph', timeout=60000)
        out = await text('#ph-out')
        check(f'{label}: photo picker ranks photos and flags the damaged ones',
              await page.locator('#ph-out .ph').count() == len(PHOTOS) and 'Lead with this one' in out and out.count('Score not reliable') == 2, out[:200])
        await page.wait_for_function("document.querySelector('#doc-out .reads').textContent.includes('the cover photo')")
        cov = await page.evaluate('({...furBoost.getCover(), fed: furBoost.model.vector(furBoost.readForm()).at(-2)})')
        check(f'{label}: the estimate reads the starred cover photo', cov['name'] == 'cat_close.jpg' and 0 < cov['risk'] < 1 and cov['fed'] == cov['risk'], str(cov))
        # The same picture saved again (darker here; smaller and more compressed below) is pointed out; a different shot is not.
        check(f'{label}: photo picker points out the darkened copy and not the other shot', out.count('Almost the same picture') == 1, out[:200])
        await page.set_input_files('#ph-in', [p for p in PHOTOS if 'close' in p] + [RESAVED])
        await page.wait_for_function("document.querySelectorAll('#ph-out .ph').length === 2", timeout=60000)
        out = await text('#ph-out')
        check(f'{label}: photo picker points out a repeated picture', out.count('Almost the same picture as the starred photo') == 1, out[:300])

    # Second Look: the photo mission in Paw Quest is checked on the device.
    if PHOTOS:
        close, dark = [p for p in PHOTOS if 'close' in p][0], [p for p in PHOTOS if 'dark' in p][0]
        # The picker takes the photo added first as the current cover and says what leading with the starred one is worth.
        ready = "document.querySelectorAll('#ph-out .ph').length === 2 && document.querySelector('#ph-out .swap-advice')"
        swap = await page.evaluate("fetch('model/cover_swap.json').then(r => r.json())")
        per, cap = swap['long_stay_score']['three_plus']['cover_minus_second']['points'], swap['long_stay_score']['short_quantiles_sd']['90']
        measured = lambda t: (m := re.search(r'about ([\d.]+) points', t)) and 0.25 * per - 0.05 <= float(m.group(1)) <= per * cap + 0.05
        await page.set_input_files('#ph-in', [TAIL, close])
        await page.wait_for_function(ready, timeout=60000)
        advice = await text('#ph-out .swap-advice')
        check(f'{label}: photo picker says what leading with the better photo is worth, within what was measured', 'added first' in advice and measured(advice), advice)
        check(f'{label}: photo picker marks the photo added first', (await text('#ph-out')).count('Added first') == 1 and 'SD behind the starred photo' in await text('#ph-out'))
        await page.set_input_files('#ph-in', [OTHER, close])
        await page.wait_for_function(ready + " && document.querySelector('#ph-out img').alt !== 'cat_tail.jpg' && !document.querySelector('#ph-out').textContent.includes('cat_tail')", timeout=60000)
        advice = await text('#ph-out .swap-advice')
        check(f'{label}: photo picker calls two close scores a tie and promises nothing', 'either can lead' in advice and 'points' not in advice, advice)
        await page.click('nav button[data-tab=quest]')
        await page.wait_for_selector('#second h3')
        intro = await text('#second')
        check(f'{label}: Second Look asks to choose a cover among the listing\'s photos', 'Second Look: choose' in intro and 'photos' in intro and 'points off that estimate' not in intro, intro[:200])

        async def hand_in(paths, what, expect):
            await page.evaluate("document.querySelector('#second-out').innerHTML = ''")
            await page.set_input_files('#second-in', paths)
            await page.wait_for_selector('#second-out .second-result', timeout=60000)
            out = await text('#second-out')
            check(f'{label}: Second Look, {what}', expect in out, out[:200])
            return out
        await page.click('#second [data-second="1"]')
        other = await page.inner_text('#second h3')
        await page.click('#second [data-second="0"]')
        check(f'{label}: Second Look lets the volunteer pick another animal', other != await page.inner_text('#second h3') and 'Second Look: choose' in other, other)
        pending = "JSON.parse(localStorage.fb_quest || '{}').pending || 0"
        before = await page.evaluate(pending)
        await hand_in([close], 'one photo gives nothing to choose from', 'one photo gives nothing to choose from')
        await hand_in([close, dark], 'a dark photo is not counted', 'darker than 99%')
        await hand_in([close, RESAVED], 'the same picture twice is not a choice', 'almost the same picture')
        out = await hand_in([TAIL, close], 'two different photos are counted and one is named as cover', 'Sent to the shelter')
        check(f'{label}: Second Look names the cover and stays within what was measured', 'Lead with cat_close.jpg' in out and 'not an experiment' in out and measured(out), out[:300])
        await hand_in([TAIL, close], 'the same photos again are not counted', 'almost the same picture as one handed in before')
        after = await page.evaluate(pending)
        check(f'{label}: Second Look adds its paws once, waiting for the shelter', after - before == 40, f'{before} -> {after}')
        await page.click('nav button[data-tab=sponsor]')
        cards = await text('#sp-list')
        check(f'{label}: sponsor cards no longer promise points for a better cover', 'could take up to' not in cards and cards.count('cover photo check') == 8, cards[:200])
        # A sponsor can cover the adoption fee of a paid listing: a pledge, charged only when the animal is adopted.
        raised = lambda: page.inner_text('#sp-stats')
        before_raised = await raised()
        fee_button = page.locator('#sp-list [data-fee]').first
        check(f'{label}: paid listings offer to cover the adoption fee', await fee_button.count() == 1 and 'pays only if' in cards, cards[:200])
        await fee_button.click()
        dialog = await text('#modal')
        check(f'{label}: the pledge says it is charged only on adoption and is not an experiment', 'only on the day' in dialog and 'not an experiment' in dialog, dialog[:200])
        check(f'{label}: the pledge keeps the shelter\'s screening of the adopter', 'screens the adopter exactly as before' in dialog, dialog[:300])
        await page.click('#pay-go'); await page.click('#pay-x')
        cards, ledger = await text('#sp-list'), await text('#sp-ledger')
        check(f'{label}: a pledge makes the animal free to adopt and moves no money', 'Free to adopt' in cards and 'Not charged yet' in ledger and await raised() == before_raised, ledger[:200])
        await page.locator('#sp-list article', has_text='Free to adopt').locator('[data-home]').click()
        ledger = await text('#sp-ledger')
        check(f'{label}: the pledge is charged when the animal is adopted', 'charged because' in ledger and await raised() != before_raised, ledger[:200])

    await page.click('nav button[data-tab=about]')
    cover_note = await text('#cover-note')
    check(f'{label}: the cover table shows the measured slots and proposes the experiment', await page.locator('#cover tr').count() == 6 and 'equal: holds' in await text('#cover')
          and 'apart: holds' in await text('#cover') and 'not an experiment' in cover_note and 'random half' in cover_note, cover_note[:120])
    lev = await text('#levers')
    check(f'{label}: the lever table shows what does and does not go with a shorter wait', await page.locator('#levers tr').count() == 11 and lev.count('Shorter wait') == 2
          and lev.count('No difference seen') >= 6 and 'not experiments' in await text('#levers-note'), lev[:200])
    out_note = await text('#outside-note')
    check(f'{label}: the outside-studies table is shown', await page.locator('#outside tr').count() == 6 and 'Holds here' in await text('#outside') and 'not experiments' in out_note, out_note[:80])
    check(f'{label}: the views-or-picture table is shown', await page.locator('#traffic tr').count() == 4 and 'not an experiment' in await text('#traffic-note'))
    check(f'{label}: the audit table has the five reruns', await page.locator('#audit tr').count() == 6 and 'shuffled photos' in await text('#audit-note'))
    check(f'{label}: the log of rejected ideas has five rows', await page.locator('#tried tr').count() == 6 and 'twice its noise' in await text('#tried-note'))
    await page.click('nav button[data-tab=doctor]'); vals = [int(t.strip('%')) for t in await page.locator('#doc-out .curve b').all_inner_texts()]
    check(f'{label}: the waiting curve rises and gives days up to 100', len(vals) == 4 and vals[0] <= vals[1] <= vals[2] and 0 <= vals[3] <= 100)
    await page.click('nav button[data-tab=impact]')
    check(f'{label}: the RM 1,000 replay shows five rules', await page.locator('#alloc .row').count() == 5 and 'RM 1,000' in await text('#alloc-note'))
    # Sponsor: validation, payment, receipt, ledger, keyboard.
    await page.click('nav button[data-tab=sponsor]')
    await page.click('#sp-list button >> nth=0')
    check(f'{label}: checkout dialog opens with focus inside', await page.evaluate("document.querySelector('#modal').contains(document.activeElement)"))
    await page.keyboard.press('Escape')
    check(f'{label}: Escape closes the checkout', not await page.is_visible('#modal'))
    total = lambda t: int(re.search(r'RM ([\d,]+)\s*raised so far', t).group(1).replace(',', ''))
    raised_before = total(await text('#sp-stats'))
    await page.click('#sp-list button >> nth=0')
    units = await text('.amounts')
    check(f'{label}: the checkout asks for whole units with a price', 'A week of food' in units and 'RM 20' in units and await page.locator('.amt').count() >= 3, units[:80])
    await page.click('.other summary')
    await page.fill('#amt-custom', '0'); await page.click('#pay-go')
    check(f'{label}: an invalid amount is refused', 'between RM 1' in await text('#pay-err'))
    await page.click('.amt >> nth=2'); await page.click('#pay-go')
    check(f'{label}: a receipt is shown', 'Receipt' in await text('#modal'))
    await page.click('#pay-x')
    check(f'{label}: the gift appears in the ledger and totals', 'RM 50' in await text('#sp-ledger') and total(await text('#sp-stats')) == raised_before + 50, await text('#sp-stats'))
    first = await text('#sp-list .pet b >> nth=0')
    await page.click('#sp-list [data-home] >> nth=0')
    check(f'{label}: when a pet goes home early its money moves to the next animal', f'Moved from {first}' in await text('#sp-ledger') and first != await text('#sp-list .pet b >> nth=0') and 'RM 50' in await text('#sp-list .pet >> nth=0'))

    # The plain JavaScript scorer must agree with ONNX Runtime on the original model file (the runtime is loaded by the photo picker).
    gap = await page.evaluate("""async () => {
        await furBoost.loadPhotoModel();
        const form = furBoost.readForm(), model = furBoost.model;
        const profiles = [form, {...form, Type: 2, Age: 3, photos: 6, vacc_yes: 1}, {...form, Age: 96, Fee: 150, Quantity: 3},
                          {...form, photo_score: -1, text_score: 0.45}, {...form, photo_score: 0.2, text_score: 0.15}];
        const js = profiles.map(model.risk), rows = profiles.map(model.vector);
        const s = await ort.InferenceSession.create('model/longstay.onnx');
        const out = await s.run({x: new ort.Tensor('float32', Float32Array.from(rows.flat()), [rows.length, rows[0].length])});
        return Math.max(...js.map((v, i) => Math.abs(v - out.probabilities.data[2 * i + 1])));
    }""")
    check(f'{label}: JavaScript scorer matches ONNX Runtime', gap < 1e-5, str(gap))

    # Paw Quest: human clicks count, the cap holds, verification pays, a script is paused.
    await page.click('nav button[data-tab=quest]')
    buttons = page.locator('#quests button')
    for i in range(6):
        await buttons.nth(i % 4).evaluate("b => b.scrollIntoView({block: 'center', behavior: 'instant'})")
        box = await buttons.nth(i % 4).bounding_box()
        x, y = box['x'] + 20 + 9 * i, box['y'] + 8 + 3 * i
        if mobile:
            await page.touchscreen.tap(x, y)
        else:
            await page.mouse.move(x, y, steps=6)
            await page.mouse.click(x, y)
        if mobile and i == 2:
            check('mobile: a toast confirms the action when the status card is off screen', 'on' in (await page.get_attribute('#toast', 'class') or ''))
        await page.wait_for_timeout(350 + 170 * i)
    log = await text('#q-log')
    check(f'{label}: the daily cap stops the sixth action', '5 of 5' in log and 'Daily limit' in log, log[:200])
    await page.click('#q-verify')
    log = await text('#q-log')
    check(f'{label}: verification releases the matching pool', 'RM 10' in log and 'Verified' in log, log[:200])
    await page.click('#q-bot')
    check(f'{label}: a scripted burst is paused', 'Paused' in await text('#qmsg'))

    # Impact and funds calculators.
    await page.click('nav button[data-tab=impact]')
    imp = await text('#imp-out')
    long = 100 * impact['within_base_rate']; per = round(round(100 * frac) * 60 / (long * reach * 0.25))   # defaults: 100 animals, 20% budget, RM 60, 25%
    check(f'{label}: impact shows the measured gain', '%.2f×' % (reach / frac) in imp and f'RM {per:,}' in imp, imp[:200])
    chart = await page.evaluate("({lines: document.querySelectorAll('#imp-chart path.line').length, rows: document.querySelectorAll('#imp-chart table tr').length, label: document.querySelector('#imp-chart svg').getAttribute('aria-label')})")
    old20 = round(100 * impact['within_oldest_first']['20'][0])
    check(f'{label}: the gain chart draws three rules and a table of the same numbers', chart['lines'] == 3 and chart['rows'] == 12 and f'{old20}% boosting the oldest' in chart['label'], str(chart))
    if not mobile:
        await page.locator('#imp-chart').scroll_into_view_if_needed()
        box = await page.locator('#imp-chart .hit').bounding_box()
        await page.mouse.move(box['x'] + box['width'] * 0.4, box['y'] + box['height'] / 2)
        tip = await text('#imp-chart .tip')
        check('desktop: hovering the chart reads out every series', 'Animals boosted: 20%' in tip and 'Oldest first' in tip and f'{round(100 * reach)}%' in tip, tip)
    check(f'{label}: impact says what the ranking read', f"{impact['shelters']:,} shelters" in await text('#impact .lede') and '%.2f×' % impact['within_shelter_lift_20_no_photo'] in await text('#impact .lede'))
    check(f'{label}: funds calculator shows the monthly total', 'RM 504' in await text('#fun-out'))
    await page.fill('#fun [name=g]', '40')
    check(f'{label}: funds calculator reacts to inputs', 'RM 824' in await text('#fun-out'), (await text('#fun-out'))[:80])
    await page.select_option('#fun [name=r]', 'qr')
    check(f'{label}: the QR rail loses half a percent of a gift', 'RM 837' in await text('#fun-out') and '0.5%' in await text('#fun-rail'), (await text('#fun-out'))[:80])
    await page.select_option('#fun [name=r]', 'covered')
    check(f'{label}: with a partner paying the fees every ringgit arrives', 'RM 840' in await text('#fun-out') and 'Every ringgit' in await text('#fun-rail'), (await text('#fun-out'))[:80])

    # How it works: the model ladder is filled from the results file of the full model.
    await page.click('nav button[data-tab=about]')
    rows = await page.locator('#ladder tr').all_inner_texts()
    check(f'{label}: the model ladder shows the app model between the form-only and the full model',
          len(rows) == 5 and '%.3f' % meta['auc'] in rows[2] and 'to' in rows[4] and rows[1].split()[-3] < rows[2].split()[-3] < rows[3].split()[-3], ' | '.join(rows))

    sub = await page.locator('#subgroups tr:not(.group)').all_inner_texts()
    check(f'{label}: the subgroup table shows every group of the results file with its AUC',
          len(sub) == len(meta['subgroups']) + 1 and all('%.3f' % g['auc'] in row for g, row in zip(meta['subgroups'], sub[1:])) and 'lowest third' in await text('#subgroups-note'), ' | '.join(sub[:3]))

    leakage = await page.evaluate("fetch('model/leakage.json').then(r => r.json())"); dup = meta['duplicates']
    rows = await page.locator('#checks tr').all_inner_texts(); note = await text('#checks-note')
    check(f'{label}: the score checks show random folds above grouped folds, and the shared cover photos',
          len(rows) == 4 and all('%.3f' % r['auc'] in row for r, row in zip(leakage['rungs'], rows[1:])) and leakage['rungs'][1]['auc'] > leakage['rungs'][2]['auc'] + 0.02
          and f"{dup['listings_two_rescuers']} of those" in note and '%.3f' % dup['auc_without'] in note, ' | '.join(rows) + ' | ' + note[-200:])

    cal = await page.evaluate("({dots: document.querySelectorAll('#cal-chart circle.dot.c-main:not(.hover *)').length, rows: document.querySelectorAll('#cal-chart table tr').length})")
    check(f'{label}: the calibration chart shows the ten groups', cal['dots'] == 10 and cal['rows'] == 11, str(cal))

    # Theme: the header button switches to dark and the choice is remembered.
    await page.click('#theme')
    dark = await page.evaluate("({theme: document.documentElement.dataset.theme, bg: getComputedStyle(document.body).backgroundColor, saved: localStorage.getItem('fb_theme')})")
    check(f'{label}: the theme button switches to dark and remembers it', dark['theme'] == 'dark' and dark['bg'] == 'rgb(22, 18, 15)' and 'dark' in dark['saved'], str(dark))

    # Accessibility scan (WCAG 2 A and AA) on every tab, in both themes.
    axe = os.environ.get('AXE')
    if axe:
        await page.add_script_tag(path=axe)
        for theme in ['dark', 'light']:
            if theme == 'light':
                await page.click('#theme')
            for tab in ['home', 'doctor', 'sponsor', 'quest', 'impact', 'about']:
                await page.click(f'nav button[data-tab={tab}]')
                await page.wait_for_timeout(300)
                r = await page.evaluate("axe.run(document, {runOnly: ['wcag2a', 'wcag2aa']}).then(r => r.violations.map(v => v.id + ' x' + v.nodes.length + ': ' + v.nodes[0].html.slice(0, 90)))")
                check(f'{label}: no WCAG A/AA violations on {tab} ({theme})', not r, '; '.join(r))
    check(f'{label}: no JavaScript errors', not errors, '; '.join(errors)[:300])
    await page.close()


async def main():
    async with async_playwright() as p:
        chrome = os.environ.get('CHROME')
        browser = await p.chromium.launch(**({'executable_path': chrome, 'args': ['--no-sandbox']} if chrome else {}))
        await run(browser, 1280, 800, False)
        await run(browser, 390, 844, True)
        await browser.close()
    print(f'\n{sum(results)} of {len(results)} checks passed')
    sys.exit(0 if all(results) else 1)

asyncio.run(main())
