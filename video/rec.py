import asyncio, json, os, shutil, sys
from playwright.async_api import async_playwright
S = json.load(open('script.json'))
only = sys.argv[1:]
PHOTOS = ['photos/cat_tail.jpg', 'photos/cat_close.jpg', 'photos/cat_dark.jpg']   # the weaker crop first: it stands for the current cover
async def scene(p, s):
    ctx = await p.new_context(viewport={'width':1280,'height':720})
    pg = await ctx.new_page(); d = s['dur']*1000
    fdir = 'frames/'+s['id']; shutil.rmtree(fdir, ignore_errors=True); os.makedirs(fdir)
    times = []; state = {'on': False, 'stop': False}
    async def cap():
        import time
        while not state['stop']:
            if state['on']:
                t = time.perf_counter(); n = len(times)
                await pg.screenshot(path=f'{fdir}/{n:05d}.jpg', type='jpeg', quality=88); times.append(t)
                await asyncio.sleep(max(0, 1/12 - (time.perf_counter()-t)))
            else: await asyncio.sleep(0.02)
    ct = asyncio.create_task(cap())
    k = s['kind']
    if k == 'slide':
        await pg.goto(f"http://localhost:8767/slides.html#{s['id']},{s['dur']:.1f}"); state['on'] = True; await pg.wait_for_timeout(d)
    else:
        await pg.goto('http://localhost:8765/' + ('' if k == 'sponsor' else '#doctor')); await pg.wait_for_selector('#home-kpi .stat', state='attached', timeout=20000)
        await pg.add_style_tag(content='html{scroll-behavior:smooth} body{zoom:1.3}'); await pg.wait_for_timeout(300); state['on'] = True
        if k == 'sponsor':
            await pg.wait_for_timeout(2400)                                    # the Overview, then the tab
            await pg.click('nav button[data-tab=sponsor]'); await pg.wait_for_timeout(2800)
            fee = pg.locator('[data-fee]').first
            await fee.evaluate("e => e.closest('article').scrollIntoView({block:'center'})"); await pg.wait_for_timeout(d * 0.14)
            await fee.click(); await pg.wait_for_timeout(d * 0.34)             # the pledge: charged only on adoption
            await pg.click('#pay-go'); await pg.wait_for_timeout(d * 0.13)
            await pg.click('#pay-x'); await pg.wait_for_timeout(d * 0.10)      # the card now says free to adopt
            await pg.evaluate("document.querySelector('#sp-ledger').scrollIntoView({block:'center'})")
            await pg.wait_for_timeout(max(800, d * 0.29 - 5200))
        elif k == 'doctor':
            # Coco's listing as the demo shelter holds it, so the story follows one animal
            await pg.evaluate("""() => { const F = document.querySelector('#pf'), f = {name:'Coco',Type:1,Age:24,Breed1:307,Gender:2,Color1:1,MaturitySize:2,FurLength:2,Health:1,Quantity:1,Fee:0,State:41326,photos:1,videos:0,rescuer_listings:12};
                for (const [k, v] of Object.entries(f)) F.elements[k].value = v; F.elements.vacc_yes.checked = true;
                F.elements.desc.value = 'Coco is a gentle two-year-old girl. She was found near a market and has lived at the shelter since.';
                F.elements.desc.dispatchEvent(new Event('input', {bubbles: true})); F.dispatchEvent(new Event('input', {bubbles: true})); }""")
            await pg.wait_for_timeout(3200)
            await pg.evaluate("document.querySelector('[name=desc]').scrollIntoView({block:'center'})"); await pg.wait_for_timeout(900)
            await pg.click('[name=desc]'); await pg.keyboard.press('Control+End')
            await pg.keyboard.type(' House trained and great with kids. Vaccinated. Come and meet her any weekend.', delay=22)
            await pg.wait_for_timeout(1200)                                    # the dock shows the new risk while typing
            await pg.click('#risk-dock')
            await pg.wait_for_timeout(max(800, d - 8400))
        elif k == 'photo':
            await pg.click('#examples button >> nth=1')                        # a cat, to match the photos
            await pg.evaluate("document.querySelector('#photo-tool').scrollIntoView({block:'start'})"); await pg.wait_for_timeout(1500)
            await pg.set_input_files('#ph-in', PHOTOS); await pg.wait_for_selector('.ph', timeout=60000); await pg.wait_for_timeout(300)
            await pg.evaluate("document.querySelector('#ph-out').scrollIntoView({block:'start'})")
            await pg.wait_for_timeout(max(800, d - 8600))
            await pg.evaluate("document.querySelector('#ph-out .swap-advice').scrollIntoView({block:'center'})")    # what leading with the starred photo is worth
            await pg.wait_for_timeout(5400)
        elif k == 'quest':
            await pg.click('nav button[data-tab=quest]'); await pg.wait_for_timeout(2000)
            await pg.click('#second [data-second="2"]'); await pg.wait_for_timeout(5200)          # Bobby, a cat, to match the photos
            for paths, wait in ((['photos/cat_close.jpg', 'photos/cat_dark.jpg'], 2800), (['photos/cat_tail.jpg', 'photos/cat_close.jpg'], 5600), (['photos/cat_tail.jpg', 'photos/cat_close.jpg'], 2800)):
                await pg.evaluate("document.querySelector('#second-out').innerHTML = ''")
                await pg.set_input_files('#second-in', paths); await pg.wait_for_selector('#second-out .second-result', timeout=60000)
                await pg.evaluate("document.querySelector('#second-out').scrollIntoView({block:'center'})"); await pg.wait_for_timeout(wait)
            await pg.evaluate("document.querySelector('#q-log').scrollIntoView({block:'center'})"); await pg.wait_for_timeout(600)
            await pg.click('#q-bot'); await pg.wait_for_timeout(2200)
            await pg.evaluate("document.querySelector('#q-test').scrollIntoView({block:'start'})")
            await pg.wait_for_timeout(max(800, d - 25000))
        elif k == 'impact':
            await pg.click('nav button[data-tab=impact]'); await pg.wait_for_timeout(700)
            await pg.evaluate("document.querySelector('#alloc').closest('.card').previousElementSibling.scrollIntoView({block:'start'})"); await pg.wait_for_timeout(8500)
            await pg.evaluate("document.querySelector('#fun').previousElementSibling.scrollIntoView({block:'start'})"); await pg.wait_for_timeout(4500)
            for v in ('2.4', '1.6'):
                await pg.evaluate("v => { const e = document.querySelector('#fun [name=c]'); e.value = v; e.dispatchEvent(new Event('input', {bubbles: true})); }", v); await pg.wait_for_timeout(2200)
            await pg.wait_for_timeout(max(800, d - 18300))
    state['stop'] = True; await ct; await ctx.close()
    with open(fdir + '/list.txt', 'w') as f:
        for i in range(len(times)):
            dt = (times[i+1] - times[i]) if i + 1 < len(times) else 0.1
            f.write(f"file '{i:05d}.jpg'\nduration {dt:.4f}\n")
        f.write(f"file '{len(times)-1:05d}.jpg'\n")
    tot = times[-1] - times[0]
    os.system(f"ffmpeg -y -loglevel error -f concat -safe 0 -i {fdir}/list.txt -i {s['id']}.wav -vf fps=30,tpad=stop_mode=clone:stop_duration=4,format=yuv420p -c:v libx264 -preset veryfast -crf 20 -c:a aac -b:a 160k -t {s['dur']:.2f} {s['id']}.mp4")
    print(s['id'], 'frames', len(times), 'span %.1f' % tot, 'fps %.1f' % (len(times)/tot))
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path='/usr/bin/google-chrome')
        for s in S:
            if not only or s['id'] in only: await scene(b, s); print('done', s['id'])
        await b.close()
asyncio.run(main())
