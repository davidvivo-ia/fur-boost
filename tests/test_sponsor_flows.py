"""Sponsor tab, the flows: staff-recorded outcomes, pooled pledges, sponsor labels, ledger dates, "Your gifts", the demo checkout, copy and look.

Serve docs/ locally, then run:  python tests/test_sponsor_flows.py http://localhost:8765/
Needs Playwright for Python; the browser is chosen in tests/common.py. The pages are opened with bypass_csp, as in the other
flow files; the Content-Security-Policy itself is tested in tests/test_shell.py.
"""
import json, re, sys, time, urllib.parse
from playwright.sync_api import sync_playwright
from common import finish, launch

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765/'
NAMES = ['Mochi', 'Bobby', 'Coco', 'Lucky', 'Oreo', 'Milo', 'Kiki', 'Snowy', 'Brownie', 'Tiger', 'Lily', 'Max', 'Putih', 'Comel',
         'Ginger', 'Rocky', 'Bella', 'Tompok', 'Luna', 'Bujang', 'Choco', 'Leo', 'Mimi', 'Sandy']
DATE = r'\d{1,2} [A-Z][a-z]{2} \d{4}'   # every date reads "24 Dec 2026", on every device
RECENT = int(time.time() * 1000) - 30 * 86400000   # a stored gift must be younger than 12 months, or it has already moved on
results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print(('ok ' if ok else 'FAIL ') + name + (f'  [{detail}]' if detail and not ok else ''))


class Tab:
    """One visitor with empty storage, on the Sponsor tab."""

    def __init__(self, browser, width=1366, height=768, storage=None):
        self.context = browser.new_context(bypass_csp=True, viewport={'width': width, 'height': height})
        self.page = self.context.new_page()
        self.errors = []
        self.page.on('pageerror', lambda e: self.errors.append(str(e)))
        self.page.on('dialog', lambda d: (self.errors.append('browser dialog: ' + d.message), d.dismiss()))
        self.page.goto(URL)
        if storage:
            self.page.evaluate('s => Object.entries(s).forEach(([k, v]) => localStorage.setItem(k, JSON.stringify(v)))', storage)
            self.page.reload()
        self.page.wait_for_selector('#home-kpi .stat', state='attached')
        self.page.click('nav button[data-tab=sponsor]')
        self.page.wait_for_selector('#sp-list .pet')

    def text(self, selector):
        return self.page.inner_text(selector)

    def stored(self, key):
        return self.page.evaluate('k => JSON.parse(localStorage.getItem(k))', key)

    def raised(self):
        return int(re.search(r'RM ([\d,]+)\s*raised so far', self.text('#sp-stats')).group(1).replace(',', ''))

    def card(self, name):
        return self.page.locator('#sp-list article', has=self.page.locator('.pet-head b', has_text=re.compile(f'^{name}$')))

    def names(self):
        return self.page.locator('#sp-list .pet-head b').all_inner_texts()

    def goals(self):
        labels = self.page.locator('#sp-list .meter').evaluate_all('els => els.map(el => el.getAttribute("aria-label"))')
        return dict(zip(self.names(), [int(re.search(r'of RM (\d+)', label).group(1)) for label in labels]))

    def fee_pet(self):
        return self.page.locator('#sp-list article:has([data-fee]) .pet-head b').first.inner_text()

    def staff(self):
        """Switches the shelter staff view on: only then do the cards carry a "Record outcome" control."""
        self.page.check('#sp-staff-on')

    def gift(self, name, amount):
        self.card(name).locator('[data-pet]').click()
        self.page.click('.other summary')
        self.page.fill('#amt-custom', str(amount))
        self.page.check('[name=moved][value=next]')   # the sponsor's choice is required: here the gift moves to the next animal
        self.page.click('#pay-go')
        self.page.click('#pay-x')

    def pledge(self, name, chip=None):
        self.card(name).locator('[data-fee]').click()
        if chip:
            self.page.click(f'.amt[data-amount="{chip}"]')
        self.page.click('#pay-go')
        self.page.click('#pay-x')

    def outcome(self, opener, value, spent=None):
        opener.click()
        self.page.check(f'[name=outcome][value={value}]')
        if spent is not None:
            self.page.fill('#out-spent', str(spent))
        self.page.click('#pay-go')
        self.page.click('#pay-go')

    def later(self, times=1):
        for _ in range(times):
            self.page.click('#sp-later')

    def overflow(self, selector='html'):
        return self.page.evaluate('s => { const el = document.querySelector(s); return el.scrollWidth - el.clientWidth; }', selector)

    def close(self):
        self.context.close()


def sponsor_cards(browser):
    tab = Tab(browser)
    cards, chips = tab.text('#sp-list'), ' | '.join(tab.page.locator('#sp-list .chip').all_inner_texts())
    check('cards: the chip is a plain label, not a percentage and a band', 'wait 100+ days' in chips and '%' not in chips and '· High' not in cards, chips)
    small = tab.page.locator('#sp-list .wait small').first
    check('cards: the percentage stays in smaller text beside the label', re.fullmatch(r'\d+% chance', small.inner_text()) is not None
          and small.evaluate('el => parseFloat(getComputedStyle(el).fontSize) < parseFloat(getComputedStyle(el.closest(".pet")).fontSize)'), small.inner_text())
    check('cards: the public one-click "went home early" button is gone, and no card has a staff control while the staff view is off',
          'went home early' not in cards and tab.page.locator('#sp-list [data-home]').count() == 0 and 'Record outcome' not in cards and not tab.page.is_checked('#sp-staff-on'))
    check('your gifts: hidden until this device has given', not tab.page.is_visible('#sp-mine'))
    tab.staff()
    check('cards: with the staff view switched on every card has "Record outcome (shelter staff)"', tab.page.locator('#sp-list [data-home]').count() == 8
          and all(t == 'Record outcome (shelter staff)' for t in tab.page.locator('#sp-list [data-home]').all_inner_texts()) and tab.stored('fb_staff') is True)
    source = tab.page.evaluate("fetch('js/sponsor.js').then(r => r.text())")
    check('wording: the word "sandbox" is gone from the sponsor module and the tab', 'sandbox' not in source.lower() and 'sandbox' not in (cards + tab.text('#sp-stats')).lower())
    check('cards: no page errors', not tab.errors, '; '.join(tab.errors)[:200])
    tab.close()


def staff_outcome_and_rollover(browser):
    tab = Tab(browser)
    goals = tab.goals()
    first, second = tab.names()[:2]
    tab.gift(first, 1000)
    tab.gift(second, goals[second] - 30)
    raised = tab.raised()
    check('rollover: the test gifts fill the first goal and leave RM 30 of the second', raised == goals[first] + goals[second] - 30, str(raised))
    tab.staff()

    tab.card(first).locator('[data-home]').click()
    dialog = tab.text('#modal')
    check('outcome: the staff dialog opens with the four outcomes and says it is for staff', all(w in dialog for w in ['Adopted', 'Returned after adoption', 'Transferred', 'Died', 'shelter staff only'])
          and tab.page.locator('[name=outcome]').count() == 4, dialog[:200])
    check('outcome: each outcome shows its rule', 'only up to what is left of that animal\'s goal' in dialog and 'charged after a 14-day return window' in dialog
          and 'not charged and stands again' in dialog and dialog.count('cancelled and never charged') == 2, dialog[:400])
    check('outcome: "returned" cannot be chosen for an animal that was not adopted', tab.page.is_disabled('[name=outcome][value=returned]'))
    tab.page.click('#pay-go')
    check('outcome: nothing is recorded without a choice', 'Choose an outcome first' in tab.text('#pay-err') and first in tab.names())
    tab.page.check('[name=outcome][value=adopted]')
    tab.page.fill('#out-spent', '10')
    tab.page.click('#pay-go')
    confirm = tab.text('#modal')
    check('outcome: a confirm step states what will happen before anything is recorded', f'Confirm: {first} was adopted' in confirm and 'RM 10 already spent stays' in confirm
          and first in tab.names() and tab.stored('fb_home') is None, confirm[:300])
    tab.page.click('#pay-back')
    check('outcome: Back returns to the choice and keeps it', tab.page.is_checked('[name=outcome][value=adopted]') and tab.page.input_value('#out-spent') == '10')
    tab.page.keyboard.press('Escape')
    check('outcome: Escape closes the dialog and records nothing', not tab.page.is_visible('#modal') and first in tab.names() and tab.stored('fb_home') is None)

    tab.outcome(tab.card(first).locator('[data-home]'), 'adopted', spent=10)
    fund, ledger = tab.stored('fb_fund'), tab.stored('fb_ledger')
    moves = [row for row in ledger if row['method'].startswith(f'Moved from {first}')]
    check('rollover: the next animal receives only what is left of its goal', fund.get(second) == goals[second] and moves[0]['pet'] == second and moves[0]['amount'] == 30, json.dumps(fund))
    check('rollover: the rest goes further down the list and no goal is overfilled', len(moves) >= 2 and all(fund[name] <= goals[name] for name in fund)
          and sum(row['amount'] for row in moves) == goals[first] - 10, json.dumps(moves)[:300])
    spent = [row for row in ledger if row['method'].startswith('Already spent')]
    check('rollover: what was already spent stays with the adopted animal, and nothing is left in its goal', len(spent) == 1 and spent[0]['pet'] == first and spent[0]['amount'] == 10 and first not in fund)
    check('rollover: moved money is not counted as raised again', tab.raised() == raised and first not in tab.names() and '1 adopted' in tab.text('#sp-stats'), tab.text('#sp-stats'))
    mine = tab.text('#sp-mine')
    check('your gifts: lists each gift with its date and what became of it', 'Your gifts' in mine and tab.page.locator('#sp-mine .mine li').count() == 2 and re.search(DATE, mine)
          and f'{first} was adopted' in mine and f'{second} is still waiting' in mine, mine[:300])
    check('rollover: no page errors', not tab.errors, '; '.join(tab.errors)[:200])
    tab.close()

    # No animal on the list has room: the unspent gift goes to the shelter's care fund and does not stay on the departed animal.
    tab = Tab(browser, storage={'fb_fund': {name: 100000 for name in NAMES}})
    target = tab.names()[0]
    tab.page.evaluate("""name => { const fund = JSON.parse(localStorage.fb_fund); fund[name] = 20; localStorage.fb_fund = JSON.stringify(fund);
        localStorage.fb_ledger = JSON.stringify([{id: 'FB-T1', pet: name, amount: 20, method: 'Card', t: Date.now() - 86400000}]); }""", target)
    tab.page.reload()
    tab.page.wait_for_selector('#sp-list .pet')
    tab.staff()
    tab.outcome(tab.card(target).locator('[data-home]'), 'transferred', spent=0)
    last = tab.stored('fb_ledger')[-1]
    check('rollover: with no room anywhere the gift goes to the care fund, not back to the departed animal', target not in tab.stored('fb_fund') and last['pet'] == 'Shelter care fund'
          and last['amount'] == 20 and '1 transferred' in tab.text('#sp-stats'), json.dumps(last))
    tab.close()


def pledges(browser):
    tab = Tab(browser)
    pet = tab.fee_pet()
    card = tab.card(pet)
    card.locator('[data-fee]').click()
    dialog = tab.text('#modal')
    check('pledge: the dialog starts with "Demo: no real money moves."', dialog.strip().startswith('DEMO: NO REAL MONEY MOVES.') or dialog.strip().startswith('Demo: no real money moves.'), dialog[:60])
    check('pledge: chips offer RM 20, RM 50 and the rest of the fee', tab.page.locator('.amt').all_inner_texts() == ['RM 20', 'RM 50', 'The rest: RM 150'])
    check('pledge: the demo line is said once in the dialog', dialog.lower().count('no real money moves') == 1 and dialog.lower().count('demo') == 2, dialog)   # the line and "Pledge RM 150 (demo)"
    tab.page.click('#pay-rules summary')   # the fine print beyond three sentences is folded under "The full rules"
    rules = tab.text('#pay-rules')
    check('pledge: the full rules are honest about charging later', 'card authorisation or an e-mandate' in rules and 'FPX and DuitNow QR are pay-now' in rules
          and tab.page.locator('#pay-m option').all_inner_texts() == ['Card (charge can fail)', 'Bank e-mandate']
          and tab.page.locator('#pay-m option').evaluate_all('options => options.map(o => o.value)') == ['Card saved now, charged later (the charge can fail)', 'Bank e-mandate (direct debit)'], rules[-400:])
    check('pledge: the screening sentence is kept in the full rules', 'The shelter meets and screens the adopter exactly as before. Only who pays the fee changes.' in rules
          and 'only on the day the return window closes' in rules and 'not an experiment' in rules, rules)
    tab.page.click('.amt[data-amount="20"]')
    tab.page.click('#pay-go')
    tab.page.click('#pay-x')
    text = card.inner_text()
    check('pledge: a part pledge shows "RM 20 of RM 150 pledged" and does not say the fee is covered', 'RM 20 of RM 150 pledged' in text and 'Fee sponsored' not in text
          and 'Free to adopt' not in text and 'The adopter pays the remaining RM 130 unless more is pledged.' in text, text)
    check('pledge: the card says when a pledge lapses', 'lapses after 90 days if not adopted' in text)
    tab.pledge(pet, 50)
    card.locator('[data-fee]').click()
    chips = tab.page.locator('.amt').all_inner_texts()
    tab.page.click('#pay-go')
    tab.page.click('#pay-x')
    text = card.inner_text()
    check('pledge: pledges pool and the last one is capped at what is left of the fee', chips == ['RM 20', 'RM 50', 'The rest: RM 80'] and tab.stored('fb_pledge')[pet] == 150
          and 'RM 150 of RM 150 pledged' in text and card.locator('[data-fee]').count() == 0, ' | '.join(chips))
    check('pledge: a fully pledged fee reads "Fee sponsored (RM 150). Interview and home check still apply."', 'Fee sponsored (RM 150). Interview and home check still apply.' in text, text)
    check('pledge: a pledge moves no money', tab.raised() == 0 and tab.text('#sp-ledger').count('Not charged yet') == 3)

    # Adopted: the pledge is due, then charged after the return window, on its own row.
    tab.staff()
    tab.outcome(card.locator('[data-home]'), 'adopted')
    ledger = tab.text('#sp-ledger')
    check('adopted: the pledge rows turn to "Due" and nothing is charged yet', ledger.count('Due: charged on') == 3 and 'Not charged yet' not in ledger and tab.raised() == 0
          and len(tab.stored('fb_ledger')) == 3, ledger[:300])
    staff = tab.text('#sp-staff')
    check('adopted: the staff area lists the adoption and its return window', f'{pet} was adopted on' in staff and 'pledge of RM 150 is charged' in staff and 'Simulate 14 days later' in staff, staff)
    tab.later()
    ledger = tab.text('#sp-ledger')
    check('adopted: 14 days later the original rows say "Charged" and no second row is added', ledger.count('Charged on') == 3 and 'Not charged yet' not in ledger and 'Due:' not in ledger
          and len(tab.stored('fb_ledger')) == 3 and tab.raised() == 150, ledger[:300])
    check('adopted: the sponsor sees the charge under "Your gifts"', 'Charged on' in tab.text('#sp-mine') and 'was charged' in tab.text('#sp-news'))
    check('pledge: no page errors', not tab.errors, '; '.join(tab.errors)[:200])
    tab.close()


def returned_cancelled_lapsed(browser):
    # Returned inside the return window: not charged, the pledge stands again and the animal is back.
    tab = Tab(browser)
    pet = tab.fee_pet()
    tab.pledge(pet)
    tab.staff()
    tab.outcome(tab.card(pet).locator('[data-home]'), 'adopted')
    tab.page.click('#sp-staff [data-back]')
    check('returned: only "returned" can be chosen for an adopted animal', tab.page.is_checked('[name=outcome][value=returned]')
          and all(tab.page.is_disabled(f'[name=outcome][value={v}]') for v in ['adopted', 'transferred', 'died']))
    tab.page.click('#pay-go')
    tab.page.click('#pay-go')
    ledger, card = tab.text('#sp-ledger'), tab.card(pet).inner_text()
    check('returned: the pledge is not charged and stands again, and the animal is back on the list', 'Not charged:' in ledger and 'The pledge stands again' in ledger
          and 'Fee sponsored (RM 150)' in card and 'Returned to the shelter on' in card and tab.raised() == 0, ledger[:300])
    tab.later()
    check('returned: 14 days later the pledge is still not charged', tab.raised() == 0 and 'Charged on' not in tab.text('#sp-ledger'))
    tab.later(6)
    ledger = tab.text('#sp-ledger')
    check('lapse: after 90 days without an adoption the pledge lapses, uncharged', 'Lapsed after 90 days' in ledger and tab.raised() == 0 and pet not in (tab.stored('fb_pledge') or {})
          and 'Fee sponsored' not in tab.card(pet).inner_text(), ledger[:300])
    check('lapse: a pledge that was adopted, then returned, says so instead of "without an adoption"', 'without an adoption' not in ledger
          and f'never charged: {pet} was returned to the shelter after an adoption and was not adopted again' in ledger, ledger[:300])
    tab.close()

    # Cancel my pledge, then transferred and died.
    tab = Tab(browser)
    pet = tab.fee_pet()
    tab.pledge(pet, 50)
    tab.staff()
    tab.pledge(pet, 20)
    first, second = [row['id'] for row in tab.stored('fb_ledger')]
    buttons = tab.card(pet).locator('[data-unpledge]')
    check('cancel: each pledge has its own button, named by its receipt number', buttons.all_inner_texts() == [f'Cancel pledge {first}', f'Cancel pledge {second}']
          and buttons.first.get_attribute('aria-label') == f'Cancel pledge {first} of RM 50 for {pet}' and first != second, ' | '.join(buttons.all_inner_texts()))
    buttons.first.click()
    asked = tab.text('#modal')
    tab.page.click('#pay-x')
    kept = 'RM 70 of RM 150 pledged' in tab.card(pet).inner_text()
    buttons.first.click()
    confirm = tab.text('#pay-go')
    tab.page.click('#pay-go')
    ledger, rows = tab.text('#sp-ledger'), tab.stored('fb_ledger')
    check('cancel: "Cancel pledge FB-..." asks first, then cancels that pledge only', 'has not been charged' in asked and f'Cancel pledge {first} for {pet}?' in asked and 'No other pledge is changed.' in asked
          and kept and confirm == f'Cancel pledge {first}' and [row['status'] for row in rows] == ['cancelled', 'pledged'] and ledger.count('Cancelled, never charged: by the sponsor') == 1
          and tab.stored('fb_pledge') == {pet: 20} and 'RM 20 of RM 150 pledged' in tab.card(pet).inner_text() and buttons.all_inner_texts() == [f'Cancel pledge {second}'], ledger[:300])
    buttons.first.click()
    tab.page.click('#pay-go')
    check('cancel: with the last pledge cancelled the fee is open again', 'pledged' not in tab.card(pet).inner_text() and buttons.count() == 0 and len(tab.stored('fb_ledger')) == 2
          and tab.stored('fb_pledge') == {})
    for outcome, word in [('transferred', 'was transferred'), ('died', 'died')]:
        pet = tab.fee_pet()
        tab.pledge(pet)
        tab.outcome(tab.card(pet).locator('[data-home]'), outcome)
        row = [r for r in tab.stored('fb_ledger') if r['pet'] == pet][-1]
        check(f'{outcome}: the pledge is cancelled and never charged', row['status'] == 'cancelled' and f'Cancelled, never charged: {pet} {word}' in tab.text('#sp-ledger')
              and pet not in tab.stored('fb_pledge') and pet not in tab.names(), json.dumps(row))
    tab.page.evaluate("localStorage.setItem('fb_clock', '28')")
    tab.page.reload()
    tab.page.wait_for_selector('#sp-list .pet')
    check('transferred or died: nothing is charged later either', tab.raised() == 0 and 'Charged on' not in tab.text('#sp-ledger') and '1 transferred, 1 died' in tab.text('#sp-stats'), tab.text('#sp-stats'))
    check('outcomes: no page errors', not tab.errors, '; '.join(tab.errors)[:200])

    # Reset demo clears the new keys too.
    before = sorted(k for k in tab.page.evaluate('Object.keys(localStorage)') if k.startswith('fb_'))
    tab.page.click('footer [data-reset=ask]')
    tab.page.click('footer [data-reset=yes]')
    tab.page.wait_for_selector('#sp-list .pet')
    after = [k for k in tab.page.evaluate('Object.keys(localStorage)') if k != 'fb_theme']
    check('reset: Reset demo clears the outcomes and the simulated days', 'fb_outcome' in before and 'fb_clock' in before and not after and tab.page.locator('#sp-list .pet').count() == 8
          and not tab.page.is_visible('#sp-staff'), f'{before} -> {after}')
    tab.close()


def ledger_rows(browser):
    rows = [{'id': f'FB-T{i}', 'pet': NAMES[i], 'amount': 10 + i, 'method': 'Card', 't': RECENT + i * 86400000} for i in range(9)]
    tab = Tab(browser, storage={'fb_ledger': rows, 'fb_fund': {NAMES[i]: 10 + i for i in range(9)}})
    count = lambda: tab.page.locator('#sp-ledger tr').count() - 1
    dates = tab.page.locator('#sp-ledger tr td:first-child').all_inner_texts()
    expected = tab.page.evaluate("t => new Date(t).toLocaleDateString('en-GB', {day: 'numeric', month: 'short', year: 'numeric'})", RECENT + 8 * 86400000)
    check('ledger: every row carries its date as "24 Dec 2026", whatever the device\'s language', len(dates) == 6 and dates[0] == expected and all(re.fullmatch(DATE, d) for d in dates), ' | '.join(dates))
    check('ledger: the heading is "Ledger"', tab.text('#sp-ledger h3') == 'Ledger')
    check('ledger: the last 6 rows are shown with a "Show all" control', count() == 6 and tab.text('#sp-all') == 'Show all 9')
    tab.page.click('#sp-all')
    check('ledger: "Show all" shows every row and can fold back', count() == 9 and tab.page.get_attribute('#sp-all', 'aria-expanded') == 'true' and 'FB-T0' in tab.text('#sp-ledger'))
    check('your gifts: the newest three are shown and the earlier ones unfold', tab.page.locator('#sp-mine .mine li:visible').count() == 3 and 'Show 6 earlier' in tab.text('#sp-mine'))
    check('ledger: no page errors', not tab.errors, '; '.join(tab.errors)[:200])
    tab.close()


def checkout(browser):
    tab = Tab(browser, 390, 844)
    first = tab.names()[0]
    tab.card(first).locator('[data-pet]').click()
    dialog = tab.text('#modal')
    check('checkout: the dialog starts with "Demo: no real money moves." and says it once', dialog.strip().lower().startswith('demo: no real money moves.') and dialog.lower().count('no real') == 1, dialog[:60])
    check('checkout: the chance reads "chance of waiting 100+ days"', re.search(r'has a \d+% chance of waiting 100\+ days\.', dialog), dialog[:200])
    check('checkout: the QR option names Touch \'n Go eWallet', tab.page.locator('#pay-m option').all_inner_texts()[0] == "Touch 'n Go eWallet" and tab.page.locator('#pay-m option').first.get_attribute('value') == "Touch 'n Go eWallet (DuitNow QR)")
    check('checkout: the vet-care sentence is out of the pay step', 'vet care does not go with a shorter wait' not in dialog and 'What a care gift does and does not do' in dialog
          and not tab.page.evaluate("document.querySelector('.does').open"))
    box = tab.page.evaluate("""() => { const note = document.querySelector('.dialog .note.last').getBoundingClientRect(), foot = document.querySelector('.dialog .foot').getBoundingClientRect(),
        dialog = document.querySelector('.dialog'); dialog.scrollTop = dialog.scrollHeight;
        const n2 = document.querySelector('.dialog .note.last').getBoundingClientRect(), f2 = document.querySelector('.dialog .foot').getBoundingClientRect();
        return {note: n2.bottom, foot: f2.top, scroll: dialog.scrollHeight - dialog.clientHeight}; return {note: note.bottom, foot: foot.top, scroll: dialog.scrollHeight - dialog.clientHeight}; }""")
    check('checkout: on a 390x844 screen the last note scrolls clear of the sticky Pay bar', box['note'] <= box['foot'] + 1 and 'Pay (demo)' in dialog, json.dumps(box))
    tab.page.click('.does summary')
    check('checkout: the collapsed section holds the vet-care sentence', 'vet care does not go with a shorter wait' in tab.text('.does'))
    tab.page.click('#pay-go')
    check('checkout: paying is refused until the sponsor chooses where the gift goes if the animal is adopted first', 'Choose what happens to your gift' in tab.text('#pay-err')
          and 'Receipt' not in tab.text('#modal') and tab.stored('fb_ledger') is None, tab.text('#pay-err'))
    tab.page.check('[name=moved][value=next]')
    tab.page.click('#pay-go')
    receipt = tab.text('#modal')
    check('checkout: the receipt is a demo receipt and says so once', 'Receipt' in receipt and receipt.lower().count('no real') == 1 and 'sandbox' not in receipt.lower()
          and receipt.strip().lower().startswith('demo: no real money moves.'), receipt[:200])
    tab.page.click('#pay-x')
    check('checkout: the method in the ledger is the one chosen', "Touch 'n Go eWallet (DuitNow QR)" in tab.text('#sp-ledger'))
    check('checkout: no page errors', not tab.errors, '; '.join(tab.errors)[:200])
    tab.close()


def copy_and_look(browser):
    """On a 360x780 phone: the first animal is in the first screenful, the ledger's stacked cells show their column names, and the small print is readable."""
    tab = Tab(browser, 360, 780)
    tab.page.wait_for_timeout(300)   # the tab fades in
    top = tab.page.evaluate("({name: document.querySelector('#sp-list .pet-head b').getBoundingClientRect().bottom, screen: innerHeight, scrolled: scrollY})")
    check('360x780: the first animal, with its name, is in the first screenful', top['scrolled'] == 0 and top['name'] <= top['screen'], json.dumps(top))
    said = tab.text('#sponsor').lower()
    check('copy: the tab says once that no real money moves', said.count('no real money') == 1 and 'no real money moves' in said, said[:300])
    pet = tab.fee_pet()
    tab.gift(pet, 20)
    tab.pledge(pet, 20)
    cells = tab.page.evaluate("""() => [...document.querySelectorAll('#sp-ledger tr')].slice(1).flatMap(tr => [...tr.cells].slice(1).map(td => { const before = getComputedStyle(td, '::before');
        return {head: document.querySelector('#sp-ledger tr').cells[td.cellIndex].textContent, label: before.content.replace(/"/g, ''), shown: before.clipPath === 'none' && before.position === 'static' && parseFloat(before.fontSize) >= 12,
                stacked: getComputedStyle(td).display !== 'table-cell'}; }))""")
    check('360px: every stacked ledger value is shown after its column name', len(cells) == 10 and all(c['label'] == c['head'] and c['shown'] and c['stacked'] for c in cells)
          and [c['head'] for c in cells[:5]] == ['Receipt', 'Pet', 'Amount', 'Method', 'Status'], json.dumps(cells[:5]))
    whole = tab.page.evaluate("[...document.querySelectorAll('#sp-ledger .rid, #sp-mine .rid, #sp-list .rid')].map(el => [getComputedStyle(el).whiteSpace, el.getClientRects().length])")
    check('360px: no receipt number breaks across two lines', len(whole) == 5 and all(w == ['nowrap', 1] for w in whole), json.dumps(whole))
    tab.staff()
    tab.card(pet).locator('[data-home]').click()
    look = tab.page.evaluate("""({small: Math.min(...[...document.querySelectorAll('.sp-outcomes small')].map(el => parseFloat(getComputedStyle(el).fontSize))),
        label: Math.min(...[...document.querySelectorAll('.sp-outcomes label')].map(el => el.getBoundingClientRect().height))})""")
    check('staff dialog: the rule under each outcome is at least 12 px and each choice at least 44 px tall', look['small'] >= 12 and round(look['label'], 2) >= 44, json.dumps(look))
    tab.page.check('[name=outcome][value=died]')
    tab.page.click('#pay-go')
    confirm = tab.text('#modal')
    check('staff dialog: with nothing spent there is no "RM 0 already spent" line, and the button reads "Confirm: NAME has died"', 'RM 0 already spent' not in confirm and 'already spent' not in confirm
          and tab.text('#pay-go') == f'Confirm: {pet} has died' and confirm.lower().count('no real money moves') == 1, confirm)
    tab.page.click('#pay-go')
    tab.page.click('#sp-undo')
    mine = [tab.text(s) for s in ['#sp-stats', '#sp-list', '#sp-mine', '#sp-ledger', '#sp-view']]
    check('copy: the undo says the animal is back on the list, and no text of the tab says "donor"', tab.text('#sp-live') == f'Outcome undone: {pet} is back on the list. Gifts and pledges are as before.'
          and not any('donor' in text.lower() for text in mine) and pet in tab.names(), tab.text('#sp-live'))
    check('360px: the tab has no sideways scroll and no page errors', tab.overflow() <= 0 and not tab.errors, '; '.join(tab.errors)[:200])
    tab.close()


# Each option of the dialog's method field: its label, the width of the label in the field's font, and the room the field has for it (less the arrow).
OPTIONS_FIT = """(() => { const field = document.querySelector('#pay-m'), style = getComputedStyle(field), pen = document.createElement('canvas').getContext('2d');
    pen.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
    const room = field.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight) - 24;
    return [...field.options].map(o => [o.text, pen.measureText(o.text).width, room]); })()"""


def jump_links(browser):
    """The sections below the eight cards can be reached: a "Jump to" line under the intro, and a button on the receipt of a gift."""
    tab = Tab(browser)
    active = "(el => [el.tagName, el.id, el.textContent.trim().slice(0, 20), Math.round(el.getBoundingClientRect().top)])(document.activeElement)"
    jumps = lambda: tab.page.evaluate("[...document.querySelectorAll('#sp-jump [data-jump]')].filter(b => !b.hidden).map(b => b.textContent)")
    check('jump: before any gift the line under the intro links to the staff view only, as "Your gifts" and the ledger are empty',
          tab.text('#sp-jump').startswith('Jump to:') and jumps() == ['Staff view'], tab.text('#sp-jump'))
    stats = tab.text('#sp-stats')
    flagged, shown = int(re.search(r'(\d+)\s*flagged for a boost', stats).group(1)), len(tab.names())
    check('stats: when more animals are flagged than have a card, the figure says how many are shown', flagged <= shown or f'the {shown} most likely to wait are shown above' in stats, stats)
    pet = tab.names()[0]
    tab.card(pet).locator('[data-pet]').click()
    tab.page.check('[name=moved][value=next]')
    tab.page.click('#pay-go')
    check('jump: the receipt of a gift has a button to "Your gifts"', tab.page.locator('#pay-mine').inner_text() == 'See “Your gifts”' and tab.page.locator('#pay-mine').bounding_box()['height'] >= 44)
    tab.page.focus('#pay-mine')
    tab.page.keyboard.press('Enter')
    tab.page.wait_for_timeout(700)   # the scroll settles
    at = tab.page.evaluate(active)
    check('jump: the button closes the receipt, scrolls to "Your gifts" and moves the focus to its heading',
          at[0] == 'H3' and at[2] == 'Your gifts' and 0 <= at[3] < 768 and not tab.page.is_visible('.dialog') and pet in tab.text('#sp-mine'), str(at))
    check('jump: after a gift the line links to Your gifts, Ledger and Staff view', jumps() == ['Your gifts', 'Ledger', 'Staff view'], str(jumps()))
    tab.page.evaluate('scrollTo(0, 0)')
    tab.page.focus('#sp-jump [data-jump=ledger]')
    tab.page.keyboard.press('Enter')
    tab.page.wait_for_timeout(700)
    ledger = tab.page.evaluate(active)
    tab.page.evaluate('scrollTo(0, 0)')
    tab.page.focus('#sp-jump [data-jump=view]')
    tab.page.keyboard.press('Enter')
    tab.page.wait_for_timeout(700)
    view = tab.page.evaluate(active)
    check('jump: from the keyboard, "Ledger" moves the focus to the heading of the ledger and "Staff view" to the switch that heads the staff view, both on screen',
          ledger[0] == 'H3' and ledger[2] == 'Ledger' and 0 <= ledger[3] < 768 and view[1] == 'sp-staff-on' and 0 <= view[3] < 768, f'{ledger} {view}')
    check('jump: no page errors', not tab.errors, '; '.join(tab.errors)[:200])
    tab.close()
    phone = Tab(browser, 360, 740)
    sizes = phone.page.evaluate("[...document.querySelectorAll('#sp-jump [data-jump]')].filter(b => !b.hidden).map(b => { const box = b.getBoundingClientRect(); return [box.width, box.height]; })")
    check('jump: on a phone each link of the line is a 44 px target and the tab has no sideways scroll', sizes and all(w >= 44 and h >= 44 for w, h in sizes) and phone.overflow() <= 0, str(sizes))
    phone.close()


def narrow(browser):
    tab = Tab(browser, 360, 740)
    pet = tab.fee_pet()
    tab.gift(pet, 20)
    tab.pledge(pet, 20)
    check('360px: the tab with a gift, a pledge and the ledger has no sideways scroll', tab.overflow() <= 0, f'{tab.overflow()}px')
    tab.card(pet).locator('[data-pet]').click()
    check('360px: the checkout has no sideways scroll', tab.overflow('.dialog') <= 0 and tab.overflow() <= 0, f'{tab.overflow(".dialog")}px')
    fits = tab.page.evaluate(OPTIONS_FIT)
    check('360px: every "Pay with" option fits its field with 15% to spare', all(1.15 * text <= room for _, text, room in fits), str(fits))
    tab.page.keyboard.press('Escape')
    tab.card(pet).locator('[data-fee]').click()
    fits = tab.page.evaluate(OPTIONS_FIT)
    check('360px: every "Charge later with" option of the pledge dialog fits its field with 15% to spare, so no label is cut', len(fits) == 2 and all(1.15 * text <= room for _, text, room in fits), str(fits))
    check('360px: the pledge dialog has no sideways scroll', tab.overflow('.dialog') <= 0 and tab.overflow() <= 0, f'{tab.overflow(".dialog")}px')
    tab.page.keyboard.press('Escape')
    tab.staff()
    tab.card(pet).locator('[data-home]').click()
    check('360px: the staff dialog has no sideways scroll', tab.overflow('.dialog') <= 0 and tab.overflow() <= 0, f'{tab.overflow(".dialog")}px')
    tab.page.check('[name=outcome][value=adopted]')
    tab.page.click('#pay-go')
    tab.page.click('#pay-go')
    check('360px: the tab with the staff area has no sideways scroll', tab.page.is_visible('#sp-staff') and tab.overflow() <= 0, f'{tab.overflow()}px')
    check('360px: no page errors', not tab.errors, '; '.join(tab.errors)[:200])
    tab.close()


def story_demo_and_whatsapp(browser):
    """The first screen tells one animal's story; the pledge shows as three steps; "See it happen" plays them into the ledger; every animal has a WhatsApp share."""
    tab = Tab(browser)
    names = tab.names()
    lead = tab.page.evaluate("""(() => { const card = document.querySelector('#sp-list .pet'), inView = el => { const box = el.getBoundingClientRect(); return box.top >= 0 && box.bottom <= innerHeight && box.width > 0; };
        return {leads: document.querySelectorAll('#sp-list .pet.lead').length, first: card.classList.contains('lead'), name: card.querySelector('.pet-head b').textContent, scrolled: scrollY,
                seen: ['.portrait', '.pet-head b', '.wait', '.story', '[data-pet]'].map(sel => inView(card.querySelector(sel))), story: [...card.querySelectorAll('.story li')].map(li => li.textContent.replace(/\\s+/g, ' ').trim()),
                primary: [...card.querySelectorAll('.act')].map(b => b.textContent.trim()), wide: card.getBoundingClientRect().width / document.querySelector('#sp-list').getBoundingClientRect().width,
                belowList: document.querySelector('#sp-stats').getBoundingClientRect().top > document.querySelector('#sp-list').getBoundingClientRect().bottom}; })()""")
    name = names[0]
    check('story: at 1366x768 the first screen shows one animal with its portrait, why it may wait, what RM 20 buys and one primary button',
          lead['leads'] == 1 and lead['first'] and lead['name'] == name and lead['scrolled'] == 0 and all(lead['seen']) and lead['primary'] == [f'Sponsor {name}'] and lead['wide'] > 0.99
          and len(lead['story']) == 2 and re.fullmatch(rf"Why {name} may wait The model's estimate is raised most by [A-Za-z0-9', ()]+( and by [A-Za-z0-9', ()]+)?\.", lead['story'][0])
          and not re.search(r'photos and videos|and state\b', lead['story'][0])
          and lead['story'][1] == f'What RM 20 buys A week of food for {name}.', json.dumps(lead))
    check('story: the rest of the list follows the lead card, and the shelter\'s figures come after the list', len(names) == 8 and lead['belowList']
          and tab.page.locator('#sp-list .pet:not(.lead) .story').count() == 0, str(names))

    # The pledge as three steps: only on animals with a fee, none done before a pledge, the first done after it.
    steps = lambda scope: tab.page.evaluate("""scope => [...document.querySelectorAll(`${scope} .sp-steps`)].map(ol => [...ol.children].map(li => [li.classList.contains('done'), li.textContent.replace(/\\s+/g, ' ').trim()]))""", scope)
    fee_cards = tab.page.locator('#sp-list article:has([data-fee])').count()
    before = steps('#sp-list')
    check('timeline: every animal with an adoption fee shows the pledge as three steps, none of them done',
          fee_cards >= 1 and len(before) == fee_cards and all(card == [[False, '1Pledge'], [False, '2Adopted'], [False, '3Charged after 14 days']] for card in before), str(before[:1]))
    pet = tab.fee_pet()
    tab.pledge(pet, 20)
    own = tab.card(pet).locator('.sp-steps li').evaluate_all("items => items.map(li => [li.classList.contains('done'), li.textContent.replace(/\\s+/g, ' ').trim()])")
    check('timeline: after a pledge the first step is done, with the amount and a "done" for screen readers', own == [[True, 'Pledge (done)RM 20'], [False, '2Adopted'], [False, '3Charged after 14 days']], str(own))
    tab.close()

    # "See it happen": pledge, adoption and charge, one after the other, with the functions of the pledge dialog and the staff view.
    tab = Tab(browser)
    pet, fee = tab.fee_pet(), 150
    tab.page.evaluate("window.said = []; new MutationObserver(() => window.said.push(document.querySelector('#sp-live').textContent)).observe(document.querySelector('#sp-live'), {childList: true, characterData: true, subtree: true})")
    idle = tab.page.evaluate("[document.querySelector('#sp-play').textContent.trim(), document.querySelector('#sp-demo-out').textContent, document.querySelector('#sp-demo .say').textContent]")
    tab.page.click('#sp-play')
    early = tab.page.evaluate("document.querySelector('#sp-play').click(), ({inert: document.querySelector('#sp-list').inert, busy: document.querySelector('#sp-play').getAttribute('aria-disabled'), label: document.querySelector('#sp-play').textContent.trim(),"
                              " done: document.querySelectorAll('#sp-demo-out .sp-steps .done').length, focus: document.activeElement.id})")
    check('demo: one button offers to play the three steps on one made-up animal; pressed, the first step shows and the list waits, and a second press while it plays starts nothing',
          idle[0] == 'See it happen' and idle[1] == '' and 'one made-up animal' in idle[2] and early == {'inert': True, 'busy': 'true', 'label': 'Playing…', 'done': 1, 'focus': 'sp-play'}
          and tab.stored('fb_pledge') == {pet: fee} and pet in tab.names(), f'{idle} {early}')
    tab.page.wait_for_function("document.querySelectorAll('#sp-demo-out .sp-steps .done').length === 3 && document.querySelector('#sp-play').getAttribute('aria-disabled') === 'false'", timeout=8000)
    row = tab.stored('fb_ledger')
    ledger, out, said = tab.text('#sp-ledger'), tab.text('#sp-demo-out'), tab.page.evaluate('window.said')
    check('demo: the animal was pledged for, adopted and charged 14 days later, on one ledger row that the played steps name',
          len(row) == 1 and row[0]['pet'] == pet and row[0]['amount'] == fee and row[0]['status'] == 'charged' and row[0]['id'] in out and row[0]['id'] in ledger and 'Charged on' in ledger
          and tab.stored('fb_clock') == 14 and tab.stored('fb_home') == [pet] and tab.stored('fb_outcome')[pet]['outcome'] == 'adopted' and pet not in tab.names()
          and tab.raised() == fee and f"The shelter received {pet}'s fee of RM {fee} from a sponsor, not from the adopter." in out, json.dumps(row)[:300])
    check('demo: the result is announced once, when the last step is done, and the list can be used again',
          len([text for text in said if text.startswith('Played: ')]) == 1 and said[-1] == f"Played: RM {fee} was pledged toward {pet}'s adoption fee, {pet} was adopted, and the pledge was charged 14 days later. Receipt {row[0]['id']} is in the ledger."
          and not tab.page.evaluate("document.querySelector('#sp-list').inert") and tab.text('#sp-play').strip() == 'Play it again', str(said))
    tab.staff()
    staff = tab.text('#sp-staff')
    check('demo: the staff view holds the adoption like any other, with its note and the correction', f'{pet} was adopted on' in staff and 'RM 150 was charged.' in staff
          and 'Played with “See it happen”' in staff and tab.page.locator('#sp-staff [data-correct]').count() == 1, staff[:300])
    tab.close()

    # Reduced motion: the three steps are there at once, with no timer.
    context = browser.new_context(bypass_csp=True, viewport={'width': 390, 'height': 844}, reduced_motion='reduce')
    page = context.new_page()
    page.goto(URL)
    page.wait_for_selector('#home-kpi .stat', state='attached')
    page.click('nav button[data-tab=sponsor]')
    page.wait_for_selector('#sp-list .pet')
    at_once = page.evaluate("(() => { document.querySelector('#sp-play').click(); return [document.querySelectorAll('#sp-demo-out .sp-steps .done').length, document.querySelector('#sp-list').inert, JSON.parse(localStorage.fb_ledger)[0].status]; })()")
    fit = page.evaluate("(({left, right}) => left >= 0 && right <= innerWidth)(document.querySelector('#sp-demo-out .sp-steps').getBoundingClientRect()) && document.documentElement.scrollWidth <= innerWidth")
    check('demo: with reduced motion the three steps are done at once, and they fit a 390 px screen', at_once == [3, False, 'charged'] and fit, str(at_once))
    context.close()

    # WhatsApp: a plain link on every animal, with the caption a rescuer would post and the link that opens this animal's card.
    tab = Tab(browser)
    tab.context.grant_permissions(['clipboard-read', 'clipboard-write'])
    names = tab.names()
    links = tab.page.locator('#sp-list .pet a.wa').evaluate_all("links => links.map(a => ({href: a.getAttribute('href'), target: a.target, rel: a.rel, label: a.getAttribute('aria-label'), text: a.textContent.trim(), height: a.getBoundingClientRect().height}))")
    texts = [urllib.parse.unquote(link['href'].split('?text=', 1)[1]) for link in links]
    check('whatsapp: each of the eight animals has a plain wa.me link with a caption in a rescuer\'s words and its own ?pet= link',
          len(links) == 8 and all(link['href'].startswith('https://wa.me/?text=') and (link['target'], link['rel'], link['text']) == ('_blank', 'noopener noreferrer', 'Share on WhatsApp') and link['height'] >= 44 for link in links)
          and [link['label'] for link in links] == [f'Share {n} on WhatsApp' for n in names]
          and all(text.startswith(f'{n} is still waiting for a forever home. A') and 'Serious adopters only, please.' in text and f'(Fur Boost demo: {n} is a made-up animal.)' in text
                  and text.endswith(f' {URL}?pet={n}#sponsor') for n, text in zip(names, texts)), texts[0])
    outside = tab.page.evaluate("({scripts: [...document.scripts].filter(s => new URL(s.src, location.href).origin !== location.origin).length, policy: document.querySelector('meta[http-equiv=Content-Security-Policy]').content})")
    check('whatsapp: no script from outside is loaded and the policy names no other site', outside['scripts'] == 0 and 'wa.me' not in outside['policy'] and 'whatsapp' not in outside['policy'].lower()
          and "default-src 'none'" in outside['policy'], str(outside))
    tab.card(names[2]).locator('[data-caption]').click()
    tab.page.wait_for_function("document.querySelector('#sp-live').textContent.startsWith('Caption')")
    check('whatsapp: "Copy caption" puts the same words and link on the clipboard and says so on the card',
          tab.page.evaluate('navigator.clipboard.readText()') == texts[2] and tab.card(names[2]).locator('.shared').inner_text() == f'Caption and link copied for {names[2]}.'
          and tab.text('#sp-live') == f'Caption and link copied for {names[2]}.' and tab.card(names[2]).locator('[data-caption]').get_attribute('aria-label') == f'Copy the caption for {names[2]}', tab.text('#sp-live'))
    check('story: no page errors', not tab.errors, '; '.join(tab.errors)[:200])
    tab.close()


def main():
    with sync_playwright() as p:
        browser = launch(p)
        for scenario in [story_demo_and_whatsapp, sponsor_cards, staff_outcome_and_rollover, pledges, returned_cancelled_lapsed, ledger_rows, checkout, copy_and_look, jump_links, narrow]:
            try:
                scenario(browser)
            except Exception as e:   # a broken step fails its scenario and the others still run
                check(f'{scenario.__name__}: ran to the end', False, str(e).splitlines()[0][:200])
        browser.close()
    finish(results)


if __name__ == '__main__':
    main()
