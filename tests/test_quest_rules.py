"""Checks for Paw Quest: keyboard use is not taken for a script, paws are not given for nothing, errors are tied to their
fields and shown under them, and a confirmed action says what the animal gained. One open foster offer with dates inside a
year, a floor on how fast a task counts from the keyboard, a full storage that is said, and two tabs that add up.
After the volunteers' round: honest work is never refused for its style. Every genuine description of GENUINE must pass and
every text of JUNK must be refused; taps in the exact centre of a button count like any other; a pause strikes nothing out.

Serve docs/ locally, then run:  NO_PROXY=localhost python3 tests/test_quest_rules.py http://localhost:8765/
Prints "ok name" or "FAIL name" for each check and exits non-zero when one fails.
The browser is chosen in tests/common.py. AXE must be a local axe.min.js: without it the accessibility scan fails, it is not skipped.
"""
import json, re, sys, tempfile, time
from pathlib import Path
from playwright.sync_api import sync_playwright
from common import AXE, AXE_MISSING, finish, launch

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765/'
results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print(('ok   ' if ok else 'FAIL ') + name + (f'  [{str(detail)[:400]}]' if detail and not ok else ''))


def block(name, run, *args):
    """Runs one group of checks; an exception in it fails the group and the others still run."""
    try:
        run(*args)
    except Exception as error:   # a broken page must not hide the other groups
        check(f'{name}: ran to the end', False, repr(error))


# A clock that starts at a fixed time and is moved from the test: `shiftClock(ms)` moves it forward.
CLOCK = """(() => {
  const Real = Date; let shift = Real.parse('2026-12-24T02:00:00Z') - Real.now();
  window.shiftClock = ms => { shift += ms; };
  window.Date = class extends Real {
    constructor(...args) { if (args.length) super(...args); else super(Real.now() + shift); }
    static now() { return Real.now() + shift; }
  };
})()"""
DAY = 24 * 3600 * 1000
QUEST = "JSON.parse(localStorage.fb_quest || '{}')"
DONE = "JSON.parse(localStorage.fb_quest_done || '[]')"
FEED = "document.querySelector('#q-feed-list').innerText"
FOCUS = "document.activeElement.id || document.activeElement.dataset.mission || document.activeElement.tagName"
# What a field's error is tied to: the texts of the nodes its aria-describedby names.
# True when the node `note` is the last thing in the box of the field `id`, straight after the label that holds the field.
UNDER = "([note, id]) => (n => n.textContent !== '' && n.parentElement.classList.contains('q-field') && !n.nextElementSibling && n.previousElementSibling.contains(document.getElementById(id)))(document.getElementById(note))"
DESCRIBED = "id => (document.getElementById(id).getAttribute('aria-describedby') || '').split(' ').map(ref => document.getElementById(ref)?.textContent ?? '<missing>').join(' | ')"
MASH = 'asdf jkl qwer uiop zxcv bnm ghty rtyu fghj vbnm sdfg hjkl wert yuio xcvb nmqw erty uiop asdfg hjklz xcvbn mqwer tyuio pasdf ghjkl zxcvb nmqwe rtyui opasd fghjk lzxcv bnmqa'
WORDS = 'window bowl street golden heart nine morning lost world chance paw ginger orange weight noise stranger floor water door ball toy leash bed sofa lap tray litter food treat face nose coat tail ear'
RANDOM = 'abacus quorum lantern velvet harbour compass thimble orchard pebble anchor biscuit canyon dagger ember falcon gravel hammock igloo jigsaw kettle ladder magnet napkin oyster pillow quiver ribbon saddle tunnel umbrella'
ALPHABET = ' '.join('abcdefghijklmnopqrstuvwxyz0123456789')
# Genuine descriptions in the styles volunteers write in: {N} is the animal's name, {K} "dog" or "cat", {M} the same in Malay. Every one must be accepted.
GENUINE = [
    # plain sentences, 23 words
    '{N} is a sweet, shy two-year-old {K}. He is vaccinated and neutered. He would suit a quiet home without small children.',
    # two long sentences
    '{N} is a sweet and shy {K} who warms up quickly once he trusts you. He is fully vaccinated, neutered and litter trained. '
    'He would do best in a quiet adult home where he can settle at his own pace.',
    # contractions and an exclamation
    "Meet {N}! This handsome tabby adores chin scratches and will headbutt your hand for more. He's about three, neutered, vaccinated and "
    "toilet-trained. He gets on fine with other cats but would rather not share his humans with dogs.",
    # a story, a Malay word, verbless lists
    '{N} was rescued from a drain in Subang last March. Extremely manja, loves belly rubs, and follows the kennel staff everywhere. '
    'Dewormed, vaccinated, spayed. Good with kids and other dogs. Needs a landed property with a secure gate, no condos please.',
    # starts with adjectives
    'Friendly, playful and very food-motivated, {N} is a medium-sized mixed breed of roughly four years. She walks well on a leash, knows sit and paw, '
    'and is house-trained. Vaccinated and spayed. Would thrive with an active family.',
    # contractions
    "{N} is blind in one eye but it doesn't slow her down at all. She's a gentle senior who mostly wants a soft bed and a lap. "
    "Healthy otherwise, on no medication. Ideal for a retired couple or a calm household.",
    # no capitals, no name, no full stop at the end
    'a very loving {K}, about 2 years old, neutered and vaccinated. gets along with kids and other pets. needs a home with a garden as he has lots of energy. '
    'please give him a chance, he has waited so long',
    # label lines
    '{N} is calm.\nAge: 3 years.\nHealth: vaccinated, dewormed, neutered.\nTemperament: gentle, quiet, a little timid with strangers.\n'
    'Best home: an apartment is fine, with someone who is around during the day because he dislikes being left alone.',
    # Malay
    '{N} seekor {M} yang sangat manja dan jinak. Sudah divaksin dan dimandulkan. Umur lebih kurang dua tahun. Sesuai untuk keluarga yang mempunyai anak kecil. '
    'Dia suka bermain bola dan tidur di sofa. Sila hubungi kami.',
    # one very long sentence and a second one
    '{N} is the gentlest {K} in the shelter; volunteers call him the professor because he watches everything thoughtfully before joining in. '
    'Around five years old, fully vaccinated, neutered and microchipped, he would suit a peaceful household, ideally one without boisterous toddlers.',
    # fragments, slang, neither the name nor the species
    'This boy is a total goofball. Zoomies every morning, snores every afternoon. Around 18 months, 12kg, vaccinated and neutered. Not suitable for flats. '
    'Great with older children.',
    # short plain sentences
    '{N} loves people. She is three years old and healthy. She needs a home with a garden. She is good with children and other dogs, and she walks nicely on the lead.',
    # Malay, informal, with short forms
    '{N} ni {M} jantan yg sgt aktif dan peramah. Umur dalam 3 tahun, sihat, dah divaksin tapi belum dikembiri. Dia tak garang, suka dibelai dan ikut orang ke mana-mana. '
    'Sesuai utk rumah yang ada halaman. Tolong beri dia peluang.',
    # Malay and English mixed
    '{N} memang manja gila, very clingy one. Dah vaccinated and dewormed, tapi belum spayed. Dia okay dengan kids, cuma takut bunyi kuat like thunder. '
    'Prefer rumah landed with a small garden, condo pun boleh if ada orang at home.',
    # a bare list, almost no small words
    '{N}. Male. Three years. Medium size, short coat. Calm, gentle, friendly, quiet. Vaccinated, dewormed, neutered, healthy. House trained. Good with children, cats, dogs.',
    # typos
    '{N} is a verry frendly {K} and realy loves peple. He is vacinated and dewormd, the vet says he is helthy. He neeeds a famly with a gardn becuase he has alot of enrgy.',
    # about 80 words
    '{N} came to us as a stray and spent the first week hiding at the back of the kennel. Three months on, the same {K} runs to the gate when a volunteer arrives '
    'and leans in for an ear scratch. {N} is about four years old, of medium size, vaccinated, dewormed and neutered, with no health problems that we know of. '
    'A quiet home would suit best, with a patient adopter who lets trust grow slowly. Older children are fine; very young ones may be too loud.',
]
# The cheapest junk: every one must be refused. {OLD} is the text the listing has now.
JUNK = [
    ('empty', ''),
    ('two words', 'Nice {K}.'),
    ('fourteen words', '{N} is a nice {K} and he is very good, please adopt him today.'),
    ('one word repeated', ' '.join(['{K}'] * 40)),
    ('the name repeated', ' '.join(['{N}'] * 30)),
    ('two words repeated', ' '.join(['good {K}'] * 20)),
    ('keyboard mash', MASH),
    ('mash with the name', '{N} sdfgh jklqw zxcvb qwrtp mnbvc lkjhg pqwzx wrtyp dfghj cvbnm qazws edcrf vtgby hnujm ikolp plokm ijnuh bygvt fcrdx eszwa'),
    ('the alphabet and the digits', ALPHABET),
    ('the name and dictionary words', '{N} ' + WORDS),
    ('the name and dictionary words, with full stops', '{N} window bowl street golden heart. Nine morning lost world chance paw. Ginger orange weight noise stranger floor. '
     'Water door ball toy leash bed. Sofa lap tray litter food treat face nose coat tail ear.'),
    ('the name and random dictionary words', '{N} ' + RANDOM),
    ('the current text, eight times', ' '.join(['{OLD}'] * 8)),
    ('the current text with a few words added', '{OLD} {N} is a {K} for adoption now, please adopt {N} now.'),
]


def described(page, field):
    return page.evaluate(DESCRIBED, field)


def good_text(name):
    return (f'{name} is a calm and gentle soul who loves sitting beside people in the evening. {name} walks nicely on a lead and sleeps through '
            'the night. The vet has vaccinated her and she is healthy. She gets along with children and visitors in a quiet flat or house.')


def near_copy(name):
    """The same text with the sentences turned round and two words changed."""
    return (f'The vet has vaccinated her and she is healthy. In the evening {name} loves sitting beside people and is a gentle and calm soul. '
            f'{name} walks nicely on a lead and sleeps through the night. She gets along with kids and visitors in a peaceful flat or house.')


def other_text(name):
    return (f'Shy at first, {name} needs a patient family with a garden. After a few days this playful friend follows you everywhere and '
            'fetches a ball. He is two years old and of medium size. He waits by the door every morning.')


# Well-formed but off the subject: the device lets it through, and the shelter reads it.
STORY = ('My dog and my cat went with me to the market yesterday and we bought some fruit. The weather was nice and the street was full of people. '
         'We met a friend who told us about a new car. Then we came back and had a long lunch together.')
FULL = "Not saved: this browser's storage is full or blocked (private browsing). Nothing was counted."


def sign(page, mission, name='Aisha', contact='aisha@example.org'):
    """Fills the first name and the contact of a sign-up card."""
    page.fill(f'#q-{mission}-name', name); page.fill(f'#q-{mission}-contact', contact)


def open_quest(browser, **context):
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, permissions=['clipboard-read', 'clipboard-write'], **context)
    page = ctx.new_page()
    page.errors = []
    page.on('pageerror', lambda e: page.errors.append(str(e)))
    page.add_init_script(CLOCK)
    page.goto(URL)
    page.wait_for_selector('#home-kpi .stat')
    page.click('nav button[data-tab=quest]')
    page.wait_for_selector('#q-strip .stat')
    page.wait_for_selector('#q-days input')
    return page


def until(page, expression, timeout=5):
    """Waits until the expression is true in the page (polled from here: the page's policy forbids eval)."""
    end = time.time() + timeout
    while time.time() < end:
        if page.evaluate(expression):
            return True
        page.wait_for_timeout(50)
    return False


def human_click(page, selector, n=[0]):
    """A click as a person makes it: the pointer travels, lands off centre, and the pauses differ."""
    n[0] += 1
    page.locator(selector).scroll_into_view_if_needed()
    box = page.locator(selector).bounding_box()
    x, y = box['x'] + box['width'] * (0.2 + 0.13 * (n[0] % 5)), box['y'] + box['height'] * (0.3 + 0.1 * (n[0] % 4))
    page.mouse.move(x - 60, y - 90, steps=4)
    page.mouse.move(x, y, steps=7)
    page.mouse.click(x, y)
    page.wait_for_timeout(350 + 190 * (n[0] % 4))


def days_from_now(page, *offsets):
    return page.evaluate("ns => ns.map(n => { const d = new Date(Date.now() + n * 864e5); return [d.getFullYear(), d.getMonth() + 1, d.getDate()].map(v => String(v).padStart(2, '0')).join('-'); })", list(offsets))


def state(page):
    return page.evaluate(QUEST)


def keyboard_checks(browser):
    page = open_quest(browser)
    name = page.evaluate("document.querySelector('#q-rewrite-pet').value")
    dates = page.evaluate("[...document.querySelectorAll('#q-days input')].map(i => i.value)")
    start, focus, messages = days_from_now(page, 3, 5), [], []
    work = lambda: page.wait_for_timeout(3200)   # a person at work: a task takes a little over three seconds from its first field to its button

    def after():
        page.wait_for_timeout(200)
        focus.append(page.evaluate(FOCUS))
        messages.append(page.inner_text('#qmsg'))
        page.wait_for_timeout(1300)   # a person going from one task to the next

    # 1: a date chosen with Space, name and contact typed, the form sent with Enter from the radio button itself.
    page.focus(f'#q-day-{dates[0]}'); page.keyboard.press('Space')
    page.focus('#q-photoday-name'); page.keyboard.type('Aisha'); page.keyboard.press('Tab'); page.keyboard.type('012 345 6789')
    work(); page.focus(f'#q-day-{dates[0]}'); page.keyboard.press('Enter'); after()
    # 2 and 3: the other two dates, with Space and with Enter on the button.
    page.focus(f'#q-day-{dates[1]}'); page.keyboard.press('Space'); work(); page.focus('[data-mission=photoday]'); page.keyboard.press('Space'); after()
    page.focus(f'#q-day-{dates[2]}'); page.keyboard.press('Space'); work(); page.focus('[data-mission=photoday]'); page.keyboard.press('Enter'); after()
    # 4: the action that used to be paused. Foster dates, sent with Enter on the button; the name and contact are already there.
    page.fill('#q-foster-from', start[0]); page.fill('#q-foster-to', start[1])
    work(); page.focus('[data-mission=foster]'); page.keyboard.press('Enter'); after()
    fourth = state(page)
    check('keyboard: the fourth mission activated from the keyboard counts and the first three stay', fourth.get('today') == 4 and fourth.get('pending') == 140
          and 'fast clicks' not in ' '.join(messages) and 'not counted' not in page.evaluate(FEED), f'{fourth} {messages}')
    # 5: a description typed in, handed in with Space.
    page.focus('#q-rewrite-text'); page.keyboard.type(good_text(name), delay=1)
    work(); page.focus('[data-mission=rewrite]'); page.keyboard.press('Space'); after()
    check('keyboard: five missions done at a person\'s speed all count, by Enter and by Space', state(page).get('today') == 5 and state(page).get('pending') == 160
          and all('Thanks' in m for m in messages), f'{state(page)} {messages}')
    check('keyboard: the focus is never thrown back to the page body after an activation', all(f not in ('BODY', 'HTML') for f in focus)
          and focus[1:] == ['photoday', 'photoday', 'foster', 'rewrite'], focus)
    check('keyboard: the score shown to judges for keyboard use is below the pause level', float(page.evaluate("document.querySelector('#q-score').textContent")) < 0.5,
          page.evaluate("document.querySelector('#q-score').textContent"))
    page.focus('[data-mission=share]'); page.keyboard.press('Enter'); page.wait_for_timeout(300)
    check('keyboard: the daily limit of five still holds', 'Daily limit reached' in page.inner_text('#qmsg') and state(page)['today'] == 5 and page.is_visible('#q-cap'), page.inner_text('#qmsg'))
    check('keyboard: no JavaScript errors', not page.errors, page.errors)
    page.context.close()

    # Enter inside a field sends its form, like any form.
    page = open_quest(browser)
    page.fill('#q-foster-from', start[0]); page.fill('#q-foster-to', start[1]); sign(page, 'foster')
    work(); page.focus('#q-foster-to'); page.keyboard.press('Enter'); page.wait_for_timeout(300)
    check('keyboard: Enter in a date field sends the offer', state(page).get('pending') == 50 and page.evaluate(FOCUS) == 'q-foster-to', f'{state(page)} {page.evaluate(FOCUS)}')
    page.context.close()

    # The tester's exploit: a field set and Enter pressed, once a second, five times. No task is done that fast.
    page = open_quest(browser)
    said = []
    for i in range(5):
        if i < 3:
            page.focus(f'#q-day-{dates[i]}'); page.keyboard.press('Space')
            if i == 0:
                sign(page, 'photoday')
            page.focus('[data-mission=photoday]')
        elif i == 3:
            page.fill('#q-foster-from', start[0]); page.fill('#q-foster-to', start[1]); sign(page, 'foster'); page.focus('[data-mission=foster]')
        else:
            page.fill('#q-rewrite-text', good_text(name)); page.focus('[data-mission=rewrite]')
        page.keyboard.press('Enter'); page.wait_for_timeout(150)
        said.append(page.inner_text('#qmsg'))
        page.wait_for_timeout(600)
    now = state(page)
    check('keyboard: Enter at one-second gaps earns nothing in five seconds, and each press is told how long to wait', now.get('today', 0) == 0 and now.get('pending', 0) == 0
          and all(re.fullmatch(r'Too many fast clicks\. Wait [1-3] seconds?\.', m.strip()) for m in said), f'{now} {said}')
    check('keyboard: an early press is not a pause: nothing is struck out', 'not counted' not in page.evaluate(FEED) and 'Nothing yet' in page.evaluate(FEED), page.evaluate(FEED))
    page.wait_for_timeout(2500)
    page.keyboard.press('Enter'); page.wait_for_timeout(300)
    first = state(page).get('pending')
    page.focus('[data-mission=foster]'); page.keyboard.press('Enter'); page.wait_for_timeout(300)
    early = page.inner_text('#qmsg')
    page.wait_for_timeout(3000)
    page.keyboard.press('Enter'); page.wait_for_timeout(300)
    check('keyboard: the same press counts once the task has had its three seconds, also counted from the last action', first == 20 and 'Too many fast clicks. Wait 3 seconds.' in early
          and state(page)['pending'] == 70 and 'Thanks' in page.inner_text('#qmsg'), f'{first} {early} {state(page)}')
    page.click('#q-judges summary')
    judges = page.inner_text('#q-judges')
    check('judges: the keyboard floor and the limits of a static demo are said, once', 'only 3 seconds after its own fields were first touched' in judges
          and page.evaluate("document.querySelector('#quest').textContent").count('the counters live in this browser in the demo; in production they live on the server') == 1, judges[:600])
    check('keyboard: no JavaScript errors after the exploit', not page.errors, page.errors)
    page.context.close()


BURST = """async dates => {
  const wait = ms => new Promise(done => setTimeout(done, ms));
  for (const date of dates) { document.getElementById('q-day-' + date).checked = true; document.querySelector('[data-mission=photoday]').click(); await wait(110); }
}"""


def script_checks(browser):
    page = open_quest(browser)
    # One honest action first, made with the pointer; the script starts three seconds later.
    human_click(page, '[data-mission=share]')
    until(page, f"{QUEST}.pending === 10")
    span = days_from_now(page, 3, 5)
    page.fill('#q-foster-from', span[0]); page.fill('#q-foster-to', span[1]); sign(page, 'foster'); sign(page, 'photoday')
    page.wait_for_timeout(3200)
    dates = page.evaluate("[...document.querySelectorAll('#q-days input')].map(i => i.value)")
    page.evaluate(BURST, dates)
    message, feed, now = page.inner_text('#qmsg'), page.evaluate(FEED), state(page)
    check('script: a burst of scripted activations is still paused', message.strip().startswith('Too many fast clicks. Wait 10 seconds.'), message)
    # The first activation of the burst came three seconds after the last action, so it counted; the second was too early; the third paused the burst.
    check('script: a pause strikes nothing out, and the message says so', 'What you handed in before is kept.' in message and 'struck out' not in message
          and 'not counted' not in feed and now['pending'] == 40 and now['today'] == 2 and len(page.evaluate(DONE)) == 2, f'{message} | {feed} | {now}')
    check('script: the honest action made before the burst is kept', 'waiting for a friend to open the link' in feed and 'signed up for Saturday' in feed, feed)
    page.evaluate("document.querySelector('[data-mission=foster]').click()")
    page.wait_for_timeout(200)
    check('script: what the script sends straight after the pause does not count', re.fullmatch(r'Too many fast clicks\. Wait (10|9) seconds\.', page.inner_text('#qmsg').strip())
          and state(page)['pending'] == 40, page.inner_text('#qmsg'))
    page.wait_for_timeout(10000)
    page.check('#q-days input:not(:disabled)')
    human_click(page, '[data-mission=photoday]')
    check('script: ten seconds later an honest action counts again', state(page)['pending'] == 70 and 'Thanks' in page.inner_text('#qmsg'), page.inner_text('#qmsg'))

    # The demo for judges: the script is paused at its fourth press, and the message says what it got before that.
    before = page.evaluate('[localStorage.fb_quest, localStorage.fb_quest_feed, localStorage.fb_quest_done]')
    page.click('#q-judges summary'); page.click('#q-bot')
    text = page.inner_text('#q-bot-out')
    check('simulation: the script is paused at its fourth press, and the message says honestly what it earned', "Paused at the script's press 4" in text
          and 'Of its 4 presses 1 counted, as waiting' in text and 'a pause never strikes out what came before' in text
          and 'bot score' in text and 'your own paws and actions are as they were' in text and 'Nothing was counted' not in text, text)
    judges = page.inner_text('#q-judges')
    check('judges: the limit of the device checks is said in one sentence', 'These device checks stop only careless junk and fast scripts; cropped copies of a photo, screenshots from a gallery '
          'and a changed device clock pass here and would be caught on the server by comparing with stored photos and server time.' in judges, judges[:400])
    check('judges: the section says that position is not read and that the figures are of an earlier model', 'Where a button was pressed is not read' in judges
          and 'It is no longer used' in judges and 'A pause never strikes out what was handed in before it' in judges, judges)
    check('simulation: the visitor\'s own counters and hand-ins are untouched', page.evaluate('[localStorage.fb_quest, localStorage.fb_quest_feed, localStorage.fb_quest_done]') == before)
    page.click('#q-verify')
    feed = page.evaluate(FEED)
    page.click('#q-verify')
    check('verify: with nothing waiting the card says what to do', page.inner_text('#qmsg').strip() == 'Nothing to verify yet. Do a task first.', page.inner_text('#qmsg'))
    check('motivation: a confirmed share says a friend opened the link, without a number', "A friend opened your link to" in feed and "'s listing" in feed and not re.search(r'\d+ friends', feed), feed)
    check('script: no JavaScript errors', not page.errors, page.errors)
    page.context.close()


def exploit_checks(browser):
    page = open_quest(browser, timezone_id='Asia/Kuala_Lumpur')
    page.evaluate("window.liveNodes = [document.querySelector('#q-live'), document.querySelector('#qmsg')]")
    names = page.evaluate("[...document.querySelectorAll('#q-share-pet option')].map(o => o.value)")

    # Share: four taps in two seconds, one for each animal.
    for i in range(4):
        page.select_option('#q-share-pet', index=i)
        page.click('[data-mission=share]', position={'x': 30 + 17 * i, 'y': 12 + 5 * i})
        page.wait_for_timeout(300)
    note = page.inner_text('#q-share-note')
    check('share: four taps in two seconds, one per animal, count once', state(page)['pending'] == 10 and state(page)['today'] == 1 and page.evaluate(FEED).count('caption and link copied') == 1, state(page))
    check('share: the refusal says how long to wait', re.search(r'The next one counts in \d+ seconds', note), note)
    check('a11y: a refusal is announced through a status node that stays in the page', page.evaluate("document.querySelector('#q-live').textContent.trim()") == note
          and page.evaluate("document.querySelector('#q-live').getAttribute('role')") == 'status', page.evaluate("document.querySelector('#q-live').textContent"))
    page.evaluate('shiftClock(21000)')
    human_click(page, '[data-mission=share]')
    second = state(page)['pending']
    page.evaluate('shiftClock(21000)')
    page.select_option('#q-share-pet', index=2)
    human_click(page, '[data-mission=share]')
    check('share: a second share counts after 20 seconds, a third the same day does not', second == 20 and state(page)['pending'] == 20
          and '2 shares a day count' in page.inner_text('#q-share-note'), f'{second} {state(page)} {page.inner_text("#q-share-note")}')

    # Rewrite: junk is refused under the field; a real description counts.
    page.select_option('#q-rewrite-pet', index=1)
    name = names[1]

    def hand_in(text):
        page.fill('#q-rewrite-text', text)
        human_click(page, '[data-mission=rewrite]')
        return page.inner_text('#q-rewrite-note')

    mash, alphabet = hand_in(MASH), hand_in(ALPHABET)
    check('rewrite: keyboard mash is refused, with what to do', 'do not read as words' in mash and f'Write what you know about {name}, in English or Malay' in mash and state(page)['pending'] == 20, mash)
    check('rewrite: the alphabet plus digits is refused', 'do not read as words' in alphabet and state(page)['pending'] == 20, alphabet)
    field = page.evaluate("(({id}, t) => ({focus: id, invalid: t.getAttribute('aria-invalid'), required: t.required}))(document.activeElement, document.querySelector('#q-rewrite-text'))")
    check('a11y: a refused text marks its field invalid, moves the focus to it and is tied to it', field == {'focus': 'q-rewrite-text', 'invalid': 'true', 'required': True}
          and alphabet in described(page, 'q-rewrite-text'), f'{field} {described(page, "q-rewrite-text")}')
    check('a11y: the error of a refused text is directly under the text field', page.evaluate(UNDER, ['q-rewrite-note', 'q-rewrite-text']), page.evaluate(UNDER, ['q-rewrite-note', 'q-rewrite-text']))
    shown = page.inner_text('#q-rewrite')
    page.click('#q-rewrite .q-how summary')
    honest = page.inner_text('#q-rewrite') if 'The shelter reads every text before it counts.' in shown and 'in English or Malay' in shown else ''
    check('rewrite: the card says that the shelter checks the truth and that the device stops only junk', 'The shelter reads every text before it counts.' in honest
          and 'It cannot tell whether a text is true or about this animal' in honest and 'in English or Malay' in honest and 'never the text' in honest, honest[-600:])
    facts = page.inner_text('#q-rewrite-facts')
    check('rewrite: the card lists what the shelter told us about the chosen animal, labelled as made up', f'What the shelter told us about {name} (made up for the demo)'.upper() in facts.upper()
          and all(label in facts for label in ('About:', 'Temperament:', 'Health:', 'Home needs:')) and re.search(r'About: (Male|Female), [\d.]+ (months?|years?) old, ', facts)
          and re.search(r'Health: .*(vaccinated).*(dewormed).*(neutered|spayed)', facts), facts)
    page.select_option('#q-rewrite-pet', index=0)
    other = page.inner_text('#q-rewrite-facts')
    page.select_option('#q-rewrite-pet', index=1)
    check('rewrite: the facts are those of the animal chosen', names[0].upper() in other.upper() and other != facts and page.inner_text('#q-rewrite-facts') == facts, other)
    page.focus('#q-rewrite-text'); page.keyboard.type(' ')
    check('a11y: the invalid mark is taken off as soon as the field is corrected', page.get_attribute('#q-rewrite-text', 'aria-invalid') is None)
    accepted = hand_in(good_text(name))
    praise = page.inner_text('#qmsg')
    check('rewrite: a real description is accepted with a short positive line that says who reads it', accepted == '' and state(page)['pending'] == 40
          and re.search(r'Thanks! Handed in: \d+ words on temperament, health and home needs\. The shelter reads it before it counts\.', praise), f'{accepted} | {praise}')
    check('a11y: with no error on show the error line is back at the foot of the card, empty', page.evaluate("(n => n.textContent === '' && n.parentElement.id === 'q-rewrite')(document.querySelector('#q-rewrite-note'))"))
    stored = page.evaluate('JSON.stringify(localStorage)')
    record = [r for r in page.evaluate(DONE) if r['key'] == f'rewrite:{name}']
    check('rewrite: only number codes of its words and a word count are stored, never the text', len(record) == 1 and len(record[0]['said']) > 15
          and all(isinstance(code, int) for code in record[0]['said']) and record[0]['words'] > 30 and not re.search(r'gentle|sitting|evening|visitors', stored), record)

    # Photo day: a sign-up for a date, not a tap.
    human_click(page, '[data-mission=photoday]')
    group = page.evaluate("(({id}, g) => ({focus: id, invalid: g.getAttribute('aria-invalid'), role: g.getAttribute('role'), note: document.getElementById(g.getAttribute('aria-describedby')).textContent}))"
                          "(document.activeElement, document.querySelector('#q-days'))")
    dates = page.evaluate("[...document.querySelectorAll('#q-days input')].map(i => i.value)")
    check('photo day: one tap without a date counts nothing, and the error is tied to the dates', state(page)['pending'] == 40
          and group == {'focus': f'q-day-{dates[0]}', 'invalid': 'true', 'role': 'radiogroup', 'note': 'Choose one of the dates first.'}
          and page.evaluate("document.querySelector('#q-days').nextElementSibling.id") == 'q-photoday-note', group)
    check('photo day: the dates offered are the shelter\'s next three Saturdays', dates == ['2026-12-26', '2027-01-02', '2027-01-09'] and 'Saturday' in page.inner_text('#q-days'), dates)
    page.check(f'#q-day-{dates[0]}')
    human_click(page, '[data-mission=photoday]')
    nameless = page.inner_text('#q-photoday-note'), page.evaluate(FOCUS), page.get_attribute('#q-photoday-name', 'aria-invalid'), state(page)['pending']
    under = [page.evaluate(UNDER, ['q-photoday-note', 'q-photoday-name'])]
    sign(page, 'photoday', 'Aisha', 'call me')
    human_click(page, '[data-mission=photoday]')
    unreachable = page.inner_text('#q-photoday-note'), page.evaluate(FOCUS), state(page)['pending']
    under.append(page.evaluate(UNDER, ['q-photoday-note', 'q-photoday-contact']))
    check('sign-up: each error is directly under its field, which names it in aria-describedby', under == [True, True] and nameless[0] != unreachable[0]
          and page.evaluate("document.querySelector('#q-photoday-contact').getAttribute('aria-describedby').split(' ')[0]") == 'q-photoday-note', under)
    fill = page.evaluate("['photoday-name', 'foster-name', 'foster-contact'].map(field => document.getElementById(`q-${field}`).autocomplete)")   # the foster card is still empty
    page.fill('#q-foster-contact', 'aisha@example.org')
    mail = page.get_attribute('#q-foster-contact', 'autocomplete')
    page.fill('#q-foster-contact', '')
    check('sign-up: the contact fields tell the browser what to fill in: a given name, and a phone number or an email address as fits',
          fill == ['given-name', 'given-name', 'tel'] and mail == 'email' and page.get_attribute('#q-foster-contact', 'autocomplete') == 'tel', f'{fill} {mail}')
    check('sign-up: a photo day needs a first name and a phone number or an email address', nameless == ('Add your first name, so the shelter knows who to expect.', 'q-photoday-name', 'true', 40)
          and unreachable == ('Add a phone number or an email address the shelter can use.', 'q-photoday-contact', 40) and unreachable[0] in described(page, 'q-photoday-contact'), f'{nameless} {unreachable}')
    beside = page.inner_text('#q-photoday-kept')
    check('sign-up: the note beside the fields says where the name and contact are kept', beside == 'So the shelter can reach you. Kept only in this browser in the demo, removed by Reset demo, never shown elsewhere.'
          and beside in described(page, 'q-photoday-name'), beside)
    sign(page, 'photoday', 'Aisha', '012-345 6789')
    human_click(page, '[data-mission=photoday]')
    signed = state(page)['pending']
    kept = page.evaluate("({stored: JSON.parse(localStorage.fb_quest_contact), foster: [document.querySelector('#q-foster-name').value, document.querySelector('#q-foster-contact').value],"
                         " shown: document.querySelector('#quest').innerText + document.querySelector('#toast').textContent,"
                         " others: Object.entries(localStorage).filter(([key]) => key !== 'fb_quest_contact').map(([, value]) => value).join()})")
    check('sign-up: name and contact are kept in this browser for the other sign-up, and shown nowhere else', kept['stored'] == {'name': 'Aisha', 'contact': '012-345 6789'}
          and kept['foster'] == ['Aisha', '012-345 6789'] and 'Aisha' not in kept['shown'] + kept['others'] and '345 6789' not in kept['shown'] + kept['others'], kept)
    human_click(page, '[data-mission=photoday]')
    check('photo day: a sign-up counts once for its date, which then cannot be chosen again', signed == 70 and state(page)['pending'] == 70 and page.is_disabled(f'#q-day-{dates[0]}')
          and 'you are signed up' in page.inner_text('#q-days') and 'signed up for Saturday' in page.evaluate(FEED), f'{signed} {state(page)}')

    # Foster: the errors are on the fields; the offer counts.
    span = days_from_now(page, 2, 4, 1, 3, 6, 9)
    human_click(page, '[data-mission=foster]')
    missing = page.evaluate(FOCUS), page.get_attribute('#q-foster-from', 'aria-invalid'), described(page, 'q-foster-from')
    page.fill('#q-foster-from', span[0]); page.fill('#q-foster-to', span[2])
    human_click(page, '[data-mission=foster]')
    wrong = page.evaluate(FOCUS), page.get_attribute('#q-foster-to', 'aria-invalid'), page.get_attribute('#q-foster-from', 'aria-invalid'), described(page, 'q-foster-to')
    check('a11y: foster errors go to the first field that is wrong, marked invalid and described', missing == ('q-foster-from', 'true', 'Choose the first day.')
          and wrong == ('q-foster-to', 'true', None, 'The last day must be after the first.') and page.evaluate("document.querySelector('#q-foster-from').required && document.querySelector('#q-foster-to').required"),
          f'{missing} {wrong}')
    # A year that no calendar reaches, typed or set by a script: refused, and the limit is shown with its year.
    far = []
    for year in ('2036', '9999', '275760'):
        page.evaluate("([id, value]) => { const field = document.getElementById(id); field.value = value; field.dispatchEvent(new Event('input', {bubbles: true})); }", ['q-foster-to', f'{year}-01-05'])
        page.fill('#q-foster-from', span[0] if year == '275760' else f'{year}-01-04')   # the field takes 275760 only from a script
        human_click(page, '[data-mission=foster]')
        far.append(page.inner_text('#q-foster-note'))
    limit = page.evaluate("(d => new Date(d.getFullYear() + 1, d.getMonth(), d.getDate()).toLocaleDateString('en-GB', {day: 'numeric', month: 'short', year: 'numeric'}))(new Date())")
    check('foster: dates in 2036, 9999 or 275760 are refused, and the last day allowed is shown with its year', all(t == f'Choose dates within the next 12 months, up to {limit}.' for t in far)
          and re.search(r' 2027\.$', far[0]) and state(page)['pending'] == 70 and page.get_attribute('#q-foster-to', 'max') == days_from_now(page, 365)[0], far)
    page.fill('#q-foster-from', span[0]); page.fill('#q-foster-to', span[1])
    human_click(page, '[data-mission=foster]')
    check('foster: an offer with sensible dates counts, and is shown with its year', state(page)['pending'] == 120 and state(page)['today'] == 5
          and re.search(r'The shelter has your dates, \d+ Dec 2026 to \d+ Dec 2026\.', page.inner_text('#qmsg')), f"{state(page)} {page.inner_text('#qmsg')}")
    check('a11y: the status nodes are the same nodes after every change', page.evaluate("liveNodes[0] === document.querySelector('#q-live') && liveNodes[1] === document.querySelector('#qmsg') && liveNodes.every(n => n.isConnected && n.getAttribute('role') === 'status')"))
    check('layout: no horizontal overflow at 390 px', page.evaluate('document.documentElement.scrollWidth - innerWidth') <= 0)

    # The next day: nothing that was handed in counts a second time.
    page.evaluate(f'shiftClock({DAY})')
    page.select_option('#q-share-pet', index=0)
    human_click(page, '[data-mission=share]')
    again = page.inner_text('#q-share-note')
    check('share: an animal already shared does not count again the next day', state(page)['today'] == 0 and f'{names[0]} was already shared from this device' in again
          and page.evaluate(FOCUS) == 'q-share-pet' and page.get_attribute('#q-share-pet', 'aria-invalid') == 'true' and again in described(page, 'q-share-pet'), f'{state(page)} {again}')
    check('share: the list shows which animals were shared', page.evaluate("[...document.querySelectorAll('#q-share-pet option')].filter(o => o.textContent.includes('already shared')).length") == 2)
    REPEAT = 'This repeats most of a description already handed in from this device'
    copy, exact, mashed = hand_in(near_copy(name)), hand_in(good_text(name)), hand_in(MASH)
    check('rewrite: yesterday\'s text does not count again, as it was or turned round and lightly edited', REPEAT in copy and REPEAT in exact and state(page)['today'] == 0, f'{copy} | {exact}')
    check('rewrite: the same mash is refused the next day too', 'do not read as words' in mashed and state(page)['today'] == 0, mashed)
    padded = hand_in(f'{good_text(name)} {STORY}')
    check('rewrite: yesterday\'s text with 49 unrelated words after it is still a copy', len(STORY.split()) == 49 and REPEAT in padded and state(page)['today'] == 0, padded)
    page.select_option('#q-rewrite-pet', index=0)
    moved = hand_in(good_text(names[0]))
    check('rewrite: the same text with another animal\'s name does not count either', REPEAT in moved and state(page)['today'] == 0, moved)
    page.select_option('#q-rewrite-pet', index=1)
    fresh = hand_in(other_text(name))
    check('rewrite: a new description of the same animal counts the next day', fresh == '' and state(page)['today'] == 1 and state(page)['pending'] == 140, f'{fresh} {state(page)}')
    human_click(page, '[data-mission=photoday]')
    check('photo day: one tap the next day counts nothing', state(page)['today'] == 1 and 'Choose one of the dates first.' in page.inner_text('#q-photoday-note'), page.inner_text('#q-photoday-note'))
    # The tester's exploit: five adjacent one-night offers. One offer is open, so none of them is sent.
    nights, refused = days_from_now(page, 10, 11, 12, 13, 14, 15), []
    for first, last in zip(nights, nights[1:]):
        page.fill('#q-foster-from', first); page.fill('#q-foster-to', last)
        human_click(page, '[data-mission=foster]')
        refused.append(page.inner_text('#q-foster-note'))
    check('foster: with one offer open, five adjacent one-night offers earn nothing, and the reason names the open offer with its year', state(page)['today'] == 1 and state(page)['pending'] == 140
          and all(re.fullmatch(r'You have an open offer for \d+ Dec 2026 to \d+ Dec 2026\. One offer at a time: the next can be sent once those dates have passed\.', t) for t in refused), refused)

    # What the confirmed actions did, in words; nothing the device cannot know.
    waiting = page.evaluate(FEED)
    human_click(page, '#q-verify')
    feed, card = page.evaluate(FEED), page.inner_text('#qmsg')
    check('motivation: a confirmed action says what the animal gained', f"{name}'s listing has a fuller description" in feed
          and 'in a home instead of a kennel' in feed and 'What it changed' in card, f'{feed} | {card}')
    pets = page.evaluate("[...document.querySelectorAll('#q-share-pet option')].map(o => o.value)")
    words = re.sub('|'.join(map(re.escape, pets)), '', feed + card)   # without the animals' names: one of them is called Lucky
    check('motivation: nothing is claimed before confirmation, and no number of friends is invented', 'fuller description' not in waiting and 'opened your link' not in waiting
          and len(pets) == 4 and not re.search(r'\d+ friends|streak|jackpot|lucky|bonus|prize draw', words, re.I), waiting)
    check('motivation: the paws and the matching money are still exact', '140 paws confirmed' in card and 'RM 12' in page.inner_text('#q-strip') and page.evaluate(FOCUS) == 'q-verify', card)

    # Touch targets, at the size of a phone.
    small = page.evaluate("""[...document.querySelectorAll('#q-log, #quests, #q-feed, #q-judges')].flatMap(part => [...part.querySelectorAll('button, select, textarea, summary, input:not([type=radio]), label.q-day')])
        .filter(el => el.getClientRects().length).map(el => [el.id || el.className || el.tagName, Math.round(el.getBoundingClientRect().height), Math.round(el.getBoundingClientRect().width)])
        .filter(([, height, width]) => height < 44 || width < 44)""")
    check('a11y: every control of the tab is at least 44 px high and wide', small == [], small)
    refs = page.evaluate("[...document.querySelectorAll('#quests [aria-describedby], #quests [aria-labelledby]')].flatMap(el => ((el.getAttribute('aria-describedby') || '') + ' ' + (el.getAttribute('aria-labelledby') || '')).trim().split(/\\s+/)).filter(id => !document.getElementById(id))")
    check('a11y: every aria reference points at a node that exists', refs == [], refs)

    # A new list of animals redraws the cards: what was typed and the focus stay.
    page.fill('#q-rewrite-text', 'Half a sentence about')
    page.check('#q-days input:not(:disabled)')
    page.focus('#q-rewrite-text')
    page.evaluate("import('./js/quest.js').then(quest => quest.setQuestPets([{name: 'Zed & <b>Co</b>', Type: 2, Age: 30}, {name: 'Brownie', Type: 2, Age: 14}]))")
    kept = page.evaluate("({focus: document.activeElement.id, text: document.querySelector('#q-rewrite-text').value, day: !!document.querySelector('#q-days input:checked'), options: document.querySelectorAll('#q-share-pet option').length,"
                         " markup: document.querySelectorAll('#q-missions b:not(.t)').length, label: document.querySelector('#q-share-pet option').textContent})")
    check('a11y: a redraw keeps the focus, the typed text and the chosen date, and escapes the names', kept == {'focus': 'q-rewrite-text', 'text': 'Half a sentence about', 'day': True, 'options': 2,
          'markup': 0, 'label': 'Zed & <b>Co</b> · cat'}, kept)
    page.screenshot(path=str(Path(tempfile.gettempdir()) / 'r3_quest.png'), full_page=True)
    check('layout: no horizontal overflow at 390 px after a day of use', page.evaluate('document.documentElement.scrollWidth - innerWidth') <= 0)
    check('exploits: no JavaScript errors', not page.errors, page.errors)
    page.context.close()


def text_checks(browser):
    """Every genuine description is accepted and every piece of junk refused, each on a clean slate (the storage is emptied before each hand-in)."""
    page = open_quest(browser)
    pets = [option.split(' · ') for option in page.locator('#q-rewrite-pet option').all_inner_texts()]

    def hand_in(text, pet):
        page.evaluate("['fb_quest', 'fb_quest_done', 'fb_quest_feed'].forEach(key => localStorage.removeItem(key))")
        page.select_option('#q-rewrite-pet', pet[0])
        old = page.inner_text('#q-rewrite-old').split('“')[1].rstrip('”')
        text = text.replace('{N}', pet[0]).replace('{K}', pet[1]).replace('{M}', {'dog': 'anjing', 'cat': 'kucing'}[pet[1]]).replace('{OLD}', old)
        page.fill('#q-rewrite-text', text)
        human_click(page, '[data-mission=rewrite]')
        return text, page.inner_text('#q-rewrite-note').strip(), page.inner_text('#qmsg').strip(), state(page).get('pending', 0)

    lengths, passed = [], 0
    for i, genuine in enumerate(GENUINE):
        text, note, card, pending = hand_in(genuine, pets[i % len(pets)])
        lengths.append(len(text.split()))
        ok = note == '' and pending == 20 and card.startswith('Thanks! Handed in:')
        passed += ok
        check(f'genuine {i + 1}: accepted ({lengths[-1]} words: {text[:40]!r}…)', ok, note or card)
    check('genuine: at least 12 descriptions of 20 to 90 words, two of them in Malay and one mixed', len(GENUINE) >= 12 and min(lengths) >= 20 and max(lengths) <= 90
          and sum('{M}' in text for text in GENUINE) == 2 and any('memang manja' in text and 'vaccinated' in text for text in GENUINE), lengths)
    refused = 0
    for name, junk in JUNK:
        text, note, card, pending = hand_in(junk, pets[0])
        no = note != '' and pending == 0 and 'Thanks' not in card
        refused += no
        check(f'junk: {name} is refused', no, f'{note} | {card}')
    # A copy of a description that was handed in: as it was, lightly edited, and with unrelated words after it.
    first, note, card, pending = hand_in(GENUINE[1], pets[0])
    for name, copy in (('an exact copy of a description already handed in', first), ('a near copy of it', first.replace('quickly', 'fast').replace('quiet', 'peaceful')),
                       ('the same text with 49 unrelated words after it', f'{first} {STORY}'), ('the unrelated words before it', f'{STORY} {first}')):
        page.fill('#q-rewrite-text', copy)
        human_click(page, '[data-mission=rewrite]')
        note = page.inner_text('#q-rewrite-note')
        no = 'repeats most of a description already handed in' in note and state(page)['pending'] == 20
        refused += no
        check(f'junk: {name} is refused', no, note)
    print(f'     {passed} of {len(GENUINE)} genuine descriptions accepted, {refused} of {len(JUNK) + 4} junk texts refused')
    # Off the subject but well formed, and a text with unknown words in it: not for the device to refuse.
    story = hand_in(STORY, pets[1])
    mixed = hand_in('{N} is a calm {K} and he is old. He has a home with qwe asd zxc. He is healthy and the vet saw him rty fgh vbn. He likes to play and eat uio jkl bnm wer sdf.', pets[2])
    check('rewrite: a well-formed text that is off the subject passes here, because the shelter reads it', story[1] == '' and story[3] == 20 and 'The shelter reads it before it counts' in story[2], story[1:])
    check('rewrite: a text in which some words are not words passes; only a clear majority is refused', mixed[1] == '' and mixed[3] == 20, mixed[1:])
    check('texts: no JavaScript errors', not page.errors, page.errors)
    page.context.close()


def tap_checks(browser):
    """Taps in the exact centre of the buttons, as a touch screen, switch access or voice control make them: five actions, none refused or struck out."""
    page = open_quest(browser, has_touch=True, is_mobile=True)
    sign(page, 'photoday', 'Aisha', '012-345 6789'); sign(page, 'foster', 'Aisha', '012-345 6789')
    span = days_from_now(page, 2, 3)
    page.fill('#q-foster-from', span[0]); page.fill('#q-foster-to', span[1])
    said = []
    for mission in ('photoday', 'photoday', 'photoday', 'foster', 'share'):
        page.wait_for_timeout(900)
        if mission == 'photoday':
            page.locator('#q-days input:not(:disabled)').first.check()
        button = page.locator(f'[data-mission={mission}]')
        button.scroll_into_view_if_needed()
        box = button.bounding_box()
        page.touchscreen.tap(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
        page.wait_for_timeout(300)
        said.append(page.inner_text('#qmsg').strip() or page.inner_text(f'#q-{mission}-note'))
    now, feed = state(page), page.evaluate(FEED)
    check('taps: five taps in the exact centre of the buttons all count', now.get('today') == 5 and now.get('pending') == 150 and all(m.startswith('Thanks!') for m in said), f'{now} {said}')
    check('taps: nothing is struck out and nothing is called automated', 'not counted' not in feed and 'automated' not in feed and feed.count('waiting for') == 5, feed)
    page.click('#q-judges summary')
    check('taps: the score shown to judges is below the pause level', float(page.inner_text('#q-score')) < 0.5, page.inner_text('#q-score'))
    check('taps: no JavaScript errors', not page.errors, page.errors)
    page.context.close()


def stored_checks(browser):
    # Storage from an older version or damaged by hand: the tab still starts, and nothing counts twice.
    page = open_quest(browser, bypass_csp=bool(AXE))   # the scan is a script from outside the site
    page.evaluate("""(() => { localStorage.fb_quest_done = JSON.stringify([null, 7, {id: 'x'}, {id: 1, key: 'photoday:2020-01-04', day: '2020-01-01', until: '2020-01-04'},
        {id: 2, key: 'foster:a:b', day: '2026-12-24'}, {id: 3, key: 'rewrite:Brownie', day: '2026-12-24', sign: 'short'}, {id: 4, key: 'share:Brownie', day: '2026-12-20', at: 5}]);
      localStorage.fb_quest_feed = JSON.stringify([{id: 4, mission: 'share', who: 'Brownie', what: 'shared', key: 'share:Brownie', paws: 10, status: 'waiting'}]); })()""")
    page.reload()
    page.wait_for_selector('#home-kpi .stat', state='attached')
    page.click('nav button[data-tab=quest]')
    page.wait_for_selector('#q-days input')
    shared = page.evaluate("[...document.querySelectorAll('#q-share-pet option')].filter(o => o.textContent.includes('already shared')).map(o => o.value)")
    check('storage: damaged or outdated records are dropped and valid ones kept', shared == ['Brownie'] and 'Brownie: shared' in page.evaluate(FEED)
          and page.evaluate("document.querySelectorAll('#q-days input:disabled').length") == 0 and not page.errors, f'{shared} {page.errors}')
    if AXE:
        page.add_script_tag(path=AXE)
        human_click(page, '[data-mission=photoday]')   # with an error on show
        found = page.evaluate("axe.run('#quest', {resultTypes: ['violations']}).then(r => r.violations.map(v => v.id + ': ' + v.nodes.map(n => n.target.join(' ')).join(', ')))")
        check('a11y: axe finds nothing in the tab, with an error on show', found == [], found)
    else:
        check('a11y: the axe scan ran', False, AXE_MISSING)
    page.context.close()


def honest_checks(browser):
    # A browser that refuses to store: the action is not counted, and the card says so instead of "Thanks".
    page = open_quest(browser)
    page.check('#q-days input'); sign(page, 'photoday')
    page.evaluate("void (window.realSet = Storage.prototype.setItem, Storage.prototype.setItem = () => { throw new DOMException('full', 'QuotaExceededError'); })")
    human_click(page, '[data-mission=photoday]')
    card, strip, feed = page.inner_text('#qmsg').strip(), page.inner_text('#q-strip'), page.evaluate(FEED)
    check('storage: when the browser refuses to store, the card says so and promises no paws', card == FULL and 'Thanks' not in card and '+30' not in card, card)
    check('storage: the counters on screen are what a reload would show', re.search(r'\b0\s*paws waiting', strip) and '0 of 5' in strip and 'Nothing yet' in feed
          and page.evaluate("document.querySelectorAll('#q-days input:disabled').length") == 0, f'{strip} | {feed}')
    page.evaluate('void (Storage.prototype.setItem = window.realSet)')
    page.reload(); page.wait_for_selector('#home-kpi .stat', state='attached'); page.click('nav button[data-tab=quest]'); page.wait_for_selector('#q-days input')
    same = page.inner_text('#q-strip')
    page.check('#q-days input'); sign(page, 'photoday')
    human_click(page, '[data-mission=photoday]')
    check('storage: after the reload the counters are the same, and the action counts once storing works', re.search(r'\b0\s*paws waiting', same)
          and state(page).get('pending') == 30 and 'Thanks' in page.inner_text('#qmsg'), f'{same} {state(page)}')

    # Two tabs of the same browser: the second adds to what the first counted, and each shows the sum.
    other = page.context.new_page()
    other.add_init_script(CLOCK)
    other.goto(URL); other.wait_for_selector('#home-kpi .stat'); other.click('nav button[data-tab=quest]'); other.wait_for_selector('#q-days input')
    span = days_from_now(page, 3, 5)
    page.check('#q-days input:not(:disabled)')
    human_click(page, '[data-mission=photoday]')            # the first tab counts a second date after the other tab was opened
    other.fill('#q-foster-from', span[0]); other.fill('#q-foster-to', span[1])
    human_click(other, '[data-mission=foster]')
    page.wait_for_timeout(300)
    both = state(page), page.inner_text('#q-strip'), other.inner_text('#q-strip'), page.evaluate(FEED)
    check('tabs: an action in a second tab adds to the first tab\'s paws instead of overwriting them', both[0]['pending'] == 110 and both[0]['today'] == 3
          and len(page.evaluate(DONE)) == 3, both[0])
    check('tabs: both tabs show the sum, and the first lists what the second did', all(re.search(r'\b110\s*paws waiting', strip) and '3 of 5' in strip for strip in both[1:3])
          and 'Weekend foster' in both[3] and other.evaluate("document.querySelectorAll('#q-days input:disabled').length") == 2, both[1:])
    other.click('#q-verify')
    page.wait_for_timeout(300)
    page.check('#q-days input:not(:disabled)')
    human_click(page, '[data-mission=photoday]')
    after = state(page)
    check('tabs: a verification in one tab is kept when the other tab counts the next action', after['confirmed'] == 110 and after['pending'] == 30 and after['pool'] == 6 and after['today'] == 4, after)
    check('tabs: no JavaScript errors in either tab', not page.errors, page.errors)

    # Reset demo removes the name and the contact with everything else.
    page.click('footer [data-reset=ask]'); page.click('footer [data-reset=yes]')
    page.wait_for_selector('#home-kpi .stat', state='attached')
    check('sign-up: Reset demo removes the name and the contact', page.evaluate("localStorage.fb_quest_contact ?? null") is None)
    page.context.close()

    # Day three: every animal on the list has been shared. The refusal says so and what is still possible.
    page = open_quest(browser)
    page.evaluate("""localStorage.fb_quest_done = JSON.stringify([...document.querySelectorAll('#q-share-pet option')].map((option, i) => ({id: i + 1, key: 'share:' + option.value, day: '2026-12-2' + (2 + (i >> 1)), at: 5})))""")
    page.reload(); page.wait_for_selector('#home-kpi .stat', state='attached'); page.click('nav button[data-tab=quest]'); page.wait_for_selector('#q-days input')
    human_click(page, '[data-mission=share]')
    none = page.inner_text('#q-share-note')
    check('share: with every animal shared the refusal explains it and offers what is still possible, not "Choose another animal"', 'Choose another animal' not in none
          and 'You have shared every animal on this list' in none and 'New animals appear here when these go home' in none
          and 'you can still write a description, sign up for a photo day, offer to foster or choose a cover photo' in none and state(page).get('today', 0) == 0
          and page.get_attribute('#q-share-pet', 'aria-invalid') is None, none)
    page.context.close()


def planted(browser, storage):
    """Paw Quest reopened with `storage` (key -> value) planted as another page on the address could; console errors are kept with page errors."""
    page = open_quest(browser)
    page.on('console', lambda m: page.errors.append(m.text) if m.type == 'error' else None)
    page.evaluate("data => { for (const [key, value] of Object.entries(data)) localStorage.setItem(key, JSON.stringify(value)); }", storage)
    page.reload()
    page.wait_for_selector('#home-kpi .stat', state='attached')
    page.click('nav button[data-tab=quest]')
    page.wait_for_selector('#q-days input')
    return page


def planted_checks(browser):
    """Stored values no version of the app writes: the tab still starts, every control answers, and nothing absurd is shown."""
    first = open_quest(browser)
    today, soon, later = days_from_now(first, 0, 3, 5)
    first.context.close()
    absurd = r'Invalid|NaN|undefined|Infinity|e\+\d|\d{7,} seconds'

    # A foster offer without its dates, or with dates that are no dates: forgotten, so the Foster button still answers.
    for what, record in [('without a first day', {'until': '9999-12-31'}), ('whose days are not dates', {'from': 'zzz', 'until': 'zzz'}),
                         ('that ends before it starts', {'from': later, 'until': soon}), ('beyond the next 12 months', {'from': '2099-01-01', 'until': '2099-01-03'})]:
        page = planted(browser, {'fb_quest_done': [{'id': 1, 'key': 'foster:x', 'day': today, **record}]})
        page.fill('#q-foster-from', soon); page.fill('#q-foster-to', later); sign(page, 'foster')
        human_click(page, '[data-mission=foster]')
        shown = page.inner_text('#quest')
        check(f'planted: a foster offer {what} is forgotten, and a new offer is sent', state(page).get('today') == 1 and page.inner_text('#q-foster-note') == ''
              and 'The shelter has your dates' in page.inner_text('#qmsg') and not re.search(absurd, shown) and not page.errors, f"{page.inner_text('#q-foster-note')} {page.errors}")
        page.context.close()

    # A share dated in the far future would lock sharing for thousands of years: it is forgotten.
    page = planted(browser, {'fb_quest_done': [{'id': 1, 'key': 'share:Nobody', 'day': today, 'at': 8.64e15}]})
    human_click(page, '[data-mission=share]')
    note = page.inner_text('#q-share-note')
    check('planted: a share dated in the future does not lock the next one', state(page).get('today') == 1 and note == '' and not re.search(absurd, page.inner_text('#quest')) and not page.errors, f'{note} {page.errors}')
    page.context.close()

    # Counters that are fractions, minus zero or beyond any real count start at zero; the daily counter never passes the limit.
    for what, counters, strip in [('fractional or negative-zero', {'today': 2.5, 'pending': 999999.5, 'confirmed': -0.0, 'pool': -0.0, 'pendingActions': 0.5}, ['0', '0', '0 of 5', 'RM 0']),
                                  ('absurd', {'today': 99, 'pending': 1e7, 'confirmed': 1e308, 'pool': -5, 'pendingActions': 1e21}, ['0', '0', '5 of 5', 'RM 0'])]:
        page = planted(browser, {'fb_quest': {'day': today, **counters}})
        shown = page.locator('#q-strip .stat b').all_inner_texts()
        check(f'planted: {what} counters read as whole numbers inside the limits', shown == strip and page.is_visible('#q-cap') == (strip[2] == '5 of 5')
              and not re.search(absurd + r'|-0|\.5', page.inner_text('#q-log')) and not page.errors, f'{shown} {page.errors}')
        page.context.close()

    # Megabytes of stored text: the feed and the sign-up fields show it cut to the lengths the app writes, and escaped.
    evil = '<img src=x onerror="window.pwned=1">'
    page = planted(browser, {'fb_quest_feed': [{'id': 1, 'mission': 'share', 'who': evil + 'W' * 200000, 'what': evil + 'T' * 200000, 'gain': 'G' * 200000, 'status': 'confirmed'}],
                             'fb_quest_contact': {'name': 'N' * 100000, 'contact': 'C' * 100000}})
    lengths = page.evaluate("[document.querySelector('#q-feed-list').textContent.length, ...['photoday-name', 'foster-name', 'photoday-contact', 'foster-contact'].map(id => document.querySelector('#q-' + id).value.length)]")
    check('planted: a feed entry and a contact of 100,000 characters and more are cut on load, and escaped', lengths[0] < 700 and lengths[1:] == [40, 40, 80, 80]
          and page.evaluate("window.pwned === undefined && document.querySelectorAll('#q-feed-list img').length === 0") and 'W' * 20 in page.evaluate(FEED) and not page.errors, f'{lengths} {page.errors}')
    page.context.close()


with sync_playwright() as p:
    chrome = launch(p)
    block('keyboard', keyboard_checks, chrome)
    block('script', script_checks, chrome)
    block('exploits', exploit_checks, chrome)
    block('texts', text_checks, chrome)
    block('taps', tap_checks, chrome)
    block('storage', stored_checks, chrome)
    block('planted', planted_checks, chrome)
    block('honest', honest_checks, chrome)
    chrome.close()

finish(results)
