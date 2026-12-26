/** Overview: headline numbers and a preview of the ranking. Everything is read from the model files, so it cannot drift. */
import {$, agedPhrase, ageText, avatar, chip, esc, fmt, stat} from './dom.js';
import {portrait} from './portrait.js';
import {resetControl} from './reset.js';

let headline;
/**
 * model/headline.json, the evaluation with intervals and the test on rescuers set aside, fetched once for the Overview
 * tiles and the Impact calculator. Resolves to null when the file cannot be read: the tiles then show the cross-validated
 * figures of model_meta.json and impact.json alone and say that the second test could not be loaded.
 */
export const loadHeadline = () => headline ??= fetch('model/headline.json')
  .then(response => response.ok ? response.json() : null).catch(() => null);

/**
 * The two model tiles lead with the cross-validated figures of the shipped model (linked accounts kept together) and give
 * the figure on the rescuers set aside in the small line. model_meta.json and impact.json hold the same cross-validated
 * figures (train/app_model_v2.py and train/headline.py use the same folds and seed), so the fallback shows the same numbers.
 */
export function renderHomeNumbers({meta}, impact, funnel) {
  const [low, expected, high] = funnel.net_to_shelters_rm;   // gifts only, by FPX: the low, expected and high case
  $('#k-base').textContent = `${Math.round(impact.base_rate * 100)}%`;
  loadHeadline().then(h => {
    const cv = h?.cross_validated, lock = h?.locked;
    const aucValue = cv ? cv.auc.value : meta.auc, reach = cv ? cv.reach20_x.value : impact.within_shelter_lift_20;
    const timesIn100 = Math.round(aucValue * 100);   // AUC: how often a long-stayer is ranked above an animal that is not one
    $('#home-kpi').innerHTML =
      stat(`${timesIn100} in 100`, `The model ranks a true long-stayer above another animal ${timesIn100} times in 100`,
        cv ? `50 is a coin toss. Cross-checked with linked accounts kept together (AUC ${aucValue.toFixed(2)}). ${lock.auc.value.toFixed(2)} on rescuers it never saw`
          : `50 is a coin toss. Cross-checked with linked accounts kept together (AUC ${aucValue.toFixed(2)}). The test on rescuers set aside could not be loaded`) +
      stat(`${reach.toFixed(2)}×`, 'more long-stayers reached',
        cv ? `same budget, inside the same shelter. ${lock.reach20_x.value.toFixed(2)}× on rescuers it never saw` : 'same budget, inside the same shelter (cross-checked; the test on rescuers set aside could not be loaded)') +
      stat(`RM ${fmt(expected)}`, 'to shelters per 1,000 monthly users', `expected case: ${funnel.conversion_pct[1]}% give RM ${fmt(funnel.mean_gift_rm)}; RM ${fmt(low)} to ${fmt(high)} in the low and high case`) +
      stat('RM 0', 'hosting and AI running cost', `everything runs in the browser, up to about ${fmt(funnel.hosting.ceiling_users_rounded)} monthly users`);
  });
}

/**
 * The animal at the top of the demo shelter's ranking, introduced by name, and the three that follow.
 * @param {object[]} waiting the animals still in the shelter, riskiest first
 */
export function renderHomePreview(waiting, goalOf) {
  const [first, ...rest] = waiting;
  $('#home-meet').innerHTML = first ? meet(first, goalOf(first))
    : `<div class="meet-body"><h3>Everyone went home</h3><p>No animal of the demo shelter is waiting any more. ${resetControl()} to start again.</p></div>`;
  $('#home-top').innerHTML = rest.slice(0, 3).map(pet => `<div class="row">${avatar(pet)}
    <span><b>${esc(pet.name)}</b> · ${ageText(pet.Age)}<div class="meter" style="margin-top:.3rem"><i style="width:${pet.risk * 100}%"></i></div></span>
    ${chip(pet.risk, `${Math.round(pet.risk * 100)}%`)}</div>`).join('');
}

function meet(pet, goal) {
  return `${portrait(pet, 'banner')}<div class="meet-body">
    <span class="eyebrow">Top of this week's ranking</span>
    <h3>Meet ${esc(pet.name)}</h3>
    <p>${agedPhrase(pet.Age).replace(/^a/, 'A')} ${pet.Type === 1 ? 'dog' : 'cat'} with a <b>${Math.round(pet.risk * 100)}%</b> chance of still waiting after 100 days. RM ${fmt(goal)} covers the extra care and a boost.</p></div>`;
}
