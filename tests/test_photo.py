"""Checks for the species head (dog, cat or cannot tell), for the review fixes of the photo picker and Second Look, and for the
download of the photo model: its progress over every file, Cancel, a browser that cannot run it, and no connection.

Serve docs/ locally, then run:  NO_PROXY=localhost python3 tests/test_photo.py http://localhost:8765/
Prints "ok name" or "FAIL name" for each check and exits non-zero when one fails.

Only cat photos exist in tests/fixtures and video/photos, so NO REAL DOG PHOTO is scored here. The dog path is tested in
two synthetic ways, both derived from the fitted head (docs/model/species_head.json):
  1. embeddings built from the head itself: a multiple of the weight vector whose logit lands where the test wants it
     (below `dog_to`, above `cat_from`, in between, and exactly on each limit), given to photoSpecies();
  2. a mirrored head served in place of the real one (weights and bias negated, the two limits swapped and negated), which
     makes the browser read the cat fixtures as clear dogs, so the screens can be driven down their "dog photo" branch.
"""
import base64, json, re, sys, tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from common import finish, launch

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765/'
ROOT = Path(__file__).parent.parent
FIX = ROOT / 'tests' / 'fixtures'
CLOSE, OTHER, TAIL = (str(FIX / f) for f in ('cat_close_resaved.jpg', 'cat_other.jpg', 'cat_tail.jpg'))
DARK = str(ROOT / 'video' / 'photos' / 'cat_dark.jpg')
SIX = [str(ROOT / 'video' / 'photos' / f) for f in ('cat_blurry.jpg', 'cat_close.jpg', 'cat_dark.jpg')] + [OTHER, TAIL, CLOSE]
MODEL, SPECIES = '**/model/photo_backbone.onnx', '**/model/species_head.json'
HEAD = json.load(open(ROOT / 'docs' / 'model' / 'species_head.json'))
MIRRORED = {**HEAD, 'w': [-v for v in HEAD['w']], 'b': -HEAD['b'], 'dog_to': -HEAD['cat_from'], 'cat_from': -HEAD['dog_to']}
NEVER_SURE = {**HEAD, 'dog_to': -1e6, 'cat_from': 1e6}
QUEST = "JSON.parse(localStorage.fb_quest || '{}')"
ACTIVE = "(document.activeElement === document.body ? 'body' : document.activeElement.id || document.activeElement.className)"
results = []

# Records what the picker shows and announces while it works: the visible line, the bar, and the status node.
PROBE = """(() => {
  window.rec = {texts: [], values: [], scored: [], labels: [], once: [], said: [], hiddenText: true, barTag: ''};
  const push = (list, value) => { if (value !== '' && list.at(-1) !== value) list.push(value); };
  addEventListener('DOMContentLoaded', () => new MutationObserver(() => {
    const text = document.querySelector('#ph-out .ph-progress-text'), bar = document.querySelector('#ph-out .ph-progress progress');
    if (text) { push(rec.texts, text.textContent); rec.hiddenText &&= text.getAttribute('aria-hidden') === 'true'; }
    if (bar && !bar.hidden) { rec.barTag = bar.tagName; push(text.textContent.startsWith('Downloading') ? rec.values : rec.scored, bar.value); push(rec.labels, bar.getAttribute('aria-label')); }
    const once = document.querySelector('#ph-out .ph-once');
    if (once && text) push(rec.once, `${text.textContent.split(/[ :]/)[0]}: ${once.hidden ? 'hidden' : once.textContent}`);
    const status = document.querySelector('#ph-status') ?? document.querySelector('#ph-live');
    if (status) push(rec.said, status.textContent);
  }).observe(document.body, {childList: true, subtree: true, characterData: true, attributes: true}));
})()"""


def check(name, ok, detail=''):
    results.append(bool(ok))
    print(('ok   ' if ok else 'FAIL ') + name + (f'  [{str(detail)[:300]}]' if detail and not ok else ''))


def block(name, run, *args):
    """Runs one group of checks; an exception in it fails the group and the others still run."""
    try:
        run(*args)
    except Exception as error:   # a broken page must not hide the other groups
        check(f'{name}: ran to the end', False, repr(error))


def open_page(browser, head=None, width=390):
    """A fresh browser profile on the app. `head` replaces species_head.json: a dict is served, 404 answers "not found"."""
    page = browser.new_context(viewport={'width': width, 'height': 844}).new_page()
    page.errors = []
    page.on('pageerror', lambda e: page.errors.append(str(e)))
    page.add_init_script(PROBE)
    if head == 404:
        page.route(SPECIES, lambda route: route.fulfill(status=404, body='not found'))
    elif head is not None:
        page.route(SPECIES, lambda route: route.fulfill(status=200, content_type='application/json', body=head if isinstance(head, str) else json.dumps(head)))
    page.goto(URL)
    page.wait_for_selector('#home-kpi .stat')
    return page


def wait(page, expression, timeout=120):
    """Waits until the expression is true in the page. Polled with evaluate, because the page's Content-Security-Policy forbids
    the eval that wait_for_function needs for a string."""
    for _ in range(timeout * 10):
        if page.evaluate(expression):
            return
        page.wait_for_timeout(100)
    raise TimeoutError(f'not true after {timeout} s: {expression}')


def tab(page, name):
    page.click(f'nav button[data-tab={name}]')


def chip(page, kind):
    """Chooses the first offered animal of that species in Second Look; returns its name."""
    page.wait_for_selector('#second [data-second]')
    index = page.evaluate(f"[...document.querySelectorAll('#second [data-second]')].findIndex(b => b.textContent.endsWith('· {kind}'))")
    page.click(f'#second [data-second="{index}"]')
    return page.inner_text(f'#second [data-second="{index}"]').split(' · ')[0]


def hand_in(page, files):
    page.evaluate("document.querySelector('#second-out').innerHTML = ''")
    page.set_input_files('#second-in', files)
    page.wait_for_selector('#second-out > p:not(.ph-progress, .skipped), #second-out .second-result', timeout=120000)
    return page.inner_text('#second-out')


def pick(page, files, cards):
    page.set_input_files('#ph-in', files)
    wait(page, f"document.querySelectorAll('#ph-out .ph').length === {cards} && !document.querySelector('#ph-out .ph-progress')")


def head_checks(browser):
    v = HEAD['validation']
    check('head: the file holds 384 weights, a bias, two limits, the validation figures and the note on 8-bit drift',
          len(HEAD['w']) == 384 and HEAD['dog_to'] < 0 < HEAD['cat_from'] and HEAD['n'] > 14000 and v['grouped_by'] == 'rescuer' and v['folds'] == 5
          and '8-bit' in HEAD['note'] and HEAD['drift_8bit_vs_float']['covers'] == 2000, {k: HEAD[k] for k in ('dog_to', 'cat_from', 'n')})
    check('head: held-out accuracy above 99%, and each "clearly" answer wrong on fewer than 1 cover in 100',
          v['accuracy'] > 0.99 and v['auc'] > 0.995 and v['clearly_cat_wrong'] < 0.01 and v['clearly_dog_wrong'] < 0.01 and 0 < v['unsure'] < 0.1, v)
    check('head: the limits leave room for the 8-bit drift measured on covers',
          HEAD['cat_from'] - HEAD['limits_before_8bit_margin']['cat_from'] >= HEAD['drift_8bit_vs_float']['p99_abs'] - 0.01
          and HEAD['limits_before_8bit_margin']['dog_to'] - HEAD['dog_to'] >= HEAD['drift_8bit_vs_float']['p99_abs'] - 0.01, HEAD['limits_before_8bit_margin'])

    page = open_page(browser, width=1100)
    tab(page, 'doctor')
    # Synthetic embeddings derived from the head: t * w / |w|^2 has the logit b + t, so any logit can be asked for.
    answers = page.evaluate("""async () => {
      const {photoSpecies, loadPhotoModel} = await import('./js/photo.js'), head = await (await fetch('model/species_head.json')).json();
      const before = photoSpecies(new Float32Array(384));
      await loadPhotoModel();
      const norm = head.w.reduce((sum, v) => sum + v * v, 0), at = logit => Float32Array.from(head.w, v => v * (logit - head.b) / norm);
      return {before, dog: photoSpecies(at(head.dog_to - 1)), cat: photoSpecies(at(head.cat_from + 1)), middle: photoSpecies(at((head.dog_to + head.cat_from) / 2)),
        dogEdge: photoSpecies(at(head.dog_to - 1e-3)), catEdge: photoSpecies(at(head.cat_from + 1e-3)), justInside: [photoSpecies(at(head.dog_to + 0.05)), photoSpecies(at(head.cat_from - 0.05))],
        short: photoSpecies(new Float32Array(10)), list: photoSpecies(Array.from(at(head.dog_to - 3))), none: photoSpecies(null)};
    }""")
    check('head: photoSpecies is "unsure" before the head is on the device', answers['before'] == 'unsure', answers)
    check('head: a synthetic embedding below the dog limit is a dog, above the cat limit a cat (no real dog photo is used)',
          answers['dog'] == 'dog' and answers['cat'] == 'cat' and answers['dogEdge'] == 'dog' and answers['catEdge'] == 'cat' and answers['list'] == 'dog', answers)
    check('head: between the limits, or with an embedding of the wrong size, the answer is "unsure"',
          answers['middle'] == 'unsure' and answers['justInside'] == ['unsure', 'unsure'] and answers['short'] == 'unsure' and answers['none'] == 'unsure', answers)

    # Drift: the fixture photos scored in the browser (8-bit ONNX on WebAssembly, canvas decoding) against Python on the same file.
    files = [{'name': Path(f).name, 'data': base64.b64encode(Path(f).read_bytes()).decode()} for f in (CLOSE, OTHER, TAIL)]
    scored = page.evaluate("""async files => {
      const {scorePhotos, releasePhotos} = await import('./js/photo.js'), head = await (await fetch('model/species_head.json')).json();
      const photos = await scorePhotos(files.map(f => new File([Uint8Array.from(atob(f.data), c => c.charCodeAt(0))], f.name, {type: 'image/jpeg'})));
      const out = Object.fromEntries(photos.map(p => [p.name, {logit: p.embedding.reduce((sum, v, i) => sum + v * head.w[i], head.b), species: p.species}]));
      releasePhotos(photos);
      return out;
    }""", files)
    python = HEAD['fixtures_python_8bit']
    gaps = {name: round(scored[name]['logit'] - python[name], 3) for name in scored}
    print('     browser logits: ' + json.dumps({name: round(s['logit'], 3) for name, s in scored.items()}) + f'  browser minus Python: {gaps}')
    check('head: the three cat fixtures are clearly cats in the browser', [s['species'] for s in scored.values()] == ['cat'] * 3 and min(s['logit'] for s in scored.values()) > HEAD['cat_from'], scored)
    check('head: the browser is within 1 logit of Python on the same 8-bit file, far less than the distance to the limit',
          len(gaps) == 3 and max(abs(g) for g in gaps.values()) < 1 and all(scored[n]['logit'] - abs(gaps[n]) > HEAD['cat_from'] for n in gaps), gaps)
    page.context.close()


def picker_checks(browser):
    page = open_page(browser, width=1100)
    tab(page, 'doctor')
    intro = page.inner_text('#photo-tool > p')
    box = page.evaluate("(p => p.getBoundingClientRect().height / parseFloat(getComputedStyle(p).lineHeight))(document.querySelector('#photo-tool > p'))")
    check('picker: the intro is one line', box < 1.5 and len(intro) < 110 and 'current cover first' in intro and 'nothing is uploaded' in intro, f'{box} {intro}')

    folder = Path(tempfile.mkdtemp())
    (folder / 'drawing.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg" width="300" height="300"><rect width="300" height="300" fill="red"/></svg>')
    page.set_input_files('#ph-in', [str(folder / 'drawing.svg')])
    page.wait_for_selector('#ph-out .skipped')
    out = page.inner_text('#ph-out')
    check('picker: an SVG file is left out and never opened', '1 file is not an image' in out and page.locator('#ph-out img').count() == 0 and page.evaluate('furBoost.getCover()') is None, out)
    check('picker: the filter itself turns SVG down by type and by name, and still takes JPEG and typeless HEIC', page.evaluate("""import('./js/photo.js').then(({isPhotoFile}) =>
        [['a.svg', 'image/svg+xml'], ['a.svg', ''], ['a.png', 'image/svg+xml'], ['a.svgz', 'image/x-thing'], ['a.jpg', 'image/jpeg'], ['a.heic', '']].map(([name, type]) => isPhotoFile({name, type})))""")
          == [False, False, False, False, True, True])

    # First photos: the model downloads with a native progress bar, the words change at most five times, and a status node says them.
    page.focus('#ph-in')
    before = len(page.evaluate('rec.said'))
    pick(page, SIX, 6)
    rec = page.evaluate('rec')
    run = rec['said'][before:]
    downloads = [t for t in rec['texts'] if t.startswith('Downloading')]
    check('picker: the download shows a native <progress> that moves', rec['barTag'] == 'PROGRESS' and len(rec['values']) >= 3 and rec['values'] == sorted(rec['values']) and rec['values'][-1] == 1,
          f"{rec['barTag']} {rec['values'][:8]}")
    amounts = [int(m.group(1)) for m in (re.fullmatch(r'Downloading the photo model: (\d+) of 35 MB…', t) for t in downloads) if m]
    check('picker: the download text counts megabytes over every file fetched, backbone and runtime (35 MB), up to the end',
          len(amounts) == len(downloads) >= 3 and amounts == sorted(amounts) and len(set(amounts)) == len(amounts) and amounts[-1] == 35 and len(rec['values']) > len(downloads) - 1, downloads)
    check('picker: while it downloads, a line says it is a one-time download kept on this device; the line is gone while photos are scored',
          set(rec['once']) == {'Getting: hidden', 'Downloading: One-time download, kept on this device.', 'Starting: hidden', 'Scoring: hidden'}, rec['once'])
    check('picker: while photos are scored the same bar counts the photos done, under its own name',
          rec['scored'] == [i / 6 for i in range(6)] and rec['labels'] == ['Photo model download', 'Photos scored'], f"{rec['scored']} {rec['labels']}")
    check('picker: the model ran in a worker: the page never loaded the runtime', page.evaluate('typeof ort') == 'undefined' and [w.url for w in page.workers] == [URL + 'js/photo-worker.js'])
    status = page.evaluate("(n => n && {role: n.getAttribute('role'), id: n.id})(document.querySelector('#ph-status') ?? document.querySelector('#ph-live'))")
    check('picker: progress is announced once, through a role=status node, and the visible words are hidden from screen readers',
          status and (status['id'] == 'ph-status' or status['role'] == 'status') and rec['hiddenText'] and page.evaluate("document.querySelectorAll('#ph-status, #ph-live').length") == 1, f"{status} {rec['said']}")
    check('picker: a run of six photos with a download is announced in five lines: each step once, then the result',
          len(run) == 5 and re.fullmatch(r'Downloading the photo model: \d of 35 MB\. One-time download, kept on this device\.', run[1]) and [run[0]] + run[2:4] == ['Getting ready on your device', 'Starting the photo model', 'Scoring photo 1 of 6']
          and run[4].startswith('6 photos scored.') and 'Scoring photo 6 of 6…' in rec['texts'], run)
    check('picker: after choosing files the focus stays on the file field', page.evaluate(ACTIVE) == 'ph-in', page.evaluate(ACTIVE))

    cards = page.evaluate("""[...document.querySelectorAll('#ph-out .ph')].filter(c => !c.querySelector('.warn')).map(c => +c.textContent.match(/Appeal score (-?\\d+)/)[1])""")
    disagree = any(b > a for i, a in enumerate(cards) for b in cards[i + 1:])
    out = page.inner_text('#ph-out')
    check('picker: "Two different scores" is said once for the whole set, not on every card',
          disagree and out.count('Two different scores') == 1 and page.locator('#ph-out .ph .two-scores').count() == 0 and page.locator('#ph-out > .ph-notes .two-scores').count() == 1, f'{cards} {out.count("Two different scores")}')
    block_ = page.evaluate("""(() => { const notes = document.querySelector('#ph-out > .ph-notes'), parts = [...notes.children].filter(p => p.checkVisibility()).map(p => p.getBoundingClientRect());
        return {loose: document.querySelectorAll('#ph-out > p.note, #ph-out > .swap-advice').length, parts: parts.length, gaps: parts.slice(1).map((box, i) => Math.round(box.top - parts[i].bottom)),
          advice: !!notes.querySelector('.swap-advice'), text: notes.innerText}; })()""")
    check('picker: the advice and its notes are one short block, a few pixels apart, not four stacked paragraphs', block_['loose'] == 0 and block_['advice'] and block_['parts'] == 3
          and max(block_['gaps']) <= 6 and 'The risk estimate above now uses the starred photo.' in block_['text'] and len(block_['text']) < 520, block_)
    check('picker: photos that cannot be judged still say why', out.count('Score not reliable') == 2 and 'darker than 99% of listing photos' in out)

    # The form says Dog (its first state) and the starred photo is clearly a cat: a gentle note, gone when the species is set to Cat.
    note = lambda: page.evaluate("(n => n.hidden ? '' : n.textContent)(document.querySelector('#ph-out .ph-species'))")
    check('picker: a cat cover on a dog listing gets a gentle note', page.input_value('[name=Type]') == '1' and note().startswith('The starred photo looks like a cat, but the form says dog.'), note())
    tied = lambda: page.evaluate("(id => id && document.getElementById(id)?.textContent)(document.querySelector('[name=Type]').getAttribute('aria-describedby'))")
    check('picker: the note is part of the announced result and describes the Species field', run[4].endswith(note()) and tied() == note(), f'{run[4]} | {tied()}')
    page.select_option('[name=Type]', '2')
    hidden, untied, said = note(), tied(), len(page.evaluate('rec.said'))
    page.select_option('[name=Type]', '1')
    check('picker: the note goes when the form says Cat and comes back with Dog', hidden == '' and 'looks like a cat' in note(), f'{hidden!r} {note()!r}')
    check('picker: a note that comes back is announced through the status node, and the Species field points at it only while it shows',
          untied is None and tied() == note() and page.evaluate('rec.said')[said:] == [note()] and page.text_content('#ph-status') == note(), f"{untied} {page.evaluate('rec.said')[said:]}")
    check('picker: the note does not stop the cover from feeding the estimate', page.evaluate('furBoost.getCover()') is not None)
    source = page.evaluate("fetch('js/photo.js').then(r => r.text())") + page.evaluate("fetch('js/second.js').then(r => r.text())")
    check('picker: warnings are escaped wherever they are put into the page', 'warnings.join' not in source and source.count('warnings.map(esc).join') == 3, source.count('warnings.map(esc).join'))
    check('picker: no JavaScript errors and no sideways scroll', not page.errors and page.evaluate('document.documentElement.scrollWidth - innerWidth') <= 0, page.errors)
    page.context.close()

    # The mirrored head: the cat fixtures read as dogs, so the form set to Cat gets the "looks like a dog" note.
    page = open_page(browser, head=MIRRORED, width=1100)
    tab(page, 'doctor')
    page.select_option('[name=Type]', '2')
    pick(page, [TAIL, CLOSE], 2)
    said = page.evaluate("(n => n.hidden ? '' : n.textContent)(document.querySelector('#ph-out .ph-species'))")
    check('picker: with the mirrored head (synthetic dog) a cat listing gets "looks like a dog"', said.startswith('The starred photo looks like a dog, but the form says cat.'), said)
    page.context.close()

    # A failed download, then Retry: the button goes away, the focus does not fall to the page.
    page = open_page(browser)
    page.route(MODEL, lambda route: route.abort() if route.request.method == 'GET' else route.continue_())
    tab(page, 'doctor')
    page.set_input_files('#ph-in', [TAIL, CLOSE])
    page.wait_for_selector('#ph-retry', timeout=60000)
    page.unroute(MODEL)
    page.focus('#ph-retry')
    page.keyboard.press('Enter')
    at_once = page.evaluate(ACTIVE)
    wait(page, "document.querySelectorAll('#ph-out .ph').length === 2")
    check('picker: after Retry the focus is on the file field, not on <body>', at_once == 'ph-in' and page.evaluate(ACTIVE) == 'ph-in', f'{at_once} {page.evaluate(ACTIVE)}')
    page.context.close()


def sample_checks(browser):
    """A visitor with no pet photos: "Try with sample pictures" draws four pictures in the browser and the picker scores them, honestly."""
    page = open_page(browser, width=390)
    page.fetched = []
    page.on('request', lambda r: page.fetched.append(r.url))
    page.click('[data-guide=cover]')
    button = page.locator('#ph-sample')
    box = button.bounding_box()
    check('sample: guided step 2 offers "Try with sample pictures", a 44 px button the keyboard reaches',
          button.inner_text() == 'Try with sample pictures' and box['height'] >= 44 and page.evaluate("document.querySelector('#ph-sample').tabIndex") == 0, str(box))
    before = page.evaluate('furBoost.getCover()')
    button.focus()
    page.keyboard.press('Enter')
    wait(page, "document.querySelectorAll('#ph-out .ph').length === 4 && !document.querySelector('#ph-out .ph-progress')")
    out = page.inner_text('#ph-out')
    cards = page.evaluate("""[...document.querySelectorAll('#ph-out .ph')].map(c => ({src: c.querySelector('img').src.slice(0, 5), name: c.querySelector('img').alt,
        warn: (c.querySelector('.warn') || {textContent: ''}).textContent, star: !!c.querySelector('.badge.best')}))""")
    check('sample: four pictures are scored, each one drawn in the browser (a blob, named sample-...), none fetched from anywhere',
          len(cards) == 4 and all(c['src'] == 'blob:' and c['name'].startswith('sample-') and c['name'].endswith('.png') for c in cards)
          and sorted(c['name'] for c in cards) == ['sample-blurred.png', 'sample-dark.png', 'sample-sharp-centred.png', 'sample-small-in-corner.png']
          and not [u for u in page.fetched if re.search(r'\.(jpe?g|png|webp|gif)(\?|$)', u) and '/media/' not in u], str(cards) + str([u for u in page.fetched if 'sample' in u]))
    check('sample: the result is headed "Sample drawings, to show how the picker works; real photos give a real score."',
          out.strip().startswith('Sample drawings, to show how the picker works; real photos give a real score.')
          and page.inner_text('#ph-status').startswith('Sample drawings, to show how the picker works; real photos give a real score.'), out[:200])
    check('sample: every drawing is still labelled "Score not reliable", the dark one as dark and the blurred one as blurry, and none is starred',
          all('Score not reliable.' in c['warn'] and 'drawing' in c['warn'] and not c['star'] for c in cards)
          and 'darker than' in next(c['warn'] for c in cards if c['name'] == 'sample-dark.png') and 'blurrier than' in next(c['warn'] for c in cards if c['name'] == 'sample-blurred.png'), str(cards))
    check('sample: the risk estimate never reads a sample drawing', before is None and page.evaluate('furBoost.getCover()') is None, str(page.evaluate('furBoost.getCover()')))
    check('sample: no sideways scroll at 390 px and no page errors', page.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 0 and not page.errors, str(page.errors))
    page.context.close()


def download_checks(browser):
    """Cancel, a browser without WebAssembly, and no connection."""
    asked = lambda page: [url.split('/')[-1] for url in page.asked if url.endswith(('.onnx', '.wasm', 'ort.min.js', '.mjs'))]

    def start():
        page = open_page(browser)
        page.asked, page.aborted = [], []
        page.on('request', lambda r: page.asked.append(r.url))
        page.on('requestfailed', lambda r: page.aborted.append(r.url.split('/')[-1]))
        tab(page, 'doctor')
        return page

    # Cancel while the backbone is still downloading (its request is held back): the download stops, and a new selection works.
    page = start()
    size = page.inner_text('#ph-size')
    check('download: before the first photo the picker says what it costs: one download of up to 35 MB, backbone and runtime, then kept',
          size == 'The first photo needs a one-time download of up to 35 MB: the photo model (23 MB) and its runtime. Both are then kept on this device.', size)
    page.route(MODEL, lambda route: None if route.request.method == 'GET' else route.continue_())
    page.set_input_files('#ph-in', [TAIL, CLOSE])
    page.wait_for_selector('#ph-out .ph-cancel')
    for _ in range(100):   # until the backbone has been asked for
        if 'photo_backbone.onnx' in asked(page):
            break
        page.wait_for_timeout(100)
    button = page.evaluate("(b => ({tag: b.tagName, type: b.type, text: b.textContent, height: Math.round(b.getBoundingClientRect().height)}))(document.querySelector('#ph-out .ph-cancel'))")
    said = len(page.evaluate('rec.said'))
    page.click('#ph-out .ph-cancel')
    page.wait_for_timeout(500)
    state = page.evaluate(f"({{out: document.querySelector('#ph-out').innerText.trim(), said: rec.said.slice({said}), focus: {ACTIVE}, cover: furBoost.getCover()}})")
    check('download: Cancel is a real button of at least 44 px beside the progress', button == {'tag': 'BUTTON', 'type': 'button', 'text': 'Cancel', 'height': button['height']} and button['height'] >= 44, button)
    check('download: Cancel stops the download, says so once on screen and to screen readers, and moves the focus to the file field',
          'photo_backbone.onnx' in page.aborted and state == {'out': 'Cancelled: no photo was scored, so the risk estimate does not use a cover photo.', 'said': ['Cancelled. No photo was scored.'],
                                                              'focus': 'ph-in', 'cover': None}, f'{page.aborted} {state}')
    page.unroute(MODEL)
    pick(page, [TAIL, CLOSE], 2)
    check('download: after Cancel a new selection downloads the model and scores', page.evaluate('furBoost.getCover()') is not None and not page.errors, page.errors)

    # Cancel while photos are scored: the photos left are not scored and nothing is shown for the ones that were.
    page.set_input_files('#ph-in', SIX)
    wait(page, "document.querySelector('#ph-out .ph-progress-text')?.textContent.startsWith('Scoring photo')")
    page.click('#ph-out .ph-cancel')
    page.wait_for_timeout(3000)
    state = page.evaluate("({cards: document.querySelectorAll('#ph-out .ph').length, out: document.querySelector('#ph-out').innerText.trim(), cover: furBoost.getCover(), last: rec.texts.at(-1)})")
    check('download: Cancel while scoring drops the run: no card appears afterwards and the estimate reads no cover',
          state['cards'] == 0 and state['out'].startswith('Cancelled') and state['cover'] is None and state['last'] != 'Scoring photo 6 of 6…', state)
    page.context.close()

    # Cancel in Second Look: nothing is counted, the focus goes to its file field.
    page = start()
    page.route(MODEL, lambda route: None if route.request.method == 'GET' else route.continue_())
    tab(page, 'quest')
    chip(page, 'cat')
    page.set_input_files('#second-in', [TAIL, OTHER])
    page.wait_for_selector('#second-out .ph-cancel')
    for _ in range(100):
        if 'photo_backbone.onnx' in asked(page):
            break
        page.wait_for_timeout(100)
    page.click('#second-out .ph-cancel')
    page.wait_for_timeout(500)
    state = page.evaluate(f"({{out: document.querySelector('#second-out').innerText.trim(), live: document.querySelector('#second-live').textContent, focus: {ACTIVE}, pending: {QUEST}.pending ?? 0}})")
    check('download: Cancel in Second Look stops the download, counts nothing, says so and moves the focus to the file field',
          'photo_backbone.onnx' in page.aborted and state == {'out': 'Cancelled: no photo was checked and nothing was counted.', 'live': 'Cancelled: no photo was checked and nothing was counted.',
                                                              'focus': 'second-in', 'pending': 0}, f'{page.aborted} {state}')
    page.context.close()

    # A browser that cannot run the model is told so before anything large is downloaded. The page's WebAssembly is taken away;
    # the worker's cannot be from here, so its own check (SIMD, OffscreenCanvas) is read in its source.
    page = browser.new_context(viewport={'width': 390, 'height': 844}).new_page()
    page.add_init_script("Object.defineProperty(globalThis, 'WebAssembly', {value: undefined});")
    page.asked = []
    page.on('request', lambda r: page.asked.append(r.url))
    page.goto(URL)
    page.wait_for_selector('#home-kpi .stat')
    tab(page, 'doctor')
    page.set_input_files('#ph-in', [TAIL, CLOSE])
    page.wait_for_selector('#ph-retry')
    out = page.inner_text('#ph-out .ph-fail')
    check('download: without WebAssembly the picker says the model cannot run here, and not one byte of model or runtime is fetched',
          out.strip().startswith('The photo model cannot run in this browser.') and 'could not be downloaded' not in out and asked(page) == [], f'{asked(page)} {out}')
    source = page.evaluate("fetch('js/photo-worker.js').then(r => r.text())")
    check('download: the worker checks SIMD and OffscreenCanvas before it loads the runtime, and the page asks it before the download starts',
          0 < source.index('WebAssembly.validate(SIMD_PROBE)') < source.index('importScripts(') and "typeof OffscreenCanvas === 'function'" in source
          and (lambda js: 0 < js.index("type: 'prepare'") < js.index('await downloadFiles()'))(page.evaluate("fetch('js/photo.js').then(r => r.text())")))
    page.context.close()

    # No connection and no model on this device: the message says which of the two is the matter.
    page = start()
    page.context.set_offline(True)
    page.set_input_files('#ph-in', [TAIL, CLOSE])
    page.wait_for_selector('#ph-retry')
    out = page.inner_text('#ph-out .ph-fail')
    check('download: offline with no model on the device, the picker says so and what to do',
          out.strip().startswith('You are offline, and the photo model (up to 35 MB) is not on this device yet, so it could not be downloaded. Connect once, then try again') and 'cannot run' not in out, out)
    page.context.set_offline(False)
    page.click('#ph-retry')
    wait(page, "document.querySelectorAll('#ph-out .ph').length === 2")
    check('download: Retry works once the connection is back, and backbone and WebAssembly are each fetched once',
          sorted(set(asked(page))) == ['ort-wasm-simd-threaded.mjs', 'ort-wasm-simd-threaded.wasm', 'ort.min.js', 'photo_backbone.onnx']
          and asked(page).count('photo_backbone.onnx') == 1 and asked(page).count('ort-wasm-simd-threaded.wasm') == 1, asked(page))
    stores = page.evaluate("Promise.all(['fb-photo-model', 'fb-photo-runtime'].map(name => caches.open(name).then(cache => cache.keys()).then(keys => keys.map(k => k.url.split('/').pop()))))")
    check('download: the picker then says the model is on this device', stores == [['photo_backbone.onnx'], ['ort-wasm-simd-threaded.wasm']]
          and page.inner_text('#ph-size') == 'The photo model is already on this device, so nothing more is downloaded.', f"{stores} {page.inner_text('#ph-size')}")
    page.context.close()


def second_checks(browser):
    page = open_page(browser)
    tab(page, 'quest')
    page.wait_for_selector('#second h3')
    label = page.inner_text('label[for=second-in]')
    check('second: says a numeric fingerprint of each photo is kept in this browser and that Reset demo removes it',
          'never uploaded' in label and 'numeric fingerprint of each is kept in this browser to spot repeats' in label and 'Reset demo removes it' in label, label)
    check('second: one persistent role=status node, and the result box is no longer a status of its own',
          page.get_attribute('#second-live', 'role') == 'status' and page.text_content('#second-live') == '' and page.get_attribute('#second-out', 'role') is None
          and page.evaluate("!document.querySelector('#second').contains(document.querySelector('#second-live'))"))
    page.evaluate("document.querySelector('#second-live').mark = 'same node'")

    # The real head: cat photos for a dog are refused, nothing is counted or remembered.
    dog = chip(page, 'dog')
    out = hand_in(page, [TAIL, OTHER])
    state = page.evaluate(f"({{pending: {QUEST}.pending ?? 0, kept: localStorage.fb_second ?? null}})")
    check('second: cat photos handed in for a dog are refused, with the reason', f'These look like cat photos; {dog} is a dog' in out and 'Not counted' in out and 'Sent to the shelter' not in out
          and f'Add photos of {dog}, or choose the animal these photos belong to' in out, out)
    check('second: a refused hand-in earns nothing and leaves no fingerprint', state == {'pending': 0, 'kept': None}, state)
    live = page.text_content('#second-live')
    check('second: the result is put into the status node after the card is redrawn, without the skipped test',
          page.evaluate("document.querySelector('#second-live').mark") == 'same node' and f'These look like cat photos; {dog} is a dog' in live and 'Not counted' in live and 'handed in before' not in live, live)

    # Keyboard: choosing another animal keeps the focus on its chip; choosing files keeps it on the file field.
    index = page.evaluate("[...document.querySelectorAll('#second [data-second]')].findIndex(b => b.textContent.endsWith('· cat'))")
    page.focus(f'#second [data-second="{index}"]')
    page.keyboard.press('Enter')
    focus = page.evaluate("({on: document.activeElement.matches('[data-second].on'), text: document.activeElement.textContent})")
    cat = focus['text'].split(' · ')[0]
    check('second: after picking another animal the focus is on its chip, not on <body>', focus['on'] and focus['text'].endswith('· cat') and page.text_content('#second-live') == '', focus)
    page.focus('#second-in')
    out = hand_in(page, [CLOSE, DARK])
    check('second: the message about a photo set aside no longer contradicts itself',
          'At least two judgeable photos are needed: cat_dark.jpg (darker than 99% of listing photos) was set aside' in out and 'can be judged: cat_dark' not in out, out)
    check('second: after choosing files the focus is on the file field, not on <body>', page.evaluate(ACTIVE) == 'second-in', page.evaluate(ACTIVE))
    out = hand_in(page, [TAIL, OTHER])
    state = page.evaluate(f"({{pending: {QUEST}.pending, kept: JSON.parse(localStorage.fb_second).length}})")
    check('second: cat photos for a cat pass the species test and go to the shelter', 'They look like cat photos' in out and 'Sent to the shelter' in out and state == {'pending': 40, 'kept': 2}, f'{state} {out}')
    check('second: the accepted result is announced too', 'Sent to the shelter' in page.text_content('#second-live') and cat in page.text_content('#second-live'), page.text_content('#second-live'))
    out = hand_in(page, [CLOSE, str(ROOT / 'video' / 'photos' / 'cat_blurry.jpg')])
    check('second: the same animal counts once a day, whatever the photos', f'a cover for {cat} was already handed in from this device today' in out and 'Choose another animal, or come back tomorrow' in out
          and page.evaluate(f'{QUEST}.pending') == 40 and page.locator('#second-out img').count() == 0, out)

    folder = Path(tempfile.mkdtemp())
    (folder / 'drawing.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg" width="300" height="300"/>')
    page.set_input_files('#second-in', [str(folder / 'drawing.svg')])
    wait(page, "document.querySelector('#second-out').textContent.includes('none of these files is a photo')")
    check('second: an SVG is not taken as a photo, and says so', page.locator('#second-out img').count() == 0 and page.evaluate(f'{QUEST}.pending') == 40)

    # Reset demo removes the fingerprints.
    page.click('footer [data-reset=ask]')
    page.click('footer [data-reset=yes]')
    page.wait_for_selector('#home-kpi .stat', state='attached')
    check('second: Reset demo removes the fingerprints kept in this browser', page.evaluate('localStorage.fb_second ?? null') is None)
    check('second: no JavaScript errors and no sideways scroll at 390 px', not page.errors and page.evaluate('document.documentElement.scrollWidth - innerWidth') <= 0, page.errors)
    page.context.close()

    # Synthetic dog path: with the mirrored head the cat fixtures are clear dogs. Refused for a cat, accepted for a dog.
    page = open_page(browser, head=MIRRORED)
    tab(page, 'quest')
    cat = chip(page, 'cat')
    out = hand_in(page, [TAIL, OTHER])
    check('second: (mirrored head, synthetic dogs) dog photos handed in for a cat are refused', f'These look like dog photos; {cat} is a cat' in out and 'Sent to the shelter' not in out
          and page.evaluate('localStorage.fb_second ?? null') is None, out)
    chip(page, 'dog')
    out = hand_in(page, [TAIL, OTHER])
    check('second: (mirrored head, synthetic dogs) dog photos for a dog are accepted', 'They look like dog photos' in out and 'Sent to the shelter' in out, out)
    page.context.close()

    # The tester's exploit: screenshots of the app handed in for a dog. The head reads flat screens as dogs, so they are set aside as not photos.
    page = open_page(browser)
    folder = Path(tempfile.mkdtemp())
    for name in ('doctor', 'impact', 'sponsor'):
        tab(page, name)
        page.wait_for_timeout(300)
        page.screenshot(path=str(folder / f'{name}.png'))
    tab(page, 'quest')
    dog = chip(page, 'dog')
    out = hand_in(page, [str(folder / f'{name}.png') for name in ('doctor', 'impact', 'sponsor')])
    check('second: screenshots of the app handed in for a dog are set aside as not photos, and nothing is counted', page.locator('#second-out .second-tests li.yes').count() == 0 and 'Sent to the shelter' not in out
          and out.count('mostly flat colour, like a screenshot or a drawing') == 3 and 'Not counted' in out and page.evaluate(f'{QUEST}.pending ?? 0') == 0
          and page.evaluate('localStorage.fb_second ?? null') is None, out)
    tab(page, 'doctor')
    pick(page, [str(folder / 'impact.png'), TAIL], 2)
    cards = page.locator('#ph-out .ph').all_inner_texts()
    check('picker: a screenshot is not judged as a cover, and a photo beside it still is', 'Lead with this one' in cards[0] and 'Score not reliable' not in cards[0]
          and 'mostly flat colour, like a screenshot or a drawing. Score not reliable.' in cards[1], cards)
    page.context.close()

    # Photos the head cannot place are not counted on the device; neither is anything when the head is missing or broken.
    for name, head in (('a head that is never sure', NEVER_SURE), ('no head file (404)', 404), ('a head file that is not JSON', '<html>'), ('a head of the wrong shape', {'w': 'x', 'b': 0})):
        page = open_page(browser, head=head)
        tab(page, 'quest')
        chip(page, 'dog')
        out = hand_in(page, [TAIL, OTHER])
        check(f'second: with {name}, photos that are not clearly a dog are not counted, and the shelter is named as the way on',
              'We could not see a dog in these photos; the shelter can still accept them in person' in out and 'Not counted' in out and 'Sent to the shelter' not in out
              and 'look like cat photos' not in out and page.evaluate(f'{QUEST}.pending ?? 0') == 0 and not page.errors, f'{page.errors} {out}')
        page.context.close()

    # A failed download, then Retry by keyboard: the focus lands on the file field.
    page = open_page(browser)
    page.route(MODEL, lambda route: route.abort() if route.request.method == 'GET' else route.continue_())
    tab(page, 'quest')
    chip(page, 'cat')
    page.set_input_files('#second-in', [TAIL, OTHER])
    page.wait_for_selector('#second-retry', timeout=60000)
    failure = page.text_content('#second-live')
    page.unroute(MODEL)
    page.focus('#second-retry')
    page.keyboard.press('Enter')
    at_once = page.evaluate(ACTIVE)
    page.wait_for_selector('#second-out .second-result', timeout=120000)
    check('second: a failed download is announced, and after Retry the focus is on the file field, not on <body>',
          'could not be downloaded' in failure and at_once == 'second-in' and page.evaluate(ACTIVE) == 'second-in', f'{at_once} {page.evaluate(ACTIVE)} {failure}')
    check('second: the download in Second Look uses the same native progress bar', page.evaluate("rec.said.length") == 0
          and page.evaluate("fetch('js/second.js').then(r => r.text())").count('progressView(') == 1)
    page.context.close()


with sync_playwright() as p:
    chrome = launch(p)
    block('head', head_checks, chrome)
    block('picker', picker_checks, chrome)
    block('sample', sample_checks, chrome)
    block('download', download_checks, chrome)
    block('second', second_checks, chrome)
    chrome.close()

finish(results)
