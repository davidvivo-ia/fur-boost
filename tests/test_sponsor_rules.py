"""Sponsor tab, the rules: staff view, the undo stack, part pledges, failed charges and their second request, corrections with a refund, the
sponsor's choice for moved gifts, the 12-month rule, "Your gifts", planted storage, two tabs, accessibility, failed saves.

Serve docs/ locally, then run:  python tests/test_sponsor_rules.py http://localhost:8765/
Needs Playwright for Python; the browser is chosen in tests/common.py. AXE must be a local axe.min.js: without it the
accessibility scans fail, they are not skipped.
"""
import json, os, re, sys, time
from playwright.sync_api import sync_playwright
from common import AXE, AXE_MISSING, finish, launch

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765/'
# The seeded demo shelter as the shipped model ranks it, riskiest first, with each goal; the arithmetic below is worked by hand from these.
GOALS = {'Brownie': 160, 'Choco': 110, 'Mimi': 170, 'Lucky': 180, 'Sandy': 260, 'Milo': 260, 'Bujang': 280, 'Coco': 250}
FUND = 'Shelter care fund'
BEARS = 'the adopter owes nothing more; the shelter absorbs the unpaid RM %d and can ask the sponsor once more'   # who bears a failed charge
DAY_MS = 86400000
results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print(('ok ' if ok else 'FAIL ') + name + (f'  [{detail}]' if detail and not ok else ''))


class Tab:
    """One visitor with empty storage, on the Sponsor tab. The staff view stays off unless asked for."""

    def __init__(self, browser, width=1366, height=768, staff=False, init_script=None, permissions=None, context=None):
        self.context = context or browser.new_context(viewport={'width': width, 'height': height}, permissions=permissions or [], bypass_csp=bool(AXE))   # the page's policy would refuse the injected axe script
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
    expected = round(float(re.search(r'([\d.]+)\s+expected to wait 100\+ days', stats).group(1)))   # the tile's own figure, as the model scores the demo shelter
    check('wording: the "expected to wait 100+ days" tile has a plain gloss', 0 < expected < 24 and f'about {expected} of these 24 animals are expected to still be waiting after 100 days' in stats, stats)
    rules = tab.js("document.querySelector('#sp-rules').textContent")   # the paragraph may sit folded under "Read more"
    check('wording: the tab says when a pledge is charged and when an unspent care gift moves', 'charged 14 days after adoption, if the pet is not returned' in rules
          and 'after 12 months unspent money moves as you chose' in rules and 'charged 14 days after adoption, if the pet is not returned' in tab.text('#sp-list'), rules)
    check('staff view: no page errors', not tab.errors, '; '.join(tab.errors)[:200])
    tab.close()


def consent_scenario_adopted(browser):
    """Coco gets RM 50 (move on) and RM 20 (care fund); Brownie, the top of the list, gets RM 140 and so has room for RM 20. Coco is adopted with RM 30 spent.
    Oldest money is spent first: RM 30 of the RM 50. Its other RM 20 moves to Brownie, the RM 20 gift goes to the care fund."""
    tab = Tab(browser, staff=True)
    check('scenario 1: the demo shelter has the goals the arithmetic was worked from', list(tab.goals().items()) == list(GOALS.items()), json.dumps(tab.goals()))
    tab.card('Coco').locator('[data-pet]').click()
    tab.page.click('.amt[data-amount="50"]')
    tab.page.click('#pay-go')
    group = tab.js("({invalid: document.querySelector('#pay-moved').getAttribute('aria-invalid'), by: document.querySelector('#pay-moved').getAttribute('aria-describedby'), role: document.querySelector('#pay-moved').getAttribute('role'), err: document.querySelector('#pay-err').textContent, focus: document.activeElement.name})")
    check('consent: paying without the choice is refused, and the error is tied to the radio group', group['invalid'] == 'true' and group['by'] == 'pay-err' and group['role'] == 'radiogroup'
          and 'Choose what happens' in group['err'] and group['focus'] == 'moved' and tab.stored('fb_ledger') is None, json.dumps(group))
    legend, options = tab.text('#pay-moved legend'), tab.page.locator('#pay-moved label').all_inner_texts()
    check('consent: the choice names the animal and offers the next animal or the care fund', legend.startswith('If Coco is adopted before this is spent')
          and [o.strip() for o in options] == ['Move it to the next animal on the list', "Give it to the shelter's care fund"] and tab.page.locator('[name=moved]:checked').count() == 0, legend)
    check('rule: the checkout says unspent money stays with a waiting animal and moves after 12 months', 'Unspent money stays with Coco while Coco waits; after 12 months unspent money moves as you chose.' in tab.text('#modal'))
    sizes = tab.js("[...document.querySelectorAll('#pay-moved label')].map(el => el.getBoundingClientRect().height)")
    check('a11y: the two choices of the checkout are at least 44 px tall', len(sizes) == 2 and all(round(h, 2) >= 44 for h in sizes), json.dumps(sizes))
    tab.page.check('[name=moved][value=next]')
    cleared = tab.js("document.querySelector('#pay-moved').hasAttribute('aria-invalid') || document.querySelector('#pay-err').textContent")
    tab.page.select_option('#pay-m', 'FPX online banking')
    tab.page.click('#pay-go')
    receipt, today = tab.text('#pay-receipt'), tab.js("new Date().toLocaleDateString('en-GB', {day: 'numeric', month: 'short', year: 'numeric'})")
    check('receipt: shows the date as "24 Dec 2026", the method and the choice', not cleared and f'Date: {today}' in receipt and re.fullmatch(r'\d{1,2} [A-Z][a-z]{2} \d{4}', today)
          and 'Paid with: FPX online banking' in receipt and 'If Coco is adopted before this is spent, or it is unspent after 12 months: move it to the next animal on the list.' in receipt, receipt)
    number = tab.js("document.querySelector('#modal .rid').textContent")
    check('a11y: the gift receipt is announced through the status node, with its number', tab.text('#sp-live') == f'Gift made: RM 50 for Coco, receipt {number}.' and number.startswith('FB-'), tab.text('#sp-live'))
    tab.page.click('#pay-x')
    tab.gift('Coco', 20, 'fund')
    tab.gift('Brownie', 140, 'next')
    before = tab.books()
    check('scenario 1: RM 210 raised, RM 70 with Coco and RM 140 with Brownie', before['raised'] == 210 and before['fund'] == {'Coco': 70, 'Brownie': 140}, json.dumps(before['fund']))
    mine = tab.text('#sp-mine')
    check('rule: "Your gifts" says when unspent money moves', 'Coco is still waiting. After 12 months unspent money moves as you chose.' in mine and 'RM 50 with Coco, not yet spent' in mine, mine[:300])

    tab.card('Coco').locator('[data-home]').click()
    tab.page.check('[name=outcome][value=adopted]')
    tab.page.fill('#out-spent', '30')
    tab.page.fill('#out-note', 'Adopted by <b id="xss">the Lee family</b> & co')
    tab.page.click('#pay-go')
    confirm = tab.text('#modal')
    check('scenario 1: the confirm step previews the split by each sponsor\'s choice', 'RM 30 already spent stays with Coco.' in confirm and 'RM 20 to Brownie' in confirm
          and "RM 20 unspent goes to the shelter's care fund, as its sponsors chose." in confirm, confirm)
    tab.page.click('#pay-go')
    after = tab.books()
    check('scenario 1: the fund is exactly Brownie RM 160 and the moved rows are spent 30, Brownie 20, care fund 20', after['fund'] == {'Brownie': GOALS['Brownie']} == {'Brownie': 160}
          and tab.moved_rows() == [('Coco', 30), ('Brownie', 20), (FUND, 20)], json.dumps(tab.moved_rows()))
    lots = [[(lot['pet'], lot['amount'], bool(lot.get('spent'))) for lot in row['lots']] for row in after['ledger'] if 'lots' in row]
    check('scenario 1: each gift follows its own choice and every ringgit is accounted for', lots == [[('Coco', 30, True), ('Brownie', 20, False)], [(FUND, 20, False)], [('Brownie', 140, False)]]
          and after['raised'] == 210, json.dumps(lots))
    day = tab.js("new Date().toLocaleDateString('en-GB', {day: 'numeric', month: 'short', year: 'numeric'})")
    mine = tab.text('#sp-mine')
    check('your gifts: a move is dated with its year', re.search(r'moved to Brownie on \d{1,2} \w{3} \d{4}', mine) is not None, mine)
    check('your gifts: says where each ringgit is now', f'RM 30 spent on Coco · RM 20 moved to Brownie on {day}' in mine and f"RM 20 given to the shelter's care fund on {day}" in mine
          and 'RM 140 with Brownie, not yet spent' in mine and 'Coco was adopted on' in mine, mine)
    staff = tab.text('#sp-staff')
    check('note: the optional reason is shown escaped to staff', 'Staff note: Adopted by <b id="xss">the Lee family</b> & co' in staff and tab.page.locator('#xss').count() == 0, staff)
    check('a11y: after the outcome focus is on the card that received the money (Brownie, now fully funded), not on <body>', tab.active()['tag'] == 'ARTICLE' and tab.active()['card'] == str(list(GOALS).index('Brownie')), json.dumps(tab.active()))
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
    check('undo: focus returns to the restored card and the status node says so', tab.active()['pet'] == str(list(GOALS).index('Coco')) and tab.text('#sp-live') == 'Outcome undone: Coco is back on the list. Gifts and pledges are as before.'
          and tab.page.locator('#sp-undo').count() == 0 and 'RM 50 with Coco, not yet spent' in tab.text('#sp-mine'), json.dumps(tab.active()))
    check('scenario 1: no page errors', not tab.errors, '; '.join(tab.errors)[:200])
    tab.close()


def consent_scenario_cascade(browser):
    """Coco: RM 100 (move on), RM 40 (care fund). Brownie: RM 145, room 15. Choco: RM 100 (care fund), room 10. Coco is transferred with RM 60 spent.
    RM 60 of the RM 100 is spent; its RM 40 goes down the list from the top as 15 + 10 + 15 (Mimi); the RM 40 gift goes to the care fund.
    Then Choco is adopted with nothing spent: the RM 100 goes to the care fund, the moved RM 10 goes on to Mimi (Brownie is full)."""
    tab = Tab(browser, staff=True)
    tab.gift('Coco', 100, 'next')
    tab.gift('Coco', 40, 'fund')
    tab.gift('Brownie', 145, 'next')
    tab.gift('Choco', 100, 'fund')
    start = tab.books()
    tab.outcome(tab.card('Coco').locator('[data-home]'), 'transferred', spent=60)
    check('scenario 2: Brownie RM 160, Choco RM 110, Mimi RM 15 after Coco leaves', tab.stored('fb_fund') == {'Brownie': 160, 'Choco': 110, 'Mimi': 15}, json.dumps(tab.stored('fb_fund')))
    check('scenario 2: the moved rows are spent 60, then 15, 10, 15 down the list and 40 to the care fund', tab.moved_rows() == [('Coco', 60), ('Brownie', 15), ('Choco', 10), ('Mimi', 15), (FUND, 40)]
          and tab.raised() == 385, json.dumps(tab.moved_rows()))
    tab.outcome(tab.card('Choco').locator('[data-home]'), 'adopted', spent=0)
    rows = tab.stored('fb_ledger')
    check('scenario 2: after Choco too, Brownie RM 160 and Mimi RM 25, with RM 100 in the care fund by choice', tab.stored('fb_fund') == {'Brownie': 160, 'Mimi': 25}
          and tab.moved_rows()[5:] == [('Mimi', 10), (FUND, 100)] and rows[-1]['method'].endswith("the sponsor chose the shelter's care fund"), json.dumps(tab.moved_rows()))
    lots = sum(lot['amount'] for row in rows if 'lots' in row for lot in row['lots'])
    day = tab.js("new Date().toLocaleDateString('en-GB', {day: 'numeric', month: 'short', year: 'numeric'})")
    tab.page.click('#sp-mine summary')
    mine = tab.text('#sp-mine')
    check('scenario 2: nothing is counted twice and all RM 385 is somewhere', tab.raised() == 385 and lots == 385
          and f'RM 60 spent on Coco · RM 15 moved to Brownie on {day} · RM 25 moved to Mimi on {day}' in mine, mine)
    # The undo stack: the two outcomes are taken back newest first, and the books are those from before both.
    last = tab.text('#sp-staff .last')
    tab.page.click('#sp-undo')
    middle = (tab.stored('fb_fund'), tab.names()[:3], tab.text('#sp-staff .last'), len(tab.stored('fb_undo')))
    check('undo stack: the first undo takes back only the newest outcome and offers the one before', 'Choco was adopted' in last and '1 earlier can follow' in last
          and middle[0] == {'Brownie': 160, 'Choco': 110, 'Mimi': 15} and 'Choco' in middle[1] and 'Coco' not in middle[1] and 'Coco was transferred' in middle[2] and middle[3] == 1, json.dumps(middle))
    tab.page.click('#sp-undo')
    end = tab.books()
    check('undo stack: the second undo takes back the outcome before it, and every book is as before both', all(end[k] == start[k] for k in ['fund', 'pledge', 'home', 'outcome', 'raised'])
          and end['ledger'][:4] == start['ledger'] and all(row.get('reversed') for row in end['ledger'][4:]) and tab.page.locator('#sp-undo').count() == 0 and tab.stored('fb_undo') == []
          and tab.names() == list(GOALS), json.dumps({k: end[k] for k in ['fund', 'home', 'outcome', 'raised']}))
    check('scenario 2: no page errors', not tab.errors, '; '.join(tab.errors)[:200])
    tab.close()


def pledges_and_failed_charge(browser):
    tab = Tab(browser, staff=True)
    tab.card('Brownie').locator('[data-fee]').click()
    dialog = tab.text('#modal')
    pressed = lambda: tab.page.locator('.amt').evaluate_all("els => els.map(el => [el.getAttribute('aria-pressed'), getComputedStyle(el.querySelector('.tick')).display !== 'none'])")
    check('a11y: the chosen chip is pressed and carries a tick, not only a colour', pressed() == [['false', False], ['false', False], ['true', True]], json.dumps(pressed()))
    terms = tab.text('#pay-terms')
    check('pledge dialog: three sentences of fine print are in view and the rest is folded under "The full rules"', terms == 'No adoption, no charge. Charged 14 days after adoption, if the pet is not returned. Cancel any time before adoption.'
          and tab.text('#pay-rules summary') == 'The full rules' and not tab.js("document.querySelector('#pay-rules').open") and 'screens the adopter' not in dialog
          and len(re.findall(r'[.?!](?:\s|$)', dialog)) <= 8, dialog)
    check('a11y: "The full rules" is at least 44 px high', tab.height('#pay-rules summary') >= 44, str(tab.height('#pay-rules summary')))
    tab.page.click('#pay-rules summary')
    rules = tab.text('#pay-rules')
    check('part pledge: the full rules say who bears a failed charge, and keep the screening sentence', 'If the charge fails: the adopter owes nothing more; the shelter absorbs the unpaid amount and can ask the sponsor once more.' in rules
          and 'A failed charge is never counted as raised.' in rules and 'The shelter meets and screens the adopter exactly as before. Only who pays the fee changes.' in rules
          and 'shelter staff refund you; the ledger keeps both rows' in rules and tab.page.locator('#pay-m option').first.inner_text() == 'Card (charge can fail)' and tab.page.locator('#pay-m').input_value() == 'Card saved now, charged later (the charge can fail)', rules)
    tab.page.click('.amt[data-amount="20"]')
    check('part pledge: the dialog says who pays the rest', tab.text('#pay-rest') == 'With this pledge: RM 20 of RM 150 pledged. The adopter pays the remaining RM 130 unless more is pledged.'
          and pressed()[0] == ['true', True] and pressed()[2] == ['false', False], tab.text('#pay-rest'))
    tab.page.click('#pay-go')
    thanks = tab.text('#modal')
    check('pledge: the receipt number is one unbreakable piece and the demo line is said once', tab.js("getComputedStyle(document.querySelector('#modal .rid')).whiteSpace") == 'nowrap'
          and thanks.lower().count('demo') == 1 and thanks.lower().count('no real money moves') == 1, thanks)
    tab.page.click('#pay-x')
    check('part pledge: the card says who pays the rest', 'RM 20 of RM 150 pledged. The adopter pays the remaining RM 130 unless more is pledged.' in tab.card('Brownie').inner_text(), tab.card('Brownie').inner_text())
    tab.pledge('Brownie', 50)
    tab.pledge('Sandy', 50)
    tab.outcome(tab.card('Brownie').locator('[data-home]'), 'adopted')
    tab.outcome(tab.card('Sandy').locator('[data-home]'), 'adopted')
    brownie = tab.page.locator('#sp-staff li', has_text='Brownie')
    brownie.locator('[data-fail]').click()
    ledger = tab.text('#sp-ledger')
    check('failed charge: each of Brownie\'s pledges reads "Charge failed" and says who bears its amount', ledger.count('Charge failed: ' + BEARS % 20) == 1 and ledger.count('Charge failed: ' + BEARS % 50) == 1
          and ledger.count('Due: charged on') == 1 and [r['status'] for r in tab.stored('fb_ledger')] == ['failed', 'failed', 'due'], ledger[:400])
    check('failed charge: focus stays in the staff view and the status node announces who bears the RM 70', tab.js("document.activeElement.closest('#sp-staff') !== null")
          and tab.text('#sp-live') == "Charge failed for Brownie's pledge: " + BEARS % 70 + '.' and brownie.locator('[data-fail]').count() == 0, tab.text('#sp-live'))
    check('failed charge: the staff row keeps the failure in view, and the second request waits for the return window', 'The charge of RM 70 failed on' in brownie.inner_text() and BEARS % 70 in brownie.inner_text()
          and 'The second request can be made once the return window has closed.' in brownie.inner_text() and brownie.locator('[data-ask]').count() == 0, brownie.inner_text())
    tab.page.click('#sp-later')
    check('failed charge: after the return window only Sandy\'s RM 50 counts; the failed RM 70 stays open for the second request', tab.raised() == 50
          and [r['status'] for r in tab.stored('fb_ledger')] == ['failed', 'failed', 'charged'] and BEARS % 70 in brownie.inner_text(), tab.text('#sp-stats'))
    check('part pledge: the ledger says who paid the rest when charged', 'Sponsors paid RM 50 of the RM 150 fee; the adopter paid the remaining RM 100' in tab.text('#sp-ledger'), tab.text('#sp-ledger')[:300])
    check('a11y: the status node announces the charge and the failed charge', 'the pledge of RM 50 was charged' in tab.text('#sp-live') and 'The charge of RM 70 failed: ' + BEARS % 70 in tab.text('#sp-live'), tab.text('#sp-live'))
    check('undo: an outcome whose pledge was charged can no longer be undone, and says why', tab.page.locator('#sp-undo').count() == 0 and 'can no longer be undone' in tab.text('#sp-staff'))
    asks = brownie.locator('[data-ask]').evaluate_all('els => els.map(el => [el.textContent, el.getAttribute("aria-label"), Math.round(el.getBoundingClientRect().height)])')
    check('second request: the staff row has "Simulate the second request" with paid and closed, 44 px high', [a[:2] for a in asks] == [['paid', 'Simulate the second request for Brownie: paid'], ['closed', 'Simulate the second request for Brownie: closed']]
          and all(a[2] >= 44 for a in asks) and 'Simulate the second request:' in brownie.inner_text(), json.dumps(asks))
    brownie.locator('[data-ask][data-result=closed]').click()
    ledger = tab.text('#sp-ledger')
    check('second request, closed: the pledge is closed, never counted, and the ledger says the shelter absorbed it', [r['status'] for r in tab.stored('fb_ledger')] == ['closed', 'closed', 'charged'] and tab.raised() == 50
          and 'Closed: the second request was not paid either. Never charged; the shelter absorbed RM 20' in ledger and 'the shelter absorbed RM 50' in ledger, ledger[:400])
    check('second request, closed: the failure stays in the staff row and is announced', 'The charge of RM 70 failed on' in brownie.inner_text() and 'not paid, so the pledge was closed and the shelter absorbed RM 70' in brownie.inner_text()
          and brownie.locator('[data-ask]').count() == 0 and 'the pledge is closed and the shelter absorbs RM 70' in tab.text('#sp-live') and tab.js("document.activeElement.closest('#sp-staff') !== null"), brownie.inner_text())

    # Undo of a "returned": the animal is away again and its pledge is due again, exactly as before the return. Then the adoption before it.
    tab.pledge('Bujang')
    standing = tab.books()
    tab.outcome(tab.card('Bujang').locator('[data-home]'), 'adopted')
    before = tab.books()
    tab.page.locator('#sp-staff li', has_text='Bujang').locator('[data-back]').click()
    tab.page.click('#pay-go')
    tab.page.click('#pay-go')
    back = 'Bujang' in tab.names() and tab.stored('fb_ledger')[-1]['status'] == 'pledged'
    tab.page.click('#sp-undo')
    check('undo: a wrong "returned" is taken back exactly', back and tab.books() == before and 'Bujang' not in tab.names() and tab.js("document.activeElement !== document.body")
          and tab.text('#sp-live') == 'Outcome undone: Bujang counts as adopted again. Gifts and pledges are as before.', json.dumps(tab.stored('fb_ledger')[-1]))
    tab.page.click('#sp-undo')
    check('undo stack: the adoption before it is taken back next, and the charged one under it stays blocked', tab.books() == standing and 'Bujang' in tab.names()
          and tab.page.locator('#sp-undo').count() == 0 and 'Sandy was adopted' in tab.text('#sp-staff .last') and 'can no longer be undone' in tab.text('#sp-staff .last'), tab.text('#sp-staff .last'))

    # The second request is paid, and the charged outcome is then corrected: a refund row, with nothing deleted.
    tab.outcome(tab.card('Bujang').locator('[data-home]'), 'adopted')
    bujang = tab.page.locator('#sp-staff li', has_text='Bujang')
    bujang.locator('[data-fail]').click()
    tab.page.click('#sp-later')
    bujang.locator('[data-ask][data-result=paid]').click()
    ledger = tab.text('#sp-ledger')
    check('second request, paid: the pledge is charged, counts as raised and says it was paid at the second request', tab.stored('fb_ledger')[-1]['status'] == 'charged' and tab.raised() == 200
          and 'at the second request, after the first charge failed' in ledger and 'paid at the second request' in bujang.inner_text() and 'RM 150 was paid and now counts as raised' in tab.text('#sp-live'), ledger[:300])
    check('correction: a charged adoption has "Correct a charged outcome" in its staff row, and focus is on it', bujang.locator('[data-correct]').inner_text() == 'Correct a charged outcome'
          and tab.js("document.activeElement.dataset.correct !== undefined") and tab.height('#sp-staff [data-correct]') >= 44)
    rows = tab.stored('fb_ledger')
    bujang.locator('[data-correct]').click()
    dialog = tab.text('#modal')
    check('correction: the dialog says a refund row is written and nothing is deleted', 'Correct a charged outcome for Bujang' in dialog and 'RM 150 is refunded to the sponsor, on a new ledger row.' in dialog
          and 'Nothing is deleted: the charged row stays in the ledger and is marked as refunded.' in dialog and dialog.lower().count('no real money moves') == 1, dialog)
    tab.page.click('#pay-go')
    refused = tab.js("({err: document.querySelector('#pay-err').textContent, invalid: document.querySelector('#out-note').getAttribute('aria-invalid'), focus: document.activeElement.id})")
    tab.page.fill('#out-note', 'Entered for the wrong animal')
    tab.page.click('#pay-go')
    after = tab.stored('fb_ledger')
    kept = [{k: v for k, v in row.items() if k not in ('status', 'at', 'chargedAt')} for row in after[:len(rows)]] == [{k: v for k, v in row.items() if k not in ('status', 'at')} for row in rows]
    check('correction: a reason is required, then a refund row is added and no row is deleted', refused == {'err': 'Give the reason for the correction.', 'invalid': 'true', 'focus': 'out-note'} and len(after) == len(rows) + 1 and kept
          and after[-2]['status'] == 'refunded' and after[-1].get('refund') is True and after[-1]['amount'] == 150 and after[-1]['id'].startswith('FB-F'), json.dumps(after[-2:]))
    ledger = tab.text('#sp-ledger')
    check('correction: the refund is not counted, the animal is back, and the ledger and the status node say so', tab.raised() == 50 and 'Bujang' in tab.names() and '−RM 150' in ledger
          and 'refunded on' in ledger and 'Paid back to the sponsor (simulated). The charged row stays in the ledger' in ledger and 'Back on the list since' in tab.card('Bujang').inner_text()
          and tab.text('#sp-live') == 'Outcome corrected: RM 150 is refunded on a new ledger row and Bujang is back on the list. Nothing was deleted.' and tab.page.locator('#sp-mine li').count() == 4, tab.text('#sp-live'))
    check('correction: the reason staff gave is on the refund row of the ledger', after[-1].get('why') == 'Entered for the wrong animal'
          and 'Refund to the sponsor, staff corrected a charged outcome: Entered for the wrong animal' in ledger, ledger[:300])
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
    key('Tab'); key('Tab')   # past "Pledge toward the rest" to "Cancel pledge FB-..."
    cancel = tab.js("document.activeElement.getAttribute('aria-label')")
    key('Enter'); key('Shift+Tab'); key('Enter')
    check('keyboard: the pledge is cancelled by its receipt number, announced, and focus is back on the card', re.fullmatch(r'Cancel pledge FB-P\w+ of RM 20 for \w+', cancel or '') and tab.stored('fb_pledge') == {} and tab.active()['pet'] == index
          and re.match(r'Pledge FB-P\w+ cancelled for', tab.text('#sp-live')) and tab.js("document.querySelector('#sp-live').dataset.same") == 'yes', f'{cancel} | {tab.text("#sp-live")}')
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


def plant(data):
    """An init script that writes `data` into storage before the app starts, as another page on the same address could."""
    return 'for (const [key, value] of Object.entries(%s)) localStorage.setItem(key, JSON.stringify(value));' % json.dumps(data)


def planted_storage(browser):
    """Storage is shared by every page on the address, so a planted value must never break the tab, show as money or travel out in a share."""
    recent = int(time.time() * 1000) - DAY_MS
    gift = {'id': 'FB-T1', 'pet': 'Coco', 'amount': 20, 'method': 'Card', 't': recent}
    bad = {'pet': 'Coco', 'outcome': 'adopted', 't': recent, 'prev': None, 'funded': 20, 'pledged': 0, 'rows': {'0': None}, 'moves': [], 'added': [], 'gone': []}
    for what, undo in [('whose row is null', bad), ('that is a list of broken records', [None, 7, bad, {'rows': 'x'}, {**bad, 'rows': {}, 'outcome': 'constructor'}])]:
        tab = Tab(browser, staff=True, init_script=plant({'fb_undo': undo, 'fb_ledger': [gift], 'fb_fund': {'Coco': 20}}))
        around = tab.js("({hero: document.querySelector('#home-meet h3')?.textContent || '', second: document.querySelectorAll('#second [data-second]').length, failed: document.querySelectorAll('.screen-error').length})")
        check(f'planted: an undo record {what} is ignored, and the tab, the Overview preview and the Paw Quest animals still show', tab.page.locator('#sp-list .pet').count() == 8 and list(GOALS)[0] in around['hero']
              and around['second'] > 0 and not around['failed'] and tab.page.locator('#sp-undo').count() == 0 and 'Last outcome' not in tab.text('#sp-staff') and tab.raised() == 20 and not tab.errors,
              json.dumps(around) + ' ' + '; '.join(tab.errors)[:200])
        tab.outcome(tab.card('Coco').locator('[data-home]'), 'adopted', spent=0)
        tab.page.click('#sp-undo')
        check(f'planted: with an undo record {what}, a new outcome is still recorded and undone', tab.stored('fb_fund') == {'Coco': 20} and tab.stored('fb_undo') == [] and 'Coco' in tab.names() and not tab.errors)
        tab.close()

    # A pet name and a method that are attacker text with a link, megabytes long: shown cut and escaped, and never shared.
    evil = '<img src=x onerror="window.pwned=1"> claim your refund at http://evil.example '
    rows = [gift, {'id': 'FB-T2', 'pet': evil + 'A' * 1500000, 'amount': 30, 'method': evil * 20, 't': recent},
            {'id': 'FB-P1' + 'B' * 500, 'pet': evil, 'amount': 10, 'method': 'Pledge', 'pledge': True, 'status': 'cancelled', 'why': evil * 20, 't': recent}]
    tab = Tab(browser, init_script=plant({'fb_ledger': rows}), permissions=['clipboard-read', 'clipboard-write'])
    shown = tab.js("document.querySelector('#sponsor').textContent")
    longest = tab.js("Math.max(...[...document.querySelectorAll('#sp-ledger td, #sp-mine li > *')].map(el => el.textContent.length))")
    check('planted: megabytes of stored text are shown cut to the lengths the app writes, and escaped', len(shown) < 20000 and 'A' * 60 not in shown and 'B' * 60 not in shown and longest < 400
          and tab.js("window.pwned === undefined && document.querySelectorAll('#sponsor img').length === 0") and tab.page.locator('#sp-mine li').count() == 3, f'{len(shown)} characters, longest cell {longest}')
    shares = tab.page.locator('#sp-mine [data-share]')
    check('planted: only the gift for one of the app\'s own animals has a Share button', shares.count() == 1 and shares.first.get_attribute('aria-label') == 'Share that you sponsored Coco')
    shares.first.click()
    tab.page.wait_for_function("() => document.querySelector('#sp-mine .shared').textContent !== ''")
    copied = tab.js('navigator.clipboard.readText()')
    tab.js("document.querySelector('#sp-mine [data-share]').dataset.share = 'FB-T2'")   # a share control pointed at the planted row
    shares.first.click()
    tab.page.wait_for_timeout(300)
    check('planted: the shared text is built from the app\'s own animal, and a planted row is never shared', 'I sponsored Coco, a dog who needs a little extra help' in copied and 'evil' not in copied
          and tab.js('navigator.clipboard.readText()') == copied and len(copied) < 200, copied[:200])
    check('planted text: no page errors', not tab.errors, '; '.join(tab.errors)[:200])
    tab.close()

    # Amounts and dates no real gift could have: ignored, so no total overflows and no date is broken.
    tab = Tab(browser, staff=True, init_script=plant({'fb_ledger': [gift, {**gift, 'id': 'FB-T3', 'amount': 1e308}, {**gift, 'id': 'FB-T4', 'amount': 1e308}, {**gift, 'id': 'FB-T5', 'amount': -5},
        {**gift, 'id': 'FB-T6', 'amount': 1000001}, {**gift, 'id': 'FB-T7', 't': 1e308}], 'fb_fund': {'Coco': 1e308, 'Brownie': 5, 'Nobody': 5}, 'fb_pledge': {'Brownie': 1e308}, 'fb_clock': 1e308,
        'fb_outcome': {'Milo': {'outcome': 'adopted', 't': 1e308}}, 'fb_home': ['Milo', 'Nobody']}))
    shown = tab.text('#sponsor')
    check('planted: amounts that are not finite, positive and under RM 1,000,000 are ignored, so nothing reads "RM ∞"', tab.raised() == 20 and not re.search(r'∞|Infinity|NaN|Invalid|e\+', shown)
          and tab.page.locator('#sp-ledger tr').count() == 2 and 'RM 0 raised' in tab.card('Coco').inner_text() and 'RM 5 raised' in tab.card('Brownie').inner_text()
          and 'Fee sponsored' not in tab.card('Brownie').inner_text() and 'days simulated' not in shown and '1 adopted' in tab.text('#sp-stats'), shown[:400])
    check('planted amounts: no page errors', not tab.errors, '; '.join(tab.errors)[:200])
    tab.close()


def planted_shapes(browser):
    """Stored rows and dates of a shape the app never writes: the row or the outcome is ignored, and every part of the tab still shows."""
    recent = int(time.time() * 1000) - DAY_MS
    gift = {'id': 'FB-T1', 'pet': 'Coco', 'amount': 20, 'method': 'Card', 't': recent}
    lot = {'pet': 'Coco', 'amount': 20, 't': recent}
    absurd = r'null|undefined|NaN|Invalid|∞|275760| on \.| on $'
    for what, lots in [('true', True), ('a record', {}), ('a text', 'x'), ('a list with null', [None]), ('a lot for an unknown animal', [{**lot, 'pet': '<b>Nobody</b>'}]),
                       ('a lot without a time', [{'pet': 'Coco', 'amount': 20}]), ('a lot dated at the end of the calendar', [{**lot, 'spent': True, 't': 8.64e15}])]:
        console = []
        context = browser.new_context(viewport={'width': 1366, 'height': 768})
        context.on('console', lambda m: console.append(m.text) if m.type == 'error' else None)
        tab = Tab(browser, staff=True, context=context, init_script=plant({'fb_ledger': [gift, {**gift, 'id': 'FB-T2', 'amount': 5, 'lots': lots}], 'fb_fund': {'Coco': 20}}))
        around = tab.js("({hero: document.querySelector('#home-meet h3')?.textContent || '', second: document.querySelectorAll('#second [data-second]').length, failed: document.querySelectorAll('.screen-error').length})")
        shown = tab.text('#sponsor')
        check(f'planted: a ledger row whose lots are {what} is ignored, and the tab, the Overview preview and the Paw Quest animals still show', tab.page.locator('#sp-list .pet').count() == 8
              and list(GOALS)[0] in around['hero'] and around['second'] > 0 and not around['failed'] and tab.page.locator('#sp-ledger tr').count() == 2 and tab.raised() == 20
              and not re.search(absurd, shown, re.M) and not tab.errors and not console, json.dumps(around) + ' ' + '; '.join(tab.errors + console)[:200])
        tab.close()

    # An adoption dated at the end of the calendar, or more than a year past the demo date, is no adoption; one inside the year is.
    for what, t, kept in [('at the end of the calendar', 8.64e15, False), ('two years from now', recent + 730 * DAY_MS, False), ('yesterday', recent, True)]:
        tab = Tab(browser, staff=True, init_script=plant({'fb_outcome': {'Coco': {'outcome': 'adopted', 't': t}}, 'fb_home': ['Coco']}))
        shown = tab.text('#sponsor')
        check(f'planted: an adoption dated {what} is {"shown with its return window" if kept else "ignored"}, and no date is absurd or empty',
              ('Coco was adopted on' in shown and re.search(r'The return window closes on \d+ \w+ 20\d\d', shown) is not None) == kept
              and not re.search(absurd, shown, re.M) and not tab.errors, shown[-400:])
        tab.close()


def two_tabs(browser):
    """The same visitor in two tabs: a control drawn before the other tab moved on must read storage again and change nothing that is settled."""
    a = Tab(browser, staff=True)
    a.pledge('Brownie')
    a.outcome(a.card('Brownie').locator('[data-home]'), 'adopted')
    offered = a.page.is_visible('#sp-undo')
    b = Tab(browser, context=a.context)
    b.page.click('#sp-later')
    charged = b.raised() == 150 and b.stored('fb_ledger')[0]['status'] == 'charged'
    a.page.click('#sp-undo')
    check('two tabs: Undo pressed after the other tab charged the pledge undoes nothing and says why', offered and charged and a.stored('fb_ledger')[0]['status'] == 'charged' and a.raised() == 150
          and 'Brownie' not in a.names() and a.stored('fb_home') == ['Brownie'] and a.text('#sp-live') == 'Nothing was undone. It can no longer be undone here: its pledge has since been charged, cancelled, closed or lapsed.'
          and a.text('#sp-news') == a.text('#sp-live') and a.page.locator('#sp-undo').count() == 0, a.text('#sp-live'))
    a.pledge('Sandy')
    a.outcome(a.card('Sandy').locator('[data-home]'), 'adopted')
    b.page.click('#sp-later')
    a.page.locator('#sp-staff li', has_text='Sandy').locator('[data-fail]').click()
    check('two tabs: a failed charge simulated after the other tab charged the pledge changes nothing', a.stored('fb_ledger')[1]['status'] == 'charged' and a.raised() == 300
          and a.text('#sp-live').startswith('Nothing was changed') and a.page.locator('#sp-staff [data-fail]').count() == 0, a.text('#sp-live'))
    a.pledge('Bujang')
    a.outcome(a.card('Bujang').locator('[data-home]'), 'adopted')
    b.page.reload()
    b.page.click('nav button[data-tab=sponsor]')
    b.page.click('#sp-undo')   # the other tab takes the adoption back; this tab still offers the same undo
    a.page.click('#sp-undo')
    check('two tabs: an Undo that the other tab already used is not applied to an older outcome', a.stored('fb_home') == ['Brownie', 'Sandy'] and len(a.stored('fb_undo')) == 2
          and a.text('#sp-live').startswith('Nothing was changed') and 'Bujang' in a.names(), a.text('#sp-live'))
    check('two tabs: no page errors', not a.errors and not b.errors, '; '.join(a.errors + b.errors)[:200])
    a.close()


def twelve_months(browser):
    """Brownie: RM 50 (move on) and RM 20 (care fund). Choco: RM 90, room 20. Nobody is adopted. After 12 months Brownie's RM 50 moves down the list
    past Brownie as 20 (Choco) + 30 (Mimi) and the RM 20 goes to the care fund; Choco's own RM 90 moves to the top of the list, Brownie."""
    tab = Tab(browser, staff=True)
    tab.gift('Brownie', 50, 'next')
    tab.gift('Brownie', 20, 'fund')
    tab.gift('Choco', 90, 'next')
    tab.page.click('#sp-later')
    check('12 months: 14 days later the unspent gifts are still with their animals', tab.stored('fb_fund') == {'Brownie': 70, 'Choco': 90} and not tab.moved_rows() and tab.text('#sp-year') == 'Simulate 12 months later')
    tab.page.click('#sp-year')
    rows = [row for row in tab.stored('fb_ledger') if row.get('moved')]
    check('12 months: unspent gifts of animals still waiting move as each sponsor chose', tab.stored('fb_fund') == {'Brownie': 90, 'Choco': 20, 'Mimi': 30}
          and tab.moved_rows() == [('Choco', 20), ('Mimi', 30), (FUND, 20), ('Brownie', 90)] and tab.raised() == 160 and tab.names()[:3] == ['Brownie', 'Choco', 'Mimi'], json.dumps(tab.moved_rows()))
    check('12 months: the ledger rows say why the money moved', [row['method'] for row in rows] == ['Moved from Brownie after 12 months unspent'] * 2
          + ["Moved from Brownie after 12 months unspent: the sponsor chose the shelter's care fund", 'Moved from Choco after 12 months unspent'], json.dumps([row['method'] for row in rows]))
    day = tab.js("new Date(Date.now() + 379 * 86400000).toLocaleDateString('en-GB', {day: 'numeric', month: 'short', year: 'numeric'})")
    mine, lots = tab.text('#sp-mine'), sum(lot['amount'] for row in tab.stored('fb_ledger') if 'lots' in row for lot in row['lots'])
    check('12 months: "Your gifts" says where each ringgit went and all RM 160 is somewhere', f'RM 20 moved to Choco on {day} · RM 30 moved to Mimi on {day}' in mine
          and f"RM 20 given to the shelter's care fund on {day}" in mine and f'RM 90 moved to Brownie on {day}' in mine and lots == 160, mine)
    check('12 months: the move is announced and the staff view shows the demo date', 'RM 70 given for Brownie was still unspent after 12 months and moved as its sponsors chose.' in tab.text('#sp-live')
          and 'RM 90 given for Choco' in tab.text('#sp-live') and '379 days simulated' in tab.text('#sp-staff') and tab.js("document.activeElement.id") == 'sp-year', tab.text('#sp-live'))
    tab.js("localStorage.setItem('fb_clock', '3640')")
    tab.page.reload()
    tab.page.click('nav button[data-tab=sponsor]')
    check('12 months: the demo clock stops at ten years', tab.page.is_disabled('#sp-later') and tab.page.is_disabled('#sp-year') and tab.raised() == 160)
    check('12 months: no page errors', not tab.errors, '; '.join(tab.errors)[:200])
    tab.close()


def date_in(tab, days):
    return tab.js("d => new Date(Date.now() + d * 86400000).toLocaleDateString('en-GB', {day: 'numeric', month: 'short', year: 'numeric'})", days)


def failed_charge_then_return(browser):
    """Bujang's RM 150 pledge fails after the adoption and Bujang is returned inside the window: the pledge stands again, in the dialog and in the ledger."""
    tab = Tab(browser, staff=True)
    tab.pledge('Bujang')
    tab.outcome(tab.card('Bujang').locator('[data-home]'), 'adopted')
    bujang = tab.page.locator('#sp-staff li', has_text='Bujang')
    bujang.locator('[data-fail]').click()
    row, closes = tab.stored('fb_ledger')[0], date_in(tab, 14)
    check('failed charge: the failure is dated on the day the charge is attempted, the day the return window closes', f'The return window closes on {closes}' in bujang.inner_text()
          and f'The charge of RM 150 failed on {closes}' in bujang.inner_text() and row['failedAt'] == tab.stored('fb_outcome')['Bujang']['t'] + 14 * DAY_MS, bujang.inner_text())
    bujang.locator('[data-back]').click()
    rule = tab.text('#out-what')
    tab.page.click('#pay-go')
    confirm = tab.text('#modal')
    tab.page.click('#pay-go')
    ledger, row = tab.text('#sp-ledger'), tab.stored('fb_ledger')[0]
    check('return after a failed charge: the dialog and the ledger state one rule, the pledge stands again', 'The pledge of RM 150 is not charged and stands again.' in confirm
          and 'also when its charge had failed' in rule and 'Not charged: the charge failed and Bujang was returned to the shelter. The pledge stands again' in ledger
          and 'Closed' not in ledger and 'never charged' not in ledger, ledger)
    check('return after a failed charge: the pledge is pledged again, counts toward the fee and can be cancelled by its sponsor', row['status'] == 'pledged' and 'failedAt' not in row
          and tab.stored('fb_pledge') == {'Bujang': 150} and 'Fee sponsored (RM 150)' in tab.card('Bujang').inner_text() and tab.card('Bujang').locator('[data-unpledge]').count() == 1
          and tab.raised() == 0, json.dumps(row))
    tab.page.click('#sp-undo')
    undone = tab.stored('fb_ledger')[0]
    check('return after a failed charge: Undo puts the failed charge back with its date', undone['status'] == 'failed' and undone['failedAt'] == undone['at']
          and 'Bujang' not in tab.names() and f'failed on {closes}' in tab.text('#sp-staff'), json.dumps(undone))
    tab.page.locator('#sp-staff li', has_text='Bujang').locator('[data-back]').click()
    tab.page.click('#pay-go')
    tab.page.click('#pay-go')
    for _ in range(7):
        tab.page.click('#sp-later')
    ledger = tab.text('#sp-ledger')
    check('lapse after a return: the ledger says what happened, not "without an adoption"', tab.stored('fb_ledger')[0]['status'] == 'lapsed' and 'without an adoption' not in ledger
          and 'Lapsed after 90 days from the pledge, never charged: the charge failed and Bujang was returned to the shelter after an adoption and was not adopted again' in ledger, ledger)
    check('failed charge then return: no page errors', not tab.errors, '; '.join(tab.errors)[:200])
    tab.close()


def correction_without_a_charge(browser):
    """Brownie: RM 20 pledged, the charge fails and the second request is not paid. Sandy: RM 50 pledged, the charge fails and is still open.
    Coco: adopted with no gift and no pledge. Each adoption was a mistake and can be corrected once its window has closed; no money was charged, so no refund is written."""
    tab = Tab(browser, staff=True)
    tab.pledge('Brownie', 20)
    tab.pledge('Sandy', 50)
    tab.outcome(tab.card('Coco').locator('[data-home]'), 'adopted')
    first = tab.stored('fb_ledger')[-1]
    confirm_row = tab.text('#sp-ledger')
    check('outcome without money: a dated zero-money row goes into the ledger, as the confirm step says', first.get('event') is True and first['amount'] == 0 and first['pet'] == 'Coco'
          and first['method'] == 'Outcome recorded by staff: Coco was adopted' and first['id'].startswith('FB-O') and 'RM 0' in confirm_row and 'No money moved' in confirm_row
          and date_in(tab, 0) in confirm_row and tab.raised() == 0 and 'Coco' not in tab.text('#sp-mine'), json.dumps(first))
    tab.outcome(tab.card('Brownie').locator('[data-home]'), 'adopted')
    tab.outcome(tab.card('Sandy').locator('[data-home]'), 'adopted')
    check('outcome with a pledge: the pledge row carries it, so no extra row is written', len(tab.stored('fb_ledger')) == 3)
    row = lambda name: tab.page.locator('#sp-staff li', has_text=name)
    row('Brownie').locator('[data-fail]').click()
    row('Sandy').locator('[data-fail]').click()
    check('correction: not offered while the return window is open', tab.page.locator('#sp-staff [data-correct]').count() == 0)
    tab.page.click('#sp-later')
    row('Brownie').locator('[data-ask][data-result=closed]').click()
    offered = [row(name).locator('[data-correct]').inner_text() for name in ('Coco', 'Brownie', 'Sandy')]
    check('correction: offered for every adoption whose return window has closed, whatever happened to the charge', offered == ['Correct this adoption'] * 3
          and tab.height('#sp-staff [data-correct]') >= 44 and tab.page.locator('#sp-undo').count() == 0, json.dumps(offered))
    before = tab.stored('fb_ledger')
    row('Brownie').locator('[data-correct]').click()
    dialog = tab.text('#modal')
    tab.page.fill('#out-note', 'Wrong kennel card <b>')
    tab.page.click('#pay-go')
    after, ledger = tab.stored('fb_ledger'), tab.text('#sp-ledger')
    check('correction, charge closed: the dialog and the ledger say that nothing was charged and nothing is refunded', 'Correct the adoption recorded for Brownie' in dialog and 'nothing was charged' in dialog
          and 'It refunds nothing, because no money was charged.' in dialog and tab.page.locator('#sp-ledger b').count() == 0
          and 'Staff corrected an adoption recorded by mistake, nothing was charged so nothing is refunded: Wrong kennel card <b>' in ledger and '−RM' not in ledger, dialog)
    check('correction, charge closed: one zero-money correction row is added, no refund row, and Brownie is back', len(after) == len(before) + 1 and after[:-1] == before
          and after[-1].get('event') is True and after[-1]['amount'] == 0 and after[-1]['why'] == 'Wrong kennel card <b>' and not any(r.get('refund') for r in after)
          and 'Brownie' in tab.names() and 'Back on the list since' in tab.card('Brownie').inner_text() and tab.raised() == 0
          and tab.text('#sp-live') == 'Outcome corrected: a correction row without money is in the ledger and Brownie is back on the list. Nothing was deleted.', tab.text('#sp-live'))
    row('Sandy').locator('[data-correct]').click()
    dialog = tab.text('#modal')
    tab.page.fill('#out-note', 'Adopter withdrew before pickup')
    tab.page.click('#pay-go')
    ledger = tab.text('#sp-ledger')
    check('correction, charge failed and still open: the failed charge is closed and the ledger says why', 'The failed charge of RM 50 is closed and never asked for again.' in dialog
          and tab.stored('fb_ledger')[1]['status'] == 'closed' and 'Closed, never charged: the charge had failed when staff corrected the adoption' in ledger
          and 'Adopter withdrew before pickup' in ledger and 'Sandy' in tab.names() and tab.raised() == 0, ledger[:400])
    row('Coco').locator('[data-correct]').click()
    tab.page.fill('#out-note', 'Recorded for the wrong animal')
    tab.page.click('#pay-go')
    check('correction, no pledge at all: Coco is back, and the corrected adoption can no longer be undone', 'Coco' in tab.names() and tab.page.locator('#sp-staff .pending').count() == 0
          and tab.page.locator('#sp-undo').count() == 0 and tab.stored('fb_ledger')[-1]['why'] == 'Recorded for the wrong animal' and tab.stored('fb_home') == [], tab.text('#sp-staff'))
    tab.page.reload()
    tab.page.click('nav button[data-tab=sponsor]')
    tab.page.wait_for_selector('#sp-list .pet')
    check('correction: the zero-money rows are still in the ledger after a reload', sum(1 for r in tab.stored('fb_ledger') if r.get('event')) == 4 and tab.page.locator('#sp-ledger tr').count() == 7
          and tab.page.locator('#sp-mine li').count() == 2, str(tab.page.locator('#sp-ledger tr').count()))
    check('correction without a charge: no page errors', not tab.errors, '; '.join(tab.errors)[:200])
    tab.close()


def spending(browser):
    """Brownie: RM 50 (move on) then RM 20 (care fund); staff record RM 30 spent. Milo: RM 40, RM 15 recorded as spent, then adopted with RM 5 more spent: RM 20 moves to Brownie, the top of the list.
    After 12 months only the RM 60 unspent with Brownie moves, 40 to Choco and 20 to the care fund, and no ringgit is made or lost."""
    tab = Tab(browser, staff=True)
    check('spending: no "Record spending" control on a card without unspent gifts', tab.page.locator('#sp-list [data-spend]').count() == 0)
    tab.gift('Brownie', 50, 'next')
    tab.gift('Brownie', 20, 'fund')
    tab.gift('Milo', 40, 'next')
    control = tab.card('Brownie').locator('[data-spend]')
    check('spending: a card with unspent gifts has "Record spending (shelter staff)", 44 px high', control.inner_text() == 'Record spending (shelter staff)' and tab.page.locator('#sp-list [data-spend]').count() == 2
          and control.get_attribute('aria-label') == 'Record spending (shelter staff) for Brownie' and control.evaluate('el => el.getBoundingClientRect().height') >= 43.99)
    control.click()
    dialog = tab.text('#modal')
    tab.page.fill('#spend-amount', '71')
    tab.page.click('#pay-go')
    too_much = tab.js("({err: document.querySelector('#pay-err').textContent, invalid: document.querySelector('#spend-amount').getAttribute('aria-invalid'), focus: document.activeElement.id})")
    tab.page.fill('#spend-amount', '30')
    tab.page.click('#pay-go')
    no_reason = tab.js("({err: document.querySelector('#pay-err').textContent, focus: document.activeElement.id})")
    check('spending: the amount is at most what was raised and is not yet spent, and what it was for is required', 'RM 70 given for Brownie is not yet spent.' in dialog
          and too_much == {'err': 'Enter a whole amount between RM 1 and RM 70.', 'invalid': 'true', 'focus': 'spend-amount'}
          and no_reason == {'err': 'Say what the money was spent on.', 'focus': 'spend-what'} and len(tab.stored('fb_ledger')) == 3, json.dumps([too_much, no_reason]))
    if AXE:
        tab.page.add_script_tag(path=AXE)
        found = tab.js("axe.run(document.querySelector('#modal')).then(r => r.violations.map(v => v.id))")
    check('a11y: the spending dialog has no axe violations', AXE and not found, AXE_MISSING if not AXE else json.dumps(found))
    tab.page.fill('#spend-what', 'Vet check & deworming <i>')
    tab.page.click('#pay-go')
    rows, ledger, mine = tab.stored('fb_ledger'), tab.text('#sp-ledger'), tab.text('#sp-mine')
    check('spending: a dated ledger row says the amount and what it was for, and is not counted as raised again', rows[-1]['amount'] == 30 and rows[-1].get('moved') is True and rows[-1]['id'].startswith('FB-S')
          and "Spent on Brownie's care: Vet check & deworming <i>" in ledger and date_in(tab, 0) in ledger and tab.page.locator('#sp-ledger i').count() == 0 and tab.raised() == 110
          and tab.stored('fb_fund') == {'Brownie': 70, 'Milo': 40}, ledger[:300])
    check('spending: the card, "Your gifts" and the status node say it, oldest gift first', "RM 30 of it spent on Brownie's care so far." in tab.card('Brownie').inner_text() and 'RM 30 spent on Brownie · RM 20 with Brownie, not yet spent' in mine
          and tab.text('#sp-live') == "Spending recorded: RM 30 on Brownie's care, on a new ledger row. RM 40 given for Brownie is still unspent." and tab.active()['card'] == '0', tab.text('#sp-live'))
    tab.card('Brownie').locator('[data-spend]').click()
    check('spending: the next record is limited to what is left', 'RM 40 given for Brownie is not yet spent.' in tab.text('#modal') and tab.page.get_attribute('#spend-amount', 'max') == '40')
    tab.page.keyboard.press('Escape')
    tab.card('Milo').locator('[data-spend]').click()
    tab.page.fill('#spend-amount', '15')
    tab.page.fill('#spend-what', 'Flea treatment')
    tab.page.click('#pay-go')
    tab.card('Milo').locator('[data-home]').click()
    tab.page.check('[name=outcome][value=adopted]')
    limit = tab.page.get_attribute('#out-spent', 'max')
    tab.page.fill('#out-spent', '5')
    tab.page.click('#pay-go')
    confirm = tab.text('#modal')
    tab.page.click('#pay-go')
    lots = sum(lot['amount'] for r in tab.stored('fb_ledger') if 'lots' in r for lot in r['lots'])
    check('spending: when the animal leaves, only what is not yet spent can be spent or moved', limit == '25' and 'RM 15 recorded as spent earlier stays with Milo.' in confirm and 'RM 20 to Brownie' in confirm
          and tab.moved_rows() == [('Brownie', 30), ('Milo', 15), ('Milo', 5), ('Brownie', 20)] and tab.stored('fb_fund') == {'Brownie': 90} and lots == 110 and tab.raised() == 110, json.dumps(tab.moved_rows()))
    tab.gift('Bujang', 10, 'next')
    tab.card('Bujang').locator('[data-spend]').click()
    tab.page.fill('#spend-amount', '10')
    tab.page.fill('#spend-what', 'Food')
    tab.page.click('#pay-go')
    check('spending: an outcome recorded before it can no longer be undone, and the staff view says why', tab.page.locator('#sp-undo').count() == 0
          and 'gifts have moved between animals or been spent since' in tab.text('#sp-staff .last') and tab.card('Bujang').locator('[data-spend]').count() == 0, tab.text('#sp-staff .last'))
    tab.page.click('#sp-year')
    lots = sum(lot['amount'] for r in tab.stored('fb_ledger') if 'lots' in r for lot in r['lots'])
    check('spending: after 12 months the spent RM 30 stays with Brownie and only the unspent money moves', tab.moved_rows()[5:] == [('Choco', 40), (FUND, 20)] and tab.stored('fb_fund') == {'Brownie': 30, 'Choco': 40, 'Bujang': 10}
          and lots == 120 and tab.raised() == 120 and 'RM 60 given for Brownie was still unspent after 12 months' in tab.text('#sp-live'), json.dumps([tab.moved_rows(), tab.stored('fb_fund')]))
    check('spending: no page errors', not tab.errors, '; '.join(tab.errors)[:200])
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
        for scenario in [staff_view, consent_scenario_adopted, consent_scenario_cascade, pledges_and_failed_charge, keyboard_pledge, errors_and_failed_save, share_and_reset,
                         planted_storage, planted_shapes, two_tabs, twelve_months, failed_charge_then_return, correction_without_a_charge, spending, narrow]:
            try:
                scenario(browser)
            except Exception as e:   # a broken step fails its scenario and the others still run
                check(f'{scenario.__name__}: ran to the end', False, str(e).splitlines()[0][:200])
        browser.close()
    finish(results)


if __name__ == '__main__':
    main()
