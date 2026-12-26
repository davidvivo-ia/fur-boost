"""End-to-end smoke test for the Fur Boost web app.

Serve docs/ locally, then run:  python tests/smoke.py http://localhost:8765/
(The scorer itself also has unit tests that need no browser:  node --test)
Needs Playwright for Python and AXE set to a local axe.min.js for the accessibility scan (without it the scan fails, it is not skipped).
The browser is chosen in tests/common.py: CHROME, else /usr/bin/google-chrome, else Playwright's own Chromium.
The pages are opened with bypass_csp, because the scan and Playwright's string predicates are scripts from outside the site;
the Content-Security-Policy itself is tested, without the bypass, in tests/test_shell.py.
"""
import asyncio, json, re, sys, tempfile
from pathlib import Path
from playwright.async_api import async_playwright
from common import AXE, AXE_MISSING, finish, launch

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765/'
PHOTOS = sorted(str(p) for p in (Path(__file__).parent.parent / 'video' / 'photos').glob('*.jpg'))
OTHER = str(Path(__file__).parent / 'fixtures' / 'cat_other.jpg')   # another framing of the same cat: mirrored and cropped
TAIL = str(Path(__file__).parent / 'fixtures' / 'cat_tail.jpg')     # the lower left of the same photo, no face: a clearly weaker cover
RESAVED = str(Path(__file__).parent / 'fixtures' / 'cat_close_resaved.jpg')   # video/photos/cat_close.jpg at 60% size and JPEG quality 70
TEXTS = json.load(open(Path(__file__).parent / 'fixtures' / 'text_scores.json'))   # made-up texts scored by the Python model
results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print(('PASS ' if ok else 'FAIL ') + name + (f'  [{detail}]' if detail and not ok else ''))


async def unfold(page, table):
    """On a phone the long sections of How it works start folded: opens the one that holds `table`, as a reader would, by its summary."""
    if not await page.evaluate("sel => document.querySelector(sel).closest('details.fold').open", table):
        await page.click(f'details.fold:has({table}) > summary')


async def record_adopted(page, target):
    # The outcome is recorded by shelter staff in a dialog: choose, continue, confirm.
    await target.click()
    await page.check('[name=outcome][value=adopted]')
    await page.click('#pay-go'); await page.click('#pay-go')
    if await page.locator('#modal #pay-x').is_visible():
        await page.click('#pay-x')


async def run(browser, width, height, mobile):
    label = 'mobile' if mobile else 'desktop'
    page = await browser.new_page(bypass_csp=True, viewport={'width': width, 'height': height}, has_touch=mobile)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('console', lambda m: errors.append(m.text) if m.type == 'error' and 'VerifyOutputSizes' not in m.text else None)
    await page.goto(URL)
    await page.wait_for_selector('#home-kpi .stat')
    text = lambda sel: page.locator(sel).first.text_content()   # also reads text folded inside a closed <details>


    # Overview: numbers are filled from the model files.
    # Expected values are worked out here from the same files, so a retrained model does not need a new test.
    meta, impact, head, funnel = [await page.evaluate("f => fetch('model/' + f).then(r => r.json())", f) for f in ('model_meta.json', 'impact.json', 'headline.json', 'funnel.json')]
    low, expected, high = (round(v) for v in funnel['net_to_shelters_rm'])

    def to_shelters(gift, rail=None):
        """What the funds calculator must show per 1,000 users in the expected case of funnel.json: the gifts less the fee of the rail (None: a partner pays it)."""
        donors = 1000 * funnel['conversion_pct'][1] / 100
        fee = funnel['rails'][rail]['flat_rm'] * donors + funnel['rails'][rail]['pct'] / 100 * donors * gift if rail else 0
        return 'RM %s' % f'{int(donors * gift - fee + 0.5):,}'
    reach, frac = impact['within']['20']
    # The Overview and the calculator lead with the cross-validated figures of headline.json; impact.json holds the same shipped model.
    cv, locked = head['cross_validated'], head['locked']
    kpi = await text('#home-kpi')
    check(f'{label}: overview shows AUC, reach, funds and cost', all(s in kpi for s in ['(AUC %.2f)' % cv['auc']['value'], '%.2f on rescuers it never saw' % locked['auc']['value'], '%.2f×' % cv['reach20_x']['value'],
                                                                                    '%.2f× on rescuers it never saw' % locked['reach20_x']['value'], f'RM {expected}', f'RM {low} to {high} in the low and high case', 'RM 0'])
          and abs(impact['within_shelter_lift_20'] - cv['reach20_x']['value']) < 1e-9, kpi)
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
    check(f'{label}: Profile Doctor starts with an empty state: no estimate and no Save button until the form is touched',
          await page.locator('#doc-out .risk').count() == 0 and await page.locator('#doc-empty').count() == 1 and not await page.is_visible('#save-listing'))
    await page.fill('[name=photos]', '1')   # the untouched form has no estimate
    await page.wait_for_selector('#doc-out .risk')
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
    await page.wait_for_function("document.querySelector('#doc-out .reads').textContent.toLowerCase().includes('the description')")
    reads = (await text('#doc-out .reads')).lower()
    check(f'{label}: the estimate reads the description', 'the description' in reads and 'no cover photo yet' in reads
          and await page.evaluate('furBoost.model.vector(furBoost.readForm()).at(-1)') != before, reads)
    # My shelter list: saved listings are ranked, the riskiest gets the boost, and the list survives a reload of the card.
    for i in (2, 0, 1):
        await page.click(f'#examples button >> nth={i}'); await page.click('#save-listing')
    rows = await page.locator('#sl-out tr').all_inner_texts()
    csv = await page.evaluate("decodeURIComponent(document.querySelector('#sl-csv').href)")
    check(f'{label}: the shelter list ranks saved listings and keeps the boost marker for lists of five or more', len(rows) == 4 and 'Unnamed dog' in rows[1] and 'boost first' not in rows[1].lower()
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
        check(f'{label}: photo picker marks the photo added first', (await text('#ph-out')).count('Added first') == 1 and 'cover than the starred photo' in await text('#ph-out'))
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
            await page.wait_for_selector('#second-out > p:not(.ph-progress, .skipped), #second-out .second-result', timeout=60000)
            out = await text('#second-out')
            check(f'{label}: Second Look, {what}', expect in out, out[:200])
            return out
        await page.click('#second [data-second="1"]')
        other = await page.inner_text('#second h3')
        cats = await page.eval_on_selector_all('#second [data-second]', "buttons => buttons.filter(b => b.textContent.includes('· cat')).map(b => b.dataset.second)")
        await page.click(f'#second [data-second="{cats[0]}"]')   # a cat: the fixtures are cat photos, and photos of the wrong species are refused
        check(f'{label}: Second Look is on a cat for the cat photos', '· cat' in await page.inner_text('#second [data-second].on'), await page.inner_text('#second [data-second].on'))
        check(f'{label}: Second Look lets the volunteer pick another animal', other != await page.inner_text('#second h3') and 'Second Look: choose' in other, other)
        pending = "JSON.parse(localStorage.fb_quest || '{}').pending || 0"
        before = await page.evaluate(pending)
        await hand_in([close], 'one photo gives nothing to choose from', 'one photo gives nothing to choose from')
        await hand_in([close, dark], 'a dark photo is not counted', 'darker than 99%')
        await hand_in([close, RESAVED], 'the same picture twice is not a choice', 'almost the same picture')
        out = await hand_in([TAIL, close], 'two different photos are counted and one is named as cover', 'Sent to the shelter')
        check(f'{label}: Second Look names the cover and stays within what was measured', 'Lead with cat_close.jpg' in out and 'not an experiment' in out and measured(out), out[:300])
        await hand_in([OTHER, close], 'the same animal again that day is not counted', 'was already handed in from this device today')
        await page.click(f'#second [data-second="{cats[1]}"]')   # the other cat
        await hand_in([TAIL, close], 'the same photos for another animal are not counted', 'almost the same picture as one handed in before')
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
        check(f'{label}: a pledge marks the fee as sponsored and moves no money', 'Fee sponsored (RM 150)' in cards and 'Not charged yet' in ledger and await raised() == before_raised, ledger[:200])
        check(f'{label}: no card has a "Record outcome" control until the staff view is switched on', await page.locator('#sp-list [data-home]').count() == 0)
        await page.check('#sp-staff-on')
        await record_adopted(page, page.locator('#sp-list article', has_text='Fee sponsored').locator('[data-home]'))
        due = await text('#sp-ledger')
        await page.click('#sp-later')
        ledger = await text('#sp-ledger')
        check(f'{label}: the pledge is charged only after the return window', 'Charged on' not in due and 'Charged on' in ledger and await raised() != before_raised, ledger[:200])

    await page.click('nav button[data-tab=about]')
    cover_note = await text('#cover-note')
    check(f'{label}: the cover table shows the measured slots and proposes the experiment', await page.locator('#cover tr').count() == 6 and 'equal: seen here' in await text('#cover')
          and 'apart: seen here' in await text('#cover') and 'not an experiment' in cover_note and 'random half' in cover_note, cover_note[:120])
    lev = await text('#levers')
    check(f'{label}: the lever table shows what does and does not go with a shorter wait', await page.locator('#levers tr').count() == 11 and lev.count('Shorter wait') == 2
          and lev.count('No difference seen') >= 6 and 'not experiments' in await text('#levers-note'), lev[:200])
    out_note = await text('#outside-note')
    check(f'{label}: the outside-studies table is shown', await page.locator('#outside tr').count() == 6 and 'een here' in await text('#outside') and 'not experiments' in out_note, out_note[:80])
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
    check(f'{label}: a gift is refused until the donor says where it goes if the animal is adopted first', 'Choose what happens to your gift' in await text('#pay-err') and 'Receipt' not in await text('#modal'), await text('#pay-err'))
    await page.check('[name=moved][value=next]'); await page.click('#pay-go')
    check(f'{label}: a receipt is shown', 'Receipt' in await text('#modal'))
    await page.click('#pay-x')
    check(f'{label}: the gift appears in the ledger and totals', 'RM 50' in await text('#sp-ledger') and total(await text('#sp-stats')) == raised_before + 50, await text('#sp-stats'))
    first = await text('#sp-list .pet b >> nth=0')
    await page.check('#sp-staff-on')
    await record_adopted(page, page.locator('#sp-list [data-home] >> nth=0'))
    check(f'{label}: when a pet goes home early its money moves to the next animal', f'Moved from {first}' in await text('#sp-ledger') and first != await text('#sp-list .pet b >> nth=0') and 'RM 50' in await text('#sp-list .pet >> nth=0'))

    # The plain JavaScript scorer must agree with ONNX Runtime on the original model file. The app runs the runtime in a worker
    # (js/photo-worker.js), so the test loads the vendored copy into the page itself.
    await page.add_script_tag(url=URL + 'vendor/ort.min.js')
    gap = await page.evaluate("""async () => {
        Object.assign(ort.env.wasm, {wasmPaths: new URL('vendor/', location.href).href, numThreads: 1});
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
    # A share counts once per animal and twice a day 20 s apart, so the day is filled with one share, the three photo-day dates
    # and a foster offer; one more action (a share for another animal) is then refused by the daily limit.
    # The Second Look hand-in above already counted as one of today's five, so here the route is one action shorter.
    today_before = await page.evaluate("JSON.parse(localStorage.fb_quest || '{}').today || 0")
    foster = await page.evaluate("[3, 5].map(n => { const d = new Date(Date.now() + n * 864e5); return [d.getFullYear(), d.getMonth() + 1, d.getDate()].map(v => String(v).padStart(2, '0')).join('-'); })")
    for mission in ('photoday', 'foster'):   # a sign-up needs a first name and a contact for the shelter
        await page.fill(f'#q-{mission}-name', 'Aisha'); await page.fill(f'#q-{mission}-contact', '012 345 6789')
    route = ['share', 'photoday', 'photoday', 'photoday', 'foster', 'share'][:6 - today_before]
    last = len(route) - 2   # the last action that counts
    check(f'{label}: the day starts with the Second Look hand-in as its only counted action', today_before == 1 and last >= 2, str(today_before))
    for i, mission in enumerate(route):
        if mission == 'share':
            await page.select_option('#q-share-pet', index=1 if i else 0)
        elif mission == 'photoday':
            await page.check('#q-days input:not(:disabled)')
        else:
            await page.fill('#q-foster-from', foster[0]); await page.fill('#q-foster-to', foster[1])
        button = page.locator(f'[data-mission={mission}]').first
        await button.evaluate("b => b.scrollIntoView({block: 'center', behavior: 'instant'})")
        box = await button.bounding_box()
        x, y = box['x'] + 20 + 9 * i, box['y'] + 8 + 3 * i
        if mobile:
            await page.touchscreen.tap(x, y)
        else:
            await page.mouse.move(x, y, steps=6)
            await page.mouse.click(x, y)
        if mobile and i == 2:
            check('mobile: a toast confirms the action when the status card is off screen', 'on' in (await page.get_attribute('#toast', 'class') or ''))
        await page.wait_for_timeout(350 + 170 * i)   # a person's pauses differ: the behaviour check reads the gaps between presses
        if i == last:
            counted = await page.evaluate("JSON.parse(localStorage.fb_quest || '{}').today || 0")
            check(f'{label}: every action up to the fifth of the day counts', counted == 5 and counted - today_before == last + 1 and 'Thanks' in await text('#qmsg'), f'{today_before} -> {counted}: ' + await text('#qmsg'))
    log = await text('#q-log')
    check(f'{label}: the daily cap stops the sixth action', '5 of 5' in log and 'Daily limit' in await text('#qmsg')
          and await page.evaluate("JSON.parse(localStorage.fb_quest || '{}').today") == 5, log[:200])
    await page.click('#q-verify')
    log = await text('#q-log')
    check(f'{label}: verification releases the matching pool', 'RM 10' in log and 'Verified' in log, log[:200])
    await page.click('#q-judges summary'); await page.click('#q-bot')
    check(f'{label}: a scripted burst is paused', 'Paused' in await text('#q-bot-out'))

    # Impact and funds calculators.
    await page.click('nav button[data-tab=impact]')
    imp = await text('#imp-out')
    # defaults: 100 animals, 20% budget, RM 60, 25%, evidence cross-validated (impact.json holds that curve, so the scale is 1)
    long = 100 * impact['within_base_rate']; scaled = reach * cv['reach20_x']['value'] / impact['within_shelter_lift_20']
    per = round(round(100 * frac) * 60 / (long * scaled * 0.25))
    check(f'{label}: impact shows the measured gain', '%.2f×' % cv['reach20_x']['value'] in imp.split('Two tests')[0] and f'RM {per:,}' in imp
          and await page.input_value('#imp [name=v]') == 'cv', imp[:200])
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
    check(f'{label}: funds calculator shows the monthly total', to_shelters(20, 'fpx') == f'RM {expected}' and to_shelters(20, 'fpx') in await text('#fun-out'))
    await page.fill('#fun [name=g]', '40')
    check(f'{label}: funds calculator reacts to inputs', to_shelters(40, 'fpx') in await text('#fun-out'), (await text('#fun-out'))[:80])
    await page.select_option('#fun [name=r]', 'qr')
    check(f'{label}: the QR rail loses half a percent of a gift', to_shelters(40, 'qr') in await text('#fun-out') and to_shelters(40, 'qr') != to_shelters(40, 'fpx') and '0.5%' in await text('#fun-rail'), (await text('#fun-out'))[:80])
    await page.select_option('#fun [name=r]', 'covered')
    check(f'{label}: with a partner paying the fees every ringgit arrives', to_shelters(40) in await text('#fun-out') and 'Every ringgit' in await text('#fun-rail'), (await text('#fun-out'))[:80])

    # How it works: the model ladder is filled from the results file of the full model.
    await page.click('nav button[data-tab=about]')
    await unfold(page, '#ladder')
    rows = await page.locator('#ladder tr').all_inner_texts()
    check(f'{label}: the model ladder shows the app model between the form-only and the full model',
          len(rows) == 5 and '%.3f' % meta['auc'] in rows[2] and 'to' in rows[4] and rows[1].split()[-3] < rows[2].split()[-3] < rows[3].split()[-3], ' | '.join(rows))

    await unfold(page, '#subgroups')
    sub = await page.locator('#subgroups tr:not(.group)').all_inner_texts()
    check(f'{label}: the subgroup table shows every group of the results file with its AUC',
          len(sub) == len(meta['subgroups']) + 1 and all('%.3f' % g['auc'] in row for g, row in zip(meta['subgroups'], sub[1:])) and 'lowest third' in await text('#subgroups-note'), ' | '.join(sub[:3]))

    leakage = await page.evaluate("fetch('model/leakage.json').then(r => r.json())"); dup = meta['duplicates']
    await unfold(page, '#checks')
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
    if not AXE:
        check(f'{label}: the WCAG A/AA scan ran', False, AXE_MISSING)
    else:
        await page.add_script_tag(path=AXE)
        for theme in ['dark', 'light']:
            if theme == 'light':
                await page.click('#theme')
            for tab in ['home', 'doctor', 'sponsor', 'quest', 'impact', 'about']:
                await page.click(f'nav button[data-tab={tab}]')
                await page.wait_for_selector(f'#{tab}.on')
                await page.wait_for_timeout(300)   # the tab fades in: colours are final only afterwards
                r = await page.evaluate("axe.run(document, {runOnly: ['wcag2a', 'wcag2aa']}).then(r => r.violations.map(v => v.id + ' x' + v.nodes.length + ': ' + v.nodes[0].html.slice(0, 90)))")
                check(f'{label}: no WCAG A/AA violations on {tab} ({theme})', not r, '; '.join(r))
    check(f'{label}: no JavaScript errors', not errors, '; '.join(errors)[:300])
    await page.close()


async def open_page(browser, width, height, mobile, storage=None, path=''):
    """A new page in a new browser context (so with its own storage). `storage` is put in localStorage before the first load only."""
    page = await browser.new_page(bypass_csp=True, viewport={'width': width, 'height': height}, has_touch=mobile)
    page.problems = []
    page.on('pageerror', lambda e: page.problems.append(str(e)))
    page.on('console', lambda m: page.problems.append(m.text) if m.type == 'error' else None)
    page.on('dialog', lambda d: (page.problems.append('browser dialog: ' + d.message), asyncio.ensure_future(d.dismiss())))
    if storage:
        await page.add_init_script('if (!sessionStorage.seeded) { sessionStorage.seeded = 1; for (const [k, v] of Object.entries(%s)) localStorage.setItem(k, v); }' % json.dumps(storage))
    await page.goto(URL + path)
    await page.wait_for_selector('#home-kpi .stat, #load-error:not([hidden])', state='attached')
    return page


async def regressions(browser, width, height, mobile):
    """Defects found by a QA review, one block each. Every block starts from a page with its own empty storage."""
    label = 'mobile' if mobile else 'desktop'
    size = (browser, width, height, mobile)
    in_view = """sel => { const el = document.querySelector(sel), box = el.getBoundingClientRect();
        const top = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
        return box.height > 0 && box.top >= 0 && box.bottom <= innerHeight && (top === el || el.contains(top)); }"""
    total = lambda t: int(re.search(r'RM ([\d,]+)\s*raised so far', t).group(1).replace(',', ''))

    # Sponsor: a gift counts once, also after it moves to the next animal; the dialog is usable and tidy.
    page = await open_page(*size)
    impact, funnel = [await page.evaluate("f => fetch('model/' + f).then(r => r.json())", f) for f in ('impact.json', 'funnel.json')]
    await page.click('nav button[data-tab=sponsor]')
    first = await page.inner_text('#sp-list .pet b >> nth=0')
    hero = await page.evaluate("document.querySelector('#home-meet h3').textContent")
    check(f'{label}: the Overview introduces the animal at the top of the sponsor list', first in hero, hero)
    await page.evaluate('window.scrollTo(0, 300)')
    await page.click('#sp-list [data-pet] >> nth=0')
    locked = await page.evaluate("getComputedStyle(document.documentElement).overflowY")
    check(f'{label}: the page behind the checkout does not scroll', locked == 'hidden', locked)
    check(f'{label}: the Pay button is in view without scrolling the checkout', await page.evaluate(in_view, '#pay-go'))
    await page.check('[name=moved][value=next]'); await page.click('#pay-go'); await page.click('#pay-x')
    focus = await page.evaluate("({tag: document.activeElement.tagName, pet: document.activeElement.dataset.pet, scroll: getComputedStyle(document.documentElement).overflowY})")
    check(f'{label}: closing a paid checkout returns focus to the Sponsor button and frees the page', focus['pet'] == '0' and focus['scroll'] != 'hidden', str(focus))
    await page.check('#sp-staff-on')
    await record_adopted(page, page.locator('#sp-list [data-home] >> nth=0'))
    stats, ledger = await page.inner_text('#sp-stats'), await page.inner_text('#sp-ledger')
    check(f'{label}: money moved to the next animal is not counted as raised twice', total(stats) == 20 and f'Moved from {first}' in ledger, stats)
    hero = await page.evaluate("document.querySelector('#home-meet h3').textContent")
    check(f'{label}: stats and the Overview follow when an animal goes home', '23' in stats and '1 adopted' in stats and first not in hero
          and await page.inner_text('#sp-list .pet b >> nth=0') in hero, stats + ' | ' + hero)
    # A gift larger than what is left to the goal is cut to what is left, and says so; Enter in the amount field pays.
    left = await page.evaluate("(() => { const m = document.querySelector('#sp-list .pet .meter').getAttribute('aria-label').match(/RM (\\d+) of RM (\\d+)/); return m[2] - m[1]; })()")
    await page.click('#sp-list [data-pet] >> nth=0')
    await page.click('.other summary'); await page.fill('#amt-custom', '1000')
    cap = await page.inner_text('#pay-cap')
    await page.check('[name=moved][value=next]')
    await page.press('#amt-custom', 'Enter')
    receipt = await page.inner_text('#modal')
    check(f'{label}: a gift above the goal is cut to what is left, says so, and Enter pays', f'RM {left}' in cap and 'Receipt' in receipt and f'only RM {left} was left' in receipt
          and 'fully funded' in receipt, cap + ' | ' + receipt[:200])
    await page.click('#pay-x')
    stats = await page.inner_text('#sp-stats')
    check(f'{label}: the capped gift is what the totals and the card show', total(stats) == 20 + left and 'Fully funded' in await page.inner_text('#sp-list .pet >> nth=0'), stats)
    check(f'{label}: focus stays on the card of a fully funded animal', await page.evaluate("document.activeElement.dataset.card") is not None)

    # Sponsor: with every animal gone home the screens say so, and "Reset demo" (asked inside the page) brings them back.
    names = []
    while await page.locator('#sp-list .pet').count():
        names += await page.locator('#sp-list .pet-head b').all_inner_texts()
        await page.evaluate("names => localStorage.setItem('fb_home', JSON.stringify(names))", names)
        await page.reload(); await page.wait_for_selector('#home-kpi .stat', state='attached')
    await page.click('nav button[data-tab=sponsor]')
    empty = [await page.inner_text('#sp-list'), await page.evaluate("document.querySelector('#second').textContent"), await page.evaluate("document.querySelector('#home-meet').textContent")]
    check(f'{label}: with every animal gone home, Sponsor, Second Look and the Overview say so', 'gone home' in empty[0] and 'no photo mission' in empty[1]
          and 'Everyone went home' in empty[2] and all('Reset demo' in t for t in empty) and await page.inner_text('#sp-stats >> .stat >> nth=0 >> b') == '0', ' | '.join(empty)[:300])
    await page.click('#sp-list [data-reset=ask]')
    asked = await page.inner_text('#sp-list')
    await page.click('#sp-list [data-reset=no]')
    check(f'{label}: Reset demo asks first, inside the page, and can be cancelled', 'Yes, reset' in asked and 'gone home' in await page.inner_text('#sp-list')
          and await page.evaluate("document.activeElement.dataset.reset") == 'ask', asked)
    await page.evaluate("localStorage.setItem('fb_theme', '\"dark\"'); localStorage.setItem('other_app', '1')")
    await page.click('footer [data-reset=ask]'); await page.click('footer [data-reset=yes]')
    await page.wait_for_selector('#sp-list .pet')
    kept = await page.evaluate("Object.keys(localStorage).sort().join()")
    check(f'{label}: Reset demo brings the animals back and clears only the demo\'s own data', await page.locator('#sp-list .pet').count() == 8 and kept == 'fb_theme,other_app'
          and total(await page.inner_text('#sp-stats')) == 0, kept)
    check(f'{label}: the sponsor fixes raise no errors and no browser dialogs', not page.problems, '; '.join(page.problems)[:300])
    await page.close()

    # One number per fact: the reach is the stored figure on every screen, and where two figures differ the page says why.
    page = await open_page(*size)
    head = await page.evaluate("fetch('model/headline.json').then(r => r.json())")
    lift = '%.2f×' % head['cross_validated']['reach20_x']['value']
    kpi = await page.inner_text('#home-kpi')
    await page.click('nav button[data-tab=impact]')
    imp, fun = await page.inner_text('#imp-out'), await page.inner_text('#fun-out')
    await page.click('nav button[data-tab=about]')
    await unfold(page, '#headline')
    await unfold(page, '#ladder')
    check(f'{label}: Overview, Impact and How it works show the same reach', lift in kpi and lift in imp.split('Two tests')[0] and lift in await page.inner_text('#headline tr.here')
          and lift in await page.inner_text('#ladder tr.here'), f'{lift} | {kpi} | {imp[:200]}')
    middle = 'RM %d' % round(funnel['net_to_shelters_rm'][1])
    check(f'{label}: the Overview and the funds calculator say which figure is the expected case', middle in kpi and f"expected case: {funnel['conversion_pct'][1]}% give RM {funnel['mean_gift_rm']:.0f}" in kpi and middle in fun
          and middle in await page.inner_text('#fun-point') and 'the expected case' in await page.inner_text('#fun-point') and 'median' not in await page.inner_text('#fun-point'), fun[:300])
    rates = ['%d%%' % round(100 * impact[k]) for k in ('within_base_rate', 'base_rate')]
    await page.click('nav button[data-tab=impact]')
    rate = await page.inner_text('#imp-rate')
    check(f'{label}: the Impact calculator explains its share of long-stayers against the Overview\'s', all(r in rate for r in rates) and rates[1] in await page.inner_text('#k-base'), rate)

    # Impact calculators: an empty, negative or huge field never shows NaN or a negative count.
    sane = lambda t: 'NaN' not in t and 'Infinity' not in t and not re.search(r'-\d', t)
    await page.fill('#imp [name=n]', '')
    kept_last = await page.inner_text('#imp-out')
    await page.fill('#imp [name=n]', '-50')
    low = await page.inner_text('#imp-out')
    await page.fill('#imp [name=n]', '99999999')
    high = await page.inner_text('#imp-out')
    await page.fill('#imp [name=k]', ''); await page.fill('#imp [name=d]', '-3'); await page.fill('#imp [name=c]', '1e9')
    odd = await page.inner_text('#imp-out')
    check(f'{label}: the impact calculator keeps the last value for an empty field and stays inside each field\'s range',
          'of 100 animals' in kept_last and 'of 5 animals' in low and 'of 2,000 animals' in high and all(sane(t) for t in (kept_last, low, high, odd)), f'{low[:80]} | {high[:80]} | {odd[:200]}')
    await page.press('#imp [name=c]', 'Tab')
    check(f'{label}: a field left out of range is put back in range', await page.input_value('#imp [name=c]') == '100' and await page.input_value('#imp [name=n]') == '2000')
    await page.fill('#fun [name=g]', ''); await page.fill('#fun [name=m]', '-4')
    blank = await page.inner_text('#fun-out')
    set_range = "([name, value]) => { const el = document.querySelector(`#fun [name=${name}]`); el.value = value; el.dispatchEvent(new Event('input', {bubbles: true})); }"
    await page.evaluate(set_range, ['c', '0.4']); await page.evaluate(set_range, ['v', '0'])
    one = await page.inner_text('#fun-out')
    check(f'{label}: the funds calculator survives odd input and writes "1 boost"', sane(blank) and sane(one) and '1 boost of' in one and '1 boosts' not in one, one[:120])
    check(f'{label}: the number fixes raise no errors', not page.problems, '; '.join(page.problems)[:300])

    # Skip link and history: "Skip to content" stays on the open tab; Back returns to the previous tab.
    await page.evaluate("document.querySelector('.skip').focus()")
    await page.keyboard.press('Enter')
    skip = await page.evaluate("({tab: document.querySelector('nav .on').dataset.tab, focus: document.activeElement.tagName, hash: location.hash})")
    await page.evaluate("location.hash = '#main'"); await page.wait_for_timeout(100)
    still = await page.evaluate("document.querySelector('nav .on').dataset.tab")
    check(f'{label}: Skip to content keeps the open tab and moves focus into it', skip == {'tab': 'impact', 'focus': 'MAIN', 'hash': '#impact'} and still == 'impact', f'{skip} {still}')
    await page.goto(URL); await page.wait_for_selector('#home-kpi .stat', state='attached')
    await page.click('nav button[data-tab=doctor]'); await page.click('nav button[data-tab=quest]')
    trail = []
    for _ in range(2):
        await page.go_back(); await page.wait_for_timeout(100)
        trail.append(await page.evaluate("document.querySelector('nav .on').dataset.tab + ' ' + [...document.querySelectorAll('.tab.on')].map(t => t.id).join()"))
    await page.go_forward(); await page.wait_for_timeout(100)
    trail.append(await page.evaluate("document.querySelector('nav .on').dataset.tab"))
    check(f'{label}: Back and Forward move between the tabs that were opened', trail == ['doctor doctor', 'home home', 'doctor'], str(trail))

    # Paw Quest: the first tile is as large as the others.
    await page.click('nav button[data-tab=quest]')
    sizes = await page.evaluate("[document.querySelector('#pts'), document.querySelectorAll('#q-log .stat b')[1]].map(el => getComputedStyle(el).fontSize)")
    check(f'{label}: the first Paw Quest tile is as large as the others', sizes[0] == sizes[1], str(sizes))

    # Profile Doctor: ages read well, out-of-range numbers are held in range, and a listing is saved once.
    await page.click('nav button[data-tab=doctor]')
    risk = lambda: page.evaluate('furBoost.model.risk(furBoost.readForm())')
    form = lambda: page.evaluate('(({Age, photos, Fee}) => ({Age, photos, Fee}))(furBoost.readForm())')
    await page.fill('[name=photos]', '0'); await page.fill('[name=Age]', '240'); edge = await risk()
    await page.fill('[name=photos]', '-5'); await page.fill('[name=Age]', '99999'); await page.fill('[name=Fee]', '-20')
    held = await form()
    check(f'{label}: Profile Doctor holds negative and absurd numbers inside each field\'s range', held == {'Age': 240, 'photos': 0, 'Fee': 0} and await risk() == edge, str(held))
    await page.fill('[name=Age]', '')
    check(f'{label}: an empty number field keeps its last value', (await form())['Age'] == 240 and 'NaN' not in await page.inner_text('#doc-out'))
    await page.fill('[name=Age]', '25'); await page.fill('[name=name]', 'Kopi')
    await page.dblclick('#save-listing')
    saved = await page.inner_text('#sl-out')
    check(f'{label}: a double click saves the listing once', await page.locator('#sl-out [data-remove]').count() == 1 and 'Already in your list' in await page.inner_text('#save-listing'), saved[:200])
    check(f'{label}: an age is written with at most one decimal', '2.1 years' in saved and not re.search(r'\d\.\d\d', saved.split('years')[0]), saved[:200])
    if not mobile:
        await page.click('#examples button >> nth=0'); await page.evaluate('window.scrollTo(0, 0)')
        fits = await page.evaluate("(() => { const card = document.querySelector('#doc-out'); return card.scrollHeight <= card.clientHeight + 1; })()")
        check('desktop: the result card shows the edits to try without a scroll of its own', fits and await page.evaluate(in_view, '#edits-title') and await page.evaluate(in_view, '#doc-out .edits li'))

    # Cover photo picker: what it leaves out is said, an unreadable file clears the cover, and two scores are told apart.
    if PHOTOS and not mobile:
        folder = Path(tempfile.mkdtemp())
        (folder / 'notes.txt').write_text('not a photo'); (folder / 'broken.jpg').write_bytes(b'not a jpeg')
        await page.set_input_files('#ph-in', [str(folder / 'notes.txt')])
        await page.wait_for_selector('#ph-out .skipped')
        check('desktop: the photo picker says a file is not an image', '1 file is not an image' in await page.inner_text('#ph-out'), await page.inner_text('#ph-out'))
        await page.set_input_files('#ph-in', PHOTOS[:3] + [OTHER, TAIL, RESAVED, str(folder / 'notes.txt')])
        await page.wait_for_selector('#ph-out .ph', timeout=60000)
        out = await page.inner_text('#ph-out .skipped') if await page.locator('#ph-out .skipped').count() else ''
        check('desktop: the photo picker says which files it left out', '1 file is not an image' in out and ('more was left out' in out) == (len(PHOTOS[:3]) + 3 > 6), out)
        cards = await page.evaluate("""[...document.querySelectorAll('#ph-out .ph')].filter(c => !c.querySelector('.warn')).map(c =>
            ({appeal: +c.textContent.match(/Appeal score (-?\\d+)/)[1], told: !!c.querySelector('.two-scores')}))""")
        differ = [any(b['appeal'] > a['appeal'] for b in cards[i + 1:]) or any(a['appeal'] > b['appeal'] for b in cards[:i]) for i, a in enumerate(cards)]
        notes = await page.locator('#ph-out > .ph-notes .two-scores').count()
        check('desktop: when a card\'s appeal score disagrees with its cover rank, the list says once that these are two scores', notes == (1 if any(differ) else 0) and len(cards) >= 2
              and await page.locator('#ph-out .two-scores').count() == notes, f'{notes} {cards}')
        await page.wait_for_function("document.querySelector('#doc-out .reads').textContent.includes('the cover photo')")
        await page.set_input_files('#ph-in', [str(folder / 'broken.jpg')])
        await page.wait_for_function("document.querySelector('#ph-out').textContent.includes('Could not score')", timeout=60000)
        check('desktop: after an unreadable photo the estimate no longer reads a cover', 'no cover photo yet' in (await page.inner_text('#doc-out .reads')).lower() and await page.evaluate('furBoost.getCover()') is None)
        check('desktop: the photo picker fixes raise no errors', not [p for p in page.problems if 'VerifyOutputSizes' not in p], '; '.join(page.problems)[:300])
    await page.close()

    # Old or damaged browser storage never stops the app.
    damaged = [
        {'fb_shelter': '{}', 'fb_ledger': '"abc"', 'fb_home': '{}', 'fb_pledge': '"x"', 'fb_fund': '[1]', 'fb_second': '{}',
         'fb_quest': '{"day": "x", "today": "q", "confirmed": "12", "pending": "a", "pendingActions": null, "pool": "z"}'},
        {'fb_shelter': '[null]', 'fb_ledger': '[null]', 'fb_home': '[3, null]', 'fb_pledge': '[]', 'fb_fund': '{"Coco": "x"}', 'fb_second': '[null, "a"]', 'fb_quest': '"s"'},
        {'fb_shelter': '[{"id": "x"}]', 'fb_ledger': '[{"id": 1}, {"id": "FB-1", "pet": "Coco", "method": "Card", "amount": "9"}]', 'fb_home': 'not json',
         'fb_pledge': '{"Coco": "a"}', 'fb_fund': '7', 'fb_quest': '{"confirmed": -5, "pool": 1e999}', 'fb_ab': '[]', 'fb_theme': '{}'},
    ]
    for i, storage in enumerate(damaged):
        page = await open_page(*size, storage=storage)
        state = await page.evaluate("""({error: !document.querySelector('#load-error').hidden, failed: document.querySelectorAll('.screen-error').length,
            kpi: document.querySelectorAll('#home-kpi .stat').length, pets: document.querySelectorAll('#sp-list .pet').length,
            list: document.querySelector('#sl-out').textContent, quest: document.querySelector('#q-log').textContent, stats: document.querySelector('#sp-stats').textContent,
            risk: document.querySelectorAll('#doc-out .risk').length, empty: document.querySelectorAll('#doc-empty').length, charts: document.querySelectorAll('#imp-chart svg, #cal-chart svg').length})""")
        check(f'{label}: damaged storage {i + 1} of {len(damaged)} leaves every screen working', not state['error'] and not state['failed'] and state['kpi'] == 4 and state['pets'] == 8
              and 'No animals yet' in state['list'] and 'NaN' not in state['quest'] + state['stats'] and 'RM 0' in state['stats'] and state['risk'] == 0 and state['empty'] == 1
              and state['charts'] == 2 and not page.problems, f'{state} {page.problems}'[:400])
        await page.close()

    # One screen that cannot start says so in its own tab; the others still work.
    page = await browser.new_page(bypass_csp=True, viewport={'width': width, 'height': height}, has_touch=mobile)
    await page.route('**/model/botfilter.json', lambda route: route.fulfill(content_type='application/json', body='{}'))
    await page.goto(URL); await page.wait_for_selector('#home-kpi .stat', state='attached')
    state = await page.evaluate("""({error: !document.querySelector('#load-error').hidden, quest: document.querySelectorAll('#quest .screen-error').length,
        others: document.querySelectorAll('.tab:not(#quest) .screen-error').length, pets: document.querySelectorAll('#sp-list .pet').length,
        imp: document.querySelector('#imp-out').textContent.length, about: document.querySelectorAll('#ladder tr').length})""")
    check(f'{label}: a screen that cannot start does not blank the others', state == {'error': False, 'quest': 1, 'others': 0, 'pets': 8, 'imp': state['imp'], 'about': 5} and state['imp'] > 100, str(state))
    await page.close()


async def main():
    async with async_playwright() as p:
        browser = await launch(p)
        check('fixtures: the three photos of video/photos and the three of tests/fixtures are there', len(PHOTOS) >= 3 and all(Path(f).is_file() for f in (OTHER, TAIL, RESAVED)), str(PHOTOS))
        await run(browser, 1280, 800, False)
        await run(browser, 390, 844, True)
        await regressions(browser, 1280, 800, False)
        await regressions(browser, 390, 844, True)
        await browser.close()
    finish(results)

asyncio.run(main())
