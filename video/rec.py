import asyncio, json, os, shutil, sys
from playwright.async_api import async_playwright
S = json.load(open('script.json'))
only = sys.argv[1:]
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
        await pg.goto(f"http://localhost:8766/slides.html#{s['id']}"); state['on'] = True; await pg.wait_for_timeout(d)
    else:
        await pg.goto('http://localhost:8765/'); await pg.wait_for_selector('.risk', timeout=20000)
        await pg.add_style_tag(content='html{scroll-behavior:smooth} body{zoom:1.3}'); await pg.wait_for_timeout(300); state['on'] = True
        if k == 'doctor':
            await pg.wait_for_timeout(3500)
            await pg.fill('[name=name]', ''); await pg.type('[name=name]', 'Bujang', delay=90)
            await pg.wait_for_timeout(800)
            await pg.evaluate("document.querySelector('#doc-out').scrollIntoView({block:'center'})"); await pg.wait_for_timeout(2500)
            await pg.evaluate("window.scrollTo(0,0)"); await pg.wait_for_timeout(800)
            await pg.fill('[name=photos]', '5'); await pg.dispatch_event('[name=photos]', 'input'); await pg.wait_for_timeout(1200)
            await pg.click('[name=desc]')
            await pg.type('[name=desc]', 'Bujang is a gentle, playful boy who loves walks and belly rubs. Fully toilet trained, great with kids and other dogs.', delay=25)
            await pg.wait_for_timeout(600)
            await pg.evaluate("document.querySelector('#doc-out').scrollIntoView({block:'start'})")
            await pg.wait_for_timeout(max(1000, d - 14000))
        elif k == 'sponsor':
            await pg.click('nav button[data-tab=sponsor]'); await pg.wait_for_timeout(5000)
            for i in range(3):
                await pg.click('#sp-list button >> nth=0'); await pg.wait_for_timeout(1300)
            await pg.click('#sp-list button >> nth=1'); await pg.wait_for_timeout(max(1000, d - 9500))
        elif k == 'quest':
            await pg.click('nav button[data-tab=quest]'); await pg.wait_for_timeout(2500)
            await pg.mouse.move(300, 300); await pg.mouse.move(500, 420, steps=20)
            await pg.click('#quests button >> nth=0'); await pg.wait_for_timeout(2500)
            await pg.mouse.move(700, 420, steps=15); await pg.click('#quests button >> nth=1'); await pg.wait_for_timeout(2500)
            await pg.evaluate("document.querySelector('#q-log').scrollIntoView({block:'end'})"); await pg.wait_for_timeout(700)
            for i in range(4):  # bot-like burst
                await pg.click('#quests button >> nth=2', force=True); await pg.wait_for_timeout(150)
            await pg.wait_for_timeout(max(1000, d - 8200))
    state['stop'] = True; await ct; await ctx.close()
    with open(fdir + '/list.txt', 'w') as f:
        for i in range(len(times)):
            dt = (times[i+1] - times[i]) if i + 1 < len(times) else 0.1
            f.write(f"file '{i:05d}.jpg'\nduration {dt:.4f}\n")
        f.write(f"file '{len(times)-1:05d}.jpg'\n")
    tot = times[-1] - times[0]
    os.system(f"ffmpeg -y -loglevel error -f concat -safe 0 -i {fdir}/list.txt -i {s['id']}.wav -vf fps=30,format=yuv420p -c:v libx264 -preset veryfast -crf 20 -c:a aac -b:a 160k -t {s['dur']:.2f} {s['id']}.mp4")
    print(s['id'], 'frames', len(times), 'span %.1f' % tot, 'fps %.1f' % (len(times)/tot))
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path='/usr/bin/google-chrome')
        for s in S:
            if not only or s['id'] in only: await scene(b, s); print('done', s['id'])
        await b.close()
asyncio.run(main())
