/**
 * Impact tab: two calculators.
 *   1. What a boost budget achieves with and without the ranking. Who is reached is measured on held-out data,
 *      comparing animals inside the same shelter; how well a boost works is the visitor's assumption.
 *      impact.json holds the first published run. The "Evidence" control rescales its gain to one of the stricter
 *      tests of headline.json: every result of the calculator is linear in the share of long-stayers the ranking reaches.
 *   2. Funds raised per 1,000 monthly users, with the simulated range from train/funnel.py.
 */
import {$, fieldNumber, fmt, plural, settleNumberFields} from './dom.js';
import {lineChart} from './charts.js';
import {loadHeadline} from './home.js';

// Payment rails: what the shelter loses on each gift. FPX is a flat RM 1; a QR payment is 0.5% of the gift
// (Touch 'n Go eWallet merchant rate from 1 January 2027); with a partner brand paying the fees nothing is lost.
const RAILS = {
  fpx: {label: 'RM 1 per FPX transfer', fee: (gifts, donors) => donors},
  qr: {label: '0.5% of each QR payment', fee: gifts => 0.005 * gifts},
  covered: {label: 'paid by a partner brand', fee: () => 0},
};
const MATCH_CAP_RM = 300;      // monthly cap of the corporate matching pool

let impact, funnel;
// The tests of the gain at a 20% budget the visitor can choose from, by the value of the Evidence control. Without
// headline.json only the first published run (impact.json) is known.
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
  const cv = h.cross_validated.reach20_x, lock = h.locked.reach20_x, first = impact.within_shelter_lift_20;
  evidence = {
    locked: {lift: lock.value, name: 'Cautious', tag: 'on rescuers it never saw'},
    cv: {lift: cv.value, name: 'Cross-validated', tag: 'cross-validated'},
    first: {lift: first, name: 'First published', tag: 'first published run'},
  };
  $('#imp').insertAdjacentHTML('beforeend', `<label>Evidence <select name="v">${Object.entries(evidence).map(([key, e]) =>
    `<option value="${key}"${key === 'cv' ? ' selected' : ''}>${e.name} (${x(e.lift)})</option>`).join('')}</select></label>`);
  evidence.note = `Three tests of the gain at a 20% budget. Cautious: ${x(lock.value)} (95% interval ${range(lock)}) on rescuers the model never saw. ` +
    `Cross-validated: ${x(cv.value)} (${range(cv)}), with linked accounts kept together. First published run: ${x(first)}, with folds that split linked accounts and no fixed seed. ` +
    'Only the 20% budget was tested the stricter ways. At other budgets the curve of the first published run is scaled by the same ratio.';
}

function renderImpact() {
  const form = $('#imp');
  const animals = fieldNumber(form.n), budget = +form.b.value, boostCost = fieldNumber(form.k);
  const success = +form.e.value / 100, daysSaved = fieldNumber(form.d), dayCost = fieldNumber(form.c);
  $('#imp-b').textContent = `${budget}%`;
  $('#imp-e').textContent = pct(success);

  // impact.within[budget] = [share of long-stayers reached by the ranking, share of animals boosted]
  // The chosen test rescales the reach of the first published run by (its gain at 20%) / (the first published gain at 20%).
  const chosen = evidence[form.v?.value] ?? {lift: impact.within_shelter_lift_20, tag: 'first published run'};
  const scale = chosen.lift / impact.within_shelter_lift_20, [firstReach, boosted] = impact.within[budget], reach = firstReach * scale;
  const measured = budget === 20 || scale === 1;
  const longStayers = animals * impact.within_base_rate, boosts = Math.round(animals * boosted);
  const withModel = longStayers * reach, atRandom = longStayers * boosted, spent = boosts * boostCost;
  const compareRow = (name, hit, cls) => `<div class="row"><span>${name}</span><div class="meter ${cls}"><i style="width:${hit / longStayers * 100}%"></i></div><span class="val">${hit.toFixed(1)}</span></div>`;
  const tableRow = (name, hit) => `<tr><td>${name}</td><td class="num">${hit.toFixed(1)}</td><td class="num">${(hit * success).toFixed(1)}</td><td class="num">${fmt(hit * success * daysSaved)}</td><td class="num">RM ${fmt(hit * success * daysSaved * dayCost)}</td></tr>`;

  $('#imp-out').innerHTML = `<p>About <b>${longStayers.toFixed(0)}</b> of ${fmt(animals)} animals are expected to wait 100+ days. With <b>${boosts}</b> ${boosts === 1 ? 'boost' : 'boosts'} (RM ${fmt(spent)} raised from sponsors), this many of them get one:</p>
    <p class="note" id="imp-rate">Why ${pct(impact.within_base_rate)} and not the ${pct(impact.base_rate)} of the Overview: ${pct(impact.base_rate)} is the share across all listings; ${pct(impact.within_base_rate)} is the share inside the ${fmt(impact.shelters)} larger shelters of the held-out data, where the ranking was measured.</p>
    <div class="compare" role="img" aria-label="Long-stayers reached: ${atRandom.toFixed(1)} with random choice, ${withModel.toFixed(1)} with the Fur Boost ranking, out of ${longStayers.toFixed(0)}">${compareRow('Random choice', atRandom, 'ctx')}${compareRow('Fur Boost ranking', withModel, '')}</div>
    <p class="note">Long-stayers reached. Each track is all ${longStayers.toFixed(0)} expected long-stayers.</p>
    <div class="stats">
      <div class="stat"><b>${(liftAt(budget) * scale).toFixed(2)}×</b><span>more long-stayers reached with the same money</span><small><span class="tag${measured ? ' m">Measured' : '">Scaled'}</span> ${chosen.tag}</small></div>
      <div class="stat"><b>RM ${fmt(spent / (withModel * success))}</b><span>per extra adoption with Fur Boost</span><small>RM ${fmt(spent / (atRandom * success))} when picked at random</small></div>
      <div class="stat"><b>${fmt(withModel * success * daysSaved)}</b><span>shelter days saved</span><small>${fmt(atRandom * success * daysSaved)} when picked at random</small></div>
    </div>
    <p class="note" id="imp-ev">${evidence.note ?? 'The stricter tests could not be loaded. This is the first published run, with folds that split linked accounts and no fixed seed.'}</p>
    <details><summary>See the numbers as a table</summary><div class="scroll" tabindex="0" role="region" aria-label="Random choice against the Fur Boost ranking, table"><table><caption class="sr">Random choice against the Fur Boost ranking</caption><tr><th scope="col">Who gets the boosts</th><th scope="col" class="num">Long-stayers reached</th><th scope="col" class="num">Extra adoptions</th><th scope="col" class="num">Shelter days saved</th><th scope="col" class="num">Care cost saved</th></tr>${tableRow('Random choice', atRandom)}${tableRow('Fur Boost ranking', withModel)}</table></div></details>`;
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
  const form = $('#fun');
  const boostCost = fieldNumber($('#imp').k);   // the price of one boost is the one typed in the first calculator
  const sponsorRate = +form.c.value / 100, gift = fieldNumber(form.g), questRate = +form.v.value / 100, match = fieldNumber(form.m);
  $('#fun-c').textContent = `${(sponsorRate * 100).toFixed(1)}%`;
  $('#fun-v').textContent = pct(questRate);

  const donors = 1000 * sponsorRate, gifts = donors * gift, rail = RAILS[form.r.value], fees = rail.fee(gifts, donors);
  const matched = Math.min(MATCH_CAP_RM, 1000 * questRate * match), net = gifts - fees + matched;
  const [low, median, high] = funnel.rails[form.r.value].net_to_shelters_rm.map(Math.round);
  const overview = Math.round(funnel.net_to_shelters_rm[1]);
  const lost = gift ? 100 * rail.fee(gift, 1) / gift : 0;
  const axisMax = Math.max(high * 1.15, net * 1.1), at = value => (100 * Math.min(value, axisMax) / axisMax).toFixed(1);

  $('#fun-out').innerHTML = `<span class="eyebrow">Reaches shelters each month</span>
    <div class="hero-num">RM ${fmt(net)}</div>
    <p>That funds about <b>${plural(Math.round(net / boostCost), 'boost')}</b> of RM ${fmt(boostCost)}.</p>
    <p class="note" id="fun-point">${Math.round(net) === overview ? 'The same figure as on the Overview.'
      : `This is the calculator's value for exactly these inputs. The Overview shows RM ${fmt(overview)}: the median of the simulated months below, where each input is uncertain.`}</p>
    <table><caption class="sr">Where the monthly total comes from</caption><tr><td>Sponsor gifts (${donors.toFixed(0)} donors)</td><td class="num">RM ${fmt(gifts)}</td></tr>
    <tr><td>Payment fees (${rail.label})</td><td class="num">− RM ${fmt(fees)}</td></tr>
    <tr><td>Corporate matching pool (capped at RM ${MATCH_CAP_RM})</td><td class="num">RM ${fmt(matched)}</td></tr>
    <tr><td>Hosting and AI inference (static site, model runs in the browser)</td><td class="num">RM 0</td></tr>
    <tr class="total"><td>Reaches shelters each month</td><td class="num">RM ${fmt(net)}</td></tr></table>
    <div class="range" role="img" aria-label="Simulated range: RM ${low} to RM ${high}, median RM ${median}. Your inputs give RM ${fmt(net)}."><i style="left:${at(low)}%;width:${at(high) - at(low)}%"></i><i class="mid" style="left:${at(median)}%"></i><b style="left:${at(net)}%"></b></div>
    <p class="range-key"><span class="band">Simulated range: RM ${low} to RM ${high}</span><span class="mid">Median: RM ${median}</span><span class="yours">Your inputs: RM ${fmt(net)}</span></p>
    <p class="note">The band is the range from 20,000 simulated months over the uncertainty in each input (5th to 95th percentile). The 1.6% default is the share of nonprofit website visitors who donate in the M+R Benchmarks study.</p>
    <p class="note" id="fun-rail">${form.r.value === 'covered'
      ? `<b>Every ringgit of a gift reaches the animal.</b> Covering the fees of these ${donors.toFixed(0)} gifts costs the partner about RM ${fmt(RAILS.fpx.fee(gifts, donors))} a month by FPX or RM ${fmt(RAILS.qr.fee(gifts))} by QR. In a field experiment with 40,000 letters, telling donors that the costs were already paid raised the share who gave from 3.4% to 8.6% (Gneezy, Keenan and Gneezy, Science 2014). That lift is not counted here.`
      : `A gift of RM ${gift} loses <b>${lost.toFixed(1)}%</b> to this payment fee. ${form.r.value === 'fpx' ? 'Small gifts suffer most from a flat fee: try the QR rail.' : 'Approved NGOs and small merchants are often waived even this.'}`}</p>`;
  return `RM ${fmt(net)} reaches shelters each month, about ${plural(Math.round(net / boostCost), 'boost')}.`;
}

/** A replay on held-out data: one animal in five gets a boost in every shelter, chosen by five different rules. */
function renderAllocation() {
  const rules = Object.entries(impact.allocation), top = Math.max(...rules.map(([, share]) => share));
  $('#alloc').setAttribute('role', 'img');
  $('#alloc').setAttribute('aria-label', rules.map(([name, share]) => `${name}: RM ${Math.round(1000 * share)}`).join(', '));
  $('#alloc').innerHTML = rules.map(([name, share], i) =>
    `<div class="row"><span>${name}</span><div class="meter${i ? ' ctx' : ''}"><i style="width:${share / top * 100}%"></i></div><span class="val">RM ${Math.round(1000 * share)}</span></div>`).join('');
  const [[, model], , , , [, random]] = rules;
  $('#alloc-note').textContent = `Replayed on ${fmt(impact.pets)} held-out listings in ${fmt(impact.shelters)} shelters (first published run): each shelter boosts one animal in five. ` +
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
  $('#imp-np').textContent = `With no photos the 20% budget still reaches ${impact.within_shelter_lift_20_no_photo.toFixed(2)}× more than random choice (first published run).`;
  // The result cards are not live regions: a slider would re-read a whole card at every step. One short line is said instead.
  const sayImpact = sayAtMostOncePerSecond($('#imp-status')), sayFunds = sayAtMostOncePerSecond($('#fun-status'));
  $('#imp').addEventListener('input', e => {
    sayImpact(renderImpact());
    if (e.target.name === 'k') renderFunds();   // the funds calculator counts boosts at this price
  });
  $('#fun').addEventListener('input', () => sayFunds(renderFunds()));
  settleNumberFields($('#imp'));
  settleNumberFields($('#fun'));
  renderFunds();
  renderAllocation();
  loadHeadline().then(h => {
    if (h) addEvidenceControl(h);
    renderImpact();
  });
}
