"""
What a screen reader hears and where the keyboard focus lands in "My shelter list" and the cover photo picker.

    AXE=... NO_PROXY=localhost python3 tests/test_status.py http://localhost:8765/

Every action is done with the keyboard: Tab or Shift+Tab to the control, then Enter, typing or an arrow key. The one
exception is the file dialog of the photo picker, which belongs to the system: the file field is reached with Tab and the
files are then handed to it. An init script records every write to #sl-status and #ph-status, so a check can tell that a
line was written once and that nothing else was said.

Prints "ok name" or "FAIL name" for every check and exits non-zero when one fails.
"""
import glob
import os
import re
import sys
import tempfile

from playwright.sync_api import sync_playwright

from common import finish, launch

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765/'
PHOTOS = sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures', '*.jpg')))
MODEL = '**/model/photo_backbone.onnx'
STORAGE_FAILED = "Not saved: this browser's storage is full or blocked (private browsing). Your list is unchanged."
results = []

# Records each write to the two status lines (one entry per write, empty text left out) and the element in focus then.
PROBE = """(() => {
  window.said = {sl: [], ph: []};
  addEventListener('DOMContentLoaded', () => {
    for (const key of ['sl', 'ph']) {
      const node = document.getElementById(`${key}-status`);
      new MutationObserver(() => { if (node.textContent !== '') said[key].push(node.textContent); }).observe(node, {childList: true, characterData: true, subtree: true});
    }
  });
})()"""
ACTIVE = """(() => { const a = document.activeElement;
    return !a || a === document.body ? 'body' : a.id ? '#' + a.id : a.name ? 'name=' + a.name
      : ['data-outcome', 'data-remove', 'data-edit', 'data-example'].filter(k => a.hasAttribute(k)).map(k => k + '=' + a.getAttribute(k))[0] || a.tagName; })()"""
# Controls of a container that are under 44 px in either direction. The file field is 1 px and invisible: its label is what is pressed.
SMALL = """id => [...document.querySelectorAll(`#${id} :is(button, a[href], select, summary, input, textarea)`)].filter(e => e.checkVisibility())
    .map(e => { const box = (e.type === 'file' ? e.closest('label') : e).getBoundingClientRect();
        return {name: e.id || e.getAttribute('aria-label') || e.textContent.trim().slice(0, 30), width: Math.round(box.width), height: Math.round(box.height)}; })
    .filter(box => box.width < 44 || box.height < 44)"""
LIVE = """id => [...document.querySelectorAll(`#${id} :is([aria-live], [role=status], [role=alert], [role=log], output)`)].map(e => e.id || e.className || e.tagName)
    .concat(document.getElementById(id).closest('[aria-live], [role=status], [role=alert]') ? ['an ancestor'] : [])"""


def check(name, ok, detail=''):
    results.append(bool(ok))
    print(f"{'ok  ' if ok else 'FAIL'} {name}{'' if ok or detail == '' else f'  [{str(detail)[:400]}]'}")


def block(name, run, *args):
    """Runs one group of checks; an exception in it fails the group and the others still run."""
    try:
        run(*args)
    except Exception as error:   # a broken page must not hide the other groups
        check(f'{name}: ran to the end', False, repr(error))


def open_page(browser, width=1280):
    page = browser.new_context(viewport={'width': width, 'height': 900}, reduced_motion='reduce').new_page()
    page.errors = []
    page.on('pageerror', lambda e: page.errors.append(str(e)))
    page.add_init_script(PROBE)
    page.goto(URL)
    page.wait_for_selector('#save-listing', state='attached')   # the app has started
    tab_to(page, 'nav button.on')   # the tab strip is one Tab stop; the arrow keys move along it
    for _ in range(6):
        if page.evaluate("document.querySelector('#doctor').classList.contains('on')"):
            break
        page.keyboard.press('ArrowRight')
        page.wait_for_timeout(50)
    page.wait_for_selector('#examples button')
    return page


def tab_to(page, selector, back=False):
    """Presses Tab (or Shift+Tab) until the focus is on the element the selector names. Raises when Tab never gets there."""
    for _ in range(400):
        if page.evaluate('s => { const e = document.querySelector(s); return !!e && e === document.activeElement; }', selector):
            return
        page.keyboard.press('Shift+Tab' if back else 'Tab')
    raise AssertionError(f'{selector} cannot be reached with {"Shift+Tab" if back else "Tab"}')


def wait(page, expression, timeout=120):
    """Polled with evaluate: the page's Content-Security-Policy forbids the eval that wait_for_function needs for a string."""
    for _ in range(timeout * 10):
        if page.evaluate(expression):
            return
        page.wait_for_timeout(100)
    raise TimeoutError(f'not true after {timeout} s: {expression}')


def heard(page, key='sl'):
    return page.evaluate(f'said.{key}')


def act(page, name, expected, focus, keys, key='sl'):
    """Presses the keys, then checks that exactly one line was announced, that it is the expected one, and where the focus is.
    `expected` None: nothing may be announced. `focus` is a value of ACTIVE or a function of it."""
    before = len(heard(page, key))
    for k in keys:
        page.keyboard.press(k)
    page.wait_for_timeout(350)   # a line that repeats the last one is written again after 150 ms
    new, active = heard(page, key)[before:], page.evaluate(ACTIVE)
    check(f'{name}: announces {expected!r}, once' if expected else f'{name}: announces nothing through the list', new == ([expected] if expected else []), new)
    check(f'{name}: the focus is on {focus if isinstance(focus, str) else "the control that comes next"}, not on <body>',
          active != 'body' and (active == focus if isinstance(focus, str) else focus(active)), active)


def save_example(page, index, name):
    """Loads an example, names it and saves it, with the keyboard. Returns the lines announced."""
    before = len(heard(page))
    tab_to(page, f'#examples [data-example="{index}"]', back=True)
    page.keyboard.press('Enter')
    tab_to(page, '[name=name]')
    page.keyboard.press('Control+a')
    page.keyboard.type(name)
    tab_to(page, '#save-listing')
    page.keyboard.press('Enter')
    page.wait_for_timeout(250)
    return heard(page)[before:]


def shelter(browser):
    page = open_page(browser)
    check('list: #sl-status is the only live region inside the card, and no ancestor is one', page.evaluate(LIVE, 'shelter-list') == ['sl-status'], page.evaluate(LIVE, 'shelter-list'))
    check('list: nothing is announced when the page opens', heard(page) == [], heard(page))

    new = save_example(page, 1, 'Oyen')
    check("list: saving announces 'Oyen saved. 1 animal in your list.', once", new == ['Oyen saved. 1 animal in your list.'], new)
    check('list: after saving the focus stays on the save button', page.evaluate(ACTIVE) == '#save-listing', page.evaluate(ACTIVE))
    act(page, 'list: saving the same listing again', 'Oyen is already in your list, so nothing was added. 1 animal in your list.', '#save-listing', ['Enter'])
    act(page, 'list: and a third time, the same words', 'Oyen is already in your list, so nothing was added. 1 animal in your list.', '#save-listing', ['Enter'])
    new = save_example(page, 0, '') + save_example(page, 2, 'Mochi')
    check('list: an unnamed animal is announced by its species, and the count grows', new == ['Unnamed dog saved. 2 animals in your list.', 'Mochi saved. 3 animals in your list.'], new)

    ids = page.evaluate("Object.fromEntries(JSON.parse(localStorage.fb_shelter).map(l => [l.name || 'unnamed', l.id]))")
    oyen, mochi = ids['Oyen'], ids['Mochi']
    tab_to(page, f'[data-outcome="{oyen}"]')
    act(page, 'list: choosing an outcome', 'Outcome for Oyen: Adopted. 1 of 3 saved animals adopted so far.', f'data-outcome={oyen}', ['ArrowDown'])
    act(page, 'list: choosing another outcome', 'Outcome for Oyen: Returned after adoption. 0 of 3 saved animals adopted so far.', f'data-outcome={oyen}', ['ArrowDown'])

    # Reopen in the form: #save-msg, a status line outside the list, says it; the list itself stays silent.
    tab_to(page, f'[data-edit="{oyen}"]', back=True)
    act(page, 'list: opening an animal in the form', None, 'name=Type', ['Enter'])
    check('list: the status line of the form says which animal is open, and only there', 'Editing Oyen: saving updates this animal.' in page.inner_text('#save-msg')
          and page.get_attribute('#save-msg', 'role') == 'status' and not page.evaluate("document.querySelector('#shelter-list').contains(document.querySelector('#save-msg'))"))
    tab_to(page, '[name=name]')
    page.keyboard.press('End')
    page.keyboard.type(' Besar')
    tab_to(page, '#save-listing')
    act(page, 'list: saving the open animal', 'Oyen Besar updated. 3 animals in your list.', '#save-listing', ['Enter'])
    tab_to(page, '#save-as-new')
    act(page, 'list: "Save as a new animal instead"', 'Saving now adds a new animal to your list.', '#save-listing', ['Enter'])

    for width in (1280, 390):
        page.set_viewport_size({'width': width, 'height': 900})
        small = page.evaluate(SMALL, 'shelter-list')
        check(f'list: at {width} px every control of a list of three is at least 44 px wide and tall', not small and page.locator('#sl-out select').count() == 3, small)

    # A browser that refuses to store: the failure is said once and the focus stays on the button that was pressed.
    order = page.evaluate("[...document.querySelectorAll('#sl-out [data-remove]')].map(b => b.dataset.remove)")
    tab_to(page, f'[data-remove="{order[0]}"]')
    page.evaluate("void (window.realSet = Storage.prototype.setItem, Storage.prototype.setItem = () => { throw new DOMException('full', 'QuotaExceededError'); })")
    act(page, 'list: Remove when storage refuses', STORAGE_FAILED, f'data-remove={order[0]}', ['Enter'])
    check('list: the failure is also on screen, in a paragraph that is no live region', page.inner_text('#sl-out .failed') == STORAGE_FAILED and page.locator('#sl-out [data-remove]').count() == 3)
    page.evaluate('void (Storage.prototype.setItem = window.realSet)')
    first = page.evaluate(f"(l => l.name || 'Unnamed dog')(JSON.parse(localStorage.fb_shelter).find(l => l.id === '{order[0]}'))")
    act(page, 'list: Remove', f'{first} removed. 2 animals in your list.', f'data-remove={order[1]}', ['Enter'])
    tab_to(page, f'[data-remove="{order[2]}"]')
    last = page.evaluate(f"(l => l.name || 'Unnamed dog')(JSON.parse(localStorage.fb_shelter).find(l => l.id === '{order[2]}'))")
    act(page, 'list: Remove on the last row', f'{last} removed. 1 animal in your list.', f'data-remove={order[1]}', ['Enter'])
    new = save_example(page, 0, 'Belang')
    check('list: a save after removals counts what is left', new == ['Belang saved. 2 animals in your list.'], new)

    tab_to(page, '#sl-clear')
    act(page, 'list: "Clear the list"', 'Remove all 2 animals and their outcomes from this browser?', '#sl-clear-no', ['Enter'])
    small = page.evaluate(SMALL, 'shelter-list')
    check('list: both answers to the question are at least 44 px', not small and page.locator('#sl-out .confirm button').count() == 2, small)
    act(page, 'list: "Keep the list"', 'List kept. 2 animals in your list.', '#sl-clear', ['Enter'])
    page.keyboard.press('Enter')
    act(page, 'list: "Yes, clear the list"', 'List cleared. No animals in your list.', '#save-listing', ['Shift+Tab', 'Enter'])
    said = heard(page)
    check('list: over the whole run no line was written twice in a row and the status line holds the last one',
          all(a != b for a, b in zip(said, said[1:]) if 'already in your list' not in a) and page.text_content('#sl-status') == said[-1] and len(said) == 17, f'{len(said)} {said}')
    check('list: no script error', not page.errors, page.errors)
    page.context.close()


def photos(browser):
    page = open_page(browser, 390)
    check('picker: #ph-status is the only live region inside the card, and no ancestor is one', page.evaluate(LIVE, 'photo-tool') == ['ph-status'], page.evaluate(LIVE, 'photo-tool'))
    small = page.evaluate(SMALL, 'photo-tool')
    check('picker: the drop area that stands for the file field is at least 44 px', not small, small)

    # A file that is not a photo.
    folder = tempfile.mkdtemp()
    drawing, broken = os.path.join(folder, 'drawing.svg'), os.path.join(folder, 'broken.jpg')
    with open(drawing, 'w') as f:
        f.write('<svg xmlns="http://www.w3.org/2000/svg" width="300" height="300"><rect width="300" height="300" fill="red"/></svg>')
    with open(broken, 'wb') as f:
        f.write(b'not a picture')
    tab_to(page, '#ph-in')
    page.set_input_files('#ph-in', [drawing])
    page.wait_for_selector('#ph-out .skipped')
    check('picker: a file that is not an image is announced once, with the focus on the file field',
          heard(page, 'ph') == ['1 file is not an image and was left out.'] and page.evaluate(ACTIVE) == '#ph-in', f"{heard(page, 'ph')} {page.evaluate(ACTIVE)}")

    # Three photos: the model downloads, the photos are scored, one line gives the result. Each step is announced once: five lines in all.
    before = len(heard(page, 'ph'))
    page.set_input_files('#ph-in', PHOTOS)
    wait(page, "document.querySelectorAll('#ph-out .ph').length === 3")
    page.wait_for_timeout(300)
    said = heard(page, 'ph')[before:]
    downloads = [re.fullmatch(r'Downloading the photo model: (\d+) of 35 MB\. One-time download, kept on this device\.', line) for line in said if line.startswith('Downloading')]
    check('picker: the download is announced once, when it starts, with its size over every file and that it happens once, not at every step of the bar',
          len(downloads) == 1 and downloads[0] is not None and int(downloads[0].group(1)) < 12, said)
    steps = ['Getting ready on your device', 'Starting the photo model', 'Scoring photo 1 of 3']
    check('picker: getting ready, starting and scoring are announced once, in order, and the whole run in at most five lines',
          [line for line in said if not line.startswith('Downloading')][:-1] == steps and len(PHOTOS) == 3 and len(said) <= 5, said)
    lead = page.evaluate("document.querySelector('#ph-out .ph:has(.badge.best) img').alt")
    number = [os.path.basename(path) for path in PHOTOS].index(lead) + 1
    result = said[-1]
    check(f"picker: one line gives the result and names the starred photo by its number and file ({result!r})",
          result.startswith(f'3 photos scored. ') and f'photo {number}, {lead}' in result.lower().replace(lead.lower(), lead) and said.count(result) == 1
          and sum(line.startswith('3 photos scored.') for line in said) == 1 and page.text_content('#ph-status') == result, said[-2:])
    check('picker: the result line agrees with the advice on screen', ('Lead with' in result) == ('Put the starred photo first' in page.inner_text('#ph-out .swap-advice') or 'cannot be judged, so lead' in page.inner_text('#ph-out .swap-advice'))
          and len(said) == len(set(said)), page.inner_text('#ph-out .swap-advice'))
    check('picker: after scoring the focus is on the file field', page.evaluate(ACTIVE) == '#ph-in', page.evaluate(ACTIVE))
    tab_to(page, '#ph-out summary')
    before = len(heard(page, 'ph'))
    page.keyboard.press('Enter')
    small = page.evaluate(SMALL, 'photo-tool')
    check('picker: "How this is scored" opens with Enter, keeps the focus, says nothing and is at least 44 px',
          page.evaluate("document.querySelector('#ph-out details').open && document.activeElement.tagName === 'SUMMARY'") and len(heard(page, 'ph')) == before and not small, small)

    # A file this browser cannot open, alone: nothing is scored, and that is said once.
    before = len(heard(page, 'ph'))
    tab_to(page, '#ph-in', back=True)
    page.set_input_files('#ph-in', [broken])
    wait(page, "document.querySelector('#ph-out').textContent.includes('Could not score any')")
    said = heard(page, 'ph')[before:]
    check('picker: a photo that cannot be opened is announced once, by name', said[-1] == 'No photo could be scored. broken.jpg could not be opened by this browser and was left out. Use JPEG or PNG.'
          and said.count(said[-1]) == 1 and page.evaluate(ACTIVE) == '#ph-in', said)
    check('picker: no script error', not page.errors, page.errors)
    page.context.close()

    # Cancel while the model downloads: reached with Tab, at least 44 px, announced once, and the focus goes to the file field.
    page = open_page(browser)
    page.route(MODEL, lambda route: None if route.request.method == 'GET' else route.continue_())   # the download never ends
    tab_to(page, '#ph-in')
    page.set_input_files('#ph-in', PHOTOS)
    page.wait_for_selector('#ph-out .ph-cancel')
    page.wait_for_timeout(1500)   # the download has been asked for by now
    small, before = page.evaluate(SMALL, 'photo-tool'), len(heard(page, 'ph'))
    tab_to(page, '#ph-out .ph-cancel')
    page.keyboard.press('Enter')
    page.wait_for_timeout(300)
    said = heard(page, 'ph')[before:]
    check('picker: Cancel is reached with Tab, is at least 44 px, is announced once and hands the focus to the file field',
          not small and said == ['Cancelled. No photo was scored.'] and page.evaluate(ACTIVE) == '#ph-in' and page.locator('#ph-out .ph-cancel').count() == 0
          and 'Cancelled' in page.inner_text('#ph-out') and not page.errors, f'{small} {said} {page.evaluate(ACTIVE)} {page.errors}')
    page.context.close()

    # The model cannot be downloaded: the failure is announced once; Retry is reached with Tab and hands the focus to the file field.
    page = open_page(browser)
    page.route(MODEL, lambda route: route.abort() if route.request.method == 'GET' else route.continue_())
    tab_to(page, '#ph-in')
    page.set_input_files('#ph-in', [PHOTOS[1], PHOTOS[0]])   # the weaker cover first
    page.wait_for_selector('#ph-retry', timeout=60000)
    page.wait_for_timeout(200)
    said, failure = heard(page, 'ph'), page.inner_text('#ph-out .ph-fail').strip()
    check('picker: a failed download is announced once, in the words on screen, with what to do next',
          said[-1] == f'{failure} Press Retry to try again.' and 'could not be downloaded' in failure and sum('could not be downloaded' in line for line in said) == 1
          and page.evaluate(ACTIVE) == '#ph-in', said)
    small = page.evaluate(SMALL, 'photo-tool')
    check('picker: Retry is at least 44 px', not small and page.is_visible('#ph-retry'), small)
    page.unroute(MODEL)
    tab_to(page, '#ph-retry')
    page.keyboard.press('Enter')
    at_once = page.evaluate(ACTIVE)
    wait(page, "document.querySelectorAll('#ph-out .ph').length === 2")
    page.wait_for_timeout(300)
    said = heard(page, 'ph')
    check('picker: Retry with the keyboard moves the focus to the file field and ends on one result line',
          at_once == '#ph-in' and page.evaluate(ACTIVE) == '#ph-in' and said[-1].startswith(f'2 photos scored. Lead with photo 2, {os.path.basename(PHOTOS[0])}.')
          and 'Put the starred photo first' in page.inner_text('#ph-out .swap-advice') and sum(line.startswith('2 photos scored.') for line in said) == 1, f'{at_once} {said}')
    check('picker: no script error after a failure and a retry', not page.errors, page.errors)
    page.context.close()


with sync_playwright() as p:
    browser = launch(p)
    block('list', shelter, browser)
    block('picker', photos, browser)
    browser.close()

finish(results)
