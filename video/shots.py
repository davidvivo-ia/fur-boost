"""Gallery screenshots and the social card. Serve docs/ on port 8765 first, then: python video/shots.py"""
import asyncio, os
from pathlib import Path
from playwright.async_api import async_playwright

ROOT = Path(__file__).parent.parent
PHOTOS = sorted(str(p) for p in (ROOT / 'video' / 'photos').glob('*.jpg'))
OUT = ROOT / 'docs' / 'media'
CARD = """<body style="margin:0;width:1120px;height:560px;background:#faf6f1;font-family:Inter,system-ui,sans-serif;color:#231c17">
<div style="padding:64px 72px 0"><div style="display:flex;align-items:center;gap:18px;font-size:40px;font-weight:800">
<svg width="60" height="60" viewBox="0 0 32 32"><rect width="32" height="32" rx="9" fill="#c2410c"/><g fill="#fff"><ellipse cx="10" cy="13" rx="2.6" ry="3.3"/><ellipse cx="16" cy="10.5" rx="2.6" ry="3.3"/><ellipse cx="22" cy="13" rx="2.6" ry="3.3"/><path d="M16 15.5c-3.6 0-6.6 3.2-6.6 6 0 1.9 1.5 2.9 3.2 2.9 1.3 0 2.2-.6 3.4-.6s2.100.6 3.400.6c1.700 0 3.200-1 3.200-2.900 0-2.800-3-6-6.600-6z"/></g></svg>Fur Boost</div>
<div style="font-size:66px;font-weight:800;line-height:1.08;letter-spacing:-2px;margin-top:34px">Find the pets who will wait longest. <span style="color:#c2410c">Fund the help they need.</span></div></div>
<div style="position:absolute;left:0;right:0;bottom:0;padding:26px 72px;background:#fff;border-top:1px solid #eadfd5;font-size:27px;font-weight:700">AUC 0.78 &nbsp;·&nbsp; 1.86× more long-stayers reached &nbsp;·&nbsp; $0 hosting</div></body>"""


async def main():
    async with async_playwright() as p:
        chrome = os.environ.get('CHROME')
        b = await p.chromium.launch(**({'executable_path': chrome, 'args': ['--no-sandbox']} if chrome else {}))
        pg = await b.new_page(viewport={'width': 1280, 'height': 800}, device_scale_factor=2, color_scheme='light')
        shot = lambda name: pg.screenshot(path=str(OUT / f'shot-{name}.png'))
        top = lambda sel, gap=110: pg.evaluate("([s, g]) => scrollTo({top: document.querySelector(s).getBoundingClientRect().top + scrollY - g, behavior: 'instant'})", [sel, gap])
        await pg.goto('http://localhost:8765/'); await pg.wait_for_selector('#home-kpi .stat'); await pg.wait_for_timeout(400)
        await shot('overview')

        await pg.click('nav button[data-tab=doctor]')
        await pg.click('#examples button >> nth=1')                              # "Adult cat, some gaps": bars in both directions
        await pg.wait_for_timeout(500); await shot('doctor')
        await pg.set_input_files('#ph-in', PHOTOS[:3]); await pg.wait_for_selector('#ph-out .ph', timeout=60000)
        await top('#photo-tool'); await pg.wait_for_timeout(600); await shot('photo')

        await pg.click('nav button[data-tab=sponsor]'); await pg.click('#sp-list button >> nth=0'); await pg.click('.amt >> nth=2')
        await pg.wait_for_timeout(400); await shot('sponsor')
        await pg.click('#pay-x')

        await pg.click('nav button[data-tab=quest]')
        for i, (dx, dy) in enumerate([(40, 12), (93, 20), (61, 27)]):          # three human-like clicks
            box = await pg.locator('#quests button').nth(i).bounding_box()
            await pg.mouse.move(box['x'] + dx, box['y'] + dy, steps=7); await pg.mouse.click(box['x'] + dx, box['y'] + dy)
            await pg.wait_for_timeout(500 + 230 * i)
        await pg.click('#q-verify'); await pg.click('#q-bot')
        await top('#q-log', 100); await pg.wait_for_timeout(400); await shot('quest')

        await pg.click('nav button[data-tab=impact]'); await top('#imp', 100); await pg.wait_for_timeout(400); await shot('impact')
        await pg.click('nav button[data-tab=about]'); await top('#cal-chart', 190); await pg.wait_for_timeout(400); await shot('model')

        card = await b.new_page(viewport={'width': 1120, 'height': 560})
        await card.set_content(CARD); await card.screenshot(path=str(OUT / 'card.png'))
        await b.close()

asyncio.run(main())
