"""Checks for the photo model download, the Second Look mission and the Paw Quest micro-tasks.

Serve docs/ locally, then run:  NO_PROXY=localhost python3 tests/test_quest_flows.py http://localhost:8765/
The pages are opened with bypass_csp (Playwright's string predicates are evaluated as scripts); the policy itself is tested in tests/test_shell.py.
Prints "ok name" or "FAIL name" for each check and exits non-zero when one fails.
"""
import json, re, sys, tempfile, urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright
from common import finish, launch

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765/'
FIX = Path(__file__).parent / 'fixtures'
CLOSE, OTHER, TAIL = (str(FIX / f) for f in ('cat_close_resaved.jpg', 'cat_other.jpg', 'cat_tail.jpg'))
MODEL = '**/model/photo_backbone.onnx'
results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print(('ok   ' if ok else 'FAIL ') + name + (f'  [{str(detail)[:300]}]' if detail and not ok else ''))


def block(name, run, *args):
    """Runs one group of checks; an exception in it fails the group and the others still run."""
    try:
        run(*args)
    except Exception as error:   # a broken page must not hide the other groups
        check(f'{name}: ran to the end', False, repr(error))


# Counts the object URLs that are alive, and records every text the photo picker shows while it works.
PROBE = """(() => {
  const make = URL.createObjectURL, drop = URL.revokeObjectURL; window.liveUrls = new Set(); window.seen = [];
  URL.createObjectURL = blob => { const url = make.call(URL, blob); liveUrls.add(url); return url; };
  URL.revokeObjectURL = url => { liveUrls.delete(url); drop.call(URL, url); };
  addEventListener('DOMContentLoaded', () => new MutationObserver(() => seen.push(document.querySelector('#ph-out').textContent.trim()))
    .observe(document.querySelector('#ph-out'), {childList: true, subtree: true, characterData: true}));
})()"""
# A clock that can be set and moved from the test: `shiftClock(ms)` moves it forward.
CLOCK = """(() => {
  const Real = Date; let shift = Real.parse('%s') - Real.now();
  window.shiftClock = ms => { shift += ms; };
  window.Date = class extends Real {
    constructor(...args) { if (args.length) super(...args); else super(Real.now() + shift); }
    static now() { return Real.now() + shift; }
  };
})()"""
QUEST = "JSON.parse(localStorage.fb_quest || '{}')"
FEED = "document.querySelector('#q-feed-list').innerText"
LONG_TEXT = ('%s is a calm and gentle girl who loves sitting beside people in the evening. She walks nicely on a lead and already knows her name. '
             'She is healthy and the vet has vaccinated her. She gets along with children and visitors in a quiet flat or house.')
CONTACT = "localStorage.fb_quest_contact = JSON.stringify({name: 'Aisha', contact: 'aisha@example.org'})"   # a volunteer who signed up before


def opened(page, mission):
    """The visible text of a mission card once its folded small print ("How it is checked") is open."""
    page.evaluate("id => { document.querySelector(`#q-${id} .q-how`).open = true; }", mission)
    return page.inner_text(f'#q-{mission}')


def open_page(browser, script=None, **context):
    ctx = browser.new_context(**{'bypass_csp': True, 'viewport': {'width': 390, 'height': 844}, **context})
    page = ctx.new_page()
    page.errors = []
    page.on('pageerror', lambda e: page.errors.append(str(e)))
    for init in ([PROBE] + ([script] if script else [])):
        page.add_init_script(init)
    page.goto(URL)
    page.wait_for_selector('#home-kpi .stat')
    return page


def tab(page, name):
    page.click(f'nav button[data-tab={name}]')


def human_click(page, selector, n=[0]):
    """A click as a person makes it: the pointer travels, lands off centre, and the pauses differ."""
    n[0] += 1
    page.locator(selector).scroll_into_view_if_needed()
    box = page.locator(selector).bounding_box()
    x, y = box['x'] + box['width'] * (0.2 + 0.13 * (n[0] % 5)), box['y'] + box['height'] * (0.3 + 0.1 * (n[0] % 4))
    page.mouse.move(x - 60, y - 90, steps=4)
    page.mouse.move(x, y, steps=7)
    page.mouse.click(x, y)
    page.wait_for_timeout(450 + 230 * (n[0] % 4))


def overflow(page):
    return page.evaluate('document.documentElement.scrollWidth - innerWidth')


def photo_checks(browser):
    page = open_page(browser)
    gets = []
    page.on('request', lambda r: gets.append(r.url) if r.method == 'GET' and r.url.endswith('photo_backbone.onnx') else None)
    tab(page, 'doctor')
    page.wait_for_function("document.querySelector('#ph-size')?.textContent.length > 0")
    size = page.inner_text('#ph-size')
    check('photo: the size is stated before the first download', '23 MB' in size and 'download' in size, size)
    page.set_input_files('#ph-in', [TAIL, OTHER, CLOSE])
    page.wait_for_selector('#ph-out .ph', timeout=120000)
    seen = page.evaluate('seen')
    amounts = [int(m.group(1)) for t in seen if (m := re.search(r'Downloading the photo model: (\d+) of 35 MB', t))]   # backbone and runtime together
    check('photo: the download shows real progress in MB', len(set(amounts)) >= 3 and amounts == sorted(amounts) and amounts[-1] == 35, amounts)
    check('photo: each photo is announced while it is scored (the page gets a turn between photos)',
          all(any(f'Scoring photo {i} of 3' in t for t in seen) for i in (1, 2, 3)), seen[-6:])
    out = page.inner_text('#ph-out')
    check('photo: no statistics jargon in what a rescuer sees', not re.search(r'\bSD\b|standard deviation|variance', out), out)
    check('photo: the detail sits in a collapsed "How this is scored"', page.evaluate(
        "(() => { const d = document.querySelector('#ph-out details'); return !d.open && d.querySelector('summary').textContent === 'How this is scored' && /standard deviations/.test(d.textContent); })()"))
    advice = page.inner_text('#ph-out .swap-advice')
    check('photo: one short line says which photo to put first and what it is worth', re.search(r'Put the starred photo first.*about [\d.]+ points', advice) and len(advice) < 200, advice)
    check('photo: thumbnails on the page are the only object URLs alive', page.evaluate('liveUrls.size') == 3, page.evaluate('liveUrls.size'))
    check('photo: no horizontal overflow at 390 px with results', overflow(page) <= 0, overflow(page))
    page.screenshot(path=str(Path(tempfile.gettempdir()) / 'r1_picker.png'), full_page=True)

    # A second selection straight after the first: only the latest one renders, and the old thumbnails are freed.
    page.set_input_files('#ph-in', [TAIL, OTHER, CLOSE])
    page.set_input_files('#ph-in', [OTHER])
    page.wait_for_function("document.querySelectorAll('#ph-out .ph').length === 1", timeout=60000)
    page.wait_for_timeout(4000)
    shown = page.evaluate("({alts: [...document.querySelectorAll('#ph-out img')].map(i => i.alt), cover: furBoost.getCover()?.name, urls: liveUrls.size})")
    check('photo: only the latest selection renders', shown['alts'] == ['cat_other.jpg'] and shown['cover'] == 'cat_other.jpg', shown)
    check('photo: object URLs of replaced thumbnails are revoked', shown['urls'] == 1, shown)

    # One file the browser cannot open is left out with a note; the rest of the batch is scored.
    folder = Path(tempfile.mkdtemp())
    (folder / 'IMG_0001.heic').write_bytes(b'not something Chrome can decode')
    page.set_input_files('#ph-in', [str(folder / 'IMG_0001.heic'), TAIL, CLOSE])
    page.wait_for_function("document.querySelectorAll('#ph-out .ph').length === 2", timeout=60000)
    note = page.inner_text('#ph-out .skipped')
    check('photo: an undecodable file is skipped with a note and the batch is still scored', 'IMG_0001.heic could not be opened' in note and page.evaluate('furBoost.getCover()') is not None, note)

    page.set_input_files('#ph-in', [])
    page.wait_for_function("!document.querySelector('#ph-out .ph')")
    check('photo: an empty selection clears the cover in the estimate', page.evaluate('furBoost.getCover()') is None and page.evaluate('liveUrls.size') == 0)

    # Second visit in the same browser: the model comes from the Cache API, not from the network.
    page.reload()
    page.wait_for_selector('#home-kpi .stat', state='attached')
    tab(page, 'doctor')
    page.wait_for_function("document.querySelector('#ph-size')?.textContent.length > 0")
    again = page.inner_text('#ph-size')
    page.set_input_files('#ph-in', [TAIL, CLOSE])
    page.wait_for_selector('#ph-out .ph', timeout=60000)
    check('photo: a second visit scores without downloading the model again', len(gets) == 1 and 'already on this device' in again
          and page.evaluate("caches.open('fb-photo-model').then(c => c.keys()).then(k => k.length)") == 1
          and not any('Downloading' in t for t in page.evaluate('seen')), f'{len(gets)} downloads; {again}')
    check('photo: no JavaScript errors', not page.errors, page.errors)
    page.context.close()

    # The download fails: the message says so and offers Retry, which works once the network is back.
    page = open_page(browser)
    page.route(MODEL, lambda route: route.abort() if route.request.method == 'GET' else route.continue_())
    tab(page, 'doctor')
    page.set_input_files('#ph-in', [TAIL, CLOSE])
    page.wait_for_selector('#ph-retry', timeout=60000)
    out = page.inner_text('#ph-out')
    check('photo: a failed download is reported as such, with Retry', 'could not be downloaded' in out and 'smaller JPEG' not in out and page.evaluate('furBoost.getCover()') is None, out)
    page.unroute(MODEL)
    page.click('#ph-retry')
    page.wait_for_function("document.querySelectorAll('#ph-out .ph').length === 2", timeout=120000)
    check('photo: Retry scores the same photos after the network is back', page.evaluate('furBoost.getCover()') is not None)
    page.context.close()


def second_checks(browser):
    # The animal most at risk among those on offer is a cat (Sandy). She is recorded as gone here, so the card proposes a dog and the cat photos of the fixtures meet the wrong species.
    page = open_page(browser, script="localStorage.setItem('fb_home', JSON.stringify(['Sandy']))")
    tab(page, 'quest')
    page.wait_for_selector('#second h3')
    first = page.inner_text('#second [data-second="0"]')
    cats = page.eval_on_selector_all('#second [data-second]', "buttons => buttons.filter(b => b.textContent.endsWith('· cat')).map(b => b.dataset.second)")
    cat = page.inner_text(f'#second [data-second="{cats[0]}"]').split(' · ')[0]
    proposed = page.inner_text('#second [data-second].on')
    # The card proposes the animal most at risk, a dog. The volunteer has chosen nothing and adds photos of a cat.
    page.set_input_files('#second-in', [TAIL, CLOSE])
    page.wait_for_selector('#second-out .second-result', timeout=120000)
    out = page.inner_text('#second-out')
    check('second: the animal proposed is only a default: cat photos added before any choice are handed in for the cat most at risk, and the result says so',
          proposed == first and first.endswith('· dog') and f'These look like cat photos, so they were checked for {cat}, the cat most at risk on this list' in out
          and 'choose it above and add the photos again' in out and 'Sent to the shelter' in out and page.inner_text('#second [data-second].on') == f'{cat} · cat'
          and f"choose {cat}'s cover photo" in page.inner_text('#second h3') and page.evaluate(QUEST).get('pending', 0) == 40
          and f'{cat}: cover handed in' in page.evaluate(FEED), out)
    # An animal the volunteer chose is never changed: cat photos for a dog are refused.
    page.evaluate("['fb_quest', 'fb_quest_done', 'fb_quest_feed', 'fb_second'].forEach(key => localStorage.removeItem(key))")
    page.click('#second [data-second="0"]')
    page.evaluate("document.querySelector('#second-out').innerHTML = ''")
    page.set_input_files('#second-in', [TAIL, CLOSE])
    page.wait_for_selector('#second-out .second-result', timeout=120000)
    out = page.inner_text('#second-out')
    check('second: photos of the wrong species for an animal the volunteer chose are refused and nothing is counted (the first animal is a dog, the photos are of a cat)',
          f"These look like cat photos; {first.split(' · ')[0]} is a dog" in out and 'Not counted' in out and 'Sent to the shelter' not in out and 'they were checked for' not in out
          and page.inner_text('#second [data-second].on') == first and page.evaluate(QUEST).get('pending', 0) == 0 and page.evaluate('localStorage.fb_second') is None, out)
    page.click(f'#second [data-second="{cats[0]}"]')   # a cat, for the cat photos of the fixtures
    chip = page.inner_text('#second [data-second].on')
    name = chip.split(' · ')[0]
    check('second: two of the four animals on offer are cats, and the first of them is chosen', chip.endswith('· cat') and len(cats) == 2 and name == cat, chip)
    intro = page.inner_text('#second')
    check('second: says honestly where the photos come from', f'Ask the shelter for its other photos of {name}, or take new ones on your visit' in intro and 'made up' in intro, intro[:300])

    def hand_in(files):
        page.evaluate("document.querySelector('#second-out').innerHTML = ''")
        page.set_input_files('#second-in', files)
        page.wait_for_selector('#second-out > p:not(.ph-progress, .skipped), #second-out .second-result', timeout=120000)
        return page.inner_text('#second-out')

    out = hand_in([CLOSE])
    check('second: with one photo the advice is to add one more, not framing tips', 'Add at least one more photo' in out and 'face visible' not in out, out)
    out = hand_in([TAIL, CLOSE])
    rank = page.locator('#second-out .second-rank li').all_inner_texts()
    check('second: a hand-in shows how each photo ranks', len(rank) == 2 and 'Put this one first' in rank[0] and 'cat_tail.jpg' in rank[1] and 'current cover' in rank[1], rank)
    check('second: the hand-in is in the feed, waiting for the shelter', f'{name}: cover handed in, waiting for the shelter' in page.evaluate(FEED) and '+40 paws are waiting' in page.inner_text('#qmsg'),
          page.evaluate(FEED))
    out = hand_in([OTHER, CLOSE])
    check('second: the same animal a second time that day is not counted, and the old "+40 paws are waiting" card goes', f'a cover for {name} was already handed in from this device today' in out
          and 'one a day counts for each animal' in out and '+40 paws' not in page.inner_text('#q-log') and page.evaluate(QUEST)['pending'] == 40, out)
    page.click(f'#second [data-second="{cats[1]}"]')   # the other cat
    out = hand_in([TAIL, CLOSE])
    check('second: the same photos handed in for another animal are refused', page.inner_text('#second [data-second].on').endswith('· cat') and 'handed in before' in out
          and page.evaluate(QUEST)['pending'] == 40, out)
    box = page.evaluate("(r => ({columns: getComputedStyle(r).gridTemplateColumns.split(' ').length, text: r.querySelector('div').getBoundingClientRect().width}))(document.querySelector('.second-result'))")
    check('second: at 390 px the result is one column, so its text has the width of the card', box['columns'] == 1 and box['text'] > 280, box)
    check('copy: Second Look is the task of the week', 'TASK OF THE WEEK' in page.inner_text('#second').upper() and 'Mission of the week' not in page.inner_text('#second'))

    # The animal is changed while the photos are being scored: the result is not shown for the other animal, nothing is counted.
    page.evaluate("localStorage.removeItem('fb_second')")
    page.set_input_files('#second-in', [TAIL, OTHER])
    page.evaluate("at => document.querySelector(`#second [data-second=\"${at}\"]`).click()", cats[0])   # another animal, at once, while the first photo is still being scored
    page.wait_for_timeout(5000)
    state = page.evaluate(f"({{out: document.querySelector('#second-out').textContent, pending: {QUEST}.pending, kept: localStorage.fb_second, urls: liveUrls.size}})")
    check('second: a result for an animal the volunteer left is ignored', state['out'] == '' and state['pending'] == 40 and state['kept'] is None and state['urls'] == 0, state)
    check('second: no horizontal overflow at 390 px', overflow(page) <= 0, overflow(page))
    check('second: no JavaScript errors', not page.errors, page.errors)
    page.context.close()

    # The daily limit is already reached: said before any photo is added, and a valid hand-in is still remembered.
    page = open_page(browser)
    page.evaluate("""(() => { const d = new Date(), day = [d.getFullYear(), d.getMonth() + 1, d.getDate()].map(n => String(n).padStart(2, '0')).join('-');
        localStorage.fb_quest = JSON.stringify({day, today: 5, confirmed: 0, pending: 70, pendingActions: 5, pool: 0}); })()""")
    page.reload()
    page.wait_for_selector('#home-kpi .stat', state='attached')
    tab(page, 'quest')
    page.wait_for_selector('#second-cap')
    page.click('#second [data-second]:has-text("· cat") >> nth=0')   # a cat, for the cat photos
    before = page.inner_text('#second-cap') if page.is_visible('#second-cap') else ''
    page.set_input_files('#second-in', [TAIL, CLOSE])
    page.wait_for_selector('#second-out .second-result', timeout=120000)
    out, state = page.inner_text('#second-out'), page.evaluate(f"({{pending: {QUEST}.pending, kept: JSON.parse(localStorage.fb_second || '[]').length}})")
    check('second: the daily limit is told before the work', 'Daily limit reached: come back tomorrow' in before, before)
    check('second: a valid hand-in at the limit earns nothing but is remembered as handed in', 'Daily limit reached' in out and 'Sent to the shelter' not in out and state == {'pending': 70, 'kept': 2}, f'{state} {out}')
    page.context.close()


def quest_checks(browser):
    page = open_page(browser, permissions=['clipboard-read', 'clipboard-write'])
    tab(page, 'quest')
    page.wait_for_selector('#q-strip .stat')
    strip = page.inner_text('#q-strip')
    box = page.evaluate("(({top, height}) => ({top, height}))(document.querySelector('#q-strip').getBoundingClientRect())")
    second_top = page.evaluate("document.querySelector('#second').getBoundingClientRect().top")
    check('quest: one compact status strip at the top of the tab', all(s in strip for s in ['paws confirmed', 'paws waiting', '0 of 5', 'actions today', 'RM 0', 'matching pool'])
          and box['top'] < second_top and box['height'] < 120, f'{box} {strip}')
    visible = page.inner_text('#quest')
    check('quest: says once what a paw is', visible.count('A paw is a count of confirmed help') == 1 and 'buys nothing and is not a prize' in visible)
    check('quest: the bot demo is folded away under "For judges"', not page.evaluate("document.querySelector('#q-judges').open")
          and page.inner_text('#q-judges summary') == 'For judges: how fake clicks are caught' and not re.search(r'bot score|attacker', visible, re.I) and not page.is_visible('#q-bot'), visible[-300:])
    check('quest: no bare "I did it" buttons, and a mission that cannot be checked says so', 'I did it' not in visible and 'cannot be checked on your device' in page.inner_text('#q-photoday'))
    check('quest: the feed starts empty, with no leaderboard', 'Nothing yet' in page.evaluate(FEED) and not re.search(r'leaderboard|streak', visible, re.I))

    # Share: the copy completes, so it counts; the message is ready and names the chosen animal.
    page.select_option('#q-share-pet', index=1)
    name = page.evaluate("document.querySelector('#q-share-pet').selectedOptions[0].textContent.split(' · ')[0]")
    human_click(page, '[data-mission=share]')
    page.wait_for_function(f"{QUEST}.pending === 10")
    clip = page.evaluate('navigator.clipboard.readText()')
    check('quest: Share copies a ready message with the animal and the link, then counts', name in clip and '#sponsor' in clip and f'{name}: caption and link copied, waiting for a friend to open the link' in page.evaluate(FEED), clip)
    check('copy: the share caption is in a rescuer\'s words, names the facts adopters ask for and says the animal is made up',
          clip.startswith(f'{name} is still waiting for a forever home. A') and re.search(r'-old (male|female) (dog|cat) in (Selangor|Kuala Lumpur)\. ', clip) is not None
          and 'accinated' in clip and 'Serious adopters only, please.' in clip and f'(Fur Boost demo: {name} is a made-up animal.) http' in clip
          and 'a dog of' not in clip and 'a cat of' not in clip and clip.strip() == page.inner_text('#q-share-text').strip(), clip)
    # The link of the message opens the Sponsor tab on that animal's card.
    friend = page.context.new_page()
    friend.goto(clip[clip.index('http'):])
    friend.wait_for_selector('#sp-list .pet')
    friend.wait_for_timeout(300)
    landed = friend.evaluate("({tab: document.querySelector('nav .on').dataset.tab, card: document.activeElement.matches('#sp-list .pet') && document.activeElement.querySelector('.pet-head b').textContent,"
                             " seen: (box => box.top >= 0 && box.top < innerHeight)(document.activeElement.getBoundingClientRect())})")
    check('share: the link opens the Sponsor tab with that animal\'s card in focus and in view', landed == {'tab': 'sponsor', 'card': name, 'seen': True}, landed)
    friend.close()
    labels = page.evaluate("({buttons: [...document.querySelectorAll('#quests [data-mission]')].map(b => b.textContent.trim()), titles: [...document.querySelectorAll('#quests b.t')].map(b => b.textContent)})")
    check('copy: the buttons and titles say what they do', labels['buttons'][1:] == ['Sign up', 'Send description', 'Send the offer'] and 'Write a fuller description' in labels['titles']
          and "release the sponsor's matching money to the shelter" in page.inner_text('#q-log'), labels)

    # Rewrite: too short and a copy are refused on the device; a fuller text is handed in.
    page.fill('#q-rewrite-text', 'Nice dog.')
    human_click(page, '[data-mission=rewrite]')
    short = page.inner_text('#q-rewrite-note')
    page.fill('#q-rewrite-text', ' '.join([page.inner_text('#q-rewrite-old').split('“')[1].rstrip('”')] * 8))
    human_click(page, '[data-mission=rewrite]')
    copied = page.inner_text('#q-rewrite-note')
    check('quest: Rewrite refuses a short text and a copy of the original', 'Too short' in short and copied != '' and 'Too short' not in copied and page.evaluate(QUEST)['pending'] == 10, f'{short} | {copied}')
    pet = page.evaluate("document.querySelector('#q-rewrite-pet').value")
    facts = page.inner_text('#q-rewrite-facts')
    check('quest: Rewrite gives the volunteer something to write about: what the shelter told us, labelled as made up',
          f'What the shelter told us about {pet} (made up for the demo)'.upper() in facts.upper() and all(label in facts for label in ('Temperament:', 'Health:', 'Home needs:')), facts)
    page.fill('#q-rewrite-text', LONG_TEXT.replace('%s', 'She'))   # neither the name nor the species: not for the device to refuse
    human_click(page, '[data-mission=rewrite]')
    check('quest: Rewrite hands in a fuller text and says who reads it', page.inner_text('#q-rewrite-note') == '' and page.evaluate(QUEST)['pending'] == 30
          and f'{pet}: new description handed in' in page.evaluate(FEED) and 'The shelter reads it before it counts' in page.inner_text('#qmsg')
          and 'The shelter reads every text before it counts.' in page.inner_text('#q-rewrite') and not page.is_visible('#q-rewrite .q-how small')
          and 'description model is not used' in opened(page, 'rewrite') and page.input_value('#q-rewrite-text') == '', page.evaluate(FEED))

    # Foster: a short form with dates and pet type, pending for the shelter.
    days = page.evaluate("[2, 1, 4].map(n => { const d = new Date(Date.now() + n * 864e5); return [d.getFullYear(), d.getMonth() + 1, d.getDate()].map(v => String(v).padStart(2, '0')).join('-'); })")
    page.fill('#q-foster-from', days[0]); page.fill('#q-foster-to', days[1])
    human_click(page, '[data-mission=foster]')
    wrong = page.inner_text('#q-foster-note')
    page.fill('#q-foster-to', days[2]); page.select_option('#q-foster-type', 'a cat')
    page.fill('#q-foster-name', 'Aisha'); page.fill('#q-foster-contact', 'aisha@example.org')
    human_click(page, '[data-mission=foster]')
    check('quest: Foster checks the dates and stays pending for the shelter', 'after the first' in wrong and page.evaluate(QUEST)['pending'] == 80
          and re.search(r'Weekend foster: offer for a cat, .* waiting for the shelter', page.evaluate(FEED)), f'{wrong} | {page.evaluate(FEED)}')

    # "Simulate a script" leaves the visitor's own state alone, and the next honest action still counts.
    before = page.evaluate('[localStorage.fb_quest, localStorage.fb_quest_feed]')
    page.click('#q-judges summary')
    page.click('#q-bot')
    paused = page.inner_text('#q-bot-out')
    check('quest: the simulated script is paused', 'Paused' in paused and 'bot score' in paused, paused)
    check('quest: the simulation restores the visitor\'s pending actions', page.evaluate('[localStorage.fb_quest, localStorage.fb_quest_feed]') == before and '3 of 5' in page.inner_text('#q-strip'), page.inner_text('#q-strip'))
    page.check('#q-days input:not(:disabled)')   # a photo day needs a date
    human_click(page, '[data-mission=photoday]')
    check('quest: the next honest action after the simulation counts', page.evaluate(QUEST)['pending'] == 110 and 'Thanks' in page.inner_text('#qmsg'), page.inner_text('#qmsg'))
    human_click(page, '[data-mission=photoday]')
    check('quest: a photo day counts once: a second press without a new date counts nothing, and the date signed up for cannot be chosen again',
          'Choose one of the dates first' in page.inner_text('#q-photoday-note') and page.evaluate(QUEST)['today'] == 4 and page.evaluate(QUEST)['pending'] == 110
          and page.locator('#q-days input:disabled').count() == 1 and 'you are signed up' in page.inner_text('#q-days'), page.inner_text('#q-photoday-note'))

    page.click('#q-verify')
    strip = page.inner_text('#q-strip')
    check('quest: verification confirms the paws, releases the match and updates the feed', 'RM 8' in strip and '110' in strip and page.evaluate(FEED).count('confirmed, RM 2 released') == 4, strip)
    check('quest: no horizontal overflow at 390 px', overflow(page) <= 0, overflow(page))
    check('quest: no JavaScript errors', not page.errors, page.errors)
    page.screenshot(path=str(Path(tempfile.gettempdir()) / 'r1_quest.png'), full_page=True)
    page.context.close()

    # A phone: the toast repeats the card while the card is out of view, and goes when the card is seen.
    page = open_page(browser)
    tab(page, 'quest')
    page.wait_for_selector('#q-days input')
    page.check('#q-days input'); page.fill('#q-photoday-name', 'Aisha'); page.fill('#q-photoday-contact', 'aisha@example.org')
    human_click(page, '[data-mission=photoday]')
    shown = page.evaluate("({on: document.querySelector('#toast').classList.contains('on'), toast: document.querySelector('#toast').textContent, card: document.querySelector('#qmsg').innerText.trim()})")
    page.evaluate("document.querySelector('#qmsg').scrollIntoView({block: 'center', behavior: 'instant'})")
    page.wait_for_timeout(300)
    check('toast: shown with the words of the card while the card is off screen, hidden once the card scrolls into view', shown['on'] and shown['toast'] == shown['card'] and 'Thanks' in shown['card']
          and not page.evaluate("document.querySelector('#toast').classList.contains('on')"), shown)
    page.context.close()

    # A wide screen: the mission cards are wide enough for their date fields and selects.
    page = open_page(browser, viewport={'width': 1440, 'height': 900})
    tab(page, 'quest')
    page.wait_for_selector('#q-days input')
    page.select_option('#q-foster-type', 'a dog or a cat')
    fit = page.evaluate("""({cards: [...document.querySelectorAll('#q-missions .quest')].map(card => Math.round(card.getBoundingClientRect().width)),
        clipped: [...document.querySelectorAll('#q-missions :is(select, input:not([type=radio]), textarea, button)')].filter(el => el.scrollWidth > el.clientWidth + 1 || el.getBoundingClientRect().width < 120).map(el => el.id || el.textContent),
        dates: [...document.querySelectorAll('#q-foster-from, #q-foster-to')].map(el => Math.round(el.getBoundingClientRect().width))})""")
    check('layout: at 1440 px every mission card is at least 18rem wide and no field or select is clipped', min(fit['cards']) >= 288 and fit['clipped'] == [] and min(fit['dates']) >= 125
          and overflow(page) <= 0, fit)
    page.screenshot(path=str(Path(tempfile.gettempdir()) / 'r5_quest_1440.png'), full_page=True)
    page.context.close()

    # Web Share: counts when the share sheet completes, not when it is cancelled.
    page = open_page(browser, "navigator.share = data => { window.shared = data; return window.cancelShare ? Promise.reject(new DOMException('cancelled', 'AbortError')) : Promise.resolve(); };")
    tab(page, 'quest')
    page.evaluate('window.cancelShare = true')
    top = page.evaluate("document.querySelector('#q-share-pet').value")   # the animal most at risk, which the share mission proposes
    human_click(page, '[data-mission=share]')
    cancelled = page.inner_text('#q-share-note')
    page.evaluate('window.cancelShare = false')
    human_click(page, '[data-mission=share]')
    page.wait_for_function(f"{QUEST}.pending === 10")
    shared = page.evaluate('shared')
    check('quest: Web Share counts when the sheet completes and not when it is cancelled', 'cancelled' in cancelled and shared['url'].endswith('#sponsor') and shared['text'].startswith(f'{top} is still waiting for a forever home.') and top == page.inner_text('#home-meet h3').removeprefix('Meet ') and 'http' not in shared['text']
          and ': shared, waiting' in page.evaluate(FEED), f'{cancelled} | {shared}')
    page.context.close()


def card_checks(browser):
    """The top of the tab says what it is for; each of the four cards says how long it takes, what the shelter gets and where it stands; WhatsApp counts by the rules of a share."""
    page = open_page(browser, permissions=['clipboard-read', 'clipboard-write'])
    tab(page, 'quest')
    page.wait_for_selector('#q-missions .quest')
    purpose = page.inner_text('#quest .purpose')
    top = page.evaluate("document.querySelector('#quest .purpose').getBoundingClientRect().bottom <= document.querySelector('#quest .lede').getBoundingClientRect().top")
    check('cards: one sentence at the top says who the tab is for and what a confirmed task is worth', top and len(re.findall(r'[.!?](\s|$)', purpose)) == 1
          and 'cannot adopt' in purpose and 'RM 2' in purpose and 'the shelter confirms' in purpose, purpose)
    cards = page.evaluate("""[...document.querySelectorAll('#q-missions .quest')].map(card => ({id: card.id, time: card.querySelector('.q-meta').firstChild.textContent.trim(), paws: card.querySelector('.q-meta .pill').textContent,
        gets: card.querySelector('.q-gets').textContent, state: card.querySelector('.q-state').textContent, cls: card.querySelector('.q-state').dataset.state,
        folded: [...card.querySelectorAll('.q-how')].map(d => [d.open, d.querySelector('summary').textContent, d.querySelector('small').textContent.length > 40])}))""")
    check('cards: four tasks, each with the time it takes, what the shelter gets, its paws and "To do", and the small print folded',
          [c['id'] for c in cards] == ['q-share', 'q-photoday', 'q-rewrite', 'q-foster'] and all(re.search(r'\d+ (minute|hour)', c['time']) and c['gets'].startswith('The shelter gets ') and c['gets'].endswith('.')
          and re.fullmatch(r'\+\d+ paws', c['paws']) and (c['state'], c['cls']) == ('To do', 'todo') and c['folded'] == [[False, 'How it is checked', True]] for c in cards), cards)
    wide = open_page(browser, viewport={'width': 1366, 'height': 768})
    tab(wide, 'quest')
    wide.wait_for_selector('#q-missions .quest')
    rows = wide.evaluate("[...document.querySelectorAll('#q-missions .quest')].map(card => Math.round(card.getBoundingClientRect().top))")
    check('cards: at 1366 px the four cards stand two by two, with no card alone in a row', rows[0] == rows[1] and rows[2] == rows[3] and rows[0] < rows[2] and overflow(wide) <= 0, rows)
    wide.context.close()

    # The WhatsApp link is a plain link with the caption and the link of the chosen animal, and it follows the select.
    link = lambda: page.evaluate("(a => ({href: a.href, target: a.target, rel: a.rel, tag: a.tagName, height: a.getBoundingClientRect().height}))(document.querySelector('#q-share-wa'))")
    first = link()
    page.select_option('#q-share-pet', index=1)
    name, second = page.input_value('#q-share-pet'), link()
    said = urllib.parse.unquote(second['href'].split('?text=', 1)[1])
    check('whatsapp: a plain wa.me link carries the caption and the ?pet= link of the chosen animal, in a new tab, with no script from outside',
          second['href'].startswith('https://wa.me/?text=') and said == page.inner_text('#q-share-text').strip() and said.endswith(f'?pet={name}#sponsor') and first['href'] != second['href']
          and (second['target'], second['rel'], second['tag']) == ('_blank', 'noopener noreferrer', 'A') and second['height'] >= 44
          and page.evaluate("[...document.scripts].every(s => new URL(s.src, location.href).origin === location.origin) && !document.querySelector('[data-via=copy]')"), second)
    # Opening it counts once for that animal, as a share; the test keeps the browser from leaving for wa.me.
    page.evaluate("document.addEventListener('click', e => { if (e.target.closest('a.wa')) e.preventDefault(); }, true)")
    human_click(page, '#q-share-wa')
    page.wait_for_function(f"{QUEST}.pending === 10")
    state = lambda: page.evaluate("[document.querySelector('#q-share-state').textContent, document.querySelector('#q-share-state').dataset.state, document.querySelector('#q-rewrite-state').textContent]")
    waiting = state()
    human_click(page, '#q-share-wa')
    again = page.inner_text('#q-share-note')
    check('whatsapp: opening it counts once for the animal under the rules of a share, and the card then says it is waiting',
          f'{name}: WhatsApp opened with the caption, waiting for a friend to open the link' in page.evaluate(FEED) and waiting == ['Waiting for a friend', 'waiting', 'To do']
          and f'{name} was already shared from this device' in again and page.evaluate(QUEST)['pending'] == 10 and page.evaluate(QUEST)['today'] == 1, f'{waiting} {again}')
    page.click('#q-verify')
    check('cards: once the shelter has verified, the card says "Counted"', state() == ['Counted', 'counted', 'To do'] and page.evaluate(QUEST)['confirmed'] == 10, state())
    page.context.close()

    # Where the device has a share sheet, "Copy caption" is offered beside it and counts as the copy does.
    page = open_page(browser, "navigator.share = data => { window.shared = data; return Promise.resolve(); };", permissions=['clipboard-read', 'clipboard-write'])
    tab(page, 'quest')
    human_click(page, '[data-via=copy]')
    page.wait_for_function(f"{QUEST}.pending === 10")
    clip = page.evaluate('navigator.clipboard.readText()')
    check('copy caption: beside the share sheet it copies the caption with the link, counts as a share and does not open the sheet',
          clip.strip() == page.inner_text('#q-share-text').strip() and page.evaluate('window.shared === undefined') and ': caption and link copied, waiting' in page.evaluate(FEED)
          and page.inner_text('[data-via=copy]').strip() == 'Copy caption' and page.locator('[data-via=copy]').bounding_box()['width'] >= 120, clip)
    page.context.close()


def cap_checks(browser):
    # 00:30 on 24 December in Kuala Lumpur is still 23 December in UTC. Five actions were done on the 23rd, local time.
    page = open_page(browser, CLOCK % '2026-12-23T16:30:00Z', timezone_id='Asia/Kuala_Lumpur')
    page.evaluate(CONTACT)
    page.evaluate("localStorage.fb_quest = JSON.stringify({day: '2026-12-23', today: 5, confirmed: 0, pending: 50, pendingActions: 5, pool: 0, done: ['photoday:Photo day']})")
    page.reload()
    page.wait_for_selector('#home-kpi .stat', state='attached')
    tab(page, 'quest')
    page.check('#q-days input:not(:disabled)')
    human_click(page, '[data-mission=photoday]')
    state = page.evaluate(QUEST)
    check('cap: the day ends at local midnight, not at midnight UTC', state['day'] == '2026-12-24' and state['today'] == 1 and state['pending'] == 80 and not page.is_visible('#q-cap'), state)
    # The page stays open: the limit is reached, then the next local day begins without a reload.
    page.evaluate("localStorage.fb_quest = JSON.stringify({day: '2026-12-24', today: 5, confirmed: 0, pending: 80, pendingActions: 6, pool: 0, done: ['photoday:Photo day']})")
    page.reload()
    page.wait_for_selector('#home-kpi .stat', state='attached')
    tab(page, 'quest')
    page.check('#q-days input:not(:disabled)')
    human_click(page, '[data-mission=photoday]')
    stopped = page.inner_text('#qmsg'), page.is_visible('#q-cap'), page.is_visible('#second-cap'), page.evaluate(QUEST)['pending']
    check('cap: at the limit every mission says so, before and after the click', 'Daily limit reached: come back tomorrow' in stopped[0] and stopped[1:] == (True, True, 80), stopped)
    page.evaluate('shiftClock(24 * 3600 * 1000)')
    page.check('#q-days input:not(:disabled)')
    human_click(page, '[data-mission=photoday]')
    state = page.evaluate(QUEST)
    check('cap: the limit is re-checked on every action, so a new day counts without a reload', state['day'] == '2026-12-25' and state['today'] == 1 and state['pending'] == 110
          and not page.is_visible('#q-cap') and not page.is_visible('#second-cap'), state)
    page.context.close()


with sync_playwright() as p:
    chrome = launch(p)
    block('photo', photo_checks, chrome)
    block('second', second_checks, chrome)
    block('quest', quest_checks, chrome)
    block('cards', card_checks, chrome)
    block('cap', cap_checks, chrome)
    chrome.close()

finish(results)
