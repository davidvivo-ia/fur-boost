"""Records the scenes of the video. Serve docs/ on port 8765 first, run tts.py, then: WORK=<folder> python video/rec.py [scene ids]

Each scene of script.json is filmed by stepping through the app and taking JPEG frames (1920x1080: a 1280x720 page at device scale 1.5).
Only the page is filmed: no browser window, no address bar. Nothing is drawn into the page. Beside the frames, frames/<id>/meta.json keeps the time of every frame and what the pointer did:
where it moved, where it clicked, and which part of the page to zoom onto. compose.py draws the pointer, the zoom and the captions from it.
The sentence times come from timing.json (written by tts.py), so each action happens while its sentence is spoken.
CHROME names the browser binary (default /usr/bin/google-chrome)."""
import asyncio, json, os, shutil, sys, time
from pathlib import Path
from playwright.async_api import async_playwright

HERE = Path(__file__).resolve().parent
WORK = Path(os.environ.get('WORK', '.'))
APP = 'http://localhost:8765/'
S = json.load(open(HERE / 'script.json')); T = json.load(open(WORK / 'timing.json')); only = sys.argv[1:]
W, H = 1280, 720
STYLE = 'html{scroll-behavior:smooth}'   # a recording aid: scrolling glides instead of jumping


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

    async def zoom(self, sel=None, scale=1.0, dur=0.9, dy=0, side=None, left=None, topy=None):
        """Zooms onto an element (compose.py does the zoom). No element: back to the whole page.
        side 'left' or 'right' keeps that edge of the element in the picture when the element is wider than the zoomed view.
        left and topy (page pixels) place the left and upper edge of the view instead, so that the cut falls between two columns and not through text."""
        if sel is None: cx, cy = W / 2, H / 2
        else:
            b = await self.box(sel); cx, cy = b['x'] + b['width'] / 2, b['y'] + b['height'] / 2 + dy
            if side == 'left': cx = b['x'] - 36 + W / scale / 2
            if side == 'right': cx = b['x'] + b['width'] + 36 - W / scale / 2
        if left is not None: cx = left + W / scale / 2
        if topy is not None: cy = topy + H / scale / 2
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


async def open_(c):
    """Brownie and her waiting figure from the first frame, then the share of all listed pets."""
    pg = c.pg; await open_app(pg, 'home'); await pg.wait_for_selector('#home-meet h3'); c.pos = (1100.0, 300.0)
    card = dict(left=660, topy=146)                                              # the preview card alone: the view starts in the gap beside the headline
    await c.start(); await c.zoom('#home-meet', 2.05, 0.01, **card)
    await c.at(c.s(0) + 0.3); await c.move('#home-meet h3', 0.75, 0.6, dur=1.0)
    await c.at(c.s(0) + 2.6); await c.move('#home-meet svg', 0.72, 0.6, dur=1.0)
    await c.at(c.s(1) - 0.3); await c.move('#home-meet p b', 0.5, 1.5, dur=1.0)
    await c.at(c.s(1) + 1.6); await c.move('#home-meet p', 0.75, 0.3, dur=1.0)
    await c.at(c.s(1) + 3.4); await c.move('#home-meet p', 0.3, 0.62, dur=1.0)
    await c.at(c.s(2) - 0.5); await c.move('#home-meet svg', 0.3, 0.7, dur=0.9)
    await c.at(c.s(2) + 1.2); await c.zoom(None, 1.0, 0.8); await c.move('#k-base', 0.6, 1.5, dur=0.9)
    await c.at(c.s(2) + 2.5); await c.zoom('.hero p', 1.9, 0.9, left=52)
    await c.at(c.s(2) + 3.9); await c.move('.hero p', 0.6, 0.75, dur=0.9)
    await c.at(c.t['dur'] - 1.5); await c.zoom(None, 1.0, 0.7); await c.move('nav button[data-tab=sponsor]', 0.5, 0.6, dur=0.8)


async def why(c):
    """The ranking on the Sponsor tab, and the line that says what raises Brownie's estimate."""
    pg = c.pg; await open_app(pg, 'sponsor'); await pg.wait_for_selector('#sp-list .pet'); c.pos = (420.0, 77.0); await c.start()
    lead = '#sp-list article.lead'
    await c.at(c.s(0)); await c.top(lead, 108, wait=0.7); await c.move(lead + ' .pet-head b', 0.8, 0.6, dur=0.9)
    body = await c.box(lead + ' .pet-body')
    await c.at(c.s(0) + 2.4); await c.zoom(lead, 1.7, 1.0, left=body['x'] - 8, topy=102); await c.move(lead + ' .wait small', 0.5, 0.9, dur=0.9)
    await c.at(c.s(0) + 4.6); await c.move(lead + ' .eyebrow', 0.6, 0.8, dur=0.9)
    await c.at(c.s(1) - 0.4); await c.move(lead + ' .story li', 0.5, 0.95, dur=1.0)
    await c.at(c.s(1) + 2.3); await c.move(lead + ' .story li', 0.2, 0.9, dur=0.9)


async def doctor(c):
    """A listing like Brownie's typed into Profile Doctor, the stamps on two edits, and one edit applied."""
    pg = c.pg; await open_app(pg, 'doctor')
    # Brownie's colour, sex and state sit under "More details"; they are set before filming so that the portrait and the estimate are hers.
    await pg.evaluate("() => { const f = document.querySelector('#pf'); f.Color1.value = '2'; f.Gender.value = '2'; f.State.value = '41401'; }")
    await pg.evaluate('scrollTo({top: 128, behavior: "instant"})'); c.pos = (250.0, 30.0); await c.start()
    await c.zoom('#pf', 1.12, 0.8, dy=-70, side='left')
    await c.at(c.s(0) + 0.6); await c.click('[name=Type]', dur=0.8, real=False); await pg.select_option('[name=Type]', '2')
    await c.at(c.s(0) + 2.4); await c.type('[name=name]', 'Brownie', 90)
    await c.at(c.s(1) - 1.2); await c.type('[name=Age]', '2', 90)
    await c.at(c.s(1) + 0.1); await c.type('[name=photos]', '0', 90)
    await c.at(c.s(1) + 1.2); await c.type('[name=Fee]', '150', 100)
    await c.click('label:has([name=deworm_yes])', 0.2, dur=0.4); await c.click('label:has([name=steril_yes])', 0.2, dur=0.4)
    await c.click('[name=desc]', 0.3, 0.3, dur=0.4); await pg.keyboard.type('Energetic, learns quickly for a treat.', delay=28)
    await pg.wait_for_selector('#doc-out .risk')
    out = await c.box('#doc-out'); col = dict(left=out['x'] - 14)                # the result column alone: the view starts in the gap beside the form
    await c.at(c.s(2) - 0.5); await c.zoom('#doc-out .risk-row', 2.05, 1.0, topy=out['y'] - 12, **col); await c.move('#doc-out .risk', 0.8, 0.9, dur=0.9)
    await c.at(c.s(2) + 2.5); await c.move('#edits-title', 0.7, 0.6, dur=0.9)
    await c.at(c.s(2) + 4.4); await c.move('#stamp-cover', 0.6, 0.8, dur=0.9)
    row = lambda k: f'#doc-out li:has([data-apply={k}])'
    await c.at(c.s(3) - 0.4); await c.zoom(row('photos'), 2.05, 0.9, dy=-40, **col); await c.move(row('photos') + ' b', 0.7, 0.7, dur=0.9)
    await c.at(c.s(3) + 2.3); await c.move('#stamp-photos', 0.6, 0.85, dur=0.9)
    await c.at(c.s(4) - 0.4); await c.move(row('free') + ' b', 0.7, 0.7, dur=0.9)
    await c.at(c.s(4) + 2.0); await c.move('#stamp-free', 0.6, 0.85, dur=0.9)
    await c.at(c.s(4) + 4.6); await c.move(row('free') + ' .note', 0.5, 0.85, dur=1.0)
    await c.at(c.s(5) - 0.5); await c.click('[data-apply=free]', 0.5, 0.6, dur=0.8)
    await pg.wait_for_selector('#doc-moved')
    await c.at(c.s(5) + 1.6); await c.zoom('#doc-out .risk-row', 2.05, 0.9, topy=out['y'] - 12, **col); await c.move('#doc-moved b', 0.5, 1.3, dur=0.9)
    await c.at(c.s(5) + 3.4); await c.move('#doc-out .risk', 0.9, 0.8, dur=1.0)
    await c.at(c.s(5) + 5.2); await c.move('#doc-moved span', 0.9, 0.9, dur=1.0)
    await c.at(c.s(5) + 7.0); await c.move('#undo-edit', 0.5, 0.6, dur=1.0)


async def sponsor(c):
    """A simulated gift, a pledge toward the adoption fee, and "See it happen" until the ledger shows Brownie adopted and the pledges charged."""
    pg = c.pg; await open_app(pg, 'sponsor'); await pg.wait_for_selector('#sp-list .pet'); c.pos = (700.0, 150.0)
    lead = '#sp-list article.lead'; dialog = '[role=dialog]'
    await c.top(lead, 108, False, 0.4); body = await c.box(lead + ' .pet-body')
    await c.start(); await c.zoom(lead, 1.7, 0.9, left=body['x'] - 8, topy=102)
    await c.at(c.s(0) + 0.2); await c.move(lead + ' .fee', 0.4, 0.5, dur=1.0)
    await c.at(c.s(0) + 2.2); await c.zoom(None, 1.0, 0.6); await c.click(lead + ' [data-pet]', 0.5, 0.6, dur=0.8)
    await pg.wait_for_selector(dialog); await c.zoom(dialog, 1.3, 0.7, dy=-40)
    await c.at(c.s(1) + 0.2); await c.click('.amt[data-amount="20"]', 0.5, 0.7, dur=0.7)
    await c.at(c.s(1) + 1.7); await c.click('label:has([name=moved][value=fund])', 0.06, 0.5, dur=0.7)
    await c.at(c.s(1) + 3.0); await c.click('#pay-go', 0.5, 0.6, dur=0.6); await c.wait(0.3); await c.move(dialog + ' h3', 0.6, 2.2, dur=0.6)
    await c.at(c.s(2) - 0.5); await c.zoom(None, 1.0, 0.5); await c.click('#pay-x', 0.5, 0.6, dur=0.5)
    await c.click(lead + ' [data-fee]', 0.5, 0.6, dur=0.6); await pg.wait_for_selector(dialog); await c.zoom(dialog, 1.3, 0.7)
    await c.at(c.s(2) + 2.3); await c.click(dialog + ' button:has-text("RM 50")', 0.5, 0.6, dur=0.6)
    terms = dialog + ' p:has-text("No adoption, no charge")'
    await c.at(c.s(2) + 3.8); await c.move(terms, 0.2, 0.3, dur=0.8); await c.zoom(terms, 1.7, 0.9)
    await c.at(c.s(3) + 0.8); await c.move(terms, 0.75, 0.45, dur=1.5)
    await c.at(c.s(3) + 3.0); await c.move(terms, 0.3, 0.9, dur=1.0)
    await c.at(c.s(3) + 4.3); await c.zoom(dialog, 1.3, 0.6); await c.click('#pay-go', 0.5, 0.6, dur=0.6)
    await c.at(c.s(4) - 0.6); await c.zoom(None, 1.0, 0.5)
    if await pg.locator('#pay-x').count(): await c.click('#pay-x', 0.5, 0.6, dur=0.5)
    await c.at(c.s(4) + 0.5); await c.top('#sp-demo', 112, wait=0.7); await c.move('#sp-play', 0.5, 0.6, dur=0.8)
    await c.at(c.s(4) + 2.6); await c.zoom('#sp-demo', 1.15, 0.8, left=64, topy=101); await c.move('#sp-demo', 0.3, 0.5, dur=0.9)
    await c.at(c.s(5) - 0.9); await c.click('#sp-play', 0.5, 0.6, dur=0.6)     # three steps, 1.4 s apart, as the app plays them
    await c.at(c.s(5) + 0.6); out = await c.box('#sp-demo-out'); await c.zoom('#sp-demo-out', 1.52, 0.8, left=70, topy=out['y'] - 8); await c.move('#sp-demo-out li >> nth=0', 0.5, 0.8, dur=0.8)
    await c.at(c.s(5) + 2.4); await c.move('#sp-demo-out li >> nth=1', 0.5, 0.8, dur=0.8)
    await c.at(c.s(5) + 4.2); await c.move('#sp-demo-out li >> nth=2', 0.5, 0.8, dur=0.8)
    for _ in range(20):                                                         # the site's CSP forbids wait_for_function with a string
        if await pg.evaluate("document.querySelector('#sp-demo-out').textContent.includes('The shelter received')"): break
        await c.wait(0.1)
    await c.at(c.s(5) + 5.8); await c.move('#sp-demo-out > p', 0.4, 0.6, dur=0.9)
    await c.at(c.s(6) - 0.9); await c.zoom(None, 1.0, 0.6); await c.move(lead + ' .pet-head b', 0.8, 0.6, dur=0.8)
    await c.at(c.s(6) + 1.3); await c.top('#sp-ledger', 330, wait=0.9); await c.zoom('#sp-ledger', 1.12, 0.8, dy=-40); await c.move('#sp-ledger tbody tr >> nth=1', 0.9, 0.7, dur=0.8)
    await c.at(c.s(6) + 4.3); await c.move('#sp-ledger tbody tr >> nth=2', 0.9, 0.7, dur=0.8)


async def card(c):
    """A card of slides.html: one still per sentence, each showing one more part of the card."""
    times = []
    for i, s in enumerate(c.t['sents']):
        await c.pg.goto((HERE / 'slides.html').as_uri() + f'#{c.id},{i + 1}'); await c.pg.reload(); await c.pg.wait_for_timeout(300)
        await c.pg.screenshot(path=str(c.dir / f'{i:05d}.png')); times.append(0 if i == 0 else round(s['start'] - 0.25, 3))
    json.dump({'frames': times, 'moves': [], 'zooms': [], 'clicks': [], 'dur': c.t['dur'], 'card': True}, open(c.dir / 'meta.json', 'w')); print(c.id, 'card', len(times))


KINDS = {'card': card, 'open': open_, 'why': why, 'doctor': doctor, 'sponsor': sponsor}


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
