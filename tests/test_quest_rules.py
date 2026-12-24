"""Checks for Paw Quest after the third review: keyboard use is not taken for a script, paws are not given for nothing,
errors are tied to their fields, and a confirmed action says what the animal gained.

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
DESCRIBED = "id => (document.getElementById(id).getAttribute('aria-describedby') || '').split(' ').map(ref => document.getElementById(ref)?.textContent ?? '<missing>').join(' | ')"
MASH = 'asdf jkl qwer uiop zxcv bnm ghty rtyu fghj vbnm sdfg hjkl wert yuio xcvb nmqw erty uiop asdfg hjklz xcvbn mqwer tyuio pasdf ghjkl zxcvb nmqwe rtyui opasd fghjk lzxcv bnmqa'
ALPHABET = ' '.join('abcdefghijklmnopqrstuvwxyz0123456789')


def described(page, field):
    return page.evaluate(DESCRIBED, field)


def good_text(name):
    return (f'{name} is a calm and gentle soul who loves sitting beside people in the evening, walks nicely on a lead, eats well, sleeps through '
            'the night and gets along with children, visitors and other quiet pets in a small flat or house.')


def near_copy(name):
    """The same text with the sentence turned round and two words changed."""
    return (f'In the evening {name} loves sitting beside people and is a gentle and calm soul who walks nicely on a lead, eats well, sleeps through '
            'the night and gets along with kids, visitors and other quiet pets in a tiny flat or house.')


def other_text(name):
    return (f'Shy at first, {name} needs a patient family with a garden. After a few days this playful friend follows you everywhere, fetches a '
            'ball, waits by the door every morning and naps on the sofa after a long walk.')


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

    def after():
        page.wait_for_timeout(200)
        focus.append(page.evaluate(FOCUS))
        messages.append(page.inner_text('#qmsg'))
        page.wait_for_timeout(1300)   # a person going from one task to the next: 1.5 s between activations

    # 1: a date chosen with Space, the form sent with Enter from the radio button itself.
    page.focus(f'#q-day-{dates[0]}'); page.keyboard.press('Space'); page.keyboard.press('Enter'); after()
    # 2 and 3: the other two dates, with Space and with Enter on the button.
    page.focus(f'#q-day-{dates[1]}'); page.keyboard.press('Space'); page.focus('[data-mission=photoday]'); page.keyboard.press('Space'); after()
    page.focus(f'#q-day-{dates[2]}'); page.keyboard.press('Space'); page.focus('[data-mission=photoday]'); page.keyboard.press('Enter'); after()
    # 4: the action that used to be paused. Foster dates, sent with Enter on the button.
    page.fill('#q-foster-from', start[0]); page.fill('#q-foster-to', start[1])
    page.focus('[data-mission=foster]'); page.keyboard.press('Enter'); after()
    fourth = state(page)
    check('keyboard: the fourth mission activated from the keyboard counts and the first three stay', fourth.get('today') == 4 and fourth.get('pending') == 140
          and 'Paused' not in ' '.join(messages) and 'not counted' not in page.evaluate(FEED), f'{fourth} {messages}')
    # 5: a description typed in, handed in with Space.
    page.focus('#q-rewrite-text'); page.keyboard.type(good_text(name), delay=1)
    page.focus('[data-mission=rewrite]'); page.keyboard.press('Space'); after()
    check('keyboard: five missions spaced 1.5 s apart all count, by Enter and by Space', state(page).get('today') == 5 and state(page).get('pending') == 160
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
    page.fill('#q-foster-from', start[0]); page.fill('#q-foster-to', start[1])
    page.focus('#q-foster-to'); page.keyboard.press('Enter'); page.wait_for_timeout(300)
    check('keyboard: Enter in a date field sends the offer', state(page).get('pending') == 50 and page.evaluate(FOCUS) == 'q-foster-to', f'{state(page)} {page.evaluate(FOCUS)}')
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
    page.wait_for_timeout(3000)
    span = days_from_now(page, 3, 5)
    page.fill('#q-foster-from', span[0]); page.fill('#q-foster-to', span[1])
    dates = page.evaluate("[...document.querySelectorAll('#q-days input')].map(i => i.value)")
    page.evaluate(BURST, dates)
    message, feed, now = page.inner_text('#qmsg'), page.evaluate(FEED), state(page)
    check('script: a burst of scripted activations is still paused', 'Paused' in message and 'too fast' in message, message)
    check('script: the actions of the burst are struck out, and the message says so', '2 unverified actions made in the same burst were struck out' in message
          and feed.count('not counted: the clicks looked automated') == 2, f'{message} | {feed}')
    check('script: the honest action made before the burst is kept', now['pending'] == 10 and now['today'] == 1 and 'waiting for a friend to open the link' in feed, now)
    check('script: a struck-out sign-up is open again', page.evaluate("document.querySelectorAll('#q-days input:disabled').length") == 0 and len(page.evaluate(DONE)) == 1, page.evaluate(DONE))
    page.evaluate("document.querySelector('[data-mission=foster]').click()")
    page.wait_for_timeout(200)
    check('script: what the script sends straight after the pause does not count', 'Still paused after the burst' in page.inner_text('#qmsg') and state(page)['pending'] == 10, page.inner_text('#qmsg'))
    page.wait_for_timeout(10000)
    page.check(f'#q-day-{dates[0]}')
    human_click(page, '[data-mission=photoday]')
    check('script: ten seconds later an honest action counts again', state(page)['pending'] == 40 and 'Thanks' in page.inner_text('#qmsg'), page.inner_text('#qmsg'))

    # The demo for judges: the message says whose actions were struck out.
    before = page.evaluate('[localStorage.fb_quest, localStorage.fb_quest_feed, localStorage.fb_quest_done]')
    page.click('#q-judges summary'); page.click('#q-bot')
    text = page.inner_text('#q-bot-out')
    check('simulation: the message says the three struck-out actions were the script\'s', re.search(r"The 3 actions the script had made before it were struck out, so the script earned nothing", text)
          and 'bot score' in text and 'your own paws and actions are as they were' in text and 'Nothing was counted' not in text, text)
    check('simulation: the visitor\'s own counters and hand-ins are untouched', page.evaluate('[localStorage.fb_quest, localStorage.fb_quest_feed, localStorage.fb_quest_done]') == before)
    page.click('#q-verify')
    feed = page.evaluate(FEED)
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
    check('share: four taps in two seconds, one per animal, count once', state(page)['pending'] == 10 and state(page)['today'] == 1 and page.evaluate(FEED).count('message and link copied') == 1, state(page))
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

    # Rewrite: text that is not English about this animal.
    page.select_option('#q-rewrite-pet', index=1)
    name = names[1]

    def hand_in(text):
        page.fill('#q-rewrite-text', text)
        human_click(page, '[data-mission=rewrite]')
        return page.inner_text('#q-rewrite-note')

    mash, alphabet = hand_in(MASH), hand_in(ALPHABET)
    check('rewrite: keyboard mash is refused, with what is missing', 'read as plain English' in mash and f'full sentences about {name}' in mash and state(page)['pending'] == 20, mash)
    check('rewrite: the alphabet plus digits is refused', 'read as plain English' in alphabet and state(page)['pending'] == 20, alphabet)
    field = page.evaluate("(({id}, t) => ({focus: id, invalid: t.getAttribute('aria-invalid'), required: t.required}))(document.activeElement, document.querySelector('#q-rewrite-text'))")
    check('a11y: a refused text marks its field invalid, moves the focus to it and is tied to it', field == {'focus': 'q-rewrite-text', 'invalid': 'true', 'required': True}
          and alphabet in described(page, 'q-rewrite-text'), f'{field} {described(page, "q-rewrite-text")}')
    anonymous = hand_in(good_text('This one'))
    check('rewrite: a text that names neither the animal nor its species is refused', f'Use the name {name}' in anonymous and state(page)['pending'] == 20, anonymous)
    padded = hand_in(f'{name} is very very very very very good and likes to play with a ball in the garden every morning and sleeps on the sofa at night with the family and the children.')
    check('rewrite: a word repeated to pad the text is refused, and named', '“very” comes back 5 times' in padded and state(page)['pending'] == 20, padded)
    empty = hand_in(f'{name} is the one that you see here and it is what we have now for you and for all of us, so come and see it when you can, or ask us about it some time soon.')
    check('rewrite: plain words that say nothing about the animal are refused, with what to add', 'Add character, habits or home' in empty and state(page)['pending'] == 20, empty)
    page.keyboard.type(' ')
    check('a11y: the invalid mark is taken off as soon as the field is corrected', page.get_attribute('#q-rewrite-text', 'aria-invalid') is None)
    accepted = hand_in(good_text(name))
    praise = page.inner_text('#qmsg')
    check('rewrite: a real description is accepted with a short positive line', accepted == '' and state(page)['pending'] == 40
          and re.search(rf'Thanks! A text the shelter can use: \d+ words that name {name} and cover character, habits and home', praise), f'{accepted} | {praise}')
    stored = page.evaluate('JSON.stringify(localStorage)')
    record = [r for r in page.evaluate(DONE) if r['key'] == f'rewrite:{name}']
    check('rewrite: only a fingerprint and a word count of the text are stored, never the text', len(record) == 1 and re.fullmatch('[01]{128}', record[0]['sign']) and record[0]['words'] > 30
          and not re.search(r'gentle|sitting|evening|visitors', stored), record)

    # Photo day: a sign-up for a date, not a tap.
    human_click(page, '[data-mission=photoday]')
    group = page.evaluate("(({id}, g) => ({focus: id, invalid: g.getAttribute('aria-invalid'), role: g.getAttribute('role'), note: document.getElementById(g.getAttribute('aria-describedby')).textContent}))"
                          "(document.activeElement, document.querySelector('#q-days'))")
    dates = page.evaluate("[...document.querySelectorAll('#q-days input')].map(i => i.value)")
    check('photo day: one tap without a date counts nothing, and the error is tied to the dates', state(page)['pending'] == 40
          and group == {'focus': f'q-day-{dates[0]}', 'invalid': 'true', 'role': 'radiogroup', 'note': 'Choose one of the dates first.'}, group)
    check('photo day: the dates offered are the shelter\'s next three Saturdays', dates == ['2026-12-26', '2027-01-02', '2027-01-09'] and 'Saturday' in page.inner_text('#q-days'), dates)
    page.check(f'#q-day-{dates[0]}')
    human_click(page, '[data-mission=photoday]')
    signed = state(page)['pending']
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
    page.fill('#q-foster-to', span[1])
    human_click(page, '[data-mission=foster]')
    check('foster: an offer with sensible dates counts', state(page)['pending'] == 120 and state(page)['today'] == 5, state(page))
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
    copy, mashed = hand_in(near_copy(name)), hand_in(MASH)
    check('rewrite: yesterday\'s text, turned round and lightly edited, does not count again', 'Almost the same as a description already handed in' in copy and state(page)['today'] == 0, copy)
    check('rewrite: the same mash is refused the next day too', 'read as plain English' in mashed and state(page)['today'] == 0, mashed)
    page.select_option('#q-rewrite-pet', index=0)
    moved = hand_in(good_text(names[0]))
    check('rewrite: the same text with another animal\'s name does not count either', 'Almost the same' in moved and state(page)['today'] == 0, moved)
    page.select_option('#q-rewrite-pet', index=1)
    fresh = hand_in(other_text(name))
    check('rewrite: a new description of the same animal counts the next day', fresh == '' and state(page)['today'] == 1 and state(page)['pending'] == 140, f'{fresh} {state(page)}')
    human_click(page, '[data-mission=photoday]')
    check('photo day: one tap the next day counts nothing', state(page)['today'] == 1 and 'Choose one of the dates first.' in page.inner_text('#q-photoday-note'), page.inner_text('#q-photoday-note'))
    page.fill('#q-foster-from', span[0]); page.fill('#q-foster-to', span[1])
    human_click(page, '[data-mission=foster]')
    same = page.inner_text('#q-foster-note')
    page.fill('#q-foster-from', span[3]); page.fill('#q-foster-to', span[4])
    human_click(page, '[data-mission=foster]')
    overlap = page.inner_text('#q-foster-note')
    check('foster: the same dates, or dates that overlap an offer already made, are refused with the reason', state(page)['today'] == 1
          and all(re.search(r'These dates overlap the offer you already made for \d+ \w+ to \d+ \w+\. Choose other dates\.', t) for t in (same, overlap))
          and page.evaluate(FOCUS) == 'q-foster-from', f'{same} | {overlap}')
    page.fill('#q-foster-from', span[4]); page.fill('#q-foster-to', span[5])
    human_click(page, '[data-mission=foster]')
    check('foster: other dates count', state(page)['today'] == 2 and state(page)['pending'] == 190, state(page))

    # What the confirmed actions did, in words; nothing the device cannot know.
    waiting = page.evaluate(FEED)
    human_click(page, '#q-verify')
    feed, card = page.evaluate(FEED), page.inner_text('#qmsg')
    check('motivation: a confirmed action says what the animal gained', f"{name}'s listing has a fuller description" in feed
          and 'in a home instead of a kennel' in feed and 'What it changed' in card, f'{feed} | {card}')
    check('motivation: nothing is claimed before confirmation, and no number of friends is invented', 'fuller description' not in waiting and 'opened your link' not in waiting
          and not re.search(r'\d+ friends|streak|jackpot|lucky|bonus|prize draw', feed + card, re.I), waiting)
    check('motivation: the paws and the matching money are still exact', '190 paws confirmed' in card and 'RM 14' in page.inner_text('#q-strip') and page.evaluate(FOCUS) == 'q-verify', card)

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


def stored_checks(browser):
    # Storage from an older version or damaged by hand: the tab still starts, and nothing counts twice.
    page = open_quest(browser, bypass_csp=bool(AXE))   # the scan is a script from outside the site
    page.evaluate("""(() => { localStorage.fb_quest_done = JSON.stringify([null, 7, {id: 'x'}, {id: 1, key: 'photoday:2020-01-04', day: '2020-01-01', until: '2020-01-04'},
        {id: 2, key: 'foster:a:b', day: '2026-12-24'}, {id: 3, key: 'rewrite:Coco', day: '2026-12-24', sign: 'short'}, {id: 4, key: 'share:Coco', day: '2026-12-20', at: 5}]);
      localStorage.fb_quest_feed = JSON.stringify([{id: 4, mission: 'share', who: 'Coco', what: 'shared', key: 'share:Coco', paws: 10, status: 'waiting'}]); })()""")
    page.reload()
    page.wait_for_selector('#home-kpi .stat', state='attached')
    page.click('nav button[data-tab=quest]')
    page.wait_for_selector('#q-days input')
    shared = page.evaluate("[...document.querySelectorAll('#q-share-pet option')].filter(o => o.textContent.includes('already shared')).map(o => o.value)")
    check('storage: damaged or outdated records are dropped and valid ones kept', shared == ['Coco'] and 'Coco: shared' in page.evaluate(FEED)
          and page.evaluate("document.querySelectorAll('#q-days input:disabled').length") == 0 and not page.errors, f'{shared} {page.errors}')
    if AXE:
        page.add_script_tag(path=AXE)
        human_click(page, '[data-mission=photoday]')   # with an error on show
        found = page.evaluate("axe.run('#quest', {resultTypes: ['violations']}).then(r => r.violations.map(v => v.id + ': ' + v.nodes.map(n => n.target.join(' ')).join(', ')))")
        check('a11y: axe finds nothing in the tab, with an error on show', found == [], found)
    else:
        check('a11y: the axe scan ran', False, AXE_MISSING)
    page.context.close()


with sync_playwright() as p:
    chrome = launch(p)
    block('keyboard', keyboard_checks, chrome)
    block('script', script_checks, chrome)
    block('exploits', exploit_checks, chrome)
    block('storage', stored_checks, chrome)
    chrome.close()

finish(results)
