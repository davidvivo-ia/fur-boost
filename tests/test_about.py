"""
The slot test in "How it works": the #cover-slot table and its note against docs/model/cover_slot.json, and the wording of the observational verdicts.

    NO_PROXY=localhost python3 tests/test_about.py http://localhost:8765/

The pages are opened with bypass_csp (Playwright's string predicates are evaluated as scripts); the policy itself is tested in tests/test_shell.py.

Prints "ok name" or "FAIL name" for every check and exits non-zero when one fails.
"""
import json
import sys
import urllib.request

from playwright.sync_api import sync_playwright

from common import finish, launch

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765/'
results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print(f"{'ok  ' if ok else 'FAIL'} {name}{'' if ok or not detail else f'  [{detail}]'}")


def open_about(browser, width, height, missing=False):
    """A fresh page on the "How it works" tab, once the slot test has been filled or has said it could not load."""
    page = browser.new_page(bypass_csp=True, viewport={'width': width, 'height': height}, has_touch=width < 700, reduced_motion='reduce')
    page.errors = []
    page.on('pageerror', lambda e: page.errors.append(str(e)))
    if missing:
        page.route('**/model/cover_slot.json', lambda route: route.fulfill(status=404, body='gone'))
    page.goto(URL)
    page.wait_for_selector('#home-kpi .stat', state='attached')
    page.click('nav button[data-tab=about]')
    page.wait_for_function("document.querySelector('#cover-slot-note')?.textContent")
    return page


with urllib.request.urlopen(URL + 'model/cover_slot.json') as response:
    slot = json.load(response)
signed = lambda e: f"{'−' if e['points'] < 0 else '+'}{abs(e['points']):.2f} (±{e['se']:.2f})"

with sync_playwright() as p:
    browser = launch(p)

    page = open_about(browser, 1280, 900)
    rows = page.eval_on_selector_all('#cover-slot tr', 'rows => rows.map(row => [...row.cells].map(cell => cell.textContent))')
    note, earlier = page.text_content('#cover-slot-note'), page.text_content('#cover-check-note')
    heads = list(slot['heads'].values())
    check('table: one row per scoring head with the three cover-minus-second gaps of the file',
          [row[4] for row in rows[1:4]] == [signed(h['cover_minus_second']) for h in heads], rows[1:4])
    check('table: every weight of every head matches the file',
          [row[1:] for row in rows[1:4]] == [[signed(h[k]) for k in ('cover', 'second', 'third', 'cover_minus_second', 'second_minus_third')] for h in heads], rows[1:4])
    check('table: the three reliabilities match the file',
          rows[5][1:4] == [f"{s['r']:.3f} ({s['low']:.3f} to {s['high']:.3f})" for s in slot['reliability']['slots'].values()], rows[5])
    check('table: follows the earlier check and has a caption',
          page.evaluate("""(() => { const more = document.querySelector('#cover-check-note').nextElementSibling;   // the note's own "Show the full note"
              return more.matches('button.more-note[aria-controls=cover-check-note]') && more.nextElementSibling.contains(document.querySelector('#cover-slot caption')); })()"""))
    check('note: quotes the three gaps and the three reliabilities',
          all(f"{h['cover_minus_second']['points']:.2f}" in note for h in heads) and all(f"{s['r']:.2f}" in note for s in slot['reliability']['slots'].values()), note)
    check('note: rules out the fit and the measurement, and no more',
          'does not come from fitting the head on covers' in note and 'does not come from a cleaner measurement of the cover' in note
          and 'not an experiment' in note and 'rescuers choose their cover' in note and 'random half' in note, note)
    check('note: states the in-sample wrinkle and names the source', 'likely somewhat inflated' in note and 'typed from its log' in note, note)
    check('earlier check: kept as the weaker check and no longer says the question is open',
          'earlier, weaker check' in earlier and 'on its own this check settles neither' in earlier and 'rules out two explanations' in earlier
          and page.locator('#cover-check tr').count() == 11 and 'the data cannot tell' not in page.text_content('#cover-note'), earlier)
    # Observational checks are worded as what was seen, not as what holds or what a change does.
    page.wait_for_selector('#outside caption', state='attached')
    verdicts = page.eval_on_selector_all('#outside tr', 'rows => rows.slice(1).map(row => row.cells[2].textContent)')
    written = page.eval_on_selector_all('#cover tr', 'rows => rows.slice(4).map(row => row.cells[3].textContent)')
    check('outside studies: every verdict is "Seen here" or "Not seen here"', len(verdicts) == 5 and set(verdicts) <= {'Seen here', 'Not seen here'}, verdicts)
    check('cover table: the two predictions written down before the run are marked seen here or not seen here',
          len(written) == 2 and written[0] in ('apart: seen here', 'apart: not seen here') and written[1] in ('equal: seen here', 'equal: not seen here'), written)
    about = page.text_content('#about')
    check('no table or note of the screen says a check "holds" or speaks of "the effect"',
          'Holds here' not in about and ': holds' not in about and 'the effect' not in about and 'holds up' not in about)
    readings = page.eval_on_selector_all('#levers tr', 'rows => rows.slice(1).map(row => row.cells[3].textContent)')
    check('levers table: no reading claims a shorter or longer wait outright, each says it goes with it',
          len(readings) == 10 and all(r == 'No difference seen' or 'wait goes with it' in r for r in readings)
          and sum('Shorter wait goes with it' in r for r in readings) == 2, readings)
    check('levers table: the cover row speaks of a better-scoring photo, not a better photo',
          'A better-scoring photo in the cover slot' in page.text_content('#levers') and 'A better photo in' not in page.text_content('#levers'))
    check('levers note: says the listings can only show what goes with a shorter wait',
          'these listings can only show what goes with a shorter wait' in page.text_content('#levers-note') and 'Neither is proven to cause it' in page.text_content('#levers-note'))
    check('no script error', not page.errors, page.errors)
    page.close()

    page = open_about(browser, 360, 740)
    page.eval_on_selector('#cover-slot', 'table => { table.closest("details").open = true; table.scrollIntoView(); }')
    stacked = page.eval_on_selector_all('#cover-slot td', "cells => cells.every(cell => getComputedStyle(cell).display !== 'table-cell' && cell.dataset.label)")
    wide = page.evaluate("""() => ({page: document.documentElement.scrollWidth - innerWidth,
        region: (box => box.scrollWidth - box.clientWidth)(document.querySelector('#cover-slot').closest('.scroll')),
        note: document.querySelector('#cover-slot-note').getBoundingClientRect().right - innerWidth})""")
    check('360 px: the table stacks with a label on every cell', stacked)
    check('360 px: nothing overflows sideways', wide['page'] <= 0 and wide['region'] <= 0 and wide['note'] <= 0, wide)
    page.close()

    page = open_about(browser, 1280, 900, missing=True)
    check('file missing: the note says so and the table stays empty',
          'could not be loaded' in page.text_content('#cover-slot-note') and page.locator('#cover-slot tr').count() == 0)
    check('file missing: the page still starts and the other tables fill',
          page.is_hidden('#load-error') and page.locator('.screen-error').count() == 0 and page.locator('#cover-check tr').count() == 11
          and page.locator('#levers tr').count() > 1 and not page.errors, page.errors)
    page.close()
    browser.close()

finish(results)
