"""Sponsor tab, the flows: staff-recorded outcomes, pooled pledges, donor labels, ledger dates, "Your gifts" and the demo checkout.

Serve docs/ locally, then run:  python tests/test_sponsor_flows.py http://localhost:8765/
Needs Playwright for Python; the browser is chosen in tests/common.py. The pages are opened with bypass_csp, as in the other
flow files; the Content-Security-Policy itself is tested in tests/test_shell.py.
"""
import json, re, sys
from playwright.sync_api import sync_playwright
from common import finish, launch

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765/'
NAMES = ['Mochi', 'Bobby', 'Coco', 'Lucky', 'Oreo', 'Milo', 'Kiki', 'Snowy', 'Brownie', 'Tiger', 'Lily', 'Max', 'Putih', 'Comel',
         'Ginger', 'Rocky', 'Bella', 'Tompok', 'Luna', 'Bujang', 'Choco', 'Leo', 'Mimi', 'Sandy']
DATE = r'\d{4}'   # a ledger date carries its year, in whatever order the locale writes it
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
        self.page.check('[name=moved][value=next]')   # the donor's choice is required: here the gift moves to the next animal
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


def donor_cards(browser):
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
    check('outcome: the staff dialog opens with the four outcomes and says it is for staff', all(w in dialog for w in ['Adopted', 'Returned to shelter after adoption', 'Transferred', 'Died', 'shelter staff only'])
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
    check('rollover: moved money is not counted as raised again', tab.raised() == raised and first not in tab.names() and '1 went home' in tab.text('#sp-stats'), tab.text('#sp-stats'))
    mine = tab.text('#sp-mine')
    check('your gifts: lists each gift with its date and what became of it', 'Your gifts' in mine and tab.page.locator('#sp-mine .mine li').count() == 2 and re.search(DATE, mine)
          and f'{first} was adopted' in mine and f'{second} is still waiting' in mine, mine[:300])
    check('rollover: no page errors', not tab.errors, '; '.join(tab.errors)[:200])
    tab.close()

    # No animal on the list has room: the unspent gift goes to the shelter's care fund and does not stay on the departed animal.
    tab = Tab(browser, storage={'fb_fund': {name: 100000 for name in NAMES}})
    target = tab.names()[0]
    tab.page.evaluate("""name => { const fund = JSON.parse(localStorage.fb_fund); fund[name] = 20; localStorage.fb_fund = JSON.stringify(fund);
        localStorage.fb_ledger = JSON.stringify([{id: 'FB-T1', pet: name, amount: 20, method: 'Card', t: 1700000000000}]); }""", target)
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
    check('pledge: the dialog is honest about charging later', 'card authorisation or an e-mandate' in dialog and 'FPX and DuitNow QR are pay-now' in dialog
          and tab.page.locator('#pay-m option').all_inner_texts() == ['Card saved now, charged later (the charge can fail)', 'Bank e-mandate (direct debit)'], dialog[-400:])
    check('pledge: the screening sentence is kept', 'The shelter meets and screens the adopter exactly as before. Only who pays the fee changes.' in dialog)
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
    check('adopted: the donor sees the charge under "Your gifts"', 'Charged on' in tab.text('#sp-mine') and 'was charged' in tab.text('#sp-news'))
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
    tab.close()

    # Cancel my pledge, then transferred and died.
    tab = Tab(browser)
    pet = tab.fee_pet()
    tab.pledge(pet, 50)
    tab.staff()
    tab.card(pet).locator('[data-unpledge]').click()
    asked = tab.text('#modal')
    tab.page.click('#pay-x')
    kept = 'RM 50 of RM 150 pledged' in tab.card(pet).inner_text()
    tab.card(pet).locator('[data-unpledge]').click()
    tab.page.click('#pay-go')
    ledger = tab.text('#sp-ledger')
    check('cancel: "Cancel my pledge" asks first, then marks the row cancelled and frees the fee', 'has not been charged' in asked and kept and 'Cancelled, never charged: by the sponsor' in ledger
          and 'pledged' not in tab.card(pet).inner_text() and tab.card(pet).locator('[data-unpledge]').count() == 0 and len(tab.stored('fb_ledger')) == 1, ledger[:300])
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
    rows = [{'id': f'FB-T{i}', 'pet': NAMES[i], 'amount': 10 + i, 'method': 'Card', 't': 1700000000000 + i * 86400000} for i in range(9)]
    tab = Tab(browser, storage={'fb_ledger': rows, 'fb_fund': {NAMES[i]: 10 + i for i in range(9)}})
    count = lambda: tab.page.locator('#sp-ledger tr').count() - 1
    dates = tab.page.locator('#sp-ledger tr td:first-child').all_inner_texts()
    expected = tab.page.evaluate("new Date(1700000000000 + 8 * 86400000).toLocaleDateString(undefined, {day: 'numeric', month: 'short', year: 'numeric'})")
    check('ledger: every row carries a short local date', len(dates) == 6 and dates[0] == expected and all(re.search(DATE, d) for d in dates), ' | '.join(dates))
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
    check('checkout: the dialog starts with "Demo: no real money moves."', dialog.strip().lower().startswith('demo: no real money moves.'), dialog[:60])
    check('checkout: the QR option names Touch \'n Go eWallet', tab.page.locator('#pay-m option').all_inner_texts()[0] == "Touch 'n Go eWallet (DuitNow QR)")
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
    check('checkout: paying is refused until the donor chooses where the gift goes if the animal is adopted first', 'Choose what happens to your gift' in tab.text('#pay-err')
          and 'Receipt' not in tab.text('#modal') and tab.stored('fb_ledger') is None, tab.text('#pay-err'))
    tab.page.check('[name=moved][value=next]')
    tab.page.click('#pay-go')
    receipt = tab.text('#modal')
    check('checkout: the receipt is a demo receipt', 'Receipt' in receipt and 'demo, no real charge' in receipt and 'sandbox' not in receipt.lower() and receipt.strip().lower().startswith('demo: no real money moves.'), receipt[:200])
    tab.page.click('#pay-x')
    check('checkout: the method in the ledger is the one chosen', "Touch 'n Go eWallet (DuitNow QR)" in tab.text('#sp-ledger') and 'demo, no real money' in tab.text('#sp-stats'))
    check('checkout: no page errors', not tab.errors, '; '.join(tab.errors)[:200])
    tab.close()


def narrow(browser):
    tab = Tab(browser, 360, 740)
    pet = tab.fee_pet()
    tab.gift(pet, 20)
    tab.pledge(pet, 20)
    check('360px: the tab with a gift, a pledge and the ledger has no sideways scroll', tab.overflow() <= 0, f'{tab.overflow()}px')
    tab.card(pet).locator('[data-pet]').click()
    check('360px: the checkout has no sideways scroll', tab.overflow('.dialog') <= 0 and tab.overflow() <= 0, f'{tab.overflow(".dialog")}px')
    tab.page.keyboard.press('Escape')
    tab.card(pet).locator('[data-fee]').click()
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


def main():
    with sync_playwright() as p:
        browser = launch(p)
        for scenario in [donor_cards, staff_outcome_and_rollover, pledges, returned_cancelled_lapsed, ledger_rows, checkout, narrow]:
            try:
                scenario(browser)
            except Exception as e:   # a broken step fails its scenario and the others still run
                check(f'{scenario.__name__}: ran to the end', False, str(e).splitlines()[0][:200])
        browser.close()
    finish(results)


if __name__ == '__main__':
    main()
