/** How it works: the model's headline numbers, its calibration chart, the ladder from the form-only model to the full one, where it is weaker, and two checks on the score. */
import {$, esc} from './dom.js';
import {lineChart} from './charts.js';

const auc = value => value.toFixed(3);

function renderCalibration({meta}) {
  const {pred, obs} = meta.calibration, middle = pred.length >> 1, last = pred.length - 1;
  $('#auc').textContent = auc(meta.auc);
  $('#auc-np').textContent = auc(meta.auc_no_photo);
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

/** The measured steps from the form-only model to the full offline model (train/full_model.py writes ladder.json). */
function renderLadder({meta}, ladder) {
  const app = meta.results['form + text + cover photo'], full = ladder.ladder.at(-1), splits = Object.values(ladder.summary).at(-1);
  const history = Object.values(ladder.history).map(v => v.auc).sort();
  const row = (name, r, cls = '') => `<tr${cls}><td>${name}</td><td class="num">${auc(r.auc)}</td><td class="num">${auc(r.within_auc)}</td><td class="num">${r.reach20.toFixed(2)}×</td></tr>`;
  $('#ladder').innerHTML = '<tr><th>Model</th><th class="num">AUC</th><th class="num">Same-shelter AUC</th><th class="num">Reach, 20% budget</th></tr>' +
    row('Form only (29 inputs)', meta.results['form only (version 1)'] || ladder.ladder[0]) +
    row('<b>This app</b>: form + description + cover photo, scored in your browser', app, ' class="here"') +
    row('Full model, offline: a large image network on every photo, shelter profile, two boosted models', full) +
    `<tr><td>Scenario: the platform adds how each rescuer's other listings ended</td><td class="num">${history[0].toFixed(2)} to ${history[1].toFixed(2)}</td><td class="num">no gain</td><td class="num">no gain</td></tr>`;
  $('#ladder-note').textContent = 'Every number comes from 5-fold cross-validation grouped by rescuer. Same-shelter AUC compares only animals of the same shelter, which is what a shelter\'s ranking needs. ' +
    `Split three different ways, the full model averages AUC ${auc(splits.auc.mean)} (${auc(splits.auc.min)} to ${auc(splits.auc.max)}). ` +
    'Its image network can read, so a separate test checked that it is not reading words such as "ADOPTED" written on photos: only 95 of 58,311 photos carry any. ' +
    'The last row is a scenario, not a test: the data has no dates, so each rescuer\'s listings were split at random into two halves and a pet saw only how the other half ended. ' +
    'The lower figure leaves out likely litter-mates. Only PetFinder.my holds that history.';
}

/** The app model's held-out predictions split by species, age, rescuer size and cover photo (train/app_model_v2.py writes meta.subgroups). */
function renderSubgroups({meta}) {
  const percent = v => `${(100 * v).toFixed(1)}%`, groups = meta.subgroups;
  const weakest = [...groups].sort((a, b) => a.auc - b.auc).slice(0, 2);
  const gap = g => Math.abs(g.predicted - g.observed), widest = groups.reduce((a, b) => gap(b) > gap(a) ? b : a);
  const phrase = {
    'Species': g => g.group.toLowerCase(),
    'Age': g => `pets aged ${g.group.toLowerCase()}`,
    'Listings by the same rescuer': g => `rescuers with ${g.group.toLowerCase()} listings`,
    'Cover photo': g => g.group === 'None' ? 'listings with no cover photo' : 'listings with a cover photo',
  };
  const name = g => (phrase[g.split] || (x => `${x.split.toLowerCase()}: ${x.group.toLowerCase()}`))(g);
  let split = '';
  $('#subgroups').innerHTML = '<tr><th>Group</th><th class="num">Listings</th><th class="num">Waited 100+ days</th><th class="num">Predicted</th><th class="num">AUC</th></tr>' +
    groups.map(g => (g.split === split ? '' : `<tr class="group"><th colspan="5" scope="rowgroup">${split = g.split}</th></tr>`) +
      `<tr><td>${g.group}</td><td class="num">${g.n.toLocaleString('en')}</td><td class="num">${percent(g.observed)}</td><td class="num">${percent(g.predicted)}</td><td class="num">${auc(g.auc)}</td></tr>`).join('');
  $('#subgroups-note').textContent = 'Same held-out predictions as above, split four ways. The estimate stays close to reality in every group: the widest gap is ' +
    `${(100 * gap(widest)).toFixed(1)} points, for ${name(widest)}. The ordering is weakest for ${name(weakest[0])} (AUC ${auc(weakest[0].auc)}) and ${name(weakest[1])} (AUC ${auc(weakest[1].auc)}), ` +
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
    leakage.rungs.map((r, i) => `<tr${i === ours ? ' class="here"' : ''}><td>${i === ours ? `<b>${r.name}</b>: how every number on this site is measured` : r.name}</td><td class="num">${auc(r.auc)}</td></tr>`).join('');
  $('#checks-note').textContent = `One rescuer often posts many animals. Split the listings at random and ${Math.round(100 * leakage.seen_share)}% of the test listings come from a rescuer the model has already seen, ` +
    `so it can learn who posted, and the same model looks ${(leakage.rungs[1].auc - leakage.rungs[ours].auc).toFixed(2)} better than it will be for a new shelter. ` +
    `A second check looked for the same cover photo on two listings: ${count(dup.listings)} of ${count(dup.covers)} listings share one, and ${count(dup.listings_two_rescuers)} of those were posted by two different rescuers, ` +
    `so they can sit on both sides of a grouped split. Without them the app model's AUC is ${auc(dup.auc_without)}, against ${auc(dup.auc)} with every listing.`;
}

/**
 * Five attacks on the full model's headline number (train/audit.py writes audit.json) and the cover-photo finding
 * recomputed without the photos the two starter datasets share (train/photo_twins.py writes twins.json).
 */
function renderAudit({meta}, audit, twins) {
  const FULL = 'full model: slower LightGBM + CatBoost, ranks averaged', TEXT = '+ description text';
  const run = name => audit.runs[name].rungs[FULL], count = n => n.toLocaleString('en');
  const rows = [
    ['as published', '<b>As published</b>: 5 folds grouped by rescuer'],
    ['linked rescuers', `Rescuers who share a cover photo or a copied description are kept together (${audit.links.rescuers_linked} rescuers, ${count(audit.links.listings_linked)} listings)`],
    ['nothing on rescuer', 'The model is told nothing about the rescuer: no listing count, no shelter profile'],
    ['photos shuffled', 'Control: every listing gets the photos of another, random listing'],
    ['locked rescuers', `One rescuer in five, picked by a hash and set aside (${count(audit.holdout.listings)} listings), scored once`],
  ];
  $('#audit').innerHTML = '<tr><th>What was changed</th><th class="num">AUC</th><th class="num">Same-shelter AUC</th></tr>' +
    rows.map(([key, label], i) => `<tr${i ? '' : ' class="here"'}><td>${label}</td><td class="num">${auc(run(key).auc)}</td><td class="num">${auc(run(key).within_auc)}</td></tr>`).join('');
  const [low, high] = audit.interval_published, [lockLow, lockHigh] = audit.interval_locked, noPhoto = audit.runs['as published'].rungs[TEXT].auc;
  const t = Object.values(twins.runs), points = r => `${r.points.toFixed(1).replace('-', '−')} points`;
  $('#audit-note').textContent = 'A score above 0.80 on rescuers the model has never seen deserves suspicion, so the full model was rerun from scratch five ways. ' +
    `Resampling whole rescuers 1,000 times puts the published AUC between ${auc(low)} and ${auc(high)}; on the locked rescuers it is between ${auc(lockLow)} and ${auc(lockHigh)}. ` +
    `With shuffled photos the score falls back to ${auc(run('photos shuffled').auc)}, the level of the model with no photos (${auc(noPhoto)}), so the gain comes from what is in the pictures. ` +
    `Knowing nothing about the rescuer costs ${(run('as published').auc - run('nothing on rescuer').auc).toFixed(3)}: the number of listings is counted over the whole table, which a live platform would only know up to today. ` +
    `For the model in this app the same input is worth ${(meta.auc - meta.no_rescuer.auc).toFixed(3)} (AUC ${auc(meta.no_rescuer.auc)} without it) and nothing inside a shelter, where the reach stays at ${meta.no_rescuer.reach20.toFixed(2)}×. ` +
    `Last, ${count(twins.covers_with_twin)} cover photos also appear among the Pawpularity photos that train the appeal score. Retrained without them, a more appealing cover still goes with ` +
    `${points(t[1])} of long-stay risk inside the same rescuer (${points(t[0])} before), and ${points(t[2])} when those listings are left out as well.`;
}

/** Ideas that were tried on the same folds and not adopted, each with its gain and the noise of that gain. */
function renderTried(tried) {
  const signed = v => (v < 0 ? '−' : '+') + Math.abs(v).toFixed(3);
  $('#tried').innerHTML = '<tr><th scope="col">Idea</th><th scope="col">AUC</th><th scope="col">Gain</th><th scope="col">Noise (1 SE)</th><th scope="col">Kept</th></tr>' +
    tried.tried.map(t => `<tr><td>${esc(t.change[0].toUpperCase() + t.change.slice(1))}</td><td>${t.auc.toFixed(3)}</td><td>${signed(t.gain)}</td><td>${t.se.toFixed(3)}</td><td>${t.adopted ? 'Yes' : 'No'}</td></tr>`).join('');
  $('#tried-note').textContent = `Each idea was run once on the published folds and compared with the same model without it (AUC ${tried.base_auc.toFixed(3)} for one LightGBM). ` +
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
  $('#traffic-note').textContent = `${traffic.twins.toLocaleString('en-US')} cover photos are also in the Pawpularity data, so their real popularity score, which PetFinder.my derives from page views, is known. ` +
    `Raw, the least popular fifth waits 100+ days ${Math.round(100 * traffic.lowest_fifth.long_stay)}% of the time and the most popular fifth ${Math.round(100 * traffic.highest_fifth.long_stay)}%. ` +
    `Compared inside the same rescuer (${traffic.listings.toLocaleString('en-US')} listings, ${traffic.rescuers} rescuers) the views stop mattering and the picture does not. ` +
    'It is not an experiment, and a long wait can itself add views, which would hide part of an effect. It is why a boost here starts with the cover photo before any promotion, and why the main Paw Quest mission is about photos. The next table asks whether that is the picture or only the animal in it.';
}

/** The cover slot: each animal's cover against its own second and third photo (notebook/fur-boost-cover-swap.ipynb). */
function renderCover(c, baseRate) {
  const signed = e => `${e.points < 0 ? '−' : '+'}${Math.abs(e.points).toFixed(2)} points (±${e.se.toFixed(2)})`, clear = e => Math.abs(e.points) > 2 * e.se;
  const risk = c.long_stay_score, appeal = c.appeal_score, r = risk.three_plus, a = appeal.three_plus;
  const row = (label, key, expected) => `<tr><td>${label}</td><td>${signed(r[key])}</td><td>${signed(a[key])}</td><td>${expected}</td></tr>`;
  $('#cover').innerHTML = '<tr><th scope="col">One standard deviation worse on</th><th scope="col">Long-stay photo score</th><th scope="col">Appeal score (higher is better)</th><th scope="col">Written down before the run</th></tr>' +
    row('the cover photo', 'cover', 'the largest') + row('the second photo', 'second', 'smaller') + row('the third photo', 'third', 'like the second') +
    row('<b>cover minus second</b>', 'cover_minus_second', clear(r.cover_minus_second) ? 'apart: holds' : 'apart: not seen') +
    row('<b>second minus third</b>', 'second_minus_third', clear(r.second_minus_third) ? 'equal: fails' : 'equal: holds');
  // A swap moves the better score into the cover slot and the worse one out, so it is worth (cover minus second) x the gap.
  const per = r.cover_minus_second.points, typical = per * risk.short_quantiles_sd[50], mean = per * risk.short_mean_sd;
  const perArm = gain => Math.round(2 * (1.96 + 0.84) ** 2 * baseRate * (1 - baseRate) / (gain / 100) ** 2 / 1000) * 1000;
  $('#cover-note').textContent = `A cover the model likes goes with a shorter wait, but that could be the animal and not the picture. So every photo of every listing was scored (${c.photos.toLocaleString('en-US')} photos), ` +
    `and for the ${r.listings.toLocaleString('en-US')} listings with three or more photos the cover, the second and the third were put in the same comparison, inside the same rescuer (${r.rescuers.toLocaleString('en-US')} rescuers). ` +
    'If only the animal mattered, all three would count the same; if photos simply mattered less the further down they sit, the second would beat the third. ' +
    `The cover counts about ${Math.round(r.cover.points / r.second.points)} times as much as the second, and the second counts like the third: the first slot is special. ` +
    `Only ${Math.round(100 * risk.cover_is_own_best_share)}% of listings lead with their best-scoring photo. Moving it to the front is worth the cover-minus-second figure times the gap between the two photos: ` +
    `about ${typical.toFixed(1)} points for the median listing and ${mean.toFixed(1)} on average. That is small, it costs nothing, and it is an upper estimate, because the best of several noisy scores always looks further ahead than it is. ` +
    `It is also a comparison, not an experiment. The experiment is cheap for PetFinder.my to run: among listings whose cover is not their best-scoring photo, put that photo first on a random half and compare who is still waiting after 100 days. ` +
    `With ${Math.round(100 * baseRate)}% waiting that long, a gain of ${mean.toFixed(1)} points needs about ${perArm(mean).toLocaleString('en-US')} listings in each half to be seen four times out of five, and a gain of 1 point about ${perArm(1).toLocaleString('en-US')}.`;
}

/** Everything a rescuer or a sponsor can change on a listing, compared inside the same rescuer (train/levers.py), plus the cover slot. */
function renderLevers(l, c) {
  const signed = e => `${e.points < 0 ? '−' : '+'}${Math.abs(e.points).toFixed(1)} points (±${e.se.toFixed(1)})`;
  const verdict = e => Math.abs(e.points) <= 2 * e.se ? 'No difference seen' : e.points < 0 ? 'Shorter wait' : 'Longer wait';
  const v = l.levers, swap = c.long_stay_score.three_plus.cover_minus_second;
  const rows = [
    ['No adoption fee', v.free, 'against a listing that asks a fee'], ['Vaccinated', v.vacc, 'against not vaccinated'], ['Dewormed', v.deworm, 'against not dewormed'],
    ['Sterilised', v.steril, 'against not sterilised'], ['Listed as a group', v.group, 'against one animal per listing'], ['Has a name', v.named, 'against no name'],
    ['More photos', v.lphotos, 'per 2.7 times as many'], ['Has a video', v.video, 'against none'], ['Longer description', v.lwords, 'per 2.7 times as many words'],
  ];
  $('#levers').innerHTML = '<tr><th scope="col">What can be changed</th><th scope="col">Compared</th><th scope="col">Chance of waiting 100+ days</th><th scope="col">Reading</th></tr>' +
    rows.map(([name, e, how]) => `<tr><td>${name}</td><td>${how}</td><td>${signed(e)}</td><td>${verdict(e)}</td></tr>`).join('') +
    `<tr><td>A better photo in the cover slot</td><td>per standard deviation, against the same photo in second place</td><td>${signed({points: -swap.points, se: swap.se})}</td><td>Shorter wait</td></tr>`;
  const f = l.fee, halves = Object.values(f.halves), band = f.paid_bands_vs_free;
  $('#levers-note').textContent = `A boost should pay for something that shortens the wait, so everything a rescuer or a sponsor can change was compared inside the same rescuer, with the animal's age, species, breed, sex, colour, size, coat and health held fixed ` +
    `(${l.listings.toLocaleString('en-US')} listings, ${l.rescuers.toLocaleString('en-US')} rescuers). Two things go with a shorter wait: which photo leads, and the adoption being free. Vaccination, deworming, a name, a video and a longer text show nothing. ` +
    'Sterilised animals wait longer, which is more likely about which animals a rescuer sterilises than about the operation. So vet care is care: it is worth funding for the animal, and it is not what gets it home sooner. ' +
    `That is why a sponsor here can cover the adoption fee, charged only on the day of the adoption. The limits: ${Math.round(100 * f.paid_share)}% of listings ask a fee (median RM ${f.median_fee_rm}); small fees up to RM 50 make no clear difference ` +
    `(${signed(band.up_to_50)}) and larger ones do (${signed(band['51_to_150'])} for RM 51 to 150); and split into the lower and the higher half of predicted risk the effect keeps its sign but is no longer clear ` +
    `(${halves.map(signed).join(' and ')}). These are comparisons, not experiments: a rescuer may waive the fee for animals that would have gone quickly anyway.`;
}

/** Three findings from studies on other platforms, repeated on these listings inside the same rescuer (train/outside.py). */
function renderOutside(o) {
  const signed = (points, se) => `${points < 0 ? '−' : '+'}${Math.abs(points).toFixed(1)} points (±${se.toFixed(1)})`, w = o.words.families;
  const verdict = (points, se) => Math.abs(points) > 2 * se ? 'Holds here' : 'Not seen here';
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
    `which is why a boost can cover the adoption fee of a paid listing. Black animals wait a little longer, and the model already sees it: it predicts ${(100 * m.black.predicted).toFixed(1)}% for them against ${(100 * m.black.observed).toFixed(1)}% observed, ` +
    `and a one-in-five budget reaches ${pc(m.black.long_stayers_reached)} of their long-stayers against ${pc(m.other.long_stayers_reached)} for the rest. These are comparisons, not experiments: a rescuer may waive the fee for a different kind of animal.`;
}

export function initAbout(model, ladder, leakage, audit, twins, tried, traffic, outside, coverSwap, baseRate, levers) {
  renderCover(coverSwap, baseRate);
  renderLevers(levers, coverSwap);
  renderOutside(outside);
  renderAudit(model, audit, twins);
  renderTraffic(traffic);
  renderTried(tried);
  renderCalibration(model);
  renderLadder(model, ladder);
  renderSubgroups(model);
  renderChecks(model, leakage);
}
