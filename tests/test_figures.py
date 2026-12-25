"""
The figures on Overview, Impact and How it works against the files they claim to come from, and the naming of the older run.

    NO_PROXY=localhost python3 tests/test_figures.py http://localhost:8765/

docs/model/headline.json is the stricter evaluation (linked accounts kept in one fold, a fixed seed, a locked fifth of rescuers).
model_meta.json, impact.json and within.json are the first published run. Every expected value is worked out here from the
files, so a retrained model needs no new test. The last block reads every text node, option and aria-label of the page: the
first published AUC, same-shelter AUC and reach may only stand where the words "first published" stand with them.

Prints "ok name" or "FAIL name" for every check and exits non-zero when one fails.
"""
import json
import re
import sys
import urllib.request

from playwright.sync_api import sync_playwright

from common import finish, launch

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765/'
results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print(f"{'ok  ' if ok else 'FAIL'} {name}{'' if ok or not detail else f'  [{str(detail)[:400]}]'}")


def load(name):
    with urllib.request.urlopen(f'{URL}model/{name}.json') as response:
        return json.load(response)


def open_page(browser, width=1280, height=900, missing=None):
    page = browser.new_context(viewport={'width': width, 'height': height}, has_touch=width < 700, reduced_motion='reduce').new_page()
    page.errors = []
    page.on('pageerror', lambda e: page.errors.append(str(e)))
    if missing:
        page.route(f'**/model/{missing}.json', lambda route: route.fulfill(status=404, body='gone'))
    page.goto(URL)
    page.wait_for_selector('#home-kpi .stat', state='attached')
    return page


def show(page, tab):
    page.click(f'nav button[data-tab={tab}]')
    page.wait_for_selector(f'#{tab}.on')


def rows_of(page, table):
    return page.eval_on_selector_all(f'#{table} tr', 'rows => rows.map(row => [...row.cells].map(cell => cell.textContent))')


def js_round(value):
    """Math.round: halves go up."""
    return int(value // 1 + (1 if value % 1 >= 0.5 else 0))


head, meta, impact, within, funnel, ladder, leakage, audit = (load(name) for name in ('headline', 'model_meta', 'impact', 'within', 'funnel', 'ladder', 'leakage', 'audit'))
FULL = 'full model: slower LightGBM + CatBoost, ranks averaged'
cv, lock, first = head['cross_validated'], head['locked'], head['published_check']['model_meta_json']
auc = lambda v: f'{v:.3f}'
times = lambda v: f'{v:.2f}×'
rm = lambda v: f'RM {js_round(v):,}'
between = lambda m, f: f"{f(m['value'])} ({f(m['ci95'][0])} to {f(m['ci95'][1])})"
figures = lambda text: re.findall(r'\d[\d,]*(?:\.\d+)?', text)
# The three figures of the first published run that the stricter evaluation replaces.
OLD = [auc(meta['auc']), auc(meta['within_auc']), times(impact['within_shelter_lift_20'])]

# Where a figure is shown and the nearest words that must name its run: the block the text sits in, and for a table cell
# its row or the header row of its table. Text nodes, options and aria-labels are all read, shown or folded away.
UNMARKED = """old => {
  const block = 'tr, p, li, option, .stat, label, summary, caption, h1, h2, h3, h4, figcaption, button, text, [aria-label]';
  const marked = text => /first published/i.test(text);
  const words = el => {
    const near = el.closest(block) || el.parentElement, row = near.closest('tr');
    return [near.textContent, row ? row.textContent : '', row ? row.closest('table').rows[0].textContent : ''];
  };
  const found = [], walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (node.parentElement.closest('script, style')) continue;
    for (const figure of old) if (node.data.includes(figure) && !words(node.parentElement).some(marked))
      found.push(`${figure} in #${node.parentElement.closest('.tab, body').id || 'page'}: ${(node.parentElement.closest(block) || node.parentElement).textContent.trim().slice(0, 120)}`);
  }
  for (const el of document.querySelectorAll('[aria-label], [title], [alt]')) for (const name of ['aria-label', 'title', 'alt']) {
    const text = el.getAttribute(name) || '';
    for (const figure of old) if (text.includes(figure) && !marked(text)) found.push(`${figure} in ${name}: ${text.slice(0, 120)}`);
  }
  return found;
}"""

with sync_playwright() as p:
    browser = launch(p)
    page = open_page(browser)

    # The files agree with each other about which run is which.
    check('files: model_meta.json and impact.json are the first published run that headline.json names, 0.784 / 0.814 / 1.92×',
          OLD == ['0.784', '0.814', '1.92×'] and OLD == [auc(first['auc']), auc(first['same_shelter_auc']), times(first['reach20_x'])]
          and auc(within['point']['within_auc']) == OLD[1] and times(within['point']['reach20']) == OLD[2]
          and any('rescuer-only folds (and one unseeded run)' in note for note in head['notes']), OLD)
    check('files: the stricter figures are 0.779 / 0.822 / 1.88× cross-validated and 0.767 / 0.725 / 1.55× locked',
          [auc(cv['auc']['value']), auc(cv['same_shelter_auc']['value']), times(cv['reach20_x']['value'])] == ['0.779', '0.822', '1.88×']
          and [auc(lock['auc']['value']), auc(lock['same_shelter_auc']['value']), times(lock['reach20_x']['value'])] == ['0.767', '0.725', '1.55×'])

    # Overview.
    tiles = page.eval_on_selector_all('#home-kpi .stat', "tiles => tiles.map(t => [t.querySelector('b').textContent, t.querySelector('span').textContent, t.querySelector('small').textContent])")
    in100 = js_round(100 * cv['auc']['value'])
    check('Overview: the first tile leads with the cross-validated AUC of headline.json, in plain words',
          tiles[0][0] == f'{in100} in 100' and tiles[0][1] == f'The model ranks a true long-stayer above another animal {in100} times in 100', tiles[0])
    check('Overview: its small line gives the cross-validated AUC and the figure on the locked rescuers',
          tiles[0][2] == f"50 is a coin toss. Cross-checked with linked accounts kept together (AUC {cv['auc']['value']:.2f}). {lock['auc']['value']:.2f} on rescuers it never saw"
          and f"{lock['auc']['value']:.2f}" == '0.77', tiles[0][2])
    check('Overview: the reach tile leads with the cross-validated reach and gives the locked one in the small line',
          tiles[1] == [times(cv['reach20_x']['value']), 'more long-stayers reached', f"same budget, inside the same shelter. {times(lock['reach20_x']['value'])} on rescuers it never saw"], tiles[1])
    low, median, high = funnel['net_to_shelters_rm']
    check('Overview: the funds tile is the simulated month of funnel.json and the cost tile is RM 0',
          tiles[2] == [rm(median), 'to shelters per 1,000 monthly users', f'typical month in our simulation, range {rm(low)} to {js_round(high):,}'] and tiles[3][0] == 'RM 0' and len(tiles) == 4, tiles[2:])
    expected = [str(in100), '100', str(in100), '100', '50', f"{cv['auc']['value']:.2f}", f"{lock['auc']['value']:.2f}", f"{cv['reach20_x']['value']:.2f}", f"{lock['reach20_x']['value']:.2f}",
                f'{js_round(median):,}', '1,000', f'{js_round(low):,}', f'{js_round(high):,}', '0']
    check('Overview: the tiles hold no other figure', figures(' '.join(' '.join(t) for t in tiles)) == expected, figures(' '.join(' '.join(t) for t in tiles)))
    check('Overview: the share that still waits is the class 4 share of headline.json and the base rate of impact.json',
          page.text_content('#k-base') == f"{js_round(100 * impact['base_rate'])}%" == f"{js_round(100 * head['target']['class_4_share'])}%", page.text_content('#k-base'))

    # Impact: the calculator, with each kind of evidence.
    show(page, 'impact')
    lifts = {'locked': lock['reach20_x']['value'], 'cv': cv['reach20_x']['value'], 'first': impact['within_shelter_lift_20']}
    options = page.eval_on_selector_all('#imp [name=v] option', 'options => options.map(o => [o.value, o.textContent, o.selected])')
    check('Impact: the Evidence control offers cautious, cross-validated and first published, each with its figure, cross-validated by default',
          options == [['locked', f"Cautious ({times(lifts['locked'])})", False], ['cv', f"Cross-validated ({times(lifts['cv'])})", True], ['first', f"First published ({times(lifts['first'])})", False]]
          and page.text_content('#imp label:has([name=v])').startswith('Evidence'), options)
    long_stayers = 100 * impact['within_base_rate']

    def calculator(key, budget):
        """The figures the calculator must show for 100 animals, RM 60 a boost, 25% success, 60 days: the reach of impact.json rescaled to the chosen test."""
        reach, boosted = impact['within'][str(budget)]
        scale = lifts[key] / impact['within_shelter_lift_20']
        lift = (impact['within_shelter_lift_20'] if budget == 20 else reach / boosted) * scale
        reached, spent = long_stayers * reach * scale, js_round(100 * boosted) * 60
        return {'lift': times(lift), 'reached': f'{reached:.1f}', 'random': f'{long_stayers * boosted:.1f}', 'per': rm(spent / (reached * 0.25)), 'days': f'{js_round(reached * 0.25 * 60):,}'}

    def shown(page):
        stats = page.eval_on_selector_all('#imp-out .stat', "tiles => tiles.map(t => [t.querySelector('b').textContent, t.querySelector('small').textContent.trim()])")
        values = page.eval_on_selector_all('#imp-out .compare .val', 'cells => cells.map(c => c.textContent)')
        return {'lift': stats[0][0], 'reached': values[1], 'random': values[0], 'per': stats[1][0], 'days': stats[2][0]}, stats[0][1]

    for key, tag in (('cv', 'Measured cross-validated'), ('locked', 'Measured on rescuers it never saw'), ('first', 'Measured first published run')):
        page.select_option('#imp [name=v]', key)
        got, small = shown(page)
        check(f'Impact, evidence {key}: at a 20% budget the gain is the figure of the file and every result follows from it',
              got == calculator(key, 20) and got['lift'] == times(lifts[key]) and small == tag, f'{got} {small} | {calculator(key, 20)}')
    check('Impact: the cross-validated reach at 20% is the share of long-stayers headline.json reports as boosted',
          abs(impact['within']['20'][0] * lifts['cv'] / lifts['first'] - cv['reach20_share']['value']) < 5e-4)
    page.select_option('#imp [name=v]', 'locked')
    page.fill('#imp [name=b]', '30')
    got, small = shown(page)
    check('Impact: at another budget a stricter test scales the first published curve by the same ratio, and the tile says "Scaled", not "Measured"',
          got == calculator('locked', 30) and small == 'Scaled on rescuers it never saw', f'{got} {small} | {calculator("locked", 30)}')
    page.select_option('#imp [name=v]', 'first')
    got, small = shown(page)
    check('Impact: the first published run at another budget is the measured curve of impact.json', got == calculator('first', 30) and small == 'Measured first published run', f'{got} {small}')
    page.fill('#imp [name=b]', '20')
    page.select_option('#imp [name=v]', 'cv')
    x_range = lambda m: f"{times(m['ci95'][0])} to {times(m['ci95'][1])}"
    note = page.text_content('#imp-ev')
    check('Impact: the note under the result gives the three tests with their intervals and says what is scaled',
          note == f"Three tests of the gain at a 20% budget. Cautious: {times(lifts['locked'])} (95% interval {x_range(lock['reach20_x'])}) on rescuers the model never saw. "
          f"Cross-validated: {times(lifts['cv'])} ({x_range(cv['reach20_x'])}), with linked accounts kept together. First published run: {times(lifts['first'])}, with folds that split linked accounts and no fixed seed. "
          'Only the 20% budget was tested the stricter ways. At other budgets the curve of the first published run is scaled by the same ratio.', note)
    out = page.text_content('#imp-out')
    boosts = js_round(100 * impact['within']['20'][1])
    check('Impact: the long-stayers expected, the boosts and the two shares come from impact.json',
          f'About {long_stayers:.0f} of 100 animals' in out and f'With {boosts} boosts ({rm(boosts * 60)} raised from sponsors)' in out
          and f"Why {js_round(100 * impact['within_base_rate'])}% and not the {js_round(100 * impact['base_rate'])}% of the Overview" in out
          and f"inside the {impact['shelters']:,} larger shelters" in out and impact['shelters'] == cv['shelters_10plus'], out[:300])
    lede = page.text_content('#impact .lede')
    check('Impact: the intro counts the shelters and pets of impact.json and names the run of its no-photo figure',
          f"{impact['shelters']:,} shelters, {impact['pets']:,} pets" in lede and impact['pets'] == cv['listings_in_shelters_10plus']
          and f"With no photos the 20% budget still reaches {times(impact['within_shelter_lift_20_no_photo'])} more than random choice (first published run)." in lede, lede[-200:])
    chart = page.get_attribute('#imp-chart svg', 'aria-label')
    at20 = lambda table: js_round(100 * impact[table]['20'][0])
    check('Impact: the curve is the first published one, and the page says so',
          f"At a 20% budget: {at20('within')}% with the Fur Boost ranking, {at20('within_oldest_first')}% boosting the oldest animals first" in chart
          and 'It is the curve of the first published run.' in page.text_content('#impact'), chart)
    alloc = page.eval_on_selector_all('#alloc .row', "rows => rows.map(r => [r.querySelector('span').textContent, r.querySelector('.val').textContent])")
    alloc_note = page.text_content('#alloc-note')
    check('Impact: where RM 1,000 lands is the replay of impact.json, named as the first published run',
          alloc == [[name, rm(1000 * share)] for name, share in impact['allocation'].items()]
          and f"Replayed on {impact['pets']:,} held-out listings in {impact['shelters']:,} shelters (first published run)" in alloc_note
          and f"{rm(1000 * impact['allocation']['Fur Boost ranking'])} reach an animal" in alloc_note and f"against {rm(1000 * impact['allocation']['Random choice'])} at random" in alloc_note, alloc)
    fun = page.text_content('#fun-out')
    rail = [js_round(v) for v in funnel['rails'][page.input_value('#fun [name=r]')]['net_to_shelters_rm']]
    check('Impact: the simulated range of the funds calculator is the one of funnel.json',
          f'Simulated range: RM {rail[0]} to RM {rail[2]}' in fun and f'Median: RM {rail[1]}' in fun, fun[:200])

    # Each calculator leads with one sentence and one number, above its inputs and labelled as simulated.
    reached = page.eval_on_selector_all('#imp-out .compare .val', 'cells => cells.map(c => c.textContent)')
    lead = page.evaluate("""['imp', 'fun'].map(id => { const lead = document.querySelector(`#${id}-lead`), form = document.querySelector(`#${id}`);
        return {above: lead.getBoundingClientRect().bottom <= form.getBoundingClientRect().top, sentences: lead.querySelectorAll('.lead-say').length, numbers: lead.querySelectorAll('.hero-num').length,
                number: lead.querySelector('.hero-num').textContent, tags: [...lead.querySelectorAll('.tag')].map(t => t.textContent)}; })""")
    check('Impact: the first calculator leads with the long-stayers reached, the same two figures as its bars, labelled simulated and measured',
          lead[0] == {'above': True, 'sentences': 1, 'numbers': 1, 'number': f'{reached[1]} against {reached[0]} picked at random', 'tags': ['Simulated', 'Measured']}, lead[0])

    def funds(rate_pct):
        """What the funds calculator must show for a share of givers, from its own inputs: gifts alone after the fee, and with the matching pool."""
        gift, quest, match, rail_name = (float(page.input_value(f'#fun [name={n}]')) if n != 'r' else page.input_value('#fun [name=r]') for n in ('g', 'v', 'm', 'r'))
        donors = 1000 * rate_pct / 100
        fee = {'fpx': donors, 'qr': 0.005 * donors * gift, 'covered': 0}[rail_name]
        return donors * gift - fee, donors * gift - fee + min(300, 1000 * quest / 100 * match)

    for rail_name in ('fpx', 'qr'):
        page.select_option('#fun [name=r]', rail_name)
        alone, with_pool = funds(float(page.input_value('#fun [name=c]')))
        check(f'Impact ({rail_name}): the funds lead and the line beside the full figure give the gifts alone, without the matching pool',
              page.text_content('#fun-lead .hero-num') == f'{rm(alone)} {rm(with_pool)} if a sponsor adds a matching pool' and page.text_content('#fun-lead .tag') == 'Simulated'
              and page.text_content('#fun-out .hero-num') == rm(with_pool) and page.text_content('#fun-gifts b') == rm(alone)
              and 'without the sponsor matching pool' in page.text_content('#fun-gifts') and lead[1]['above'], page.text_content('#fun-lead'))
        tiles = page.eval_on_selector_all('#fun-cases .stat', "tiles => tiles.map(t => [t.querySelector('.eyebrow').textContent, t.querySelector('b').textContent, t.querySelector('small').textContent])")
        check(f'Impact ({rail_name}): low, expected and high are the 5th, 50th and 95th percentile of the share who give in funnel.json, at the inputs on screen',
              tiles == [[f'{name}: {share:.1f}% give', rm(funds(share)[0]), f'{rm(funds(share)[1])} with the matching pool'] for name, share in zip(('Low', 'Expected', 'High'), funnel['conversion_pct'])]
              and 'model/funnel.json' in page.text_content('#fun-out') and 'No pilot has measured this share' in page.text_content('#fun-out'), tiles)
    page.select_option('#fun [name=r]', 'fpx')

    # The hosting note: data served = users x (first visit + one in ten x photo model), against the 100 GB soft limit read on its date.
    per_user_mb = 0.36 + 0.1 * 26.3
    host, host_note = rows_of(page, 'host')[1:], page.text_content('#host')
    check('Impact: the hosting table is worked out from the measured sizes and the published limit, as a dated note with its sources',
          host == [['1,000', f'{1000 * per_user_mb / 1000:.1f} GB', 'RM 0: 3% of its soft limit', 'RM 0 by its published limits'],
                   ['100,000', f'{js_round(100000 * per_user_mb / 1000):,} GB', '3 times its soft limit', 'RM 0 by its published limits'],
                   ['1,000,000', f'{js_round(1000000 * per_user_mb / 1000):,} GB', 'Not viable', 'RM 0 by its published limits']]
          and 'Dated note, 24 Dec 2026.' in host_note and f'about {int(100 * 1000 / per_user_mb // 1000 * 1000):,} users a month' in host_note
          and 'docs.github.com' in host_note and 'developers.cloudflare.com' in host_note and 'third-party summary' in host_note and 'not meant for commercial transactions' in host_note, host)

    # How it works.
    show(page, 'about')
    page.wait_for_selector('#within caption', state='attached')
    hidden = next(b for b in head['baselines'] if 'photo hidden' in b['model'])
    check('How it works: the Model card quotes the cross-validated AUC with a cover photo and with the photo hidden',
          page.text_content('#auc') == auc(cv['auc']['value']) and page.text_content('#auc-np') == auc(hidden['auc']), page.text_content('#how-model + p'))
    check('How it works: the validation card says linked accounts stay in one fold',
          'grouped by rescuer, with accounts that share a cover photo or a copied description kept in one fold' in page.text_content('#about')
          and cv['folds'] == 'GroupKFold(5) on linked rescuer groups')
    pred, obs = meta['calibration']['pred'], meta['calibration']['obs']
    check('How it works: the calibration sentence quotes model_meta.json and names its run',
          page.text_content('#cal') == f'(scores of the first published run) predicted {pred[len(pred) // 2]:.2f} → observed {obs[len(pred) // 2]:.2f} in a middle tenth, {pred[-1]:.2f} → {obs[-1]:.2f} in the riskiest tenth', page.text_content('#cal'))
    rows, note = rows_of(page, 'headline'), page.text_content('#headline-note')
    tested = lambda r: [between(r['auc'], auc), between(r['same_shelter_auc'], auc), between(r['brier'], auc), between(r['reach20_x'], times)]
    check('headline table: the cross-validated and the locked rows equal headline.json',
          rows[2][:5] == ['5-fold, linked rescuers kept together'] + tested(cv) and rows[3][:5] == ['One rescuer in five set aside before the final figures'] + tested(lock), rows[2:4])
    check('headline table: the first published run is not a row of the table; only its note names it',
          not any(OLD[0] in cell or OLD[2] in cell for row in rows for cell in row) and len(rows) == 5 + len(head['baselines']) - 1 + 1 + 3 + 1 + 2, len(rows))
    # The baselines on the rescuers set aside, and the paired gap to the one-hot logistic regression.
    signed3 = lambda v: f"{'−' if v < 0 else '+'}{abs(v):.3f}"
    signed_x = lambda v: f"{'−' if v < 0 else '+'}{abs(v):.2f}×"
    simple = lambda b: [b['model'], auc(b['auc']), auc(b['same_shelter_auc']), auc(b['brier']), times(b['reach20_x']), between(b['app_minus_this_auc'], auc)]
    start = 5 + len(head['baselines']) - 1
    kept = [b for b in head['locked_baselines'] if b['model'].startswith(('Age alone', 'Logistic regression on the 29 form inputs, categories one-hot', 'LightGBM on the 29 form inputs'))]
    check('headline table: age alone, the one-hot logistic regression and LightGBM on the form are also scored on the rescuers set aside',
          rows[start] == ['Simpler models on the rescuers set aside (each trained on the other rescuers)'] and len(kept) == 3 and rows[start + 1:start + 4] == [simple(b) for b in kept], rows[start:start + 4])
    pairs = head['app_minus_onehot_logistic']
    GAPS = [('auc', 'AUC', signed3), ('same_shelter_auc', 'same-shelter AUC', signed3), ('brier', 'Brier score', signed3), ('reach20_x', 'reach', signed_x)]

    def paired(label, d):
        clear, unclear = [name for key, name, _ in GAPS if not d[key]['interval_includes_zero']], [name for key, name, _ in GAPS if d[key]['interval_includes_zero']]
        return [label] + [between(d[key], f) for key, _, f in GAPS] + [(f"Clear of zero: {', '.join(clear)}. " if clear else '') + (f"Interval includes zero: {', '.join(unclear)}." if unclear else '')]
    check('headline table: the paired gap to the one-hot logistic regression equals headline.json on both tests and says which intervals include zero',
          rows[start + 4][0].startswith('App model minus the one-hot logistic regression') and rows[start + 5] == paired('On the 5 folds', pairs['cross_validated'])
          and rows[start + 6] == paired('On the rescuers set aside', pairs['locked']), rows[start + 4:])
    includes = lambda g: g['ci95'][0] <= 0 <= g['ci95'][1]
    check('files: interval_includes_zero agrees with every paired interval, and the gap of each test is the app model minus the one-hot row of that test',
          all(g['interval_includes_zero'] == includes(g) for d in pairs.values() if isinstance(d, dict) for g in d.values())
          and all(abs(pairs[key][m]['value'] - (test[m]['value'] - next(b for b in head[table] if 'one-hot' in b['model'])[m])) < 1e-12
                  for key, test, table in (('cross_validated', cv, 'baselines'), ('locked', lock, 'locked_baselines')) for m in ('auc', 'same_shelter_auc', 'brier', 'reach20_x')))
    said = lambda g, name, f: f"{name} {f(g['value'])} ({f(g['ci95'][0])} to {f(g['ci95'][1])}), {'an interval that includes zero' if g['interval_includes_zero'] else 'an interval clear of zero'}"
    check('headline note: gives the paired AUC and reach gaps of both tests and says plainly where the interval includes zero',
          f"the app model minus that regression is {said(pairs['cross_validated']['auc'], 'AUC', signed3)}, and {said(pairs['cross_validated']['reach20_x'], 'reach', signed_x)}, on the 5 folds; "
          f"on the rescuers set aside it is {said(pairs['locked']['auc'], 'AUC', signed3)}, and {said(pairs['locked']['reach20_x'], 'reach', signed_x)}." in note
          and 'these data do not show that the app model reaches more long-stayers than the plain regression' in note, note)
    check('headline note: the lock is described as set aside before the final figures, a stricter check and not an untouched one, and nothing is "scored once"',
          'set aside before the final figures; the photo network had been chosen earlier using all rescuers, so this is a stricter check, not a perfectly untouched one' in note
          and 'scored once' not in page.text_content('#about') and not any('scored once' in n for n in head['notes']) and 'scored once' not in ' '.join(head['keys'].values()), note[-300:])
    old = head['cv_rescuer_folds_as_first_published']
    check('headline note: says what the first published run was and why it was replaced, and no longer calls it the cross-validated figure',
          f"The first published run gave AUC {OLD[0]}, same-shelter AUC {OLD[1]} and a reach of {OLD[2]}." in note
          and f"so {old['listings_in_linked_groups_that_straddle_folds']:,} listings sat in {old['linked_groups_that_straddle_folds']} groups of linked accounts that fell on both sides of a fold, and it set no seed. The first row keeps linked accounts together, fixes the seed and replaces it." in note
          and 'is the cross-validated figure' not in note and 'rescuers kept apart' not in page.text_content('#about'), note)
    rows, note = rows_of(page, 'ladder'), page.text_content('#ladder-note')
    result = lambda r: [auc(r['auc']), auc(r['within_auc']), times(r['reach20'])]
    check('ladder: every row is named as the first published run and equals model_meta.json and ladder.json',
          rows[0][0] == 'Model (every row: first published run)' and rows[1][1:] == result(meta['results']['form only (version 1)'])
          and rows[2][0].startswith('This app, first published run') and rows[2][1:] == result(meta['results']['form + text + cover photo']) == OLD
          and rows[3][1:] == result(ladder['ladder'][-1]), rows[:4])
    full = head['full_model_offline']
    span = lambda m: f"{auc(m['value'])} (95% interval {auc(m['ci95'][0])} to {auc(m['ci95'][1])})"
    check('ladder: the full offline model row carries its interval and its figure on the rescuers set aside, as audit.json has them',
          rows[3][0].endswith(f". Rerun on a laptop: AUC {span(full['cross_validated']['auc'])}; on the rescuers set aside: {span(full['locked']['auc'])}")
          and span(full['locked']['auc']) == '0.798 (95% interval 0.771 to 0.823)' and full['locked']['same_lock_as_this_file']
          and full['cross_validated']['auc'] == {'value': audit['runs']['as published']['rungs'][FULL]['auc'], 'ci95': audit['interval_published']}
          and full['locked']['auc'] == {'value': audit['runs']['locked rescuers']['rungs'][FULL]['auc'], 'ci95': audit['interval_locked']}, rows[3][0])
    check('ladder note: names the run and points to the headline table with the stricter figures',
          note.startswith('Every number in this table comes from the first published run: 5 folds grouped by rescuer only, with no fixed seed. '
                          f"Tested with linked accounts kept together, this app scores AUC {auc(cv['auc']['value'])}, same-shelter AUC {auc(cv['same_shelter_auc']['value'])} "
                          f"and a reach of {times(cv['reach20_x']['value'])}: see the headline table above."), note[:300])
    rows, note = rows_of(page, 'within'), page.text_content('#within-note')
    point, ci, d5 = within['point'], within['interval_95'], within['without_five_largest']
    line = lambda key, f: [f(point[key]), f'{f(ci[key][0])} to {f(ci[key][1])}', f(d5[key])]
    money = lambda v: rm(1000 * v)
    keys = [('within_auc', auc), ('auc_listing_weighted', auc), ('auc_mean_of_shelters', auc), ('reach20', times), ('ranking', money), ('oldest_first', money), ('random', money), ('ranking_minus_oldest', money)]
    check('same-shelter table: every cell equals within.json, and the column and the two headline rows are named as the first published run',
          [row[1:] for row in rows[1:]] == [line(key, f) for key, f in keys] and rows[0][1] == 'App model, first published run'
          and rows[1][0].startswith('Same-shelter AUC, first published run') and rows[4][0].startswith('Reach with a 20% budget, first published run'), rows[:5])
    check('same-shelter note: names the run of its figures and gives the stricter ones of headline.json',
          f"less than the {OLD[1]} of the first published run" in note and f"The reach of {OLD[2]} (first published run) could be anywhere from {times(ci['reach20'][0])} to {times(ci['reach20'][1])}" in note
          and f"same-shelter AUC {auc(cv['same_shelter_auc']['value'])}, {auc(cv['same_shelter_auc_unweighted_shelter_mean'])} counting every shelter once, and a reach of {times(cv['reach20_x']['value'])}." in note
          and f"one shelter supplies {js_round(100 * within['pairs']['largest_shelter_share'])}% of the pairs" in note
          and abs(within['pairs']['largest_shelter_share'] - cv['largest_shelter_share_of_pairs']) < 1e-9, note[-420:])
    rows, note, dup = rows_of(page, 'checks'), page.text_content('#checks-note'), meta['duplicates']
    check('score checks: the rows equal leakage.json and the grouped row no longer claims to be how every number is measured',
          [row[1] for row in rows[1:]] == [auc(r['auc']) for r in leakage['rungs']] and 'how the first published run was measured' in rows[-1][0]
          and 'how every number on this site is measured' not in page.text_content('#about'), rows)
    check('score checks: the shared-cover figures equal model_meta.json and are named as the first published run',
          f"Without them the app model's AUC is {auc(dup['auc_without'])}, against {auc(dup['auc'])} with every listing (both in the first published run)." in note and auc(dup['auc']) == OLD[0], note[-260:])
    none = meta['no_rescuer']
    check('attacks: the worth of the rescuer input to the app model equals model_meta.json and is named as the first published run',
          f"is worth {meta['auc'] - none['auc']:.3f} in the first published run (AUC {auc(none['auc'])} without it, {OLD[0]} with it) and nothing inside a shelter, where the reach stays at {times(none['reach20'])}" in page.text_content('#audit-note'),
          page.text_content('#audit-note')[-700:-300])
    sub = page.eval_on_selector_all('#subgroups tr:not(.group)', 'rows => rows.map(row => row.cells[4].textContent)')
    check('subgroups: every AUC equals model_meta.json and the note names the run',
          sub[1:] == [auc(g['auc']) for g in meta['subgroups']] and page.text_content('#subgroups-note').startswith('The held-out predictions of the first published run, split four ways.'), sub)

    # No page shows a figure of the first published run without naming it.
    unmarked = page.evaluate(UNMARKED, OLD)
    check('no screen shows 0.784, 0.814 or 1.92× without the words "first published"', not unmarked, ' | '.join(unmarked))
    everything = page.evaluate("document.body.textContent + [...document.querySelectorAll('[aria-label]')].map(el => el.getAttribute('aria-label')).join(' ')")
    check('each of the three is still on the page, so the check above has something to read', all(figure in everything for figure in OLD), [figure for figure in OLD if figure not in everything])
    for tab in ('home', 'impact'):
        text = page.text_content(f'#{tab}')
        check(f'{tab}: neither the first published AUC nor same-shelter AUC is shown, and the first published reach only in the calculator',
              OLD[0] not in text and OLD[1] not in text and text.count(OLD[2]) == (0 if tab == 'home' else 2), text.count(OLD[2]))
    check('no script error', not page.errors, page.errors)
    page.context.close()

    # Without headline.json only the first published run is known: every figure of it is named.
    page = open_page(browser, missing='headline')
    kpi = page.eval_on_selector_all('#home-kpi .stat', "tiles => tiles.map(t => [t.querySelector('b').textContent, t.querySelector('small').textContent])")
    check('headline.json missing: the Overview falls back to the first published figures and says so on both tiles',
          kpi[0] == [f"{js_round(100 * meta['auc'])} in 100", f"50 is a coin toss. First published run, validated by rescuer (AUC {meta['auc']:.2f})"]
          and kpi[1] == [OLD[2], 'same budget, inside the same shelter (first published run)'], kpi[:2])
    show(page, 'impact')
    got, small = shown(page)
    check('headline.json missing: the calculator has no Evidence control, uses the first published run and says so',
          page.locator('#imp [name=v]').count() == 0 and got == calculator('first', 20) and small == 'Measured first published run'
          and page.text_content('#imp-ev').startswith('The stricter tests could not be loaded. This is the first published run'), f'{got} {small}')
    show(page, 'about')
    page.wait_for_selector('#within caption', state='attached')
    unmarked = page.evaluate(UNMARKED, OLD)
    check('headline.json missing: still no unnamed figure of the first published run', not unmarked and page.text_content('#auc') == f'{OLD[0]} (first published run)' and not page.errors, ' | '.join(unmarked))
    page.context.close()
    browser.close()

finish(results)
