"""End-to-end smoke test for the Fur Boost web app.

Serve docs/ locally, then run:  python tests/smoke.py http://localhost:8765/
Needs Playwright for Python. Set CHROME to a Chrome/Chromium binary if Playwright has no bundled browser,
and AXE to a local axe.min.js to add the accessibility scan.
"""
import asyncio, os, sys
from pathlib import Path
from playwright.async_api import async_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765/'
PHOTOS = sorted(str(p) for p in (Path(__file__).parent.parent / 'video' / 'photos').glob('*.jpg'))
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
    kpi = await text('#home-kpi')
    check(f'{label}: overview shows AUC, reach, funds and cost', all(s in kpi for s in ['0.76', '×', 'RM 485', 'RM 0']), kpi)
    check(f'{label}: overview preview lists 4 animals', await page.locator('#home-top .row').count() == 4)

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
    await page.click('#ab')
    check(f'{label}: A/B test plan is saved', 'saved' in await text('#ab-msg'))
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

    # Sponsor: validation, payment, receipt, ledger, keyboard.
    await page.click('nav button[data-tab=sponsor]')
    await page.click('#sp-list button >> nth=0')
    check(f'{label}: checkout dialog opens with focus inside', await page.evaluate("document.querySelector('#modal').contains(document.activeElement)"))
    await page.keyboard.press('Escape')
    check(f'{label}: Escape closes the checkout', not await page.is_visible('#modal'))
    await page.click('#sp-list button >> nth=0')
    await page.fill('#amt-custom', '0'); await page.click('#pay-go')
    check(f'{label}: an invalid amount is refused', 'between RM 1' in await text('#pay-err'))
    await page.click('.amt >> nth=2'); await page.click('#pay-go')
    check(f'{label}: a receipt is shown', 'Receipt' in await text('#modal'))
    await page.click('#pay-x')
    check(f'{label}: the gift appears in the ledger and totals', 'RM 50' in await text('#sp-ledger') and 'RM 50' in await text('#sp-stats'))

    # The plain JavaScript scorer must agree with ONNX Runtime on the original model file (the runtime is loaded by the photo picker).
    gap = await page.evaluate("""async () => {
        await phLoad();
        const profiles = [readForm(), {...readForm(), Type: 2, Age: 3, photos: 6, vacc_yes: 1}, {...readForm(), Age: 96, Fee: 150, Quantity: 3}];
        const js = await score(profiles), rows = profiles.map(vector);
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
    check(f'{label}: impact shows the measured gain', '1.74×' in imp and 'RM 790' in imp, imp[:200])
    check(f'{label}: funds calculator shows the monthly total', 'RM 504' in await text('#fun-out'))
    await page.fill('#fun [name=g]', '40')
    check(f'{label}: funds calculator reacts to inputs', 'RM 824' in await text('#fun-out'), (await text('#fun-out'))[:80])

    # Accessibility scan (WCAG 2 A and AA) on every tab.
    axe = os.environ.get('AXE')
    if axe:
        await page.add_script_tag(path=axe)
        for tab in ['home', 'doctor', 'sponsor', 'quest', 'impact', 'about']:
            await page.click(f'nav button[data-tab={tab}]')
            await page.wait_for_timeout(300)
            r = await page.evaluate("axe.run(document, {runOnly: ['wcag2a', 'wcag2aa']}).then(r => r.violations.map(v => v.id + ' x' + v.nodes.length + ': ' + v.nodes[0].html.slice(0, 90)))")
            check(f'{label}: no WCAG A/AA violations on {tab}', not r, '; '.join(r))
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
