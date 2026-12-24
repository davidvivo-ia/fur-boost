"""Sponsor tab, the rules: staff view, undo, part pledges, failed charges, donor consent for moved gifts, "Your gifts", accessibility, failed saves.

Serve docs/ locally, then run:  python tests/test_sponsor_rules.py http://localhost:8765/
Needs Playwright for Python; the browser is chosen in tests/common.py. AXE must be a local axe.min.js: without it the
accessibility scans fail, they are not skipped.
"""
import json, os, re, sys
from playwright.sync_api import sync_playwright
from common import AXE, AXE_MISSING, finish, launch

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765/'
GOALS = {'Coco': 230, 'Brownie': 110, 'Bujang': 260, 'Milo': 220}   # the first four of the seeded demo shelter; the arithmetic below is worked by hand from these
FUND = 'Shelter care fund'
FAILED = "Charge failed: the shelter keeps the adopter's fee arrangement; the sponsor is asked once more, then the pledge is closed"
results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print(('ok ' if ok else 'FAIL ') + name + (f'  [{detail}]' if detail and not ok else ''))


class Tab:
    """One visitor with empty storage, on the Sponsor tab. The staff view stays off unless asked for."""

    def __init__(self, browser, width=1366, height=768, staff=False, init_script=None, permissions=None):
        self.context = browser.new_context(viewport={'width': width, 'height': height}, permissions=permissions or [], bypass_csp=bool(AXE))   # the page's policy would refuse the injected axe script
        if init_script:
            self.context.add_init_script(init_script)
        self.page = self.context.new_page()
        self.errors = []
        self.page.on('pageerror', lambda e: self.errors.append(str(e)))
        self.page.on('dialog', lambda d: (self.errors.append('browser dialog: ' + d.message), d.dismiss()))
        self.page.goto(URL)
        self.page.wait_for_selector('#home-kpi .stat', state='attached')
        self.page.click('nav button[data-tab=sponsor]')
        self.page.wait_for_selector('#sp-list .pet')
        if staff:
            self.page.check('#sp-staff-on')

    def text(self, selector):
        return self.page.inner_text(selector)

    def js(self, script, arg=None):
        return self.page.evaluate(script, arg)

    def stored(self, key, fallback=None):
        value = self.js('k => JSON.parse(localStorage.getItem(k))', key)
        return fallback if value is None else value

    def books(self):
        """Everything money-related this device holds, with unset keys read as empty."""
        return {'fund': self.stored('fb_fund', {}), 'pledge': self.stored('fb_pledge', {}), 'home': self.stored('fb_home', []),
                'outcome': self.stored('fb_outcome', {}), 'ledger': self.stored('fb_ledger', []), 'raised': self.raised()}

    def raised(self):
        return int(re.search(r'RM ([\d,]+)\s*raised so far', self.text('#sp-stats')).group(1).replace(',', ''))

    def card(self, name):
        return self.page.locator('#sp-list article', has=self.page.locator('.pet-head b', has_text=re.compile(f'^{name}$')))

    def names(self):
        return self.page.locator('#sp-list .pet-head b').all_inner_texts()

    def goals(self):
        labels = self.page.locator('#sp-list .meter').evaluate_all('els => els.map(el => el.getAttribute("aria-label"))')
        return dict(zip(self.names(), [int(re.search(r'of RM (\d+)', label).group(1)) for label in labels]))

    def gift(self, name, amount, choice):
        self.card(name).locator('[data-pet]').click()
        self.page.click('.other summary')
        self.page.fill('#amt-custom', str(amount))
        self.page.check(f'[name=moved][value={choice}]')
        self.page.click('#pay-go')
        self.page.click('#pay-x')

    def pledge(self, name, chip=None):
        self.card(name).locator('[data-fee]').click()
        if chip:
            self.page.click(f'.amt[data-amount="{chip}"]')
        self.page.click('#pay-go')
        self.page.click('#pay-x')

    def outcome(self, opener, value, spent=None, note=None):
        opener.click()
        self.page.check(f'[name=outcome][value={value}]')
        if spent is not None:
            self.page.fill('#out-spent', str(spent))
        if note is not None:
            self.page.fill('#out-note', note)
        self.page.click('#pay-go')
        self.page.click('#pay-go')

    def moved_rows(self):
        return [(row['pet'], row['amount']) for row in self.stored('fb_ledger', []) if row.get('moved')]

    def active(self):
        return self.js("({tag: document.activeElement.tagName, pet: document.activeElement.dataset.pet ?? null, card: document.activeElement.closest('[data-card]')?.dataset.card ?? null, id: document.activeElement.id})")

    def height(self, selector):
        """The height in CSS px. A box at a fractional position reads 43.99988 for 44 (a difference of two floats), so it is rounded to 0.01 px."""
        return round(self.page.locator(selector).first.evaluate('el => el.getBoundingClientRect().height'), 2)

    def overflow(self, selector='html'):
        return self.js('s => { const el = document.querySelector(s); return el.scrollWidth - el.clientWidth; }', selector)

    def close(self):
        self.context.close()


def staff_view(browser):
    tab = Tab(browser)
    check('staff view: off by default, with no staff control on any public card', not tab.page.is_checked('#sp-staff-on') and tab.page.locator('#sp-list [data-home]').count() == 0
          and 'Record outcome' not in tab.text('#sp-list') and not tab.page.is_visible('#sp-staff') and tab.stored('fb_staff') is None)
    below = tab.js("document.querySelector('#sp-ledger').compareDocumentPosition(document.querySelector('#sp-view')) & Node.DOCUMENT_POSITION_FOLLOWING")
    check('staff view: one switch named "Shelter staff view (demo)" sits at the bottom of the tab', below and tab.text('#sp-view .switch').strip() == 'Shelter staff view (demo)'
          and tab.page.get_by_role('switch', name='Shelter staff view (demo)').count() == 1)
    tab.page.focus('#sp-staff-on')
    tab.page.keyboard.press('Space')
    names = tab.page.locator('#sp-list [data-home]').evaluate_all('els => els.map(el => el.getAttribute("aria-label"))')
    check('staff view: switched on, each of the eight cards shows the control', len(names) == 8 and tab.page.is_visible('#sp-staff') and 'Simulate 14 days later' in tab.text('#sp-staff')
          and tab.active()['id'] == 'sp-staff-on')
    check('a11y: the eight "Record outcome" controls carry the animal\'s name in their accessible name', len(set(names)) == 8
          and all(label == f'Record outcome (shelter staff) for {pet}' for label, pet in zip(names, tab.names())), ' | '.join(names))
    sizes = {s: tab.height(s) for s in ['#sp-list [data-home]', '#sp-later', '#sp-view .switch']}
    check('a11y: the staff controls are at least 44 px high', all(h >= 44 for h in sizes.values()), json.dumps(sizes))
    tab.page.uncheck('#sp-staff-on')
    check('staff view: switching it off removes the controls again', tab.page.locator('#sp-list [data-home]').count() == 0 and not tab.page.is_visible('#sp-staff'))
    stats = tab.text('#sp-stats')
    check('wording: the "expected to wait 100+ days" tile has a plain gloss', 'about 6 of these 24 animals are expected to still be waiting after 100 days' in stats, stats)
    check('wording: the tab says when a pledge is charged and that a care gift stays with a waiting animal', 'charged 14 days after adoption, if the pet is not returned' in tab.text('#sp-rules')
          and 'unspent money stays with that animal for as long as it waits' in tab.text('#sp-rules') and 'charged 14 days after adoption, if the pet is not returned' in tab.text('#sp-list'))
    check('staff view: no page errors', not tab.errors, '; '.join(tab.errors)[:200])
    tab.close()


def consent_scenario_adopted(browser):
    """Coco gets RM 50 (move on) and RM 20 (care fund); Brownie gets RM 90 and so has room for RM 20. Coco is adopted with RM 30 spent.
    Oldest money is spent first: RM 30 of the RM 50. Its other RM 20 moves to Brownie, the RM 20 gift goes to the care fund."""
    tab = Tab(browser, staff=True)
    check('scenario 1: the demo shelter has the goals the arithmetic was worked from', {k: tab.goals().get(k) for k in GOALS} == GOALS, json.dumps(tab.goals()))
    tab.card('Coco').locator('[data-pet]').click()
    tab.page.click('.amt[data-amount="50"]')
    tab.page.click('#pay-go')
    group = tab.js("({invalid: document.querySelector('#pay-moved').getAttribute('aria-invalid'), by: document.querySelector('#pay-moved').getAttribute('aria-describedby'), role: document.querySelector('#pay-moved').getAttribute('role'), err: document.querySelector('#pay-err').textContent, focus: document.activeElement.name})")
    check('consent: paying without the choice is refused, and the error is tied to the radio group', group['invalid'] == 'true' and group['by'] == 'pay-err' and group['role'] == 'radiogroup'
          and 'Choose what happens' in group['err'] and group['focus'] == 'moved' and tab.stored('fb_ledger') is None, json.dumps(group))
    legend, options = tab.text('#pay-moved legend'), tab.page.locator('#pay-moved label').all_inner_texts()
    check('consent: the choice names the animal and offers the next animal or the care fund', legend.startswith('If Coco is adopted before this is spent')
          and [o.strip() for o in options] == ['Move it to the next animal on the list', "Give it to the shelter's care fund"] and tab.page.locator('[name=moved]:checked').count() == 0, legend)
    check('rule: the checkout says unspent money stays with an animal that keeps waiting', 'While Coco waits, unspent money stays with Coco' in tab.text('#modal'))
    tab.page.check('[name=moved][value=next]')
    cleared = tab.js("document.querySelector('#pay-moved').hasAttribute('aria-invalid') || document.querySelector('#pay-err').textContent")
    tab.page.select_option('#pay-m', 'FPX online banking')
    tab.page.click('#pay-go')
    receipt, today = tab.text('#pay-receipt'), tab.js("new Date().toLocaleDateString(undefined, {day: 'numeric', month: 'short', year: 'numeric'})")
    check('receipt: shows the date, the method and the choice', not cleared and f'Date: {today}' in receipt and 'Paid with: FPX online banking' in receipt
          and 'If Coco is adopted before this is spent: move it to the next animal on the list.' in receipt, receipt)
    tab.page.click('#pay-x')
    tab.gift('Coco', 20, 'fund')
    tab.gift('Brownie', 90, 'next')
    before = tab.books()
    check('scenario 1: RM 160 raised, RM 70 with Coco and RM 90 with Brownie', before['raised'] == 160 and before['fund'] == {'Coco': 70, 'Brownie': 90}, json.dumps(before['fund']))
    mine = tab.text('#sp-mine')
    check('rule: "Your gifts" says unspent money stays with a waiting animal', 'Unspent money stays with Coco while Coco waits.' in mine and 'RM 50 with Coco, not yet spent' in mine, mine[:300])

    tab.card('Coco').locator('[data-home]').click()
    tab.page.check('[name=outcome][value=adopted]')
    tab.page.fill('#out-spent', '30')
    tab.page.fill('#out-note', 'Adopted by <b id="xss">the Lee family</b> & co')
    tab.page.click('#pay-go')
    confirm = tab.text('#modal')
    check('scenario 1: the confirm step previews the split by donor choice', 'RM 30 already spent stays with Coco.' in confirm and 'RM 20 to Brownie' in confirm
          and "RM 20 unspent goes to the shelter's care fund, as its donors chose." in confirm, confirm)
    tab.page.click('#pay-go')
    after = tab.books()
    check('scenario 1: the fund is exactly Brownie RM 110 and the moved rows are spent 30, Brownie 20, care fund 20', after['fund'] == {'Brownie': 110}
          and tab.moved_rows() == [('Coco', 30), ('Brownie', 20), (FUND, 20)], json.dumps(tab.moved_rows()))
    lots = [[(lot['pet'], lot['amount'], bool(lot.get('spent'))) for lot in row['lots']] for row in after['ledger'] if 'lots' in row]
    check('scenario 1: each gift follows its own choice and every ringgit is accounted for', lots == [[('Coco', 30, True), ('Brownie', 20, False)], [(FUND, 20, False)], [('Brownie', 90, False)]]
          and after['raised'] == 160, json.dumps(lots))
    day = tab.js("new Date().toLocaleDateString(undefined, {day: 'numeric', month: 'short'})")
    mine = tab.text('#sp-mine')
    check('your gifts: says where each ringgit is now', f'RM 30 spent on Coco · RM 20 moved to Brownie on {day}' in mine and f"RM 20 given to the shelter's care fund on {day}" in mine
          and 'RM 90 with Brownie, not yet spent' in mine and 'Coco was adopted on' in mine, mine)
    staff = tab.text('#sp-staff')
    check('note: the optional reason is shown escaped to staff', 'Staff note: Adopted by <b id="xss">the Lee family</b> & co' in staff and tab.page.locator('#xss').count() == 0, staff)
    check('a11y: after the outcome focus is on the card that received the money (Brownie, now fully funded), not on <body>', tab.active()['tag'] == 'ARTICLE' and tab.active()['card'] == '1', json.dumps(tab.active()))
    check('a11y: the persistent status node announces the recorded outcome', tab.text('#sp-live') == 'Outcome recorded: Coco was adopted.', tab.js("document.querySelector('#sp-live').textContent"))

    # Undo: exactly the books from before the outcome; the rows the outcome wrote stay, marked as reversed.
    check('a11y: "Undo last outcome" is at least 44 px high', tab.height('#sp-undo') >= 44)
    tab.page.click('#sp-undo')
    undone = tab.books()
    kept, extra = undone['ledger'][:len(before['ledger'])], undone['ledger'][len(before['ledger']):]
    check('undo: fund, pledges, list, outcomes, gifts and the total are exactly as before', all(undone[k] == before[k] for k in ['fund', 'pledge', 'home', 'outcome', 'raised']) and kept == before['ledger']
          and 'Coco' in tab.names(), json.dumps({k: undone[k] for k in ['fund', 'pledge', 'home', 'outcome', 'raised']}))
    ledger = tab.text('#sp-ledger')
    check('undo: the ledger rows are marked as reversed, not deleted', len(extra) == 3 and all(row.get('reversed') and row.get('moved') for row in extra)
          and ledger.count('Reversed on') == 3 and 'staff undid the outcome' in ledger, ledger[:300])
    check('undo: focus returns to the restored card and the status node says so', tab.active()['pet'] == '0' and 'Outcome undone: Coco' in tab.text('#sp-live')
          and tab.page.locator('#sp-undo').count() == 0 and 'RM 50 with Coco, not yet spent' in tab.text('#sp-mine'), json.dumps(tab.active()))
    check('scenario 1: no page errors', not tab.errors, '; '.join(tab.errors)[:200])
    tab.close()


def consent_scenario_cascade(browser):
    """Coco: RM 100 (move on), RM 40 (care fund). Brownie: RM 95, room 15. Bujang: RM 250 (care fund), room 10. Coco is transferred with RM 60 spent.
    RM 60 of the RM 100 is spent; its RM 40 goes down the list as 15 + 10 + 15 (Milo); the RM 40 gift goes to the care fund.
    Then Bujang is adopted with nothing spent: the RM 250 goes to the care fund, the moved RM 10 goes on to Milo (Brownie is full)."""
    tab = Tab(browser, staff=True)
    tab.gift('Coco', 100, 'next')
    tab.gift('Coco', 40, 'fund')
    tab.gift('Brownie', 95, 'next')
    tab.gift('Bujang', 250, 'fund')
    tab.outcome(tab.card('Coco').locator('[data-home]'), 'transferred', spent=60)
    check('scenario 2: Brownie RM 110, Bujang RM 260, Milo RM 15 after Coco leaves', tab.stored('fb_fund') == {'Brownie': 110, 'Bujang': 260, 'Milo': 15}, json.dumps(tab.stored('fb_fund')))
    check('scenario 2: the moved rows are spent 60, then 15, 10, 15 down the list and 40 to the care fund', tab.moved_rows() == [('Coco', 60), ('Brownie', 15), ('Bujang', 10), ('Milo', 15), (FUND, 40)]
          and tab.raised() == 485, json.dumps(tab.moved_rows()))
    tab.outcome(tab.card('Bujang').locator('[data-home]'), 'adopted', spent=0)
    rows = tab.stored('fb_ledger')
    check('scenario 2: after Bujang too, Brownie RM 110 and Milo RM 25, with RM 250 in the care fund by choice', tab.stored('fb_fund') == {'Brownie': 110, 'Milo': 25}
          and tab.moved_rows()[5:] == [('Milo', 10), (FUND, 250)] and rows[-1]['method'].endswith("the donor chose the shelter's care fund"), json.dumps(tab.moved_rows()))
    lots = sum(lot['amount'] for row in rows if 'lots' in row for lot in row['lots'])
    day = tab.js("new Date().toLocaleDateString(undefined, {day: 'numeric', month: 'short'})")
    tab.page.click('#sp-mine summary')
    mine = tab.text('#sp-mine')
    check('scenario 2: nothing is counted twice and all RM 485 is somewhere', tab.raised() == 485 and lots == 485
          and f'RM 60 spent on Coco · RM 15 moved to Brownie on {day} · RM 25 moved to Milo on {day}' in mine, mine)
    check('scenario 2: no page errors', not tab.errors, '; '.join(tab.errors)[:200])
    tab.close()


def pledges_and_failed_charge(browser):
    tab = Tab(browser, staff=True)
    tab.card('Brownie').locator('[data-fee]').click()
    dialog = tab.text('#modal')
    pressed = lambda: tab.page.locator('.amt').evaluate_all("els => els.map(el => [el.getAttribute('aria-pressed'), getComputedStyle(el.querySelector('.tick')).display !== 'none'])")
    check('a11y: the chosen chip is pressed and carries a tick, not only a colour', pressed() == [['false', False], ['false', False], ['true', True]], json.dumps(pressed()))
    check('part pledge: the dialog states the failed-charge rule and the new card wording', "If the charge fails: the shelter keeps the adopter's fee arrangement; the sponsor is asked once more, then the pledge is closed" in dialog
          and tab.page.locator('#pay-m option').first.inner_text() == 'Card saved now, charged later (the charge can fail)' and 'charged 14 days after adoption, if the pet is not returned' in dialog, dialog[:400])
    tab.page.click('.amt[data-amount="20"]')
    check('part pledge: the dialog says who pays the rest', tab.text('#pay-rest') == 'With this pledge: RM 20 of RM 150 pledged. The adopter pays the remaining RM 130 unless more is pledged.'
          and pressed()[0] == ['true', True] and pressed()[2] == ['false', False], tab.text('#pay-rest'))
    tab.page.click('#pay-go')
    tab.page.click('#pay-x')
    check('part pledge: the card says who pays the rest', 'RM 20 of RM 150 pledged. The adopter pays the remaining RM 130 unless more is pledged.' in tab.card('Brownie').inner_text(), tab.card('Brownie').inner_text())
    tab.pledge('Brownie', 50)
    tab.pledge('Oreo', 50)
    tab.outcome(tab.card('Brownie').locator('[data-home]'), 'adopted')
    tab.outcome(tab.card('Oreo').locator('[data-home]'), 'adopted')
    tab.page.locator('#sp-staff li', has_text='Brownie').locator('[data-fail]').click()
    ledger = tab.text('#sp-ledger')
    check('failed charge: both of Brownie\'s pledges read "Charge failed" with the rule', ledger.count(FAILED) == 2 and ledger.count('Due: charged on') == 1
          and [r['status'] for r in tab.stored('fb_ledger')] == ['failed', 'failed', 'due'], ledger[:400])
    check('failed charge: focus stays in the staff view and the status node announces it', tab.js("document.activeElement.closest('#sp-staff') !== null") and 'Charge failed for Brownie' in tab.text('#sp-live')
          and tab.page.locator('#sp-staff li', has_text='Brownie').locator('[data-fail]').count() == 0, tab.text('#sp-live'))
    tab.page.click('#sp-later')
    ledger = tab.text('#sp-ledger')
    check('failed charge: after the return window only Oreo\'s RM 50 counts; the failed RM 70 never does', tab.raised() == 50
          and [r['status'] for r in tab.stored('fb_ledger')] == ['closed', 'closed', 'charged'] and ledger.count('Closed after a failed charge, never charged') == 2, tab.text('#sp-stats'))
    check('part pledge: the ledger says who paid the rest when charged', 'Sponsors paid RM 50 of the RM 150 fee; the adopter paid the remaining RM 100' in ledger, ledger[:300])
    check('a11y: the status node announces the charge', 'the pledge of RM 50 was charged' in tab.text('#sp-live') and 'whose charge failed was closed' in tab.text('#sp-live'), tab.text('#sp-live'))
    check('undo: an outcome whose pledge was charged can no longer be undone, and says why', tab.page.locator('#sp-undo').count() == 0 and 'can no longer be undone' in tab.text('#sp-staff'))

    # Undo of a "returned": the animal is away again and its pledge is due again, exactly as before the return.
    tab.pledge('Bujang')
    tab.outcome(tab.card('Bujang').locator('[data-home]'), 'adopted')
    before = tab.books()
    tab.page.locator('#sp-staff li', has_text='Bujang').locator('[data-back]').click()
    tab.page.click('#pay-go')
    tab.page.click('#pay-go')
    back = 'Bujang' in tab.names() and tab.stored('fb_ledger')[-1]['status'] == 'pledged'
    tab.page.click('#sp-undo')
    check('undo: a wrong "returned" is taken back exactly', back and tab.books() == before and 'Bujang' not in tab.names() and tab.js("document.activeElement !== document.body"), json.dumps(tab.stored('fb_ledger')[-1]))
    check('pledges: no page errors', not tab.errors, '; '.join(tab.errors)[:200])
    tab.close()


def keyboard_pledge(browser):
    tab = Tab(browser)
    key, active = tab.page.keyboard.press, lambda: tab.js("({fee: document.activeElement.dataset.fee ?? null, amount: document.activeElement.dataset.amount ?? null, id: document.activeElement.id, tag: document.activeElement.tagName})")
    for _ in range(120):   # Tab from the top of the page to the first "Cover the adoption fee" button
        key('Tab')
        if active()['fee'] is not None:
            break
    index = active()['fee']
    key('Enter')
    start = active()
    inert = tab.js("[...document.body.children].filter(el => el.id !== 'modal' && el.id !== 'sp-live').every(el => el.inert) && !document.querySelector('#modal').inert && !document.querySelector('#sp-live').inert")
    check('keyboard: Enter opens the pledge dialog on the pressed chip, and the page behind is inert', start['amount'] == '150' and inert, json.dumps(start))
    key('Shift+Tab'); key('Shift+Tab')
    key('Space')
    chosen = active()['amount'] == '20' and tab.js("document.activeElement.getAttribute('aria-pressed')") == 'true'
    for _ in range(6):
        key('Tab')
        if active()['id'] == 'pay-go':
            break
    label = tab.js("document.activeElement.textContent")
    key('Enter')
    thanks = tab.text('#modal')
    check('keyboard: a part pledge is chosen with Space and made with Enter', chosen and label == 'Pledge RM 20 (demo)' and 'RM 20 toward' in thanks and active()['id'] == 'pay-x', label)
    check('a11y: the status node announces the pledge', tab.text('#sp-live').startswith('Pledge made: RM 20 toward') and tab.js("document.querySelector('#sp-live').getAttribute('role')") == 'status', tab.text('#sp-live'))
    key('Enter')
    check('keyboard: closing returns focus to the same card\'s main button and frees the page', tab.active()['pet'] == index and tab.active()['tag'] == 'BUTTON' and not tab.page.is_visible('#modal')
          and tab.js("[...document.body.children].every(el => !el.inert)"), json.dumps(tab.active()))
    tab.js("document.querySelector('#sp-live').dataset.same = 'yes'")
    key('Tab'); key('Tab')   # past "Pledge toward the rest" to "Cancel my pledge"
    cancel = tab.js("document.activeElement.getAttribute('aria-label')")
    key('Enter'); key('Shift+Tab'); key('Enter')
    check('keyboard: the pledge is cancelled, announced, and focus is back on the card', (cancel or '').startswith('Cancel my pledge for ') and tab.stored('fb_pledge') == {} and tab.active()['pet'] == index
          and tab.text('#sp-live').startswith('Pledge cancelled for') and tab.js("document.querySelector('#sp-live').dataset.same") == 'yes', f'{cancel} | {tab.text("#sp-live")}')
    check('keyboard: no page errors', not tab.errors, '; '.join(tab.errors)[:200])
    tab.close()


def errors_and_failed_save(browser):
    tab = Tab(browser, staff=True)
    tab.card('Coco').locator('[data-pet]').click()
    tab.page.click('.other summary')
    tab.page.fill('#amt-custom', '0')
    tab.page.click('#pay-go')
    field = tab.js("({invalid: document.querySelector('#amt-custom').getAttribute('aria-invalid'), by: document.querySelector('#amt-custom').getAttribute('aria-describedby'), focus: document.activeElement.id})")
    check('a11y: an invalid amount marks the amount field and ties the error to it', field == {'invalid': 'true', 'by': 'pay-err', 'focus': 'amt-custom'} and 'between RM 1' in tab.text('#pay-err'), json.dumps(field))
    tab.page.fill('#amt-custom', '40')
    check('a11y: the mark is cleared once the field changes', tab.js("!document.querySelector('#amt-custom').hasAttribute('aria-invalid') && document.querySelector('#pay-err').textContent === ''"))
    tab.page.check('[name=moved][value=fund]')
    tab.js("() => { window.realSetItem = Storage.prototype.setItem; Storage.prototype.setItem = () => { throw new DOMException('full', 'QuotaExceededError'); }; }")
    tab.page.click('#pay-go')
    dialog = tab.text('#modal')
    check('failed save: the checkout says "Could not save on this device" and shows no receipt', 'Could not save on this device' in tab.text('#pay-err') and 'Receipt' not in dialog and 'Thank you' not in dialog, dialog[-200:])
    tab.page.keyboard.press('Escape')
    check('failed save: nothing was stored and nothing counts', tab.stored('fb_ledger') is None and tab.stored('fb_fund') is None and tab.raised() == 0 and not tab.page.is_visible('#sp-mine'))
    tab.card('Brownie').locator('[data-fee]').click()
    tab.page.click('#pay-go')
    check('failed save: a pledge that could not be stored is not confirmed', 'Could not save on this device' in tab.text('#pay-err') and 'Thank you' not in tab.text('#modal') and tab.stored('fb_pledge') is None)
    tab.page.keyboard.press('Escape')
    tab.js("() => { Storage.prototype.setItem = window.realSetItem; }")
    tab.gift('Coco', 40, 'next')

    tab.card('Coco').locator('[data-home]').click()
    tab.page.click('#pay-go')
    group = tab.js("({invalid: document.querySelector('#out-what').getAttribute('aria-invalid'), by: document.querySelector('#out-what').getAttribute('aria-describedby'), role: document.querySelector('#out-what').getAttribute('role'), focus: document.activeElement.name})")
    check('a11y: the outcome radio group is marked and tied to "Choose an outcome first."', group == {'invalid': 'true', 'by': 'pay-err', 'role': 'radiogroup', 'focus': 'outcome'}
          and tab.text('#pay-err') == 'Choose an outcome first.', json.dumps(group))
    tab.page.check('[name=outcome][value=died]')
    tab.page.fill('#out-spent', '41')
    tab.page.click('#pay-go')
    spent = tab.js("({invalid: document.querySelector('#out-spent').getAttribute('aria-invalid'), by: document.querySelector('#out-spent').getAttribute('aria-describedby'), focus: document.activeElement.id})")
    check('a11y: the "already spent" field is marked and tied to its error', spent == {'invalid': 'true', 'by': 'pay-err', 'focus': 'out-spent'} and 'between RM 0 and RM 40' in tab.text('#pay-err'), json.dumps(spent))
    check('note: the reason field is optional and limited to 120 characters', tab.page.get_attribute('#out-note', 'maxlength') == '120' and 'optional' in tab.text('#modal'))
    if AXE:
        tab.page.add_script_tag(path=AXE)
        found = tab.js("axe.run(document, {runOnly: ['wcag2a', 'wcag2aa']}).then(r => r.violations.map(v => v.id + ': ' + v.nodes.map(n => n.target.join(' ')).join(', ')))")
        check('a11y: axe finds nothing in the staff dialog with an error shown', not found, ' | '.join(found)[:300])
    else:
        check('a11y: the axe scan ran', False, AXE_MISSING)
    tab.page.keyboard.press('Escape')
    tab.card('Coco').locator('[data-pet]').click()
    if AXE:
        found = tab.js("axe.run(document, {runOnly: ['wcag2a', 'wcag2aa']}).then(r => r.violations.map(v => v.id + ': ' + v.nodes.map(n => n.target.join(' ')).join(', ')))")
        check('a11y: axe finds nothing in the checkout', not found, ' | '.join(found)[:300])
    tab.page.keyboard.press('Escape')
    if AXE:
        found = tab.js("axe.run(document.querySelector('#sponsor'), {runOnly: ['wcag2a', 'wcag2aa']}).then(r => r.violations.map(v => v.id + ': ' + v.nodes.map(n => n.target.join(' ')).join(', ')))")
        check('a11y: axe finds nothing in the tab with the staff view on', not found, ' | '.join(found)[:300])
    check('errors: no page errors', not tab.errors, '; '.join(tab.errors)[:200])
    tab.close()


def share_and_reset(browser):
    tab = Tab(browser, staff=True, permissions=['clipboard-read', 'clipboard-write'])
    tab.gift('Coco', 37, 'next')
    button = tab.page.locator('#sp-mine [data-share]').first
    check('share: "Your gifts" has a Share button of at least 44 px that names the animal', button.inner_text() == 'Share' and button.get_attribute('aria-label') == 'Share that you sponsored Coco'
          and tab.height('#sp-mine [data-share]') >= 44)
    button.click()
    tab.page.wait_for_function("() => document.querySelector('#sp-mine .shared').textContent !== ''")   # a function, not a string: it must also run under the page's policy
    shown, copied = tab.text('#sp-mine .shared'), tab.js('navigator.clipboard.readText()')
    check('share: without Web Share the link is copied and a visible line confirms it', shown.startswith('Link copied') and 'Coco' in shown and tab.text('#sp-live') == shown, shown)
    check('share: the message names the animal and the link, never the amount', 'I sponsored Coco' in copied and copied.endswith('#sponsor') and '37' not in copied and 'RM' not in copied, copied)
    tab.close()

    tab = Tab(browser, init_script="navigator.share = data => { window.sharedData = data; return Promise.resolve(); }")
    tab.pledge('Brownie', 20)
    tab.page.click('#sp-mine [data-share]')
    tab.page.wait_for_function("() => document.querySelector('#sp-mine .shared').textContent !== ''")   # a function, not a string: it must also run under the page's policy
    data = tab.js('window.sharedData')
    check('share: with Web Share the share sheet gets the animal and the link, never the amount', 'Brownie' in data['text'] and data['url'].endswith('#sponsor') and not re.search(r'\d', data['text'])
          and tab.text('#sp-mine .shared').startswith('Shared'), json.dumps(data))
    tab.close()

    # Show all, and Reset demo with the new keys.
    tab = Tab(browser, staff=True)
    for _ in range(6):
        tab.gift('Coco', 10, 'fund')
    tab.outcome(tab.card('Coco').locator('[data-home]'), 'died', spent=0)
    check('a11y: "Show all" is at least 44 px high', tab.height('#sp-all') >= 44, str(tab.height('#sp-all')))
    keys = sorted(k for k in tab.js('Object.keys(localStorage)') if k.startswith('fb_'))
    tab.page.click('footer [data-reset=ask]')
    tab.page.click('footer [data-reset=yes]')
    tab.page.wait_for_selector('#sp-list .pet')
    left = [k for k in tab.js('Object.keys(localStorage)') if k != 'fb_theme']
    check('reset: Reset demo clears the staff view switch and the undo record too', 'fb_staff' in keys and 'fb_undo' in keys and not left and not tab.page.is_checked('#sp-staff-on')
          and tab.page.locator('#sp-list [data-home]').count() == 0 and tab.page.locator('#sp-list .pet').count() == 8, f'{keys} -> {left}')
    check('share and reset: no page errors', not tab.errors, '; '.join(tab.errors)[:200])
    tab.close()


def narrow(browser):
    tab = Tab(browser, 390, 844, staff=True)
    tab.gift('Coco', 50, 'next')
    tab.gift('Coco', 20, 'fund')
    tab.pledge('Brownie', 20)
    tab.pledge('Bujang')
    tab.outcome(tab.card('Bujang').locator('[data-home]'), 'adopted', note='x' * 120)
    tab.outcome(tab.card('Coco').locator('[data-home]'), 'adopted', spent=30)
    tab.page.click('#sp-mine [data-share]')
    check('390px: the tab with gifts, pledges, the staff view and the ledger has no sideways scroll', tab.overflow() <= 0 and tab.page.is_visible('#sp-undo'), f'{tab.overflow()}px')
    if os.environ.get('SHOT'):   # a full-page picture of the busiest state, for a look by eye
        tab.page.screenshot(path=os.environ['SHOT'], full_page=True)
    for name, opener in [('checkout', tab.card('Brownie').locator('[data-pet]')), ('pledge dialog', tab.card('Brownie').locator('[data-fee]')), ('staff dialog', tab.card('Brownie').locator('[data-home]'))]:
        opener.click()
        check(f'390px: the {name} has no sideways scroll', tab.overflow('.dialog') <= 0 and tab.overflow() <= 0, f'{tab.overflow(".dialog")}px')
        tab.page.keyboard.press('Escape')
    check('390px: no page errors', not tab.errors, '; '.join(tab.errors)[:200])
    tab.close()


def main():
    with sync_playwright() as p:
        browser = launch(p)
        for scenario in [staff_view, consent_scenario_adopted, consent_scenario_cascade, pledges_and_failed_charge, keyboard_pledge, errors_and_failed_save, share_and_reset, narrow]:
            try:
                scenario(browser)
            except Exception as e:   # a broken step fails its scenario and the others still run
                check(f'{scenario.__name__}: ran to the end', False, str(e).splitlines()[0][:200])
        browser.close()
    finish(results)


if __name__ == '__main__':
    main()
