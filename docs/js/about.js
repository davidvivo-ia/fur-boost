/** How it works: the model's headline numbers, its calibration chart and the tables of checks behind them, with a contents list to move between them. */
import {$, $$, esc} from './dom.js';
import {lineChart} from './charts.js';
import {ensureAboutSkeleton} from './about-skeleton.js';

const auc = value => value.toFixed(3);

/** One decimal with halves rounded up, so a standard error of 1.95 reads 2.0 and not 1.9 (toFixed alone would cut it). */
const oneDecimal = value => (Math.round(value * 10 + 1e-9) / 10).toFixed(1);

/**
 * Words that mark a figure of the first published run wherever one is shown. That run had no fixed seed, folds grouped by
 * rescuer only, and read the rescuer's listing count. Only ladder.json (the full offline model), tried.json and the note of
 * the headline table still hold figures of it; model_meta.json, impact.json and within.json are the shipped model.
 */
const FIRST = 'first published run';

/**
 * The Model card quotes the cross-validated AUC of the shipped model, with the cover photo and with the photo hidden.
 * headline.json and model_meta.json hold the same figures (same folds, same seed), so either file fills it. The calibration
 * chart is drawn from the held-out scores of the shipped model.
 */
function renderCalibration({meta}, h) {
  const {pred, obs} = meta.calibration, middle = pred.length >> 1, last = pred.length - 1;
  const hidden = h?.baselines.find(b => b.model.includes('photo hidden'));
  $('#form-inputs').textContent = meta.cols.length - 2;   // the model's columns, less the description score and the photo score
  $('#auc').textContent = auc(h ? h.cross_validated.auc.value : meta.auc);
  $('#auc-np').textContent = auc(h && hidden ? hidden.auc : meta.auc_no_photo);
  $('#cal').textContent = `predicted ${pred[middle].toFixed(2)} → observed ${obs[middle].toFixed(2)} in a middle tenth, ${pred[last].toFixed(2)} → ${obs[last].toFixed(2)} in the riskiest tenth`;
  const percent = v => `${Math.round(v)}%`;
  lineChart($('#cal-chart'), {
    series: [
      {name: 'Fur Boost model', cls: 'c-main', dots: true, points: pred.map((p, i) => [100 * p, 100 * obs[i]])},
      {name: 'Perfect calibration', cls: 'c-ref', dashed: true, points: pred.map(p => [100 * p, 100 * p])},
    ],
    x: {label: 'Predicted chance of a long wait', max: 80, ticks: [0, 20, 40, 60, 80], format: percent},
    y: {label: 'Share that really waited 100+ days', max: 80, ticks: [0, 20, 40, 60, 80], format: percent},
    height: 260, maxWidth: 560, endLabels: false,
    summary: `Calibration: listings sorted into ten groups by predicted risk. In every group the share that really waited is close to the prediction, ` +
      `from ${percent(100 * pred[0])} predicted and ${percent(100 * obs[0])} observed to ${percent(100 * pred[last])} predicted and ${percent(100 * obs[last])} observed.`,
  });
}

/**
 * The app model's own figures with their 95% intervals, cross-validated and on the locked rescuers, next to simpler models on
 * the same folds; then who a 20% budget reaches, by group (docs/model/headline.json).
 */
function renderHeadline(h) {
  const x = v => `${v.toFixed(2)}×`, pct = v => `${Math.round(100 * v)}%`, count = n => n.toLocaleString('en-US');
  const range = ([low, high], f) => `${f(low)} to ${f(high)}`, withRange = (m, f) => `<span>${f(m.value)} <span class="ci">(${range(m.ci95, f)})</span></span>`;
  const cv = h.cross_validated, lock = h.locked, published = h.published_check.model_meta_json, cells = values => values.map(v => `<td class="num">${v}</td>`).join('');
  const tested = (label, r, gap, cls = '') => `<tr${cls}><td>${label}</td>${cells([withRange(r.auc, auc), withRange(r.same_shelter_auc, auc), withRange(r.brier, auc), withRange(r.reach20_x, x), gap])}</tr>`;
  const signed3 = v => `${v < 0 ? '−' : '+'}${Math.abs(v).toFixed(3)}`, signedX = v => `${v < 0 ? '−' : '+'}${Math.abs(v).toFixed(2)}×`;
  // The app model minus the one-hot logistic regression: every gap with its paired interval, and in the last cell which gaps are clear of zero.
  const GAPS = [['auc', 'AUC', signed3], ['same_shelter_auc', 'same-shelter AUC', signed3], ['brier', 'Brier score', signed3], ['reach20_x', 'reach', signedX]];
  const verdict = d => {
    const clear = GAPS.filter(([key]) => !d[key].interval_includes_zero).map(([, name]) => name), not = GAPS.filter(([key]) => d[key].interval_includes_zero).map(([, name]) => name);
    return (clear.length ? `Clear of zero: ${clear.join(', ')}. ` : '') + (not.length ? `Interval includes zero: ${not.join(', ')}.` : '');
  };
  const paired = (label, d) => `<tr><td>${label}</td>${cells([...GAPS.map(([key, , f]) => withRange(d[key], f)), verdict(d)])}</tr>`;
  const LOCKED_ROWS = [/^Age alone/, /^Logistic regression on the \d+ form inputs, categories one-hot/, /^LightGBM on the \d+ form inputs/];
  // The earlier model, which also read the rescuer's listing count: its own figures and, in the last cell, the shipped model minus it (paired).
  const earlier = h.with_rescuer_count_not_shipped, cost = earlier?.shipped_minus_this;
  const notShipped = earlier ? '<tr class="group"><th colspan="6" scope="rowgroup">With the rescuer\'s listing count (not shipped): the earlier model, kept to show what removing that input cost</th></tr>' +
    tested('With the rescuer\'s listing count (not shipped), 5-fold', earlier.cross_validated, `shipped minus this: ${withRange(cost.cross_validated.auc, signed3)}`) +
    tested('With the rescuer\'s listing count (not shipped), rescuers set aside', earlier.locked, `shipped minus this: ${withRange(cost.locked.auc, signed3)}`) : '';
  const baseline = b => `<tr><td>${esc(b.model)}</td>${cells([auc(b.auc), auc(b.same_shelter_auc), auc(b.brier), x(b.reach20_x), b.app_minus_this_auc ? withRange(b.app_minus_this_auc, auc) : 'cannot rank'])}</tr>`;
  $('#headline').innerHTML = '<tr><th>Model and test</th><th class="num">AUC</th><th class="num">Same-shelter AUC</th><th class="num">Brier score (lower is better)</th><th class="num">Reach, 20% budget</th><th class="num">App model\'s AUC minus this one</th></tr>' +
    '<tr class="group"><th colspan="6" scope="rowgroup">The app model, tested two ways (95% interval in brackets)</th></tr>' +
    tested('<b>5-fold, linked rescuers kept together</b>', cv, 'the app model itself', ' class="here"') +
    tested('One rescuer in five set aside before the final figures', lock, 'another test, no gap taken') +
    '<tr class="group"><th colspan="6" scope="rowgroup">Simpler models on the same 5 folds</th></tr>' + h.baselines.slice(0, -1).map(baseline).join('') +
    '<tr class="group"><th colspan="6" scope="rowgroup">Simpler models on the rescuers set aside (each trained on the other rescuers)</th></tr>' +
    h.locked_baselines.filter(b => LOCKED_ROWS.some(name => name.test(b.model))).map(baseline).join('') + notShipped +
    '<tr class="group"><th colspan="6" scope="rowgroup">App model minus the one-hot logistic regression, the same rescuers resampled for both (95% interval)</th></tr>' +
    paired('On the 5 folds', h.app_minus_onehot_logistic.cross_validated) + paired('On the rescuers set aside', h.app_minus_onehot_logistic.locked);
  const logistic = h.baselines.find(b => b.model.includes('one-hot')), pairs = h.app_minus_onehot_logistic;
  const zero = (d, name) => `${name} ${signed3(d.value)} (${range(d.ci95, signed3)}), ${d.interval_includes_zero ? 'an interval that includes zero' : 'an interval clear of zero'}`;
  const zeroX = d => `reach ${signedX(d.value)} (${range(d.ci95, signedX)}), ${d.interval_includes_zero ? 'an interval that includes zero' : 'an interval clear of zero'}`;
  const straddle = h.cv_rescuer_folds_as_first_published, inputs = logistic.model.match(/(\d+) form inputs/)[1];
  const lost = d => `${auc(Math.abs(d.value))} (${range(d.ci95, signed3)})`;
  const removed = earlier ? `The app model reads nothing about who lists. An earlier version also read how many listings the rescuer had on the site (not shipped): AUC ${auc(earlier.cross_validated.auc.value)} cross-validated and ` +
    `${auc(earlier.locked.auc.value)} on the rescuers set aside, with a reach of ${x(earlier.cross_validated.reach20_x.value)} and ${x(earlier.locked.reach20_x.value)}. ` +
    'That count was removed because a new or one-time rescuer has no history, and a model that leans on who lists is less fair and less portable. ' +
    `Removing it cost ${lost(cost.cross_validated.auc)} of AUC cross-validated and ${lost(cost.locked.auc)} on the rescuers set aside; the reach changed by ${signedX(cost.cross_validated.reach20_x.value)} and ${signedX(cost.locked.reach20_x.value)}. ` +
    'The simpler models do not read the count either (the row for the count alone is a reference), so every comparison is like for like. ' : '';
  $('#headline-note').textContent = `On the locked rescuers the model is weaker: AUC ${auc(lock.auc.value)} (95% interval ${range(lock.auc.ci95, auc)}) against ${auc(cv.auc.value)} cross-validated, ` +
    `same-shelter AUC ${auc(lock.same_shelter_auc.value)} (${range(lock.same_shelter_auc.ci95, auc)}) against ${auc(cv.same_shelter_auc.value)}, and a reach of ${x(lock.reach20_x.value)} (${range(lock.reach20_x.ci95, x)}) against ${x(cv.reach20_x.value)}. ` +
    `The same-shelter figure on the locked rescuers is uncertain because only ${lock.shelters_10plus} shelters of 10+ listings fall in that fifth. ` +
    `A plain logistic regression on the ${inputs} form inputs gets most of the way: AUC ${auc(logistic.auc)}, so the app model adds ${auc(logistic.app_minus_this_auc.value)} (${range(logistic.app_minus_this_auc.ci95, auc)}). ` +
    `Resampling the same rescuers for both models, the app model minus that regression is ${zero(pairs.cross_validated.auc, 'AUC')}, and ${zeroX(pairs.cross_validated.reach20_x)}, on the 5 folds; ` +
    `on the rescuers set aside it is ${zero(pairs.locked.auc, 'AUC')}, and ${zeroX(pairs.locked.reach20_x)}. ` +
    'Where the interval includes zero, these data do not show that the app model reaches more long-stayers than the plain regression. ' + removed +
    `The ${FIRST} gave AUC ${auc(published.auc)}, same-shelter AUC ${auc(published.same_shelter_auc)} and a reach of ${x(published.reach20_x)}. Its folds were grouped by rescuer only, so ${count(straddle.listings_in_linked_groups_that_straddle_folds)} listings sat in ` +
    `${straddle.linked_groups_that_straddle_folds} groups of linked accounts that fell on both sides of a fold, and it set no seed. It also read the rescuer's listing count. The first row keeps linked accounts together, fixes the seed, reads nothing about the rescuer and replaces it. ` +
    'The fifth of rescuers was set aside before the final figures; the photo network had been chosen earlier using all rescuers, so this is a stricter check, not a perfectly untouched one, and not a pre-registration. Intervals: whole rescuers resampled.';

  const fair = h.fairness, groups = fair.subgroups, first = groups.filter(g => g.split === groups[0].split), total = key => first.reduce((sum, g) => sum + g[key], 0);
  const state = name => name.replace(/^State (\d+)$/, (whole, code) => $(`select[name=State] option[value="${code}"]`)?.textContent ?? whole);
  const reached = (g, key) => `${pct(g[key])} (${range(g[`${key}_ci95`], pct)})`;
  let split = '';
  $('#fair').innerHTML = '<tr><th>Group</th><th class="num">Reached, one budget over all listings</th><th class="num">Reached, budget inside each shelter</th><th class="num">True long-stayers (in shelters of 10+)</th></tr>' +
    `<tr class="here"><td><b>All listings</b></td>${cells([pct(fair.overall.reached_one_budget), pct(fair.overall.reached_inside_shelter), `${count(total('long_stayers'))} (${count(total('long_stayers_in_shelters_10plus'))})`])}</tr>` +
    groups.map(g => (g.split === split ? '' : `<tr class="group"><th colspan="4" scope="rowgroup">${esc(split = g.split)}</th></tr>`) +
      `<tr><td>${esc(state(g.group))}</td>${cells([reached(g, 'reached_one_budget'), reached(g, 'reached_inside_shelter'), `${count(g.long_stayers)} (${count(g.long_stayers_in_shelters_10plus)})`])}</tr>`).join('');
  const one = name => pct(groups.find(g => g.group.startsWith(name)).reached_one_budget);
  const slope = c => `${c.slope.toFixed(2)} (${c.slope_ci95[0].toFixed(2)} to ${c.slope_ci95[1].toFixed(2)})`, cal = h.calibration;
  const flagged = cal.subgroups.filter(c => c.flag).map(c => `${c.group.toLowerCase().includes(c.split.toLowerCase()) ? '' : c.split.toLowerCase() + ' '}${c.group.toLowerCase().replace(/ \(breed1 = \d+\)/, '')}, ${slope(c)}${c.slope_interval_excludes_1 ? '' : ', an interval that still includes 1'}`);
  $('#fair-note').textContent = `The share of each group's true long-stayers that sit in the ${fair.budget_percent}% highest scores, with 95% intervals. ` +
    `The ranking under-serves animals under 3 months (${one('Under 3 months')} reached, against ${pct(fair.overall.reached_one_budget)} overall), cats (${one('Cats')}, dogs ${one('Dogs')}) and non-mixed breeds (${one('Not mixed')}, mixed ${one('Mixed breed')}). ` +
    'These groups wait less often, so the model scores them low, and a shelter that boosts only from the top of the ranking would pass over most of their long-stayers: look at them separately. ' +
    `Calibration slope (1 is ideal): ${slope(cal.overall)} overall${flagged.length ? `; flagged for a slope outside 0.85 to 1.15: ${flagged.join('; ')}` : '; no subgroup is flagged'}.`;
  renderMoreDownload(h);
}

/**
 * "What more download would buy": the same model with two or three photo networks instead of one (headline.json, more_download).
 * An experiment, not shipped, computed on float embeddings; the table's header row is always written so the table is never empty.
 */
function renderMoreDownload(h) {
  const more = h.more_download, cv = h.cross_validated, lock = h.locked;
  const gain = g => `${g.value < 0 ? '−' : '+'}${Math.abs(g.value).toFixed(3)} (±${g.se.toFixed(3)})`;
  const row = (name, mb, a, ga, b, gb, cls = '') => `<tr${cls}><td>${name}</td>${[mb, a, ga, b, gb].map(v => `<td class="num">${v}</td>`).join('')}</tr>`;
  $('#more-download').innerHTML = '<tr><th>Cover photo read by</th><th class="num">Extra download</th><th class="num">AUC, 5-fold</th><th class="num">Gain over shipped (±1 SE)</th>' +
    '<th class="num">AUC, rescuers set aside</th><th class="num">Gain over shipped (±1 SE)</th></tr>' +
    row('<b>Shipped</b>: one network (DINO ViT-S/16)', 'none', auc(cv.auc.value), 'the shipped model', auc(lock.auc.value), 'the shipped model', ' class="here"') +
    (more ? more.options.map(o => row(`Not shipped: ${esc(o.photo_networks)}`, `+${o.extra_download_mb.toFixed(1)} MB`, auc(o.cross_validated.auc), gain(o.gain_auc_cross_validated),
      auc(o.locked.auc), gain(o.gain_auc_locked))).join('') : '');
  $('#more-download-note').textContent = more
    ? 'What more download would buy. Neither row is shipped: this is an experiment on the same folds, the same rescuers set aside and the same seed, with the cover photo read by two or three small image networks instead of one. ' +
      `The gains are small next to the download: ${more.options.map(o => `+${o.extra_download_mb.toFixed(1)} MB for AUC ${auc(o.cross_validated.auc)}`).join(', ')}. ` +
      'Gains are paired with the shipped recipe (the same rescuers resampled for both). They were computed on float embeddings; a browser would run 8-bit networks, which was not measured for these, so read them as an upper estimate.'
    : 'The experiment on a larger download could not be loaded.';
}

/**
 * The measured steps from the form-only model to the full offline model. The first two rows are the shipped recipe
 * (model_meta.json: linked-group folds, fixed seed, no rescuer input); the full offline model is the first published run
 * (train/full_model.py writes ladder.json) and says so.
 */
function renderLadder({meta}, ladder, h) {
  const app = meta.results['form + text + cover photo'], full = ladder.ladder.at(-1), splits = Object.values(ladder.summary).at(-1);
  const history = Object.values(ladder.history).map(v => v.auc).sort(), inputs = meta.cols.length - 2;
  const off = h?.full_model_offline, between = m => `${auc(m.value)} (95% interval ${auc(m.ci95[0])} to ${auc(m.ci95[1])})`;
  const fullNote = off ? `. Rerun on a laptop: AUC ${between(off.cross_validated.auc)}; on the rescuers set aside: ${between(off.locked.auc)}` : ' (cross-validated only)';
  const row = (name, r, cls = '') => `<tr${cls}><td>${name}</td><td class="num">${auc(r.auc)}</td><td class="num">${auc(r.within_auc)}</td><td class="num">${r.reach20.toFixed(2)}×</td></tr>`;
  $('#ladder').innerHTML = '<tr><th>Model</th><th class="num">AUC</th><th class="num">Same-shelter AUC</th><th class="num">Reach, 20% budget</th></tr>' +
    row(`Form only (${inputs} inputs, nothing about the rescuer)`, meta.results['form only (version 1)']) +
    row('<b>This app</b>: form + description + cover photo, scored in your browser', app, ' class="here"') +
    row(`Full model, offline, ${FIRST}: a large image network on every photo, shelter profile, two boosted models` + fullNote, full) +
    `<tr><td>Scenario: the platform adds how each rescuer's other listings ended</td><td class="num">${history[0].toFixed(2)} to ${history[1].toFixed(2)}</td><td class="num">no gain</td><td class="num">no gain</td></tr>`;
  $('#ladder-note').textContent = 'The first two rows are the model this app runs, tested with linked accounts kept together and a fixed seed: the same figures as the headline table above. ' +
    `The full offline model is from the ${FIRST}: 5 folds grouped by rescuer only, with no fixed seed, and it reads the rescuer's listing count and shelter profile, which this app does not. Its row is not like for like with the two above. ` +
    'Same-shelter AUC compares only animals of the same shelter, which is what a shelter\'s ranking needs. ' +
    `Split three different ways, the full model averages AUC ${auc(splits.auc.mean)} (${auc(splits.auc.min)} to ${auc(splits.auc.max)}). ` +
    'Its image network can read, so a separate test checked that it is not reading words such as "ADOPTED" written on photos: only 95 of 58,311 photos carry any. ' +
    'The last row is a scenario, not a test: the data has no dates, so each rescuer\'s listings were split at random into two halves and a pet saw only how the other half ended. ' +
    'The lower figure leaves out likely litter-mates. Only PetFinder.my holds that history.';
}

/** How much the same-shelter numbers rest on a few shelters: weights, shelter bootstrap, without the five largest (train/within.py). */
function renderWithin(w, h) {
  const p = w.point, ci = w.interval_95, d5 = w.without_five_largest, rm = v => `RM ${Math.round(1000 * v)}`, x = v => `${v.toFixed(2)}×`;
  const row = (label, key, f) => `<tr><td>${label}</td><td class="num">${f(p[key])}</td><td class="num">${f(ci[key][0])} to ${f(ci[key][1])}</td><td class="num">${f(d5[key])}</td></tr>`;
  $('#within').innerHTML = '<tr><th scope="col">Inside the same shelter</th><th scope="col" class="num">App model</th><th scope="col" class="num">95% interval, whole shelters resampled</th><th scope="col" class="num">Without the five largest shelters</th></tr>' +
    row('<b>Same-shelter AUC</b>: every pair counts once', 'within_auc', auc).replace('<tr>', '<tr class="here">') +
    row('Same-shelter AUC, every listing counts once', 'auc_listing_weighted', auc) + row('Same-shelter AUC, every shelter counts once', 'auc_mean_of_shelters', auc) +
    row('<b>Reach with a 20% budget</b>, against random choice', 'reach20', x) +
    row('Of RM 1,000 in boosts, reaches a long-stayer: this ranking', 'ranking', rm) + row('Of RM 1,000: oldest animals first', 'oldest_first', rm) +
    row('Of RM 1,000: random choice', 'random', rm) + row('Of RM 1,000: this ranking minus oldest first', 'ranking_minus_oldest', rm);
  const pct = v => `${Math.round(100 * v)}%`, n = v => v.toLocaleString('en-US');
  $('#within-note').textContent = `The same-shelter numbers come from the ${n(w.shelters)} shelters with 10 or more listings (${n(w.listings)} listings), and they pool every pair of one long-stayer and one other animal of the same shelter. ` +
    `Large shelters with both kinds of animal therefore dominate: one shelter supplies ${pct(w.pairs.largest_shelter_share)} of the pairs and five supply ${pct(w.pairs.largest_five_share)}, as much weight as about ${Math.round(w.pairs.effective_shelters)} equal shelters, ` +
    `while ${w.shelters_with_one_outcome} shelters (${n(w.listings_in_them)} listings) have only long-stayers or none and say nothing about the ordering. ` +
    `Counting every listing once the AUC is ${auc(p.auc_listing_weighted)}, and counting every shelter once ${auc(p.auc_mean_of_shelters)}, so a typical shelter should expect less than the headline ${auc(p.within_auc)}. ` +
    `The reach of ${x(p.reach20)} could be anywhere from ${x(ci.reach20[0])} to ${x(ci.reach20[1])}. What does hold across the resampling is the order of the rules: the ranking beats oldest-first by ` +
    `${rm(ci.ranking_minus_oldest[0])} to ${Math.round(1000 * ci.ranking_minus_oldest[1])} per RM 1,000. Scores: the shipped model's held-out predictions, with linked accounts kept together, as in the headline table.` +
    (h ? ` There the same-shelter AUC is ${auc(h.cross_validated.same_shelter_auc.value)}, ${auc(h.cross_validated.same_shelter_auc_unweighted_shelter_mean)} counting every shelter once, and the reach ${x(h.cross_validated.reach20_x.value)}.` : '');
}

/** The app model's held-out predictions split by species, age, rescuer size and cover photo (train/app_model_v2.py writes meta.subgroups). */
function renderSubgroups({meta}) {
  const percent = v => `${(100 * v).toFixed(1)}%`, groups = meta.subgroups;
  const weakest = [...groups].sort((a, b) => a.auc - b.auc).slice(0, 2);
  const gap = g => Math.abs(g.predicted - g.observed);
  const phrase = {
    'Species': g => g.group.toLowerCase(),
    'Age': g => `pets aged ${g.group.toLowerCase()}`,
    'Listings by the same rescuer': g => `rescuers with ${g.group.toLowerCase()} listings`,
    'Cover photo': g => g.group === 'None' ? 'listings with no cover photo' : 'listings with a cover photo',
  };
  const name = g => (phrase[g.split] || (x => `${x.split.toLowerCase()}: ${x.group.toLowerCase()}`))(g);
  let split = '';
  $('#subgroups').innerHTML = '<tr><th>Group</th><th class="num">Listings</th><th class="num">Waited 100+ days</th><th class="num">Predicted</th><th class="num">AUC</th></tr>' +
    groups.map(g => (g.split === split ? '' : `<tr class="group"><th colspan="5" scope="rowgroup">${esc(split = g.split)}</th></tr>`) +
      `<tr><td>${esc(g.group)}</td><td class="num">${g.n.toLocaleString('en')}</td><td class="num">${percent(g.observed)}</td><td class="num">${percent(g.predicted)}</td><td class="num">${auc(g.auc)}</td></tr>`).join('');
  // The model reads nothing about the rescuer, so it cannot know that large rescuers rehome faster: that split is reported on its own.
  const BY_RESCUER = 'Listings by the same rescuer', sized = groups.filter(g => g.split === BY_RESCUER), others = groups.filter(g => g.split !== BY_RESCUER);
  const widestOther = others.reduce((a, b) => gap(b) > gap(a) ? b : a), both = g => `${percent(g.predicted)} predicted against ${percent(g.observed)} observed`;
  $('#subgroups-note').textContent = 'The held-out predictions of the shipped model, split four ways. ' +
    `By species, age and cover photo the estimate stays close to reality: the widest gap is ${(100 * gap(widestOther)).toFixed(1)} points, for ${name(widestOther)}. ` +
    (sized.length ? `By the rescuer's size it does not, and that is the price of reading nothing about who lists: for ${name(sized[0])} it says ${both(sized[0])}, and for ${name(sized.at(-1))} ${both(sized.at(-1))}. ` +
      'A one-time rescuer\'s animal is under-estimated and a large shelter\'s over-estimated; inside one shelter the ranking is not affected. ' : '') +
    `The ordering is weakest for ${name(weakest[0])} (AUC ${auc(weakest[0].auc)}) and ${name(weakest[1])} (AUC ${auc(weakest[1].auc)}), ` +
    'so inside those groups the ranking separates animals less well. ' +
    `And it is a ranking, not a verdict: of the listings placed in the lowest third, ${Math.round(100 * meta.thirds[0])}% still waited 100+ days, against ${Math.round(100 * meta.thirds[2])}% in the highest third.`;
}

/**
 * Two checks that the published score is not flattering: the same model tested with random folds (train/leakage.py writes
 * leakage.json) and the listings that share a cover photo with a listing of another rescuer (meta.duplicates).
 */
function renderChecks({meta}, leakage) {
  const dup = meta.duplicates, count = n => n.toLocaleString('en'), ours = leakage.rungs.length - 1;
  $('#checks').innerHTML = '<tr><th>How the form-only model is tested</th><th class="num">AUC</th></tr>' +
    leakage.rungs.map((r, i) => `<tr${i === ours ? ' class="here"' : ''}><td>${i === ours ? `<b>${esc(r.name)}</b>: the kind of test this project reports; the headline table also keeps linked accounts in one fold` : esc(r.name)}</td><td class="num">${auc(r.auc)}</td></tr>`).join('');
  $('#checks-note').textContent = `One rescuer often posts many animals. Split the listings at random and ${Math.round(100 * leakage.seen_share)}% of the test listings come from a rescuer the model has already seen, ` +
    `so it can learn who posted, and the same model looks ${(leakage.rungs[1].auc - leakage.rungs[ours].auc).toFixed(2)} better than it will be for a new shelter. ` +
    `A second check looked for the same cover photo on two listings: ${count(dup.listings)} of ${count(dup.covers)} listings share one, and ${count(dup.listings_two_rescuers)} of those were posted by two different rescuers, ` +
    `so they could sit on both sides of a split grouped by rescuer alone. Without them the app model's AUC is ${auc(dup.auc_without)}, against ${auc(dup.auc)} with every listing. ` +
    'The folds behind every figure of the app model keep accounts linked in this way together. ' +
    'The table above was computed with the form inputs of the earlier model, which included the rescuer\'s listing count; it shows the size of the leak, not the score of this app.';
}

/**
 * Five attacks on the full model's headline number (train/audit.py writes audit.json) and the cover-photo finding
 * recomputed without the photos the two starter datasets share (train/photo_twins.py writes twins.json).
 */
function renderAudit(audit, twins, h) {
  const FULL = 'full model: slower LightGBM + CatBoost, ranks averaged', TEXT = '+ description text';
  const run = name => audit.runs[name].rungs[FULL], count = n => n.toLocaleString('en');
  const rows = [
    ['as published', '<b>As published</b>: 5 folds grouped by rescuer'],
    ['linked rescuers', `Rescuers who share a cover photo or a copied description are kept together (${audit.links.rescuers_linked} rescuers, ${count(audit.links.listings_linked)} listings)`],
    ['nothing on rescuer', 'The model is told nothing about the rescuer: no listing count, no shelter profile'],
    ['photos shuffled', 'Control: every listing gets the photos of another, random listing'],
    ['locked rescuers', `One rescuer in five, picked by a hash and set aside before the final figures (${count(audit.holdout.listings)} listings)`],
  ];
  $('#audit').innerHTML = '<tr><th>What was changed</th><th class="num">AUC</th><th class="num">Same-shelter AUC</th></tr>' +
    rows.map(([key, label], i) => `<tr${i ? '' : ' class="here"'}><td>${label}</td><td class="num">${auc(run(key).auc)}</td><td class="num">${auc(run(key).within_auc)}</td></tr>`).join('');
  const [low, high] = audit.interval_published, [lockLow, lockHigh] = audit.interval_locked, noPhoto = audit.runs['as published'].rungs[TEXT].auc;
  const t = Object.values(twins.runs), points = r => `${r.points.toFixed(1).replace('-', '−')} points`, earlier = h?.with_rescuer_count_not_shipped;
  $('#audit-note').textContent = 'A score above 0.80 on rescuers the model has never seen deserves suspicion, so the full model was rerun from scratch five ways. ' +
    `Resampling whole rescuers 1,000 times puts the published AUC between ${auc(low)} and ${auc(high)}; on the locked rescuers it is between ${auc(lockLow)} and ${auc(lockHigh)}. The locked fifth was set aside before the final figures; the photo network had been chosen earlier using all rescuers, so it is a stricter check, not a perfectly untouched one. ` +
    `With shuffled photos the score falls back to ${auc(run('photos shuffled').auc)}, the level of the model with no photos (${auc(noPhoto)}), so the gain comes from what is in the pictures. ` +
    `Knowing nothing about the rescuer costs ${(run('as published').auc - run('nothing on rescuer').auc).toFixed(3)}: the number of listings is counted over the whole table, which a live platform would only know up to today. ` +
    (earlier ? `The model in this app no longer reads that input. Removing it cost ${Math.abs(earlier.shipped_minus_this.cross_validated.auc.value).toFixed(3)} of AUC cross-validated ` +
      `(${auc(h.cross_validated.auc.value)} without it, ${auc(earlier.cross_validated.auc.value)} with it) and ${Math.abs(earlier.shipped_minus_this.locked.auc.value).toFixed(3)} on the rescuers set aside ` +
      `(${auc(h.locked.auc.value)} against ${auc(earlier.locked.auc.value)}), and nothing inside a shelter, where the reach is ${h.cross_validated.reach20_x.value.toFixed(2)}× without it and ${earlier.cross_validated.reach20_x.value.toFixed(2)}× with it. ` : '') +
    `Last, ${count(twins.covers_with_twin)} cover photos also appear among the Pawpularity photos that train the appeal score. Retrained without them, a more appealing cover still goes with ` +
    `${points(t[1])} of long-stay risk inside the same rescuer (${points(t[0])} before), and ${points(t[2])} when those listings are left out as well.`;
}

/** Ideas that were tried on the same folds and not adopted, each with its gain and the noise of that gain. */
function renderTried(tried) {
  const signed = v => (v < 0 ? '−' : '+') + Math.abs(v).toFixed(3);
  $('#tried').innerHTML = '<tr><th scope="col">Idea</th><th scope="col">AUC</th><th scope="col">Gain</th><th scope="col">Noise (1 SE)</th><th scope="col">Kept</th></tr>' +
    tried.tried.map(t => `<tr><td>${esc(t.change[0].toUpperCase() + t.change.slice(1))}</td><td>${t.auc.toFixed(3)}</td><td>${signed(t.gain)}</td><td>${t.se.toFixed(3)}</td><td>${t.adopted ? 'Yes' : 'No'}</td></tr>`).join('');
  $('#tried-note').textContent = `Each idea was run once on the folds of the first published run and compared with the same model without it (AUC ${tried.base_auc.toFixed(3)} for one LightGBM). ` +
    'The noise comes from resampling whole rescuers 300 times. The rule was set before looking: keep an idea only if it gains more than twice its noise. ' +
    `${tried.tried.filter(t => t.adopted).length} of ${tried.tried.length} passed, so the published model stays as it is and no number here was picked for looking best.`;
}

/** Page views or the picture: the listings whose real Pawpularity is known, inside the same rescuer (train/traffic.py). */
function renderTraffic(traffic) {
  const signed = e => `${e.points < 0 ? '−' : '+'}${Math.abs(e.points).toFixed(1)} points (±${e.se.toFixed(1)})`, per = traffic.per_10_points;
  $('#traffic').innerHTML = '<tr><th scope="col">Ten more points of</th><th scope="col">Held fixed</th><th scope="col">Chance of waiting 100+ days</th></tr>' +
    `<tr><td>real popularity (page views)</td><td>the rescuer and the animal</td><td>${signed(per.animal_fixed)}</td></tr>` +
    `<tr><td>real popularity (page views)</td><td>the rescuer, the animal and the look of the photo</td><td>${signed(per.animal_and_photo_fixed)}</td></tr>` +
    `<tr><td>how good the photo looks to the model</td><td>the rescuer, the animal and the real popularity</td><td>${signed(per.look_of_the_photo)}</td></tr>`;
  const n = traffic.noise, sel = traffic.long_stay, pct = v => `${Math.round(100 * v)}%`, minus = v => v.toFixed(1).replace('-', '−');
  $('#traffic-note').textContent = `${traffic.twins.toLocaleString('en-US')} cover photos are also in the Pawpularity data, so their real popularity score, which PetFinder.my derives from page views, is known. ` +
    `Raw, the least popular fifth waits 100+ days ${pct(traffic.lowest_fifth.long_stay)} of the time and the most popular fifth ${pct(traffic.highest_fifth.long_stay)}. ` +
    `Compared inside the same rescuer with the animal held fixed (${traffic.listings.toLocaleString('en-US')} listings, ${traffic.rescuers} rescuers), the real score shows no clear link with the wait, and it adds nothing once the look of the photo is in the comparison. ` +
    'That does not show that page views do not matter. These data cannot separate the views from the picture, for the reasons in the second table, and it is not an experiment: a long wait can itself add views. ' +
    'What the data do support is narrower: the look of the photo predicts the wait, and the noisy real page-view score adds nothing beyond it. ' +
    'A boost here starts with the cover photo because that is the part with evidence and it costs nothing; whether promotion shortens the wait is untested. The next section asks whether it is the picture or only the animal in it.';
  $('#traffic-limits').innerHTML = '<tr><th scope="col">Why the table above cannot settle it</th><th scope="col">What was measured</th></tr>' +
    `<tr><td>The listings with a known score are not a typical sample</td><td>${pct(sel.with_twin)} of them waited 100+ days, against ${pct(sel.others)} of the other listings</td></tr>` +
    `<tr><td>The real score is noisy: the same picture appears twice in the Pawpularity data with two scores</td><td>${n.pairs} such pairs; their scores correlate ${n.correlation.toFixed(2)} (95% interval ${n.correlation_95[0].toFixed(2)} to ${n.correlation_95[1].toFixed(2)}) and differ by ${Math.round(n.mean_gap_points)} points on average</td></tr>` +
    `<tr><td>Noise pulls the first row towards zero, so its interval understates what views could do</td><td>as measured it allows up to ${minus(n.lower_bound_95)} points per ten; corrected for that noise, up to ${minus(n.lower_bound_95_disattenuated)}; ` +
    `and more inside a rescuer, where only ${pct(n.variance_left_within)} of the score's variation is left</td></tr>` +
    `<tr><td>The look-of-the-photo score is trained to predict the real score, so with both in the comparison the real score keeps little but its noise</td><td>the two correlate ${traffic.corr_real_predicted.toFixed(2)}; the second row is close to zero almost by construction</td></tr>` +
    `<tr><td>The first row depends on holding the animal fixed</td><td>without it, ten more points go with ${minus(n.without_animal.points)} points (±${n.without_animal.se.toFixed(1)})</td></tr>`;
}

/**
 * 95% interval (Fieller) for how many times the cover's coefficient is the second photo's. The covariance of the two is the one
 * implied by the published standard error of their difference.
 */
function ratioInterval(r) {
  const a = r.cover.points, b = r.second.points, z2 = 1.96 ** 2;
  const cov = (r.cover.se ** 2 + r.second.se ** 2 - r.cover_minus_second.se ** 2) / 2;
  const A = b * b - z2 * r.second.se ** 2, B = -2 * (a * b - z2 * cov), C = a * a - z2 * r.cover.se ** 2, root = Math.sqrt(B * B - 4 * A * C);
  return A > 0 && root >= 0 ? [(-B - root) / (2 * A), (-B + root) / (2 * A)] : [0, Infinity];
}

/** The earlier, weaker check of slot against measurement: the score fitted on covers and on the other photos (train/cover_check.py). */
function renderCoverCheck(check) {
  const signed = e => `${e.points < 0 ? '−' : '+'}${Math.abs(e.points).toFixed(1)} (±${e.se.toFixed(1)})`, rows = [], all = [];
  for (const [network, heads] of Object.entries(check.networks)) {
    rows.push(`<tr class="group"><th colspan="5" scope="rowgroup">${esc(network)} features</th></tr>`);
    for (const [head, samples] of Object.entries(heads)) for (const [sample, v] of Object.entries(samples)) {
      all.push(v.cover_minus_others);
      rows.push(`<tr><td>${esc(head[0].toUpperCase() + head.slice(1))}</td><td>${esc(sample)} (${v.listings.toLocaleString('en-US')} listings)</td><td>${signed(v.cover)}</td><td>${signed(v.others)}</td><td>${signed(v.cover_minus_others)}</td></tr>`);
    }
  }
  $('#cover-check').innerHTML = '<tr><th scope="col">Photo score</th><th scope="col">Compared</th><th scope="col">Cover</th><th scope="col">Other photos</th><th scope="col">Cover minus others</th></tr>' + rows.join('');
  const clear = all.filter(e => Math.abs(e.points) > 2 * e.se).length;
  $('#cover-check-note').textContent = 'An earlier, weaker check with the features kept on a laptop: the embedding of each cover and the mean embedding of the listing\'s other photos. ' +
    'The long-stay photo score was fitted twice, on covers (as in the app) and on the other photos, and each version scored both. A special slot would favour the cover whichever photos trained the score. ' +
    'The result is mixed. Against the mean of the other photos the cover has no edge with either score. With exactly two photos, one against one, the cover is ahead when the score is fitted on covers, and less so or not at all when it is fitted on the other photos. ' +
    `${clear ? `${clear} of these ${all.length} differences is` : `None of these ${all.length} differences is`} clear of its noise, so on its own this check settles neither. The larger test in the next table rules out two explanations this one could not: the fit on covers and a cleaner measurement of the cover. Points of long-stay risk per standard deviation, inside the same rescuer.`;
}

/**
 * The slot test (notebook/fur-boost-cover-swap.ipynb, section 3): the scoring head fitted on each of the first three slots in turn,
 * and how well each slot's score agrees with the listing's later photos.
 */
function renderCoverSlot(slot) {
  const signed = e => `${e.points < 0 ? '−' : '+'}${Math.abs(e.points).toFixed(2)} (±${e.se.toFixed(2)})`, count = n => n.toLocaleString('en-US');
  const heads = Object.entries(slot.heads), {slots, listings, against} = slot.reliability, by = slot.heads;
  const agreement = s => `${s.r.toFixed(3)} (${s.low.toFixed(3)} to ${s.high.toFixed(3)})`;
  $('#cover-slot').innerHTML = '<tr><th scope="col">Scoring head fitted on</th><th scope="col">Cover</th><th scope="col">Second photo</th><th scope="col">Third photo</th><th scope="col">Cover minus second</th><th scope="col">Second minus third</th></tr>' +
    heads.map(([name, v]) => `<tr><td>Head fitted on ${esc(name)}</td><td>${signed(v.cover)}</td><td>${signed(v.second)}</td><td>${signed(v.third)}</td><td><b>${signed(v.cover_minus_second)}</b></td><td>${signed(v.second_minus_third)}</td></tr>`).join('') +
    `<tr class="group"><th colspan="6" scope="rowgroup">How well each slot is measured (${count(listings)} listings with four or more photos)</th></tr>` +
    `<tr><td>Correlation of the slot's score with ${esc(against)} (95% interval)</td><td>${agreement(slots.cover)}</td><td>${agreement(slots.second)}</td><td>${agreement(slots.third)}</td><td colspan="2">not a weight, so no difference is taken</td></tr>`;
  const gaps = heads.map(([, v]) => v.cover_minus_second.points.toFixed(2)), r = Object.values(slots).map(s => s.r.toFixed(2));
  $('#cover-slot-note').textContent = `A larger test of the same question, on the ${count(slot.listings)} listings with three or more photos. The scoring head was fitted three times, on covers, on second photos and on third photos, and each version scored all three slots. ` +
    `The cover-minus-second gap stays near ${Math.round(by['second photos'].cover_minus_second.points)} points whichever slot the head was fitted on (${gaps[0]}, ${gaps[1]} and ${gaps[2]}), so the gap does not come from fitting the head on covers. ` +
    `The three slots are also measured about equally well: the scores of the cover, the second and the third photo correlate ${r[0]}, ${r[1]} and ${r[2]} with ${against}, so the gap does not come from a cleaner measurement of the cover. ` +
    `One wrinkle: with the head fitted on third photos, the third photo's own weight rises to ${by['third photos'].third.points.toFixed(1)}, from ${by.covers.third.points.toFixed(1)} and ${by['second photos'].third.points.toFixed(1)} with the other two heads, ` +
    `as expected when a head is tested on the photos it was fitted on. For the same reason the cover's weight with the head fitted on covers (${by.covers.cover.points.toFixed(2)}) is likely somewhat inflated too; ` +
    `the gap measured with the head fitted on second photos (${gaps[1]}) is free of that for the cover. ` +
    'This is still a comparison, not an experiment: rescuers choose their cover, so a cover may differ from the other photos in ways no score sees. ' +
    'Only the proposed experiment, the best-scoring photo first on a random half of listings, can show whether moving a photo to the front shortens the wait. ' +
    `Points of long-stay risk per standard deviation of the photo's score, inside the same rescuer, ± one standard error. Source: ${slot.source}.`;
}

/** The cover slot: each animal's cover against its own second and third photo (notebook/fur-boost-cover-swap.ipynb). */
function renderCover(c, baseRate) {
  const signed = e => `${e.points < 0 ? '−' : '+'}${Math.abs(e.points).toFixed(2)} points (±${e.se.toFixed(2)})`, clear = e => Math.abs(e.points) > 2 * e.se;
  const risk = c.long_stay_score, appeal = c.appeal_score, r = risk.three_plus, a = appeal.three_plus;
  const row = (label, key, expected) => `<tr><td>${label}</td><td>${signed(r[key])}</td><td>${signed(a[key])}</td><td>${expected}</td></tr>`;
  $('#cover').innerHTML = '<tr><th scope="col">One standard deviation worse on</th><th scope="col">Long-stay photo score</th><th scope="col">Appeal score (higher is better)</th><th scope="col">Written down before the run</th></tr>' +
    row('the cover photo', 'cover', 'the largest') + row('the second photo', 'second', 'smaller') + row('the third photo', 'third', 'like the second') +
    row('<b>cover minus second</b>', 'cover_minus_second', clear(r.cover_minus_second) ? 'apart: seen here' : 'apart: not seen here') +
    row('<b>second minus third</b>', 'second_minus_third', clear(r.second_minus_third) ? 'equal: not seen here' : 'equal: seen here');
  // A swap moves the better score into the cover slot and the worse one out, so it is worth (cover minus second) x the gap.
  const per = r.cover_minus_second.points, typical = per * risk.short_quantiles_sd[50], mean = per * risk.short_mean_sd;
  const [lowRatio, highRatio] = ratioInterval(r);
  const perArm = gain => Math.round(2 * (1.96 + 0.84) ** 2 * baseRate * (1 - baseRate) / (gain / 100) ** 2 / 1000) * 1000;
  $('#cover-note').textContent = `A cover the model likes goes with a shorter wait, but that could be the animal and not the picture. So every photo of every listing was scored (${c.photos.toLocaleString('en-US')} photos), ` +
    `and for the ${r.listings.toLocaleString('en-US')} listings with three or more photos the cover, the second and the third were put in the same comparison, inside the same rescuer (${r.rescuers.toLocaleString('en-US')} rescuers). ` +
    'If only the animal mattered and every photo showed it equally well, all three would count the same; if photos simply mattered less the further down they sit, the second would beat the third. ' +
    `The cover's score is the stronger predictor: it differs from the second by ${r.cover_minus_second.points.toFixed(1)} points (±${r.cover_minus_second.se.toFixed(1)}), and the second counts like the third. ` +
    `How much stronger is uncertain: the ratio is ${(r.cover.points / r.second.points).toFixed(1)}, with a 95% interval from ${lowRatio.toFixed(1)} to ${Math.round(highRatio)}; with the appeal score the pattern is weaker; ` +
    `and over the ${risk.two_plus.listings.toLocaleString('en-US')} listings with two or more photos the cover (${risk.two_plus.cover.points.toFixed(1)}) counts the same as the average of the other photos (${risk.two_plus.others.points.toFixed(1)}). ` +
    'On its own this table cannot tell a special first slot from a score that was fitted on covers or a cover that is simply a cleaner measurement of the animal. The two tables below test that. ' +
    `Only ${Math.round(100 * risk.cover_is_own_best_share)}% of listings lead with their best-scoring photo. If the slot is what matters, moving it to the front is worth at most the cover-minus-second figure times the gap between the two photos: ` +
    `about ${typical.toFixed(1)} points for the median listing and ${mean.toFixed(1)} on average. That is small, it costs nothing, and it is an upper estimate twice over: the best of several noisy scores always looks further ahead than it is, and if the gap reflects how rescuers choose their cover and not the slot, the gain is nothing. ` +
    `It is a comparison, not an experiment, and only an experiment can settle it. It is cheap for PetFinder.my to run: among listings whose cover is not their best-scoring photo, put that photo first on a random half and compare who is still waiting after 100 days. ` +
    `With ${Math.round(100 * baseRate)}% waiting that long, a gain of ${mean.toFixed(1)} points needs about ${perArm(mean).toLocaleString('en-US')} listings in each half to be seen four times out of five, and a gain of 1 point about ${perArm(1).toLocaleString('en-US')}.`;
}

/** Everything a rescuer or a sponsor can change on a listing, compared inside the same rescuer (train/levers.py), plus the cover slot. */
function renderLevers(l, c) {
  const signed = e => `${e.points < 0 ? '−' : '+'}${Math.abs(e.points).toFixed(1)} points (±${oneDecimal(e.se)})`;
  const verdict = e => Math.abs(e.points) <= 2 * e.se ? 'No difference seen' : e.points < 0 ? 'Shorter wait goes with it' : 'Longer wait goes with it';
  const fragile = (e, text) => e === l.levers.free && text === 'Shorter wait goes with it' ? 'Shorter wait goes with it, but it rests on few rescuers (see the check below)' : text;
  const v = l.levers, swap = c.long_stay_score.three_plus.cover_minus_second;
  const rows = [
    ['No adoption fee', v.free, 'against a listing that asks a fee'], ['Vaccinated', v.vacc, 'against not vaccinated'], ['Dewormed', v.deworm, 'against not dewormed'],
    ['Sterilised', v.steril, 'against not sterilised'], ['Listed as a group', v.group, 'against one animal per listing'], ['Has a name', v.named, 'against no name'],
    ['More photos', v.lphotos, 'per 2.7 times as many'], ['Has a video', v.video, 'against none'], ['Longer description', v.lwords, 'per 2.7 times as many words'],
  ];
  $('#levers').innerHTML = '<tr><th scope="col">What can be changed</th><th scope="col">Compared</th><th scope="col">Chance of waiting 100+ days</th><th scope="col">Reading</th></tr>' +
    rows.map(([name, e, how]) => `<tr><td>${name}</td><td>${how}</td><td>${signed(e)}</td><td>${fragile(e, verdict(e))}</td></tr>`).join('') +
    `<tr><td>A better-scoring photo in the cover slot</td><td>per standard deviation, against the same photo in second place</td><td>${signed({points: -swap.points, se: swap.se})}</td><td>Shorter wait goes with it</td></tr>`;
  const f = l.fee, halves = Object.values(f.halves), band = f.paid_bands_vs_free;
  $('#levers-note').textContent = `A boost should pay for what gets an animal home sooner, and these listings can only show what goes with a shorter wait. So everything a rescuer or a sponsor can change was compared inside the same rescuer, with the animal's age, species, mixed breed or not, sex, colour, size, coat and health held fixed ` +
    `(${l.listings.toLocaleString('en-US')} listings, ${l.rescuers.toLocaleString('en-US')} rescuers). Two things go with a shorter wait: the score of the photo that leads, and the adoption being free. Neither is proven to cause it. Vaccination, deworming, a name, a video and a longer text show nothing. ` +
    'Sterilised animals wait longer, which is more likely about which animals a rescuer sterilises than about the operation. So vet care is care: it is worth funding for the animal, and it is not what gets it home sooner. ' +
    `That is why a sponsor here can cover the adoption fee, charged 14 days after adoption, if the pet is not returned. The limits: ${Math.round(100 * f.paid_share)}% of listings ask a fee (median RM ${f.median_fee_rm}); small fees up to RM 50 make no clear difference ` +
    `(${signed(band.up_to_50)}) and larger ones do (${signed(band['51_to_150'])} for RM 51 to 150); and split into the lower and the higher half of predicted risk the difference keeps its sign but is no longer clear ` +
    `(${halves.map(signed).join(' and ')}). These are comparisons, not experiments: a rescuer may waive the fee for animals that would have gone quickly anyway.`;
  renderFeeCheck(l);
}

/** How much weight the fee result can carry: jackknife, the rescuers it rests on, permutation, many levers tested (train/levers.py). */
function renderFeeCheck(l) {
  const f = l.fee.robustness, est = e => `${e.points < 0 ? '−' : '+'}${Math.abs(e.points).toFixed(1)} points (±${oneDecimal(e.se)})`, count = n => n.toLocaleString('en-US');
  const controls = Object.entries(f.more_controls), top = Object.entries(f.without_most_informative_rescuers);
  $('#fee-check').innerHTML = '<tr><th scope="col">Check on the fee result</th><th scope="col">No adoption fee, chance of waiting 100+ days</th></tr>' +
    `<tr class="here"><td><b>As published</b>: same rescuer, animal held fixed</td><td>${est({points: f.points, se: f.se_clustered})}</td></tr>` +
    `<tr><td>Standard error from leaving out one rescuer at a time</td><td>±${oneDecimal(f.se_jackknife)}</td></tr>` +
    controls.map(([name, e]) => `<tr><td>With ${esc(name)} as well</td><td>${est(e)}</td></tr>`).join('') +
    top.map(([k, e]) => `<tr><td>Without the ${esc(k)} rescuers that carry most of the comparison (${Math.round(100 * e.share_of_identifying_variation)}% of it)</td><td>${est(e)}</td></tr>`).join('') +
    `<tr><td>Chance of a result this strong if the fee were shuffled among each rescuer's listings (${count(f.permutations)} shuffles)</td><td>p = ${f.permutation_p.toFixed(3)}</td></tr>` +
    `<tr><td>The same, allowing for the ${f.levers_tested} things tested in this regression (Holm)</td><td>p = ${f.p_holm.toFixed(2)}</td></tr>`;
  const last = top.at(-1)[1];
  $('#fee-check-note').textContent = `The fee result stays the same with more controls and passes the shuffling test, but it rests on few rescuers. Only ${f.rescuers_with_both} of ${count(l.rescuers)} list both free and paid animals, ` +
    `and the comparison weighs them as if they were about ${Math.round(f.effective_rescuers)}. Without the ${top.at(-1)[0]} that carry most of it the estimate is ${est(last)}: smaller, and its interval still includes the published figure, ` +
    `so this shows how few rescuers decide it, not that the difference is absent. Fee was one of ${f.levers_tested} things tested at once; allowing for that, it no longer passes the usual 5% line (sterilisation still does). ` +
    'In the table above "breed" is a single yes or no for mixed breed; a separate yes or no for every primary breed leaves the result where it was. Read it as a lead worth an experiment, not as a measured effect.';
}

/** Three findings from studies on other platforms, repeated on these listings inside the same rescuer (train/outside.py). */
function renderOutside(o) {
  const signed = (points, se) => `${points < 0 ? '−' : '+'}${Math.abs(points).toFixed(1)} points (±${se.toFixed(1)})`, w = o.words.families;
  const verdict = (points, se) => Math.abs(points) > 2 * se ? 'Seen here' : 'Not seen here';
  const rows = [
    ['Words of restriction ("no kids", "only pet") go with a longer wait', signed(w.restriction.points, w.restriction.se), verdict(w.restriction.points, w.restriction.se)],
    ['Words of risk ("protective", "shy", "aggressive") go with a longer wait', signed(w.risk.points, w.risk.se), verdict(w.risk.points, w.risk.se)],
    ['Saying who the animal gets along with goes with a shorter wait', signed(w.compatibility.points, w.compatibility.se), verdict(w.compatibility.points, w.compatibility.se)],
    ['A listing with no adoption fee waits less', signed(o.fee.free_points, o.fee.free_se), verdict(o.fee.free_points, o.fee.free_se)],
    ['Black animals wait longer', signed(o.colour.black_points, o.colour.black_se), verdict(o.colour.black_points, o.colour.black_se)],
  ];
  $('#outside').innerHTML = '<tr><th scope="col">Reported elsewhere</th><th scope="col">Chance of waiting 100+ days, here</th><th scope="col">Verdict</th></tr>' +
    rows.map(r => `<tr><td>${r[0]}</td><td>${r[1]}</td><td>${r[2]}</td></tr>`).join('');
  const m = o.colour.model, pc = v => `${Math.round(100 * v)}%`;
  $('#outside-note').textContent = `Studies of shelters in Australia and the United States report each of these; none is from Malaysia, so each was repeated on the PetFinder.my listings, ` +
    `comparing animals of the same rescuer with the animal held fixed (${o.fee.listings.toLocaleString('en-US')} listings, ${o.fee.rescuers.toLocaleString('en-US')} rescuers; the word rows use the ${o.words.listings.toLocaleString('en-US')} with an English description). ` +
    `The wording results do not carry over, so the Profile Doctor does not police those words. The fee does: ${o.fee.rescuers_with_both} rescuers list both free and paid animals, and their free ones wait 100+ days less often, ` +
    `which is why a boost can offer to cover the adoption fee of a paid listing. Black animals wait a little longer, and the model already sees it: it predicts ${(100 * m.black.predicted).toFixed(1)}% for them against ${(100 * m.black.observed).toFixed(1)}% observed, ` +
    `and a one-in-five budget reaches ${pc(m.black.long_stayers_reached)} of their long-stayers against ${pc(m.other.long_stayers_reached)} for the rest (held-out scores of the shipped model). The fee figure here differs a little from the one in the table above only because the two regressions hold slightly different things fixed (this one has no terms for a name, a video, colour or "not sure" answers, and codes size and coat more coarsely); the checks under that table apply to both. These are comparisons, not experiments: a rescuer may waive the fee for a different kind of animal.`;
}

/**
 * Three later findings, each from its own file: the same number of boosts spent at listing or at day 30 (train/timing.py),
 * accounts with a single listing against the rest (train/onetime.py), and the listings a real test would need
 * (train/pilot_design.py). All three are counts or arithmetic on the same table: none measures what a boost does.
 */
const pc1 = value => `${value.toFixed(1)}%`, points1 = value => `${value < 0 ? '−' : '+'}${Math.abs(value).toFixed(1)} points`, whole = n => n.toLocaleString('en-US');
const between1 = e => `${e.ci95[0].toFixed(1)} to ${e.ci95[1].toFixed(1)}`;

function renderTiming(t) {
  const cell = v => `<td class="num">${v}</td>`, wait = t.still_waiting_at_day_30, in20 = t.budgets[20], inside = t.inside_shelters_10_plus_at_20, split = t.decomposition_at_20;
  const row = (name, b, cls = '') => `<tr${cls}><td>${name}</td>${cell(pc1(b.reach_at_listing.pct))}${cell(pc1(b.reach_at_day_30.pct))}${cell(`${points1(b.gap.pct)} <span class="ci">(${between1(b.gap)})</span>`)}${cell(pc1(b.random_pick_at_day_30.pct))}</tr>`;
  $('#timing').innerHTML = '<tr><th>Boosts, as a share of all listings</th><th class="num">Long-stayers reached, ranked at listing</th><th class="num">Reached, ranked at day 30 among those still waiting</th>' +
    '<th class="num">Gap (95% interval)</th><th class="num">A random pick at day 30, no model</th></tr>' +
    Object.entries(t.budgets).map(([budget, b]) => row(`${budget}% of listings`, b, budget === '20' ? ' class="here"' : '')).join('') +
    row(`20%, inside each of the ${whole(inside.shelters)} shelters with 10+ listings`, inside);
  $('#timing-note').textContent = `The data hold classes, not dates, so day 30 reveals one fact: the listing is still open. That holds for ${pc1(wait.share_of_listings_pct)} of listings, and ${pc1(wait.of_them_long_stayers_pct)} of those go on to wait past 100 days. ` +
    `With boosts for 20% of listings, ranking at listing reaches ${pc1(in20.reach_at_listing.pct)} of long-stayers; the same number at day 30, among those still waiting, reaches ${pc1(in20.reach_at_day_30.pct)} ` +
    `(gap ${in20.gap.pct.toFixed(1)} points, ${between1(in20.gap)}; inside shelters with 10+ listings, ${pc1(inside.reach_at_listing.pct)} against ${pc1(inside.reach_at_day_30.pct)}). ` +
    `The gain is mechanical: early adoptions have left the pool, and a random pick at day 30 already reaches ${pc1(in20.random_pick_at_day_30.pct)} with no model. ` +
    `The score adds ${split.score_over_random_at_listing_pct.toFixed(1)} points over a random pick at listing and ${split.score_over_random_at_day_30_pct.toFixed(1)} at day 30. ` +
    `The price is that help starts ${t.cost_of_waiting.delay_days} days later. Observational: no boost was ever given in these data, so this counts where boosts would land, not what they do. Intervals: whole rescuers resampled.`;
}

function renderOneTime(o) {
  const cell = v => `<td class="num">${v}</td>`, withRange = e => `${pc1(e.pct)} <span class="ci">(${between1(e)})</span>`, c = o.counts;
  const row = (name, key) => `<tr><td>${name}</td>${cell(withRange(o[key].one_time))}${cell(withRange(o[key].repeat))}</tr>`;
  const later = o.adopted_by_day_90_if_waiting_at_day_30, adjusted = o.adjusted.adopted_by_day_90_if_waiting_at_day_30_difference;
  $('#onetime').innerHTML = '<tr><th>In this table (95% interval)</th><th class="num">Accounts with a single listing</th><th class="num">Accounts with two or more</th></tr>' +
    `<tr><td>Accounts</td>${cell(whole(c.one_time.accounts))}${cell(whole(c.repeat.accounts))}</tr>` +
    row('Share of all listings', 'share_of_listings') + row('Share of all long-stayers', 'share_of_long_stayers') + row('Their listings that wait 100+ days', 'long_stay_rate') +
    row('Still waiting at day 30: adopted by day 90', 'adopted_by_day_90_if_waiting_at_day_30');
  $('#onetime-note').textContent = `${whole(c.one_time.accounts)} of the ${whole(o.rescuers)} accounts appear once in the table. They hold ${pc1(o.share_of_listings.one_time.pct)} of listings and ${pc1(o.share_of_long_stayers.one_time.pct)} of long-stayers ` +
    `(${between1(o.share_of_long_stayers.one_time)}). Their long-stay rate is ${pc1(o.long_stay_rate.one_time.pct)}, against ${pc1(o.long_stay_rate.repeat.pct)} for accounts with two or more listings. ` +
    `Among animals still waiting at day 30, ${pc1(later.one_time.pct)} of theirs are adopted by day 90, against ${pc1(later.repeat.pct)} for repeat listers; with the animal's traits held fixed the difference is ` +
    `${Math.abs(adjusted.pct).toFixed(1)} points (${Math.abs(adjusted.ci95[1]).toFixed(1)} to ${Math.abs(adjusted.ci95[0]).toFixed(1)}). ` +
    'A private list for shelter admins does not reach these accounts, and the model reads nothing about who lists, so it cannot single them out either. ' +
    'Observational: the table cannot tell a stale listing from a long wait, or whether they listed again later.';
}

function renderPilot(p) {
  const cell = v => `<td class="num">${v}</td>`, fresh = p.populations.new_listings, waiting = p.populations.waiting_at_day_30, effect = fresh.design_effect, cover = p.cover_test_check;
  $('#pilot').innerHTML = '<tr><th>Fall in the long-stay rate to detect</th><th class="num">Listings per arm, listings randomised</th><th class="num">Listings per arm, whole rescuers randomised</th></tr>' +
    Object.entries(fresh.effects).map(([size, e]) => `<tr><td>${size} points: ${pc1(e.from_pct)} to ${pc1(e.to_pct)}</td>${cell(whole(e.listing_level.per_arm))}` +
      `${cell(`${whole(e.rescuer_level.per_arm_simulated_design_effect)} to ${whole(e.rescuer_level.per_arm)}`)}</tr>`).join('');
  const sizes = population => Object.values(population.effects).map(e => whole(e.listing_level.per_arm));
  const list = values => `${values.slice(0, -1).join(', ')} or ${values.at(-1)}`;
  $('#pilot-note').textContent = `The test PetFinder.my could run: sizes for a two-arm test at ${Math.round(100 * p.power)}% power, two-sided ${Math.round(100 * p.alpha_two_sided)}%. ` +
    `With listings randomised, a fall of the ${pc1(fresh.base_rate_pct)} long-stay rate by ${list(p.effects_points)} points needs ${list(sizes(fresh))} listings per arm. ` +
    `Outcomes inside one rescuer resemble each other (intraclass correlation ${fresh.icc_by_rescuer.value.toFixed(3)}; a typical listing sits in an account of ${Math.round(fresh.cluster_size.seen_by_a_random_listing)}), ` +
    `so randomising whole rescuers multiplies those sizes by about ${Math.round(effect.simulated)} (re-randomising the table) to ${Math.round(effect.formula)} (formula). ` +
    `For animals still waiting at day 30, a rise of the ${pc1(waiting.base_rate_pct)} adopted by day 90 by the same points needs ${list(sizes(waiting))} per arm. ` +
    `The cover test above (${cover.from_pct.toFixed(1)}% to ${cover.to_pct.toFixed(1)}%) needs ${whole(cover.listing_level_per_arm)} per half only with listings randomised. ` +
    'The effects are inputs, not findings. The table has no dates, so the number of weeks cannot be derived; the platform\'s monthly volume is the missing input.';
}

/**
 * Finishes a filled table: a caption (the name of its scroll region), a scope on every header cell, and on every
 * cell the name of its column, which the stacked phone layout shows before the value.
 */
function finishTable(table) {
  const columns = [...table.rows[0].cells].map(th => th.textContent);
  table.insertAdjacentHTML('afterbegin', `<caption class="sr">${esc(table.closest('.scroll').getAttribute('aria-label').replace(/, table$/, ''))}</caption>`);
  for (const th of $$('th', table)) th.scope ||= 'col';
  for (const td of $$('td', table)) td.dataset.label = columns[td.cellIndex];
}

/**
 * Fills one part of the screen. When a file it needs did not load, the part says so in its note and the others still fill.
 * @param {string} name the id shared by the part's table (#name) and note (#name-note)
 * @param {Array<object|null>} files the parsed files the part reads  @param {() => void} render
 * @param {string[]} [more] ids of further tables the same render fills
 */
function part(name, files, render, more = []) {
  if (files.includes(null)) {
    $(`#${name}-note`).textContent = 'This check could not be loaded. Reload the page to see it.';
    return;
  }
  render();
  [name, ...more].forEach(id => finishTable($(`#${id}`)));
}

/**
 * Adds the slot test after the earlier check and fills it from model/cover_slot.json, which only this screen reads.
 * When the file fails, the table says so and the rest of the screen is untouched.
 */
function initCoverSlot() {
  $('#cover-check-note').insertAdjacentHTML('afterend', '<div class="scroll" tabindex="0" role="region" aria-label="The cover slot with the score fitted on each slot, table">' +
    '<table id="cover-slot" class="cards"></table></div><p class="note" id="cover-slot-note"></p>');
  fetch('model/cover_slot.json')
    .then(response => response.ok ? response.json() : Promise.reject(new Error(`model/cover_slot.json: HTTP ${response.status}`)))
    .catch(error => {
      console.warn(error);
      return null;
    })
    .then(slot => {
      part('cover-slot', [slot], () => renderCoverSlot(slot));
      clampNote($('#cover-slot-note'));
    });
}

/** The contents chips and the "Back to contents" links scroll inside the tab; the address stays on the tab, so Back and reload still work. */
function initContents() {
  $('#about').addEventListener('click', e => {
    const link = e.target.closest('a[href^="#how-"]');
    if (!link) return;
    e.preventDefault();
    const target = $(link.getAttribute('href')), fold = $('details.fold', target.nextElementSibling ?? target);
    if (fold) fold.open = true;
    target.tabIndex = -1;
    target.focus({preventScroll: true});
    target.scrollIntoView();
  });
}

/** The longest sections are open on a wide screen and folded on a phone, where the page would otherwise run to dozens of screens. */
function initFolds() {
  // Set once, on load: a fold the reader opened is never closed under them (and the focus with it) when the window is resized or the phone turned.
  const phone = matchMedia('(max-width: 640px)').matches;
  $$('#about details.fold').forEach(fold => { fold.open = !phone; });
}

/**
 * A long note shows about six lines and a button that shows the rest. The whole text stays in the page (it is cut by
 * CSS only), so a screen reader and the browser's search still reach all of it. The button appears only while lines are hidden.
 */
function clampNote(note) {
  if (!note || note.dataset.clamp) return;
  note.dataset.clamp = 'on';
  note.classList.add('clamp');
  const button = document.createElement('button');
  Object.assign(button, {type: 'button', className: 'link more-note', textContent: 'Show the full note', hidden: true});
  button.setAttribute('aria-expanded', 'false');
  button.setAttribute('aria-controls', note.id);
  note.after(button);
  button.addEventListener('click', () => {
    const open = !note.classList.toggle('clamp');
    button.setAttribute('aria-expanded', open);
    button.textContent = open ? 'Show less of the note' : 'Show the full note';
  });
  new ResizeObserver(() => {
    if (note.classList.contains('clamp')) button.hidden = note.scrollHeight <= note.clientHeight + 2;
  }).observe(note);
}

/**
 * @param {object} model the loaded model  @param {Object<string, object|null>} checks the optional result files by name, null when one failed
 * @param {object} coverSwap parsed model/cover_swap.json  @param {number} baseRate share of listings that wait 100+ days
 */
export function initAbout(model, checks, coverSwap, baseRate) {
  ensureAboutSkeleton();
  const {headline, ladder, leakage, audit, twins, tried, traffic, outside, levers, within, cover_check: coverCheck, timing, onetime, pilot} = checks;
  initContents();
  initFolds();
  renderCalibration(model, headline);
  part('subgroups', [], () => renderSubgroups(model));
  part('cover', [], () => renderCover(coverSwap, baseRate));
  part('headline', [headline], () => renderHeadline(headline), ['fair', 'more-download']);
  if (!headline) $('#more-download').closest('.scroll').hidden = $('#more-download-note').hidden = true;   // the note above already says the file did not load
  part('ladder', [ladder], () => renderLadder(model, ladder, headline));
  part('within', [within], () => renderWithin(within, headline));
  part('checks', [leakage], () => renderChecks(model, leakage));
  part('audit', [audit, twins], () => renderAudit(audit, twins, headline));
  part('traffic', [traffic], () => renderTraffic(traffic), ['traffic-limits']);
  part('cover-check', [coverCheck], () => renderCoverCheck(coverCheck));
  initCoverSlot();
  part('levers', [levers], () => renderLevers(levers, coverSwap), ['fee-check']);
  part('timing', [timing], () => renderTiming(timing));
  part('onetime', [onetime], () => renderOneTime(onetime));
  part('pilot', [pilot], () => renderPilot(pilot));
  part('outside', [outside], () => renderOutside(outside));
  part('tried', [tried], () => renderTried(tried));
  $$('#about p.note[id]').forEach(clampNote);
}
