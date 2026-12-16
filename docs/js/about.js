/** How it works: the model's headline numbers, its calibration chart and the ladder from the form-only model to the full one. */
import {$} from './dom.js';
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

export function initAbout(model, ladder) {
  renderCalibration(model);
  renderLadder(model, ladder);
}
