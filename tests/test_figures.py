"""
The figures on Overview, Impact and How it works against the files they claim to come from, and the naming of the older run.

    NO_PROXY=localhost python3 tests/test_figures.py http://localhost:8765/

docs/model/headline.json is the stricter evaluation (linked accounts kept in one fold, a fixed seed, a locked fifth of rescuers).
model_meta.json, impact.json and within.json are the shipped model (no rescuer input, linked-group folds, fixed seed) and agree
with headline.json; the first published run survives only as recorded figures. Every expected value is worked out here from the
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
# The three figures of the first published run (no seed, rescuer-only folds, with the rescuer's listing count), which no shipped file holds any more.
OLD = [auc(first['auc']), auc(first['same_shelter_auc']), times(first['reach20_x'])]
earlier = head['with_rescuer_count_not_shipped']   # the earlier model, which read the rescuer's listing count: figures kept, not shipped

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
    now = meta['results']['form + text + cover photo']
    check('files: model_meta.json, impact.json and within.json are the shipped model and equal the cross-validated figures of headline.json',
          [auc(meta['auc']), auc(meta['within_auc']), times(impact['within_shelter_lift_20'])] == [auc(cv['auc']['value']), auc(cv['same_shelter_auc']['value']), times(cv['reach20_x']['value'])]
          and abs(now['auc'] - cv['auc']['value']) < 1e-9 and abs(now['reach20'] - cv['reach20_x']['value']) < 1e-9 and head['shipped_check']['largest_gap_to_model_meta'] < 1e-9
          and head['shipped_check']['model_meta_cols_match'] and abs(within['point']['within_auc'] - cv['same_shelter_auc']['value']) < 1e-9
          and abs(within['point']['reach20'] - cv['reach20_x']['value']) < 1e-9, [meta['auc'], cv['auc']['value']])
    check('files: the model reads nothing about the rescuer: 28 form inputs and two scores, and every baseline but the count-alone row is on the same 28',
          'rescuer_listings' not in meta['cols'] and len(meta['cols']) == 30 and 'no_rescuer' not in meta and meta['evaluation']['rescuer_inputs'] == 'none'
          and sum('28 form inputs' in b['model'] for b in head['baselines']) == 3 and not any('29 form inputs' in b['model'] for b in head['baselines'] + head['locked_baselines'])
          and sum('Rescuer listing count alone' in b['model'] for b in head['baselines']) == 1, meta['cols'])
    check('files: the shipped figures are 0.769 / 0.812 / 1.88× cross-validated and 0.748 / 0.727 / 1.55× on the rescuers set aside',
          [auc(cv['auc']['value']), auc(cv['same_shelter_auc']['value']), times(cv['reach20_x']['value'])] == ['0.769', '0.812', '1.88×']
          and [auc(lock['auc']['value']), auc(lock['same_shelter_auc']['value']), times(lock['reach20_x']['value'])] == ['0.748', '0.727', '1.55×'])
    check('files: the earlier model with the rescuer listing count is kept as not shipped, 0.779 / 0.767 / 1.88× / 1.55×, with the paired cost of removing it',
          [auc(earlier['cross_validated']['auc']['value']), auc(earlier['locked']['auc']['value']), times(earlier['cross_validated']['reach20_x']['value']), times(earlier['locked']['reach20_x']['value'])]
          == ['0.779', '0.767', '1.88×', '1.55×'] and earlier['what'].startswith('NOT SHIPPED') and earlier['form_inputs'] == 29
          and all(abs(earlier['shipped_minus_this'][k]['auc']['value'] - (t['auc']['value'] - earlier['rerun_two_threads'][k]['auc']['value'])) < 1e-12 for k, t in (('cross_validated', cv), ('locked', lock)))
          and earlier['shipped_minus_this']['cross_validated']['auc']['value'] < 0 and earlier['shipped_minus_this']['locked']['auc']['value'] < 0)
    check('files: the first published run is recorded as 0.784 / 0.814 / 1.92× and no shipped file holds it',
          OLD == ['0.784', '0.814', '1.92×'] and auc(meta['auc']) != OLD[0] and times(impact['within_shelter_lift_20']) != OLD[2])
    more = head['more_download']
    check('files: "what more download buys" is recorded as not shipped, on float embeddings: +44.7 MB for 0.775 and +67.8 MB for 0.778, with paired gains',
          more['what'].startswith('NOT SHIPPED') and 'FLOAT embeddings' in more['what'] and more['shipped_recipe_in_that_run']['matches_this_file']
          and [(o['extra_download_mb'], f"{o['cross_validated']['auc']:.4f}") for o in more['options']] == [(44.7, '0.7749'), (67.8, '0.7780')]
          and all(o['gain_auc_cross_validated']['se'] > 0 and abs(o['gain_auc_cross_validated']['value'] - (o['cross_validated']['auc'] - cv['auc']['value'])) < 1e-9 for o in more['options']))

    # Overview.
    tiles = page.eval_on_selector_all('#home-kpi .stat', "tiles => tiles.map(t => [t.querySelector('b').textContent, t.querySelector('span').textContent, t.querySelector('small').textContent])")
    in100 = js_round(100 * cv['auc']['value'])
    check('Overview: the first tile leads with the cross-validated AUC of headline.json, in plain words',
          tiles[0][0] == f'{in100} in 100' and tiles[0][1] == f'The model ranks a true long-stayer above another animal {in100} times in 100', tiles[0])
    check('Overview: its small line gives the cross-validated AUC and the figure on the locked rescuers',
          tiles[0][2] == f"50 is a coin toss. Cross-checked with linked accounts kept together (AUC {cv['auc']['value']:.2f}). {lock['auc']['value']:.2f} on rescuers it never saw"
          and f"{lock['auc']['value']:.2f}" == '0.75', tiles[0][2])
    check('Overview: the reach tile leads with the cross-validated reach and gives the locked one in the small line',
          tiles[1] == [times(cv['reach20_x']['value']), 'more long-stayers reached', f"same budget, inside the same shelter. {times(lock['reach20_x']['value'])} on rescuers it never saw"], tiles[1])
    low, median, high = funnel['net_to_shelters_rm']
    give, gift, ceiling = funnel['conversion_pct'][1], js_round(funnel['mean_gift_rm']), funnel['hosting']['ceiling_users_rounded']
    check('Overview: the funds tile is the expected case of funnel.json with the low and high case, and the cost tile is RM 0 up to the hosting ceiling',
          tiles[2] == [rm(median), 'to shelters per 1,000 monthly users', f'expected case: {give}% give RM {gift}; {rm(low)} to {js_round(high):,} in the low and high case']
          and tiles[3] == ['RM 0', 'hosting and AI running cost', f'everything runs in the browser, up to about {ceiling:,} monthly users'] and len(tiles) == 4, tiles[2:])
    expected = [str(in100), '100', str(in100), '100', '50', f"{cv['auc']['value']:.2f}", f"{lock['auc']['value']:.2f}", f"{cv['reach20_x']['value']:.2f}", f"{lock['reach20_x']['value']:.2f}",
                f'{js_round(median):,}', '1,000', str(give), str(gift), f'{js_round(low):,}', f'{js_round(high):,}', '0', f'{ceiling:,}']
    check('Overview: the tiles hold no other figure', figures(' '.join(' '.join(t) for t in tiles)) == expected, figures(' '.join(' '.join(t) for t in tiles)))
    check('Overview: the share that still waits is the class 4 share of headline.json and the base rate of impact.json',
          page.text_content('#k-base') == f"{js_round(100 * impact['base_rate'])}%" == f"{js_round(100 * head['target']['class_4_share'])}%", page.text_content('#k-base'))

    # Impact: the calculator, with each kind of evidence.
    show(page, 'impact')
    lifts = {'locked': lock['reach20_x']['value'], 'cv': cv['reach20_x']['value']}
    options = page.eval_on_selector_all('#imp [name=v] option', 'options => options.map(o => [o.value, o.textContent, o.selected])')
    check('Impact: the Evidence control offers cautious and cross-validated, each with its figure, cross-validated by default, and no longer the first published run',
          options == [['locked', f"Cautious ({times(lifts['locked'])})", False], ['cv', f"Cross-validated ({times(lifts['cv'])})", True]]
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

    for key, tag in (('cv', 'Measured cross-validated'), ('locked', 'Measured on rescuers it never saw')):
        page.select_option('#imp [name=v]', key)
        got, small = shown(page)
        check(f'Impact, evidence {key}: at a 20% budget the gain is the figure of the file and every result follows from it',
              got == calculator(key, 20) and got['lift'] == times(lifts[key]) and small == tag, f'{got} {small} | {calculator(key, 20)}')
    check('Impact: impact.json is the cross-validated curve: its gain at 20% is the reach of headline.json, and its reach at 20% the share headline.json reports as boosted',
          abs(impact['within_shelter_lift_20'] - lifts['cv']) < 1e-9 and abs(impact['within']['20'][0] - cv['reach20_share']['value']) < 5e-4)
    page.select_option('#imp [name=v]', 'locked')
    page.fill('#imp [name=b]', '30')
    got, small = shown(page)
    check('Impact: at another budget the test on rescuers set aside scales the cross-validated curve by the same ratio, and the tile says "Scaled", not "Measured"',
          got == calculator('locked', 30) and small == 'Scaled on rescuers it never saw', f'{got} {small} | {calculator("locked", 30)}')
    page.select_option('#imp [name=v]', 'cv')
    got, small = shown(page)
    check('Impact: cross-validated at another budget is the measured curve of impact.json', got == calculator('cv', 30) and small == 'Measured cross-validated', f'{got} {small}')
    page.fill('#imp [name=b]', '20')
    page.select_option('#imp [name=v]', 'cv')
    x_range = lambda m: f"{times(m['ci95'][0])} to {times(m['ci95'][1])}"
    note = page.text_content('#imp-ev')
    check('Impact: the note under the result gives the two tests with their intervals, says what is scaled and names the first published run as not offered',
          note == f"Two tests of the gain at a 20% budget. Cautious: {times(lifts['locked'])} (95% interval {x_range(lock['reach20_x'])}) on rescuers the model never saw. "
          f"Cross-validated: {times(lifts['cv'])} ({x_range(cv['reach20_x'])}), with linked accounts kept together. "
          'Only the 20% budget was tested on the rescuers set aside. At other budgets the cross-validated curve is scaled by the same ratio. '
          f"The first published run gave {OLD[2]}, with folds that split linked accounts, no fixed seed and the rescuer's listing count among its inputs; it is not offered here.", note)
    out = page.text_content('#imp-out')
    boosts = js_round(100 * impact['within']['20'][1])
    check('Impact: the long-stayers expected, the boosts and the two shares come from impact.json',
          f'About {long_stayers:.0f} of 100 animals' in out and f'With {boosts} boosts ({rm(boosts * 60)} raised from sponsors)' in out
          and f"Why {js_round(100 * impact['within_base_rate'])}% and not the {js_round(100 * impact['base_rate'])}% of the Overview" in out
          and f"inside the {impact['shelters']:,} larger shelters" in out and impact['shelters'] == cv['shelters_10plus'], out[:300])
    lede = page.text_content('#impact .lede')
    check('Impact: the intro counts the shelters and pets of impact.json and names the run of its no-photo figure',
          f"{impact['shelters']:,} shelters, {impact['pets']:,} pets" in lede and impact['pets'] == cv['listings_in_shelters_10plus']
          and f"With no photos the 20% budget still reaches {times(impact['within_shelter_lift_20_no_photo'])} more than random choice (cross-validated)." in lede and 'first published' not in lede, lede[-200:])
    chart = page.get_attribute('#imp-chart svg', 'aria-label')
    at20 = lambda table: js_round(100 * impact[table]['20'][0])
    check('Impact: the curve is the cross-validated one of the shipped model, and the page says so',
          f"At a 20% budget: {at20('within')}% with the Fur Boost ranking, {at20('within_oldest_first')}% boosting the oldest animals first" in chart
          and 'It is the cross-validated curve of the shipped model.' in page.text_content('#impact'), chart)
    alloc = page.eval_on_selector_all('#alloc .row', "rows => rows.map(r => [r.querySelector('span').textContent, r.querySelector('.val').textContent])")
    alloc_note = page.text_content('#alloc-note')
    check('Impact: where RM 1,000 lands is the replay of impact.json, named as the shipped model, cross-validated',
          alloc == [[name, rm(1000 * share)] for name, share in impact['allocation'].items()]
          and f"Replayed on {impact['pets']:,} held-out listings in {impact['shelters']:,} shelters (cross-validated, shipped model)" in alloc_note
          and f"{rm(1000 * impact['allocation']['Fur Boost ranking'])} reach an animal" in alloc_note and f"against {rm(1000 * impact['allocation']['Random choice'])} at random" in alloc_note, alloc)
    fun = page.text_content('#fun-out')
    rail = [js_round(v) for v in funnel['rails'][page.input_value('#fun [name=r]')]['net_to_shelters_rm']]
    check('Impact: the band of the funds calculator is the low, expected and high case of funnel.json, gifts only',
          f'Low to high case: RM {rail[0]} to RM {rail[2]}' in fun and f'Expected: RM {rail[1]}' in fun and rail == [js_round(v) for v in funnel['net_to_shelters_rm']], fun[:200])

    # Each calculator leads with one sentence and one number, above its inputs and labelled as simulated.
    reached = page.eval_on_selector_all('#imp-out .compare .val', 'cells => cells.map(c => c.textContent)')
    lead = page.evaluate("""['imp', 'fun'].map(id => { const lead = document.querySelector(`#${id}-lead`), form = document.querySelector(`#${id}`);
        return {above: lead.getBoundingClientRect().bottom <= form.getBoundingClientRect().top, sentences: lead.querySelectorAll('.lead-say').length, numbers: lead.querySelectorAll('.hero-num').length,
                number: lead.querySelector('.hero-num').textContent, tags: [...lead.querySelectorAll('.tag')].map(t => t.textContent)}; })""")
    check('Impact: the first calculator leads with the long-stayers reached, the same two figures as its bars, labelled simulated and measured',
          lead[0] == {'above': True, 'sentences': 1, 'numbers': 1, 'number': f'{reached[1]} against {reached[0]} picked at random', 'tags': ['Simulated', 'Measured']}, lead[0])

    all_rails = {**funnel['rails'], 'card': funnel['pledge']}

    def funds(rate_pct):
        """What the funds calculator must show for a share of givers, from its own inputs and the fees of funnel.json: what is given, and what reaches shelters after the fee. No pool."""
        gift, rail = float(page.input_value('#fun [name=g]')), all_rails[page.input_value('#fun [name=r]')]
        donors = 1000 * rate_pct / 100
        return donors * gift, donors * gift - (rail['flat_rm'] * donors + rail['pct'] / 100 * donors * gift)

    check('Impact: the giving slider opens on the expected case of funnel.json and reaches down to the low case, and the payment list is the rails of funnel.json',
          float(page.input_value('#fun [name=c]')) == funnel['conversion_pct'][1] and float(page.get_attribute('#fun [name=c]', 'min')) <= funnel['conversion_pct'][0]
          and page.eval_on_selector_all('#fun [name=r] option', 'options => options.map(o => [o.value, o.textContent])') == [[key, rail['label']] for key, rail in all_rails.items()])
    for rail_name in all_rails:
        page.select_option('#fun [name=r]', rail_name)
        given, alone = funds(float(page.input_value('#fun [name=c]')))
        reaches = f'{round(100 * alone / given, 1):g}%'
        check(f'Impact ({rail_name}): the funds figure is gifts only, with the share of gifts that reaches shelters, and no matching pool in it',
              page.text_content('#fun-lead .hero-num') == f'{rm(alone)} of {rm(given)} given: {reaches} reaches shelters' and page.text_content('#fun-lead .tag') == 'Simulated'
              and page.text_content('#fun-out .hero-num') == rm(alone) and page.text_content('#fun-gifts b') == reaches
              and 'no sponsor matching pool is in this figure' in page.text_content('#fun-gifts') and page.text_content('#fun-sum tr.total td.num') == rm(alone) and lead[1]['above'], page.text_content('#fun-lead'))
        tiles = page.eval_on_selector_all('#fun-cases .stat', "tiles => tiles.map(t => [t.querySelector('.eyebrow').textContent, t.querySelector('b').textContent, t.querySelector('small').textContent])")
        check(f'Impact ({rail_name}): low, expected and high are the three cases of funnel.json at the inputs on screen, and the low case is called an assumption',
              tiles == [[f"{c['name']}: {c['share_pct']:g}% give", rm(funds(c['share_pct'])[1]), f"{'Assumption, no source' if c['kind'] == 'assumption' else 'Published benchmark'}: {rm(funds(c['share_pct'])[0])} given"] for c in funnel['cases']]
              and 'model/funnel.json' in page.text_content('#fun-out') and 'No pilot has measured this share' in page.text_content('#fun-out'), tiles)
    page.select_option('#fun [name=r]', 'fpx')

    # The costs that are not a fee, the pledge, the pool and the unit economics quote funnel.json at the default inputs.
    money = lambda v: f'RM {v:.2f}'
    lab, unit, pool, pledge = funnel['labour'], funnel['unit_economics'], funnel['matching_pool_hypothetical'], funnel['pledge']
    costs, fun = page.inner_text('#fun-costs'), page.text_content('#fun-out')
    check('Impact: refunds and the hours of confirming actions and answering donors are priced, each marked as assumed',
          f"− {money(funnel['leakage']['refunds_rm'][1])}" in costs and f"{lab['moderation_hours']:.1f} h" in costs and f"{lab['support_hours']:.1f} h" in costs and money(lab['cost_if_paid_rm']) in costs
          and costs.count('Assumed') == 4 and 'Today they are unpaid shelter time' in costs and f"Up to about {funnel['hosting']['ceiling_users_rounded']:,} monthly users" in costs, costs)
    check('Impact: a pledge charged later is priced by card with failed charges, and the page says it cannot run on FPX',
          'cannot run on FPX' in page.text_content('#fun-pledge') and 'a card on file or an FPX e-mandate' in page.text_content('#fun-pledge')
          and f"about {money(pledge['expected_to_arrive_rm'])} of a {rm(pledge['pledge_rm'])} pledge arrives ({pledge['share_of_pledge_arriving_pct']:g}%)" in page.text_content('#fun-pledge'), page.text_content('#fun-pledge'))
    cost = unit['cost_per_boost_rm']
    stats = page.eval_on_selector_all('#fun-unit .stat', "tiles => tiles.map(t => [t.querySelector('b').textContent, t.querySelector('small').textContent])")
    even = int(-(-unit['break_even']['users'][1] // 100) * 100)
    check('Impact: boosts per 1,000 users, cost per boost and the break-even audience are those of funnel.json',
          stats == [[f"{unit['boosts_per_1000_users'][1]:.1f}", 'from gifts only'], [money(cost['payment_fee']), f"{money(cost['total_labour_paid'])} if the hours were paid"], [f'{even:,}', 'Assumed upkeep; nobody has costed it']]
          and f'once about {even:,} people use the site' in page.text_content('#fun-even'), stats)
    check('Impact: the matching pool stands apart as hypothetical, with its cap and what it is worth at 100,000 users',
          page.text_content('#fun-pool .tag') == 'Hypothetical' and 'Not counted' in page.text_content('#fun-pool') and 'No sponsor has signed' in page.text_content('#fun-pool')
          and f"it would add {rm(pool['pool_rm'][1])} a month" in page.text_content('#fun-pool') and f"worth {rm(pool['per_1000_users_at_100k_rm'])} per 1,000 users" in page.text_content('#fun-pool')
          and 'matching pool' not in page.text_content('#fun-sum'), page.text_content('#fun-pool'))
    sources = rows_of(page, 'fun-sources')[1:]
    kinds = {'source': 'Published figure', 'measured': 'Measured here', 'assumption': 'Assumption'}
    check('Impact: the fold "Assumptions and sources" lists every rate of funnel.json with its source and the day it was read, and every assumption is called one',
          page.text_content('#fun-sources summary') == 'Assumptions and sources'
          and sources == [[a['what'], a['value'], kinds[a['kind']], a['source'], a['read'] or 'Not read anywhere'] for a in funnel['assumptions']]
          and all((a['kind'] == 'assumption') == (a['read'] is None) for a in funnel['assumptions']), sources[:2])

    # The hosting note: data served = users x (first visit + one in ten x photo model), against the 100 GB soft limit read on its date.
    hosting = funnel['hosting']
    per_user_mb = hosting['shell_mb'] + hosting['photo_share'] * hosting['photo_mb']
    host, host_note = rows_of(page, 'host')[1:], page.text_content('#host')
    check('Impact: the hosting table is worked out from the measured sizes and the published limit of funnel.json, as a dated note with its sources',
          (hosting['shell_mb'], hosting['photo_share'], hosting['photo_mb'], hosting['pages_soft_limit_gb']) == (0.36, 0.1, 26.3, 100)
          and host == [['1,000', f'{1000 * per_user_mb / 1000:.1f} GB', 'RM 0: 3% of its soft limit', 'RM 0 by its published limits'],
                       ['100,000', f'{js_round(100000 * per_user_mb / 1000):,} GB', '3 times its soft limit', 'RM 0 by its published limits'],
                       ['1,000,000', f'{js_round(1000000 * per_user_mb / 1000):,} GB', 'Not viable', 'RM 0 by its published limits']]
          and f"Dated note, {hosting['read']}." in host_note and f'RM 0 up to about {int(100 * 1000 / per_user_mb // 1000 * 1000):,} users a month' in host_note
          and 'docs.github.com' in host_note and 'developers.cloudflare.com' in host_note and 'third-party summary' in host_note and 'not meant for commercial transactions' in host_note
          and 'no payment runs on this page' in host_note and 'paid at the payment provider' in host_note and 'not a quote' in host_note, host)

    # How it works.
    show(page, 'about')
    page.wait_for_selector('#within caption', state='attached')
    hidden = next(b for b in head['baselines'] if 'photo hidden' in b['model'])
    check('How it works: the Model card quotes the cross-validated AUC with a cover photo and with the photo hidden, and counts 28 inputs',
          page.text_content('#auc') == auc(cv['auc']['value']) == auc(meta['auc']) and page.text_content('#auc-np') == auc(hidden['auc']) == auc(meta['auc_no_photo'])
          and 'LightGBM with 28 inputs a shelter can type in and nothing about who lists' in page.text_content('#how-model + p') and '29 inputs' not in page.text_content('#how-model + p'), page.text_content('#how-model + p'))
    check('How it works: the validation card says linked accounts stay in one fold',
          'grouped by rescuer, with accounts that share a cover photo or a copied description kept in one fold' in page.text_content('#about')
          and cv['folds'] == 'GroupKFold(5) on linked rescuer groups')
    pred, obs = meta['calibration']['pred'], meta['calibration']['obs']
    check('How it works: the calibration sentence quotes model_meta.json, the shipped model',
          page.text_content('#cal') == f'predicted {pred[len(pred) // 2]:.2f} → observed {obs[len(pred) // 2]:.2f} in a middle tenth, {pred[-1]:.2f} → {obs[-1]:.2f} in the riskiest tenth', page.text_content('#cal'))
    rows, note = rows_of(page, 'headline'), page.text_content('#headline-note')
    tested = lambda r: [between(r['auc'], auc), between(r['same_shelter_auc'], auc), between(r['brier'], auc), between(r['reach20_x'], times)]
    check('headline table: the cross-validated and the locked rows equal headline.json',
          rows[2][:5] == ['5-fold, linked rescuers kept together'] + tested(cv) and rows[3][:5] == ['One rescuer in five set aside before the final figures'] + tested(lock), rows[2:4])
    check('headline table: the first published run is not a row of the table; only its note names it',
          not any(OLD[0] in cell or OLD[2] in cell for row in rows for cell in row) and len(rows) == 5 + len(head['baselines']) - 1 + 1 + 3 + 3 + 1 + 2, len(rows))
    # The baselines on the rescuers set aside, and the paired gap to the one-hot logistic regression.
    signed3 = lambda v: f"{'−' if v < 0 else '+'}{abs(v):.3f}"
    signed_x = lambda v: f"{'−' if v < 0 else '+'}{abs(v):.2f}×"
    simple = lambda b: [b['model'], auc(b['auc']), auc(b['same_shelter_auc']), auc(b['brier']), times(b['reach20_x']), between(b['app_minus_this_auc'], auc)]
    start = 5 + len(head['baselines']) - 1
    kept = [b for b in head['locked_baselines'] if b['model'].startswith(('Age alone', 'Logistic regression on the 28 form inputs, categories one-hot', 'LightGBM on the 28 form inputs'))]
    check('headline table: age alone, the one-hot logistic regression and LightGBM on the form are also scored on the rescuers set aside',
          rows[start] == ['Simpler models on the rescuers set aside (each trained on the other rescuers)'] and len(kept) == 3 and rows[start + 1:start + 4] == [simple(b) for b in kept], rows[start:start + 4])
    pairs = head['app_minus_onehot_logistic']
    GAPS = [('auc', 'AUC', signed3), ('same_shelter_auc', 'same-shelter AUC', signed3), ('brier', 'Brier score', signed3), ('reach20_x', 'reach', signed_x)]

    def paired(label, d):
        clear, unclear = [name for key, name, _ in GAPS if not d[key]['interval_includes_zero']], [name for key, name, _ in GAPS if d[key]['interval_includes_zero']]
        return [label] + [between(d[key], f) for key, _, f in GAPS] + [(f"Clear of zero: {', '.join(clear)}. " if clear else '') + (f"Interval includes zero: {', '.join(unclear)}." if unclear else '')]
    check('headline table: the paired gap to the one-hot logistic regression equals headline.json on both tests and says which intervals include zero',
          rows[start + 7][0].startswith('App model minus the one-hot logistic regression') and rows[start + 8] == paired('On the 5 folds', pairs['cross_validated'])
          and rows[start + 9] == paired('On the rescuers set aside', pairs['locked']) and len(rows) == start + 10, rows[start + 7:])
    cost = earlier['shipped_minus_this']
    check('headline table: a labelled group "with the rescuer\'s listing count (not shipped)" keeps the earlier figures with intervals and the paired cost in AUC',
          rows[start + 4][0].startswith("With the rescuer's listing count (not shipped)")
          and rows[start + 5] == ["With the rescuer's listing count (not shipped), 5-fold"] + tested(earlier['cross_validated']) + [f"shipped minus this: {between(cost['cross_validated']['auc'], signed3)}"]
          and rows[start + 6] == ["With the rescuer's listing count (not shipped), rescuers set aside"] + tested(earlier['locked']) + [f"shipped minus this: {between(cost['locked']['auc'], signed3)}"]
          and [rows[start + 5][1][:5], rows[start + 6][1][:5], rows[start + 5][4][:5], rows[start + 6][4][:5]] == ['0.779', '0.767', '1.88×', '1.55×'], rows[start + 4:start + 7])
    check('headline note: says the count was removed, why, and what it cost in AUC on both tests',
          'The app model reads nothing about who lists.' in note and 'a new or one-time rescuer has no history, and a model that leans on who lists is less fair and less portable' in note
          and f"Removing it cost {auc(abs(cost['cross_validated']['auc']['value']))} ({signed3(cost['cross_validated']['auc']['ci95'][0])} to {signed3(cost['cross_validated']['auc']['ci95'][1])}) of AUC cross-validated "
              f"and {auc(abs(cost['locked']['auc']['value']))} ({signed3(cost['locked']['auc']['ci95'][0])} to {signed3(cost['locked']['auc']['ci95'][1])}) on the rescuers set aside" in note
          and 'so every comparison is like for like' in note, note)
    rows_more, note_more = rows_of(page, 'more-download'), page.text_content('#more-download-note')
    gain = lambda g: f"{signed3(g['value'])} (±{g['se']:.3f})"
    check('"What more download would buy": a small table under the headline note, the shipped row first, two rows marked not shipped with their paired gains',
          rows_more[0][:2] == ['Cover photo read by', 'Extra download'] and rows_more[1] == ['Shipped: one network (DINO ViT-S/16)', 'none', auc(cv['auc']['value']), 'the shipped model', auc(lock['auc']['value']), 'the shipped model']
          and rows_more[2:] == [[f"Not shipped: {o['photo_networks']}", f"+{o['extra_download_mb']:.1f} MB", auc(o['cross_validated']['auc']), gain(o['gain_auc_cross_validated']), auc(o['locked']['auc']), gain(o['gain_auc_locked'])] for o in more['options']]
          and [row[1:3] for row in rows_more[2:]] == [['+44.7 MB', '0.775'], ['+67.8 MB', '0.778']]
          and page.evaluate("document.querySelector('#headline-note').compareDocumentPosition(document.querySelector('#more-download')) & Node.DOCUMENT_POSITION_FOLLOWING") != 0
          and page.evaluate("document.querySelector('#more-download').compareDocumentPosition(document.querySelector('#ladder')) & Node.DOCUMENT_POSITION_FOLLOWING") != 0, rows_more)
    check('"What more download would buy": the note says neither row is shipped and that the gains are on float embeddings',
          note_more.startswith('What more download would buy. Neither row is shipped') and 'computed on float embeddings' in note_more
          and '+44.7 MB for AUC 0.775, +67.8 MB for AUC 0.778' in note_more, note_more)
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
          and f"so {old['listings_in_linked_groups_that_straddle_folds']:,} listings sat in {old['linked_groups_that_straddle_folds']} groups of linked accounts that fell on both sides of a fold, and it set no seed. It also read the rescuer's listing count. The first row keeps linked accounts together, fixes the seed, reads nothing about the rescuer and replaces it." in note
          and 'is the cross-validated figure' not in note and 'rescuers kept apart' not in page.text_content('#about'), note)
    rows, note = rows_of(page, 'ladder'), page.text_content('#ladder-note')
    result = lambda r: [auc(r['auc']), auc(r['within_auc']), times(r['reach20'])]
    check('ladder: the form-only and app rows are the shipped recipe and equal model_meta.json and the headline; only the full offline model is named as the first published run',
          rows[0][0] == 'Model' and rows[1][0] == 'Form only (28 inputs, nothing about the rescuer)' and rows[1][1:] == result(meta['results']['form only (version 1)'])
          and rows[2][0] == 'This app: form + description + cover photo, scored in your browser'
          and rows[2][1:] == result(meta['results']['form + text + cover photo']) == [auc(cv['auc']['value']), auc(cv['same_shelter_auc']['value']), times(cv['reach20_x']['value'])]
          and rows[3][0].startswith('Full model, offline, first published run') and rows[3][1:] == result(ladder['ladder'][-1]), rows[:4])
    full = head['full_model_offline']
    span = lambda m: f"{auc(m['value'])} (95% interval {auc(m['ci95'][0])} to {auc(m['ci95'][1])})"
    check('ladder: the full offline model row carries its interval and its figure on the rescuers set aside, as audit.json has them',
          rows[3][0].endswith(f". Rerun on a laptop: AUC {span(full['cross_validated']['auc'])}; on the rescuers set aside: {span(full['locked']['auc'])}")
          and span(full['locked']['auc']) == '0.798 (95% interval 0.771 to 0.823)' and full['locked']['same_lock_as_this_file']
          and full['cross_validated']['auc'] == {'value': audit['runs']['as published']['rungs'][FULL]['auc'], 'ci95': audit['interval_published']}
          and full['locked']['auc'] == {'value': audit['runs']['locked rescuers']['rungs'][FULL]['auc'], 'ci95': audit['interval_locked']}, rows[3][0])
    check('ladder note: says which rows are the shipped model and that the full offline model is the first published run and reads the rescuer',
          note.startswith('The first two rows are the model this app runs, tested with linked accounts kept together and a fixed seed: the same figures as the headline table above. '
                          "The full offline model is from the first published run: 5 folds grouped by rescuer only, with no fixed seed, and it reads the rescuer's listing count and shelter profile, which this app does not."), note[:300])
    rows, note = rows_of(page, 'within'), page.text_content('#within-note')
    point, ci, d5 = within['point'], within['interval_95'], within['without_five_largest']
    line = lambda key, f: [f(point[key]), f'{f(ci[key][0])} to {f(ci[key][1])}', f(d5[key])]
    money = lambda v: rm(1000 * v)
    keys = [('within_auc', auc), ('auc_listing_weighted', auc), ('auc_mean_of_shelters', auc), ('reach20', times), ('ranking', money), ('oldest_first', money), ('random', money), ('ranking_minus_oldest', money)]
    check('same-shelter table: every cell equals within.json, which is the shipped model, so nothing in it is named as the first published run',
          [row[1:] for row in rows[1:]] == [line(key, f) for key, f in keys] and rows[0][1] == 'App model'
          and rows[1][0].startswith('Same-shelter AUC: every pair counts once') and rows[4][0].startswith('Reach with a 20% budget, against random choice')
          and rows[1][1] == auc(cv['same_shelter_auc']['value']) and rows[4][1] == times(cv['reach20_x']['value']) and 'first published' not in page.text_content('#within'), rows[:5])
    check('same-shelter note: its figures are the headline ones, with the interval of the reach',
          f"less than the headline {auc(point['within_auc'])}" in note and f"The reach of {times(point['reach20'])} could be anywhere from {times(ci['reach20'][0])} to {times(ci['reach20'][1])}" in note
          and f"There the same-shelter AUC is {auc(cv['same_shelter_auc']['value'])}, {auc(cv['same_shelter_auc_unweighted_shelter_mean'])} counting every shelter once, and the reach {times(cv['reach20_x']['value'])}." in note
          and 'first published' not in note
          and f"one shelter supplies {js_round(100 * within['pairs']['largest_shelter_share'])}% of the pairs" in note
          and abs(within['pairs']['largest_shelter_share'] - cv['largest_shelter_share_of_pairs']) < 1e-9, note[-420:])
    rows, note, dup = rows_of(page, 'checks'), page.text_content('#checks-note'), meta['duplicates']
    check('score checks: the rows equal leakage.json and the grouped row no longer claims to be how every number is measured',
          [row[1] for row in rows[1:]] == [auc(r['auc']) for r in leakage['rungs']] and 'the kind of test this project reports' in rows[-1][0]
          and 'how every number on this site is measured' not in page.text_content('#about'), rows)
    check('score checks: the shared-cover figures equal model_meta.json, and the table says it was computed with the earlier form inputs',
          f"Without them the app model's AUC is {auc(dup['auc_without'])}, against {auc(dup['auc'])} with every listing." in note and auc(dup['auc']) == auc(cv['auc']['value'])
          and "The table above was computed with the form inputs of the earlier model, which included the rescuer's listing count" in note, note[-420:])
    audit_note = page.text_content('#audit-note')
    check('attacks: the note says the app no longer reads the rescuer input and what removing it cost, from headline.json',
          f"The model in this app no longer reads that input. Removing it cost {abs(cost['cross_validated']['auc']['value']):.3f} of AUC cross-validated ({auc(cv['auc']['value'])} without it, {auc(earlier['cross_validated']['auc']['value'])} with it) "
          f"and {abs(cost['locked']['auc']['value']):.3f} on the rescuers set aside ({auc(lock['auc']['value'])} against {auc(earlier['locked']['auc']['value'])})" in audit_note, audit_note[-800:-300])
    sub = page.eval_on_selector_all('#subgroups tr:not(.group)', 'rows => rows.map(row => row.cells[4].textContent)')
    sized = [g for g in meta['subgroups'] if g['split'] == 'Listings by the same rescuer']
    sub_note = page.text_content('#subgroups-note')
    check('subgroups: every AUC equals model_meta.json, and the note says the estimate is off by the rescuer\'s size, with both figures',
          sub[1:] == [auc(g['auc']) for g in meta['subgroups']] and sub_note.startswith('The held-out predictions of the shipped model, split four ways.')
          and "By the rescuer's size it does not, and that is the price of reading nothing about who lists" in sub_note
          and f"for rescuers with 1 to 3 listings it says {100 * sized[0]['predicted']:.1f}% predicted against {100 * sized[0]['observed']:.1f}% observed" in sub_note
          and f"for rescuers with 21 or more listings {100 * sized[-1]['predicted']:.1f}% predicted against {100 * sized[-1]['observed']:.1f}% observed" in sub_note
          and sized[0]['predicted'] < sized[0]['observed'] and sized[-1]['predicted'] > sized[-1]['observed'], sub_note)

    # No page shows a figure of the first published run without naming it.
    unmarked = page.evaluate(UNMARKED, OLD)
    check('no screen shows 0.784, 0.814 or 1.92× without the words "first published"', not unmarked, ' | '.join(unmarked))
    everything = page.evaluate("document.body.textContent + [...document.querySelectorAll('[aria-label]')].map(el => el.getAttribute('aria-label')).join(' ')")
    check('each of the three is still on the page, so the check above has something to read', all(figure in everything for figure in OLD), [figure for figure in OLD if figure not in everything])
    check('"29 inputs" is nowhere on the How it works screen', '29 inputs' not in page.text_content('#about') and '29 form inputs' not in page.text_content('#about'))
    for tab, reach_shown in (('home', 0), ('impact', 1)):
        text = page.text_content(f'#{tab}')
        check(f'{tab}: neither the first published AUC nor same-shelter AUC is shown, and the first published reach only once, in the note of the calculator',
              OLD[0] not in text and OLD[1] not in text and text.count(OLD[2]) == reach_shown and page.text_content('#imp-ev').count(OLD[2]) == 1, text.count(OLD[2]))
    check('no script error', not page.errors, page.errors)
    page.context.close()

    # Without headline.json the cross-validated figures of model_meta.json and impact.json still fill the tiles: they are the same model.
    page = open_page(browser, missing='headline')
    kpi = page.eval_on_selector_all('#home-kpi .stat', "tiles => tiles.map(t => [t.querySelector('b').textContent, t.querySelector('small').textContent])")
    check('headline.json missing: the Overview shows the same cross-validated figures from model_meta.json and impact.json and says the second test did not load',
          kpi[0] == [f"{js_round(100 * meta['auc'])} in 100", f"50 is a coin toss. Cross-checked with linked accounts kept together (AUC {meta['auc']:.2f}). The test on rescuers set aside could not be loaded"]
          and kpi[1] == [times(impact['within_shelter_lift_20']), 'same budget, inside the same shelter (cross-checked; the test on rescuers set aside could not be loaded)']
          and kpi[1][0] == times(cv['reach20_x']['value']), kpi[:2])
    show(page, 'impact')
    got, small = shown(page)
    check('headline.json missing: the calculator has no Evidence control, uses the cross-validated curve of impact.json and says so',
          page.locator('#imp [name=v]').count() == 0 and got == calculator('cv', 20) and small == 'Measured cross-validated'
          and page.text_content('#imp-ev') == 'The test on rescuers set aside could not be loaded. This is the cross-validated figure of the shipped model, with linked accounts kept together.', f'{got} {small}')
    show(page, 'about')
    page.wait_for_selector('#within caption', state='attached')
    unmarked = page.evaluate(UNMARKED, OLD)
    check('headline.json missing: still no unnamed figure of the first published run', not unmarked and page.text_content('#auc') == auc(meta['auc']) and page.locator('#more-download tr').count() == 0 and not page.errors, ' | '.join(unmarked))
    page.context.close()
    browser.close()

finish(results)
