/**
 * Impact tab: two calculators.
 *   1. What a boost budget achieves with and without the ranking. Who is reached is measured on held-out data,
 *      comparing animals inside the same shelter; how well a boost works is the visitor's assumption.
 *      impact.json holds the cross-validated curve of the shipped model. The "Evidence" control can rescale it to the
 *      gain on the rescuers set aside (headline.json): every result of the calculator is linear in the share of
 *      long-stayers the ranking reaches.
 *   2. Funds raised per 1,000 monthly users, from gifts only: a low, expected and high case, the payment fee by rail, the
 *      costs that are not a fee (refunds, hours of labour), unit economics and a break-even line. A sponsor matching pool
 *      is shown apart as hypothetical and is in no total. Every rate comes from model/funnel.json (train/funnel.py), and a
 *      fold lists each one with its source and the day it was read, or says that it is an assumption.
 * Each calculator leads with one sentence and one number above its inputs. A dated note says what hosting costs as the audience grows.
 */
import {$, fieldNumber, fmt, plural, settleNumberFields} from './dom.js';
import {lineChart} from './charts.js';
import {loadHeadline} from './home.js';

const USERS = 1000;            // the funds calculator counts per this many monthly users

/**
 * The payment rails of model/funnel.json: the three ways to pay a gift now, and the card a pledge charged later needs.
 * A fee is a flat amount per gift plus a share of the gift.
 */
const railsOf = f => ({...f.rails, card: f.pledge});
const feeOf = (rail, gifts, donors) => rail.flat_rm * donors + rail.pct / 100 * gifts;
const rm2 = value => `RM ${value.toFixed(2)}`;
const share = value => `${+value.toFixed(1)}%`;

let impact, funnel;
// The tests of the gain at a 20% budget the visitor can choose from, by the value of the Evidence control. Without
// headline.json only the cross-validated figure (impact.json) is known.
const CROSS_VALIDATED = 'cross-validated';
let evidence = {};

const pct = share => `${Math.round(share * 100)}%`;

/**
 * How many times more long-stayers the ranking reaches than random choice with the same budget. At the default 20%
 * budget this is the one stored figure every screen quotes (impact.within_shelter_lift_20).
 */
function liftAt(budget) {
  const [reach, boosted] = impact.within[budget];
  return budget === 20 ? impact.within_shelter_lift_20 : reach / boosted;
}

/** The Evidence control: a select at the end of the calculator's form, cross-validated by default. */
function addEvidenceControl(h) {
  const x = v => `${v.toFixed(2)}×`, range = m => `${x(m.ci95[0])} to ${x(m.ci95[1])}`;
  const cv = h.cross_validated.reach20_x, lock = h.locked.reach20_x, first = h.published_check.model_meta_json.reach20_x;
  evidence = {
    locked: {lift: lock.value, name: 'Cautious', tag: 'on rescuers it never saw'},
    cv: {lift: impact.within_shelter_lift_20, name: 'Cross-validated', tag: CROSS_VALIDATED},   // the stored curve itself, so its scale is exactly 1
  };
  $('#imp').insertAdjacentHTML('beforeend', `<label>Evidence <select name="v">${Object.entries(evidence).map(([key, e]) =>
    `<option value="${key}"${key === 'cv' ? ' selected' : ''}>${e.name} (${x(e.lift)})</option>`).join('')}</select></label>`);
  evidence.note = `Two tests of the gain at a 20% budget. Cautious: ${x(lock.value)} (95% interval ${range(lock)}) on rescuers the model never saw. ` +
    `Cross-validated: ${x(cv.value)} (${range(cv)}), with linked accounts kept together. ` +
    'Only the 20% budget was tested on the rescuers set aside. At other budgets the cross-validated curve is scaled by the same ratio. ' +
    `The first published run gave ${x(first)}, with folds that split linked accounts, no fixed seed and the rescuer's listing count among its inputs; it is not offered here.`;
}

function renderImpact() {
  const form = $('#imp');
  const animals = fieldNumber(form.n), budget = +form.b.value, boostCost = fieldNumber(form.k);
  const success = +form.e.value / 100, daysSaved = fieldNumber(form.d), dayCost = fieldNumber(form.c);
  $('#imp-b').textContent = `${budget}%`;
  $('#imp-e').textContent = pct(success);

  // impact.within[budget] = [share of long-stayers reached by the ranking, share of animals boosted]
  // The chosen test rescales the cross-validated reach by (its gain at 20%) / (the cross-validated gain at 20%).
  const chosen = evidence[form.v?.value] ?? {lift: impact.within_shelter_lift_20, tag: CROSS_VALIDATED};
  const scale = chosen.lift / impact.within_shelter_lift_20, [measuredReach, boosted] = impact.within[budget], reach = measuredReach * scale;
  const measured = budget === 20 || scale === 1;
  const longStayers = animals * impact.within_base_rate, boosts = Math.round(animals * boosted);
  const withModel = longStayers * reach, atRandom = longStayers * boosted, spent = boosts * boostCost;
  const compareRow = (name, hit, cls) => `<div class="row"><span>${name}</span><div class="meter ${cls}"><i style="width:${hit / longStayers * 100}%"></i></div><span class="val">${hit.toFixed(1)}</span></div>`;
  // On a phone the table is stacked (table.cards in style.css): the first cell heads its row, every other cell follows its column's name.
  const columns = ['Who gets the boosts', 'Long-stayers reached', 'Extra adoptions', 'Shelter days saved', 'Care cost saved'];
  const tableRow = (name, hit) => `<tr>${[name, hit.toFixed(1), (hit * success).toFixed(1), fmt(hit * success * daysSaved), `RM ${fmt(hit * success * daysSaved * dayCost)}`]
    .map((cell, i) => `<td data-label="${columns[i]}"${i ? ' class="num"' : ''}>${cell}</td>`).join('')}</tr>`;

  $('#imp-lead').innerHTML = `<p class="lead-say">In a shelter of ${fmt(animals)} animals, ${plural(boosts, 'boost')} chosen by the ranking reach this many of the ${longStayers.toFixed(0)} who will wait 100+ days:</p>
    <div class="hero-num">${withModel.toFixed(1)} <small>against ${atRandom.toFixed(1)} picked at random</small></div>
    <p class="note"><span class="tag">Simulated</span> a shelter of this size. <span class="tag m">Measured</span> who the ranking reaches, on held-out listings.</p>`;
  $('#imp-out').innerHTML = `<p>About <b>${longStayers.toFixed(0)}</b> of ${fmt(animals)} animals are expected to wait 100+ days. With <b>${boosts}</b> ${boosts === 1 ? 'boost' : 'boosts'} (RM ${fmt(spent)} raised from sponsors), this many of them get one:</p>
    <p class="note" id="imp-rate">Why ${pct(impact.within_base_rate)} and not the ${pct(impact.base_rate)} of the Overview: ${pct(impact.base_rate)} is the share across all listings; ${pct(impact.within_base_rate)} is the share inside the ${fmt(impact.shelters)} larger shelters of the held-out data, where the ranking was measured.</p>
    <div class="compare" role="img" aria-label="Long-stayers reached: ${atRandom.toFixed(1)} with random choice, ${withModel.toFixed(1)} with the Fur Boost ranking, out of ${longStayers.toFixed(0)}">${compareRow('Random choice', atRandom, 'ctx')}${compareRow('Fur Boost ranking', withModel, '')}</div>
    <p class="note">Long-stayers reached. Each track is all ${longStayers.toFixed(0)} expected long-stayers.</p>
    <div class="stats">
      <div class="stat"><b>${(liftAt(budget) * scale).toFixed(2)}×</b><span>more long-stayers reached with the same money</span><small><span class="tag${measured ? ' m">Measured' : '">Scaled'}</span> ${chosen.tag}</small></div>
      <div class="stat"><b>RM ${fmt(spent / (withModel * success))}</b><span>per extra adoption with Fur Boost</span><small>RM ${fmt(spent / (atRandom * success))} when picked at random</small></div>
      <div class="stat"><b>${fmt(withModel * success * daysSaved)}</b><span>shelter days saved</span><small>${fmt(atRandom * success * daysSaved)} when picked at random</small></div>
    </div>
    <p class="note" id="imp-ev">${evidence.note ?? 'The test on rescuers set aside could not be loaded. This is the cross-validated figure of the shipped model, with linked accounts kept together.'}</p>
    <details><summary>See the numbers as a table</summary><div class="scroll" tabindex="0" role="region" aria-label="Random choice against the Fur Boost ranking, table"><table class="cards" id="imp-table"><caption class="sr">Random choice against the Fur Boost ranking</caption><tr>${columns.map((name, i) => `<th scope="col"${i ? ' class="num"' : ''}>${name}</th>`).join('')}</tr>${tableRow('Random choice', atRandom)}${tableRow('Fur Boost ranking', withModel)}</table></div></details>`;
  renderGainChart(budget);
  return `${plural(boosts, 'boost')}: ${withModel.toFixed(1)} long-stayers reached with the ranking, ${atRandom.toFixed(1)} at random.`;
}

/** The measured curve behind the calculator: long-stayers reached at every budget, against two simpler rules. */
function renderGainChart(budget) {
  const curve = table => Object.keys(table).map(Number).sort((a, b) => a - b).map(b => [100 * table[b][1], 100 * table[b][0]]);
  const model = curve(impact.within), oldest = curve(impact.within_oldest_first);
  const at20 = table => Math.round(100 * table[20][0]);
  lineChart($('#imp-chart'), {
    series: [
      {name: 'Fur Boost ranking', cls: 'c-main', points: model},
      {name: 'Oldest first', cls: 'c-alt', points: oldest},
      {name: 'Random choice', cls: 'c-ref', dashed: true, points: model.map(([x]) => [x, x])},
    ],
    x: {label: 'Animals boosted', max: 50, ticks: [0, 10, 20, 30, 40, 50], format: v => `${Math.round(v)}%`},
    y: {label: 'Share of long-stayers reached', max: 75, ticks: [0, 25, 50, 75], format: v => `${Math.round(v)}%`},
    marker: 100 * impact.within[budget][1], markerLabel: 'your budget',
    summary: `Share of long-stayers reached for budgets up to 50% of animals. At a 20% budget: ${at20(impact.within)}% with the Fur Boost ranking, ` +
      `${at20(impact.within_oldest_first)}% boosting the oldest animals first, 20% at random.`,
  });
}

function renderFunds() {
  const form = $('#fun'), f = funnel;
  const boostCost = fieldNumber($('#imp').k);   // the price of one boost is the one typed in the first calculator
  const sponsorRate = +form.c.value / 100, gift = fieldNumber(form.g), questRate = +form.v.value / 100, match = fieldNumber(form.m);
  $('#fun-c').textContent = `${(sponsorRate * 100).toFixed(1)}%`;
  $('#fun-v').textContent = pct(questRate);

  const rails = railsOf(f), railName = rails[form.r.value] ? form.r.value : 'fpx', rail = rails[railName];
  const pool = f.matching_pool_hypothetical, matched = Math.min(pool.cap_rm_per_month, USERS * questRate * match);
  /** What reaches shelters from gifts when this share of users gives: gifts minus the payment fee. No pool, ever. */
  const fromGifts = rate => { const givers = USERS * rate, given = givers * gift; return given - feeOf(rail, given, givers); };
  const donors = USERS * sponsorRate, gifts = donors * gift, fees = feeOf(rail, gifts, donors), net = fromGifts(sponsorRate);
  const reaches = gifts ? 100 * net / gifts : 0, lost = gift ? 100 * feeOf(rail, gift, 1) / gift : 0;
  const cases = f.cases.map(c => ({name: c.name, share: c.share_pct, given: USERS * c.share_pct / 100 * gift, net: fromGifts(c.share_pct / 100), assumed: c.kind === 'assumption'}));
  const [low, expected, high] = (f.rails[railName] ?? f.pledge).net_to_shelters_rm.map(Math.round);
  const overview = Math.round(f.net_to_shelters_rm[1]);
  const axisMax = Math.max(high * 1.15, net * 1.1), at = value => (100 * Math.min(value, axisMax) / axisMax).toFixed(1);

  // Costs that are not a payment fee: refunds, and the hours of confirming actions and answering donors.
  const refunds = gifts * f.leakage.refund_pct / 100, lab = f.labour;
  const moderation = USERS * questRate * lab.minutes_per_confirmation / 60, support = donors * lab.support_queries_per_gift * lab.minutes_per_query / 60;
  const hours = moderation + support, sampled = moderation / lab.sampled_one_in + support, paid = hours * lab.rm_per_hour_if_paid;
  const boosts = net / boostCost, perBoostFee = reaches ? boostCost / (reaches / 100) - boostCost : 0;
  const upkeep = f.unit_economics.break_even.upkeep_rm_per_month, breakEven = net > 0 ? Math.ceil(upkeep / (net / USERS) / 100) * 100 : null;
  const p = f.pledge, host = f.hosting;

  $('#fun-lead').innerHTML = `<p class="lead-say">Per ${fmt(USERS)} monthly users, this much reaches shelters each month from gifts alone, after payment fees:</p>
    <div class="hero-num">RM ${fmt(net)} <small>of RM ${fmt(gifts)} given: ${share(reaches)} reaches shelters</small></div>
    <p class="note"><span class="tag">Simulated</span> No gift has been made yet: every rate below is an assumption you can change. A sponsor matching pool is not counted.</p>`;
  $('#fun-out').innerHTML = `<span class="eyebrow">Reaches shelters each month, from gifts only</span>
    <div class="hero-num">RM ${fmt(net)}</div>
    <p id="fun-gifts"><b>${share(reaches)}</b> of what is given reaches shelters: ${donors.toFixed(0)} gifts of RM ${fmt(gift)}, less the payment fee. Gifts only: no sponsor matching pool is in this figure.</p>
    <p>That funds about <b>${plural(Math.round(boosts), 'boost')}</b> of RM ${fmt(boostCost)}.</p>
    <p class="note" id="fun-point">${Math.round(net) === overview ? `The same figure as on the Overview, RM ${fmt(overview)}: the expected case of model/funnel.json, where ${share(f.conversion_pct[1])} give RM ${fmt(f.mean_gift_rm)} by FPX.`
      : `This is the calculator's value for exactly these inputs. The Overview shows RM ${fmt(overview)}: the expected case, where ${share(f.conversion_pct[1])} give RM ${fmt(f.mean_gift_rm)} by FPX.`}</p>
    <table id="fun-sum"><caption class="sr">Where the monthly figure comes from</caption><tr><td>Gifts (${donors.toFixed(0)} donors × RM ${fmt(gift)})</td><td class="num">RM ${fmt(gifts)}</td></tr>
    <tr><td>Payment fees (${rail.label})</td><td class="num">− RM ${fmt(fees)}</td></tr>
    <tr class="total"><td>Reaches shelters each month, gifts only</td><td class="num">RM ${fmt(net)}</td></tr></table>
    <span class="eyebrow">If fewer or more people give</span>
    <div class="stats" id="fun-cases" role="group" aria-label="Low, expected and high case">${cases.map(c =>
      `<div class="stat"><span class="eyebrow">${c.name}: ${share(c.share)} give</span><b>RM ${fmt(c.net)}</b><span>reaches shelters, gifts only</span><small>${c.assumed ? 'Assumption, no source' : 'Published benchmark'}: RM ${fmt(c.given)} given</small></div>`).join('')}</div>
    <p class="note">The three shares are the cases of model/funnel.json, each at your gift and fee. Expected and high are the share of website visitors who donate in the M+R Benchmarks 2026 study: ${share(f.conversion_pct[1])} for animal welfare, ${share(f.conversion_pct[2])} across all sectors. Low is our own assumption. No pilot has measured this share on a pet-listing site.</p>
    <div class="range" role="img" aria-label="Low to high case: RM ${low} to RM ${high}, expected RM ${expected}. Your inputs give RM ${fmt(net)}."><i style="left:${at(low)}%;width:${at(high) - at(low)}%"></i><i class="mid" style="left:${at(expected)}%"></i><b style="left:${at(net)}%"></b></div>
    <p class="range-key"><span class="band">Low to high case: RM ${low} to RM ${high}</span><span class="mid">Expected: RM ${expected}</span><span class="yours">Your inputs: RM ${fmt(net)}</span></p>
    <p class="note">The band runs from the low to the high case at a mean gift of RM ${fmt(f.mean_gift_rm)} on this payment rail. One month differs from the next: in ${fmt(f.months_simulated)} simulated months of the expected case by FPX, nine in ten fall between RM ${fmt(f.cases[1].simulated_month_rm.p5)} and RM ${fmt(f.cases[1].simulated_month_rm.p95)}.</p>
    <p class="note" id="fun-rail">${railName === 'covered'
      ? `<b>Every ringgit of a gift reaches the animal.</b> <span class="tag">Assumed</span> No partner has agreed to this. Covering the fees of these ${donors.toFixed(0)} gifts would cost the partner about RM ${fmt(feeOf(rails.fpx, gifts, donors))} a month by FPX or ${rm2(feeOf(rails.qr, gifts, donors))} by QR. In a field experiment with 40,000 letters, telling donors that the costs were already paid raised the share who gave from 3.4% to 8.6% (Gneezy, Keenan and Gneezy, Science 2014). That lift is not counted here.`
      : `A gift of RM ${fmt(gift)} loses <b>${lost.toFixed(1)}%</b> to this payment fee. ${railName === 'fpx' ? 'Small gifts suffer most from a flat fee: try the QR rail.'
        : railName === 'qr' ? `From 1 January 2027 Touch 'n Go charges 0.5% and gives it back in full to a merchant taking RM ${fmt(rail.rebate_under_rm_per_month)} or less a month, so a small shelter would keep every ringgit.`
          : 'A card is the dearest rail, and the one a pledge charged later needs.'}`}</p>
    <p class="note" id="fun-pledge"><b>Pledges.</b> A pledge charged after the adoption cannot run on FPX: the payer must approve each FPX payment at their bank. It needs a card on file or an FPX e-mandate, or a reminder link the pledger pays then. By card (3% + RM 1), and if ${share(p.failed_charge_pct)} of later charges fail <span class="tag">Assumed</span>, about ${rm2(p.expected_to_arrive_rm)} of a RM ${fmt(p.pledge_rm)} pledge arrives (${share(p.share_of_pledge_arriving_pct)}).</p>
    <span class="eyebrow">Costs that are not a payment fee</span>
    <table id="fun-costs"><caption class="sr">Costs that are not a payment fee, per ${fmt(USERS)} monthly users</caption>
    <tr><td>Refunds: ${share(f.leakage.refund_pct)} of gifts go back and the fee is not returned <span class="tag">Assumed</span></td><td class="num">− ${rm2(refunds)}</td></tr>
    <tr><td>Shelter time confirming ${fmt(USERS * questRate)} Paw Quest actions, ${fmt(lab.minutes_per_confirmation)} minute each <span class="tag">Assumed</span></td><td class="num">${moderation.toFixed(1)} h</td></tr>
    <tr><td>Answering donors: one question for every ${fmt(1 / lab.support_queries_per_gift)} gifts, ${fmt(lab.minutes_per_query)} minutes each <span class="tag">Assumed</span></td><td class="num">${support.toFixed(1)} h</td></tr>
    <tr><td>Those ${hours.toFixed(1)} hours, if they were paid at RM ${fmt(lab.rm_per_hour_if_paid)} an hour <span class="tag">Assumed</span>. Today they are unpaid shelter time</td><td class="num">${rm2(paid)}</td></tr>
    <tr><td>Hosting and AI inference: static files, the model runs in the browser. Up to about ${fmt(host.ceiling_users_rounded)} monthly users (see below)</td><td class="num">RM 0</td></tr></table>
    <p class="note">Confirming one action in ${lab.sampled_one_in} instead of every one would cut the time to ${sampled.toFixed(1)} hours. After refunds, ${share(gifts ? 100 * (net - refunds) / gifts : 0)} of what is given reaches shelters.</p>
    <span class="eyebrow">Unit economics</span>
    <div class="stats" id="fun-unit" role="group" aria-label="Unit economics">
      <div class="stat"><b>${boosts.toFixed(1)}</b><span>boosts of RM ${fmt(boostCost)} per ${fmt(USERS)} monthly users</span><small>from gifts only</small></div>
      <div class="stat"><b>${rm2(perBoostFee)}</b><span>cost per boost: the payment fees on the ${rm2(boostCost + perBoostFee)} of gifts one boost takes</span><small>${boosts > 0 ? `${rm2(perBoostFee + paid / boosts)} if the hours were paid` : 'no boost is funded'}</small></div>
      <div class="stat"><b>${breakEven ? fmt(breakEven) : 'Never'}</b><span>monthly users to break even on RM ${fmt(upkeep)} of upkeep a month</span><small><span class="tag">Assumed</span> upkeep; nobody has costed it</small></div>
    </div>
    <p class="note" id="fun-even">Break-even: hosting is RM 0, so what must be recovered is the fixed upkeep. If keeping the model and the site running costs RM ${fmt(upkeep)} a month, shelters receive more than that once ${breakEven ? `about ${fmt(breakEven)} people` : 'nobody'} use the site each month at these inputs.</p>
    <p class="note" id="fun-pool"><b>Not counted: a sponsor matching pool.</b> <span class="tag">Hypothetical</span> If a company paid RM ${fmt(match)} for each verified Paw Quest action, it would add RM ${fmt(matched)} a month here. No sponsor has signed. The pool is capped at RM ${fmt(pool.cap_rm_per_month)} a month for the whole site. At 100,000 users it is worth RM ${fmt(pool.per_1000_users_at_100k_rm)} per 1,000 users. Without the cap the sponsor would owe RM ${fmt(pool.sponsor_cost_uncapped_rm['100000'])} a month.</p>
    <details id="fun-sources"><summary>Assumptions and sources</summary><div class="scroll" tabindex="0" role="region" aria-label="Assumptions and sources, table"><table class="cards"><caption class="sr">Each rate of the cost model, with its source and the day it was read</caption>
      <tr>${SOURCE_COLUMNS.map(name => `<th scope="col">${name}</th>`).join('')}</tr>
      ${f.assumptions.map(a => `<tr>${[a.what, a.value, KINDS[a.kind], a.source, a.read ?? 'Not read anywhere'].map((cell, i) => `<td data-label="${SOURCE_COLUMNS[i]}">${cell}</td>`).join('')}</tr>`).join('')}</table></div>
      <p class="note">${f.assumptions.filter(a => a.kind === 'assumption').length} of these ${f.assumptions.length} rates are assumptions with no measurement behind them. All of it is worked out by train/funnel.py (seed ${f.seed}) and stored in model/funnel.json.</p></details>`;
  return `RM ${fmt(net)} reaches shelters each month from gifts only, about ${plural(Math.round(boosts), 'boost')}.`;
}

const SOURCE_COLUMNS = ['Rate', 'Value', 'What it is', 'Source', 'Read on'];
const KINDS = {source: 'Published figure', measured: 'Measured here', assumption: 'Assumption'};

/** The payment select and the giving slider follow model/funnel.json: a card rail is added and the slider opens on the expected case. */
function setFundsDefaults() {
  const form = $('#fun'), rails = railsOf(funnel);
  form.r.innerHTML = Object.entries(rails).map(([key, rail]) => `<option value="${key}">${rail.label}</option>`).join('');
  const slider = form.c, [, expected] = funnel.conversion_pct;
  slider.setAttribute('value', expected);   // the attribute too, so Reset comes back to the expected case
  slider.value = expected;
}

/**
 * A dated note: the data the site serves at three audience sizes, against the free hosts' published limits. The sizes
 * were measured and the limits read on the day stored in model/funnel.json; nothing here is a quote for a paid plan.
 */
function renderHosting() {
  const h = funnel.hosting, limit = h.pages_soft_limit_gb;
  const columns = ['Monthly users', 'Data served a month', 'GitHub Pages, free', 'Cloudflare Pages, free plan'];
  const pages = gb => (gb <= limit ? `RM 0: ${Math.round(100 * gb / limit)}% of its soft limit` : gb < 10 * limit ? `${Math.round(gb / limit)} times its soft limit` : 'Not viable');
  const rows = h.scales.map(({users, gb_per_month: gb}) => [fmt(users), `${gb < 10 ? gb.toFixed(1) : fmt(gb)} GB`, pages(gb), 'RM 0 by its published limits']);
  $('#fun-out').insertAdjacentHTML('afterend', `<h3 class="section" id="host-title">What hosting costs as the audience grows</h3>
    <div class="card" id="host"><div class="scroll" tabindex="0" role="region" aria-labelledby="host-title"><table class="cards"><caption class="sr">Data served a month at three audience sizes, against two free hosts</caption>
      <tr>${columns.map((name, i) => `<th scope="col"${i === 1 ? ' class="num"' : ''}>${name}</th>`).join('')}</tr>
      ${rows.map(row => `<tr>${row.map((cell, i) => `<td data-label="${columns[i]}"${i === 1 ? ' class="num"' : ''}>${cell}</td>`).join('')}</tr>`).join('')}</table></div>
    <p class="note">Dated note, ${h.read}. A first visit downloads ${h.shell_mb} MB compressed, and the photo model adds ${h.photo_mb} MB for those who use it, both measured on a local copy of this site. <span class="tag">Assumed</span> every monthly user is a first visit, and one in ten opens the photo picker.</p>
    <p class="note" id="host-ceiling">Hosting is RM 0 up to about ${fmt(h.ceiling_users_rounded)} users a month: GitHub Pages has a soft limit of ${limit} GB a month (docs.github.com, GitHub Pages limits). The ceiling is ${fmt(Math.floor(h.ceiling_users_no_photos / 1000) * 1000)} if nobody uses photos and ${fmt(Math.floor(h.ceiling_users_all_photos / 100) * 100)} if everybody does.</p>
    <p class="note" id="host-pay">GitHub Pages is not meant for commercial transactions, so no payment runs on this page. A real gift is paid at the payment provider and recorded by the platform; this page is a demo and takes no money.</p>
    <p class="note">Past the ceiling, Cloudflare Pages takes files up to 25 MiB on its free plan (developers.cloudflare.com, Pages limits); the photo model fits. That it does not meter bandwidth comes from a third-party summary, not from Cloudflare's own page. On a paid CDN at RM ${h.cdn_rm_per_gb_assumed.toFixed(2)} per GB <span class="tag">Assumed</span>, not a quote, 100,000 users would cost about RM ${fmt(h.scales[1].paid_cdn_assumed_rm)} a month and 1,000,000 about RM ${fmt(h.scales[2].paid_cdn_assumed_rm)}. All sources were read on ${h.read}.</p></div>`);
}

/** A replay on held-out data: one animal in five gets a boost in every shelter, chosen by five different rules. */
function renderAllocation() {
  const rules = Object.entries(impact.allocation), top = Math.max(...rules.map(([, share]) => share));
  $('#alloc').setAttribute('role', 'img');
  $('#alloc').setAttribute('aria-label', rules.map(([name, share]) => `${name}: RM ${Math.round(1000 * share)}`).join(', '));
  $('#alloc').innerHTML = rules.map(([name, share], i) =>
    `<div class="row"><span>${name}</span><div class="meter${i ? ' ctx' : ''}"><i style="width:${share / top * 100}%"></i></div><span class="val">RM ${Math.round(1000 * share)}</span></div>`).join('');
  const [[, model], , , , [, random]] = rules;
  $('#alloc-note').textContent = `Replayed on ${fmt(impact.pets)} held-out listings in ${fmt(impact.shelters)} shelters (cross-validated, shipped model): each shelter boosts one animal in five. ` +
    `Of every RM 1,000, RM ${Math.round(1000 * model)} reach an animal that really waited more than 100 days when the ranking chooses, against RM ${Math.round(1000 * random)} at random. ` +
    'The rest is not lost, it helps an animal that would have found a home anyway.';
}

/**
 * A writer for a role=status line that speaks at most once a second: the first change at once, then the latest
 * text when the second is over, so dragging a slider is heard as one result and not as every step.
 */
function sayAtMostOncePerSecond(status) {
  let timer = 0, last = 0, pending = '';
  const write = () => {
    timer = 0;
    last = Date.now();
    if (status.textContent !== pending) status.textContent = pending;
  };
  return text => {
    pending = text;
    if (!timer) timer = setTimeout(write, Math.max(0, 1000 - (Date.now() - last)));
  };
}

/** @param {object} impactData parsed model/impact.json  @param {object} funnelData parsed model/funnel.json */
export function initImpact(impactData, funnelData) {
  impact = impactData;
  funnel = funnelData;
  $('#imp-n').textContent = `${fmt(impact.shelters)} shelters, ${fmt(impact.pets)} pets`;
  $('#imp').insertAdjacentHTML('beforebegin', '<div id="imp-lead" class="card calc-lead"></div>');
  $('#fun').insertAdjacentHTML('beforebegin', '<div id="fun-lead" class="card calc-lead"></div>');
  $('#imp-np').textContent = `With no photos the 20% budget still reaches ${impact.within_shelter_lift_20_no_photo.toFixed(2)}× more than random choice (cross-validated).`;
  $('#host-users').textContent = fmt(funnel.hosting.ceiling_users_rounded);
  // The result cards are not live regions: a slider would re-read a whole card at every step. One short line is said instead.
  const sayImpact = sayAtMostOncePerSecond($('#imp-status')), sayFunds = sayAtMostOncePerSecond($('#fun-status'));
  $('#imp').addEventListener('input', e => {
    sayImpact(renderImpact());
    if (e.target.name === 'k') renderFunds();   // the funds calculator counts boosts at this price
  });
  $('#fun').addEventListener('input', () => sayFunds(renderFunds()));
  settleNumberFields($('#imp'));
  settleNumberFields($('#fun'));
  setFundsDefaults();
  renderFunds();
  renderHosting();
  renderAllocation();
  loadHeadline().then(h => {
    if (h) addEvidenceControl(h);
    renderImpact();
  });
}
