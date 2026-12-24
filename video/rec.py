"""Records the scenes of the video. Serve docs/ on port 8765 first, run tts.py, then: WORK=<folder> python video/rec.py [scene ids]

Each scene of script.json is filmed by stepping through the app and taking JPEG frames (1920x1080: a 1280x720 page at device scale 1.5).
Nothing is drawn into the page. Beside the frames, frames/<id>/meta.json keeps the time of every frame and what the pointer did:
where it moved, where it clicked, and which part of the page to zoom onto. compose.py draws the pointer, the zoom and the captions from it.
The sentence times come from timing.json (written by tts.py), so each action happens while its sentence is spoken.
CHROME names the browser binary (default /usr/bin/google-chrome)."""
import asyncio, json, os, shutil, sys, time
from pathlib import Path
from playwright.async_api import async_playwright

HERE = Path(__file__).resolve().parent
WORK = Path(os.environ.get('WORK', '.'))
APP = 'http://localhost:8765/'
FIX = HERE.parent / 'tests' / 'fixtures'
PHOTOS = [str(FIX / n) for n in ('cat_tail.jpg', 'cat_close_resaved.jpg', 'cat_other.jpg')]   # the weaker crop first: it stands for the current cover
S = json.load(open(HERE / 'script.json')); T = json.load(open(WORK / 'timing.json')); only = sys.argv[1:]
W, H = 1280, 720
STYLE = 'html{scroll-behavior:smooth}'   # a recording aid: scrolling glides instead of jumping
REWRITE = ('Coco is a calm, friendly dog of two years who loves short walks and naps in the sun. She is healthy, vaccinated and medium sized. '
           'She would suit a quiet home with a small garden and patient people.')


class Scene:
    def __init__(self, pg, sid):
        self.pg, self.id, self.t = pg, sid, T[sid]
        self.dir = WORK / 'frames' / sid; shutil.rmtree(self.dir, ignore_errors=True); self.dir.mkdir(parents=True)
        self.times, self.moves, self.zooms, self.clicks = [], [], [], []
        self.pos = (760.0, 430.0); self.on = False; self.stop = False; self.t0 = None

    def now(self): return time.perf_counter() - self.t0
    def s(self, i): return self.t['sents'][i]['start']

    async def cap(self):
        while not self.stop:
            if self.on:
                t = time.perf_counter()
                await self.pg.screenshot(path=str(self.dir / f'{len(self.times):05d}.jpg'), type='jpeg', quality=90); self.times.append(t - self.t0)
                await asyncio.sleep(max(0.005, 1 / 12 - (time.perf_counter() - t)))
            else: await asyncio.sleep(0.02)

    async def start(self):
        await self.pg.mouse.move(*self.pos); self.t0 = time.perf_counter(); self.on = True; self.task = asyncio.create_task(self.cap())

    async def at(self, t):
        """Waits until the scene clock shows t seconds."""
        d = t - self.now()
        if d > 0: await asyncio.sleep(d)
        elif d < -0.6: print(f'  {self.id}: {-d:.1f} s late for {t:.1f}')

    async def wait(self, d): await asyncio.sleep(d)

    async def box(self, sel):
        loc = self.pg.locator(sel).first if isinstance(sel, str) else sel
        b = await loc.bounding_box()
        if not b: raise RuntimeError(f'{self.id}: nothing visible for {sel}')
        return b

    async def move(self, sel, fx=0.5, fy=0.5, dur=0.7):
        """Moves the pointer onto an element (or to a point) in dur seconds."""
        if isinstance(sel, tuple): x, y = sel
        else:
            b = await self.box(sel); x, y = b['x'] + b['width'] * fx, b['y'] + b['height'] * fy
        x0, y0 = self.pos; t = self.now(); self.moves.append([round(t, 3), round(t + dur, 3), x0, y0, x, y])
        n = max(2, int(dur * 15))
        for i in range(1, n + 1):
            e = i / n; e = e * e * (3 - 2 * e)
            await self.pg.mouse.move(x0 + (x - x0) * e, y0 + (y - y0) * e); await asyncio.sleep(dur / n)
        self.pos = (x, y)

    async def click(self, sel, fx=0.5, fy=0.5, dur=0.7, real=True):
        await self.move(sel, fx, fy, dur); await asyncio.sleep(0.12); self.clicks.append([round(self.now(), 3), *self.pos])
        if real: await self.pg.mouse.click(*self.pos)

    async def zoom(self, sel=None, scale=1.0, dur=0.9, dy=0, side=None):
        """Zooms onto an element (compose.py does the zoom). No element: back to the whole page.
        side 'left' or 'right' keeps that edge of the element in the picture when the element is wider than the zoomed view."""
        if sel is None: cx, cy = W / 2, H / 2
        else:
            b = await self.box(sel); cx, cy = b['x'] + b['width'] / 2, b['y'] + b['height'] / 2 + dy
            if side == 'left': cx = b['x'] - 36 + W / scale / 2
            if side == 'right': cx = b['x'] + b['width'] + 36 - W / scale / 2
        self.zooms.append([round(self.now(), 3), cx, cy, scale, dur])

    async def top(self, sel, gap=115, smooth=True, wait=0.8):
        await self.pg.evaluate("([s, g, b]) => scrollTo({top: document.querySelector(s).getBoundingClientRect().top + scrollY - g, behavior: b})", [sel, gap, 'smooth' if smooth else 'instant'])
        await asyncio.sleep(wait)

    async def centre(self, sel, wait=0.8, smooth=True):
        loc = self.pg.locator(sel).first if isinstance(sel, str) else sel
        await loc.evaluate("(e, b) => e.scrollIntoView({block: 'center', behavior: b})", 'smooth' if smooth else 'instant'); await asyncio.sleep(wait)

    async def type(self, sel, text, delay=60, clear=True):
        await self.click(sel, dur=0.5)
        if clear: await self.pg.keyboard.press('Control+A')
        await self.pg.keyboard.type(text, delay=delay)

    async def finish(self):
        await self.at(self.t['dur'] + 0.15); self.stop = True; await self.task
        json.dump({'frames': [round(t, 3) for t in self.times], 'moves': self.moves, 'zooms': self.zooms, 'clicks': self.clicks, 'dur': self.t['dur']}, open(self.dir / 'meta.json', 'w'))
        span = self.times[-1] - self.times[0]; print(self.id, 'frames', len(self.times), 'span %.1f' % span, 'fps %.1f' % (len(self.times) / span))


async def open_app(pg, tab):
    await pg.goto(APP); await pg.wait_for_selector('#home-kpi .stat', state='attached', timeout=20000)
    await pg.add_style_tag(content=STYLE)
    if tab != 'home': await pg.click(f'nav button[data-tab={tab}]')
    await pg.wait_for_timeout(500)


async def fill_listing(pg):
    """The listing typed in the doctor scene, for the scene that follows it."""
    await pg.select_option('[name=Type]', '2'); await pg.fill('[name=name]', 'Luna'); await pg.fill('[name=Age]', '36')
    await pg.fill('[name=photos]', '1'); await pg.fill('[name=rescuer_listings]', '8'); await pg.check('[name=vacc_yes]')
    await pg.fill('[name=desc]', 'Luna is a quiet cat, found near a market.'); await pg.wait_for_selector('#doc-out .risk')


async def home(c):
    pg = c.pg; await open_app(pg, 'home'); await c.start()
    await c.at(c.s(0) + 0.4); await c.move('#k-base', 0.6, 1.5, dur=0.9); await c.zoom('.hero p', 1.5, dy=-10, side='left')
    await c.at(c.s(1) - 0.5); await c.zoom('.hero .preview', 1.45, 1.1, dy=-10); await c.move('#home-meet', 0.75, 0.25, dur=1.0)
    await c.at(c.s(2) - 0.3); await c.zoom(); await c.wait(1.2)
    await c.move('.hero [data-go=doctor]', 0.5, 0.7, dur=1.0)
    await c.at(c.t['dur'] - 0.75); await c.click('.hero [data-go=doctor]', 0.5, 0.7, dur=0.1)


async def doctor(c):
    pg = c.pg; await open_app(pg, 'doctor'); await c.start()
    await c.zoom('#pf', 1.12, 0.8, dy=-70, side='left')
    await c.at(c.s(0)); await c.click('[name=Type]', dur=0.6, real=False); await pg.select_option('[name=Type]', '2')
    await c.type('[name=name]', 'Luna', 80); await c.type('[name=Age]', '36', 110)
    await c.type('[name=photos]', '1'); await c.type('[name=rescuer_listings]', '8')
    await c.click('label:has([name=vacc_yes])', 0.2, dur=0.5)
    await c.at(c.s(1) - 0.9); await c.click('[name=desc]', 0.3, 0.3, dur=0.5)
    await c.zoom('#doc-out', 1.5, dy=-60, side='right')
    await pg.keyboard.type('Luna is a quiet cat, found near a market.', delay=75)
    await c.at(c.s(2) - 0.5); await c.move('#doc-out', 0.06, 0.5, dur=0.7)
    await pg.evaluate("scrollTo({top: 165, behavior: 'smooth'})"); await c.wait(0.7)
    inner = "t => { const b = document.querySelector('#doc-body'), e = [...b.querySelectorAll('h3, h4, summary, b, strong')].find(x => x.textContent.trim().startsWith(t)); b.scrollTo({top: e.getBoundingClientRect().top - b.getBoundingClientRect().top + b.scrollTop - 12, behavior: 'smooth'}); }"
    await c.zoom('#doc-out', 1.4, dy=0, side='right'); await pg.evaluate(inner, 'What moves this estimate')
    await c.at(c.s(2) + 2.4); await pg.evaluate(inner, 'Edits to try')
    await c.at(c.s(3) - 0.2); await pg.evaluate(inner, 'Copy improved description'); await c.wait(1.0)
    await c.click('#copy-btn', 0.6, 0.7, dur=0.8)


async def photo(c):
    pg = c.pg; await open_app(pg, 'doctor'); await fill_listing(pg); await pg.wait_for_timeout(700)
    await c.top('#photo-tool', 112, False, 0.5); await c.start()   # the page is short until the photos are in, so the picker sits low
    await c.at(c.s(0) + 1.2); await c.click('label.drop', 0.5, 0.75, dur=0.9, real=False)
    await pg.set_input_files('#ph-in', PHOTOS); await pg.wait_for_selector('#ph-out .ph', timeout=120000)
    await c.at(c.s(0) + 4.3); await c.top('#ph-out', 125)
    await c.at(c.s(1) - 0.2); await c.move('#ph-out .ph:has(.badge.best)', 0.9, 0.5, dur=0.8); await c.zoom('#ph-out .ph:has(.badge.best)', 1.3, dy=10, side='left')
    await c.at(c.s(1) + 2.3); await c.zoom(None, 1.0, 0.5); await c.centre('#ph-out .swap-advice', 0.9)
    await c.move('#ph-out .swap-advice b', 0.5, 1.6, dur=0.6); await c.zoom('#ph-out .swap-advice', 1.3, dy=10, side='left')
    await c.at(c.s(2) - 0.5); await c.zoom(None, 1.0, 0.5); await c.click('nav button[data-tab=about]', dur=0.6)
    await c.top('#how-cover', 118, False, 0.3)
    cell = lambda r: f'#cover tr:nth-child({r}) td:nth-child(2)'
    await c.move(cell(2), 0.8, 0.75, dur=0.9); await c.zoom('#cover', 1.3, dy=10, side='left')
    await c.at(c.s(2) + 3.6); await c.move(cell(3), 0.8, 0.75, dur=0.7)
    await c.at(c.s(2) + 5.4); await c.move(cell(5), 0.8, 0.75, dur=0.7); await c.zoom('#cover tr:nth-child(5)', 1.6, dy=-50, side='left')
    await c.at(c.s(3) + 0.3); await c.zoom('#cover', 1.3, dy=10, side='left')


async def sponsor(c):
    pg = c.pg; await open_app(pg, 'sponsor'); await pg.wait_for_selector('#sp-list .pet'); await c.start()
    card = pg.locator('#sp-list article', has=pg.locator('[data-fee]')).first
    name = await card.locator('.pet-head b').inner_text()
    await c.at(c.s(0)); await c.move('#sp-stats', 0.3, 0.9, dur=0.8); await c.top('#sp-list', 118, wait=0.9); await c.move('#sp-list article >> nth=0', 0.5, 0.75, dur=0.8)
    await c.at(c.s(1) - 0.3); await c.centre(card.locator('[data-fee]'), 0.8); await c.click(card.locator('[data-fee]'), 0.5, 0.7, dur=0.8)
    await c.at(c.s(1) + 2.6); await c.zoom('#pay-terms', 1.35, dy=-20); await c.click('.amt[data-amount="50"]', 0.5, 0.75, dur=0.7)
    await c.at(c.s(2) - 0.2); await c.move('#pay-terms', 0.1, 1.05, dur=0.7)
    await c.at(c.s(3) - 1.9); await c.click('#pay-go', 0.5, 0.7, dur=0.7)
    await c.at(c.s(3) + 0.2); await c.click('#pay-x', 0.5, 0.7, dur=0.6); await c.zoom(None, 1.0, 0.6)
    await c.centre('#sp-staff-on', 0.75); await c.click('label:has(#sp-staff-on)', 0.02, 0.5, dur=0.6)
    home = pg.locator('#sp-list article', has=pg.locator('.pet-head b', has_text=name)).locator('[data-home]')
    await c.centre(home, 0.8); await c.click(home, 0.5, 0.7, dur=0.6); await c.zoom('#pay-title', 1.2, 0.6, dy=200)
    await c.click('label:has([name=outcome][value=adopted])', 0.05, 0.3, dur=0.6); await c.wait(0.5)
    await c.click('#pay-go', 0.5, 0.7, dur=0.6); await c.wait(1.0); await c.click('#pay-go', 0.5, 0.7, dur=0.5); await c.wait(0.5)
    await c.zoom(None, 1.0, 0.5); await c.top('#sp-ledger', 250, wait=0.9); await c.move('#sp-ledger tr:nth-child(2) td:last-child', 0.3, 1.0, dur=0.6); await c.zoom('#sp-ledger', 1.12, dy=30)


async def quest(c):
    pg = c.pg; await open_app(pg, 'quest'); await pg.wait_for_selector('#q-strip .stat')
    await pg.fill('#q-rewrite-text', REWRITE); await pg.evaluate('scrollTo({top: 0, behavior: "instant"})'); await pg.wait_for_timeout(3300); await c.start()
    await c.at(c.s(0) + 0.3); await c.top('#quests', 112, wait=0.9)
    await c.move('[data-mission=share]', 0.5, 0.8, dur=0.7)
    await c.at(c.s(0) + 3.0); await c.move('#q-rewrite-text', 0.9, 0.9, dur=0.9)
    await c.at(c.s(0) + 4.6); await c.click('[data-mission=rewrite]', 0.4, 0.7, dur=0.7)
    await c.at(c.s(0) + 6.2); await c.centre('[data-mission=foster]', 0.9); await c.move('[data-mission=foster]', 0.4, 0.7, dur=0.6)
    await c.at(c.s(0) + 7.8); await c.centre('[data-mission=photoday]', 0.8); await c.move('[data-mission=photoday]', 0.4, 0.7, dur=0.6)
    await c.at(c.s(1) - 0.3); await c.centre('#q-verify', 0.8); await c.zoom('#q-verify', 1.25, dy=-40, side='left')
    await c.at(c.s(1) + 1.3); await c.click('#q-verify', 0.5, 0.7, dur=0.7)
    await c.at(c.s(2) - 0.9); await c.zoom(None, 1.0, 0.5); await c.click('#q-judges summary', 0.1, 0.7, dur=0.6)
    await c.centre('#q-bot', 0.55); await c.click('#q-bot', 0.5, 0.7, dur=0.5)
    await pg.wait_for_function("document.querySelector('#q-bot-out').textContent.includes('Paused at the script')")
    await c.centre('#q-bot-out', 0.6); await c.move('#q-bot-out', 0.3, 1.1, dur=0.5); await c.zoom('#q-bot-out', 1.14)


async def evidence(c):
    pg = c.pg; await open_app(pg, 'home'); await c.top('#home-kpi', 150, False, 0.4); await c.start()
    tile = lambda i: f'#home-kpi .stat >> nth={i}'
    await c.at(c.s(0) + 0.5); await c.move(tile(0), 0.9, 0.93, dur=1.0)
    await c.at(c.s(1) - 0.4); await c.zoom(tile(0), 1.8, 1.0, dy=10)
    await c.at(c.s(2) - 0.5); await c.zoom(tile(1), 1.8, 1.1, dy=10); await c.move(tile(1), 0.9, 0.93, dur=1.0)
    await c.at(c.s(3) - 0.6); await c.zoom(None, 1.0, 0.5); await c.click('nav button[data-tab=impact]', 0.5, 0.7, dur=0.6)
    await c.top('#alloc', 190, False, 0.3); await c.move('#alloc', 0.6, 0.12, dur=0.8); await c.zoom('#alloc', 1.12, dy=40)
    await c.at(c.s(3) + 4.6); await c.move('#alloc', 0.93, 0.17, dur=0.9)
    await c.at(c.s(3) + 8.6); await c.move('#alloc', 0.93, 1.02, dur=0.9)


async def cost(c):
    pg = c.pg; await open_app(pg, 'home'); await c.top('#home-kpi', 150, False, 0.4); c.pos = (560.0, 330.0); await c.start()
    await c.at(c.s(0)); await c.move('#home-kpi .stat >> nth=3', 0.9, 0.93, dur=0.9); await c.zoom('#home-kpi .stat >> nth=3', 1.8, 1.0, dy=10)


async def card(c):
    await c.pg.goto((HERE / 'slides.html').as_uri() + '#' + c.id); await c.pg.wait_for_timeout(400)
    await c.pg.screenshot(path=str(c.dir / '00000.png'))
    json.dump({'frames': [0], 'moves': [], 'zooms': [], 'clicks': [], 'dur': c.t['dur'], 'card': True}, open(c.dir / 'meta.json', 'w')); print(c.id, 'card')


KINDS = {'card': card, 'home': home, 'doctor': doctor, 'photo': photo, 'sponsor': sponsor, 'quest': quest, 'evidence': evidence, 'cost': cost}


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
        for s in S:
            if only and s['id'] not in only: continue
            ctx = await b.new_context(viewport={'width': W, 'height': H}, device_scale_factor=1.5, bypass_csp=True, color_scheme='light')
            await ctx.grant_permissions(['clipboard-read', 'clipboard-write'])
            c = Scene(await ctx.new_page(), s['id']); c.pg.set_default_timeout(10000)
            await KINDS[s['kind']](c)
            if s['kind'] != 'card': await c.finish()
            await ctx.close()
        await b.close()

asyncio.run(main())
