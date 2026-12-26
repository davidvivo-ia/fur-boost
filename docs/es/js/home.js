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
export const loadHeadline = () => headline ??= fetch('../model/headline.json')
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
      stat(`${timesIn100} de 100`, `El modelo coloca a un animal de larga espera por delante de otro que no lo es ${timesIn100} de cada 100 veces`,
        cv ? `50 sería echarlo a cara o cruz. Validación cruzada con las cuentas vinculadas en el mismo grupo (AUC ${aucValue.toFixed(2)}). ${lock.auc.value.toFixed(2)} con rescatadores que nunca vio`
          : `50 sería echarlo a cara o cruz. Validación cruzada con las cuentas vinculadas en el mismo grupo (AUC ${aucValue.toFixed(2)}). La prueba con los rescatadores apartados no se ha podido cargar`) +
      stat(`${reach.toFixed(2)}×`, 'más animales de larga espera alcanzados',
        cv ? `con el mismo presupuesto, dentro de la misma protectora. ${lock.reach20_x.value.toFixed(2)}× con rescatadores que nunca vio` : 'con el mismo presupuesto, dentro de la misma protectora (validación cruzada; la prueba con los rescatadores apartados no se ha podido cargar)') +
      stat(`RM ${fmt(expected)}`, 'para las protectoras por cada 1000 usuarios al mes', `caso esperado: el ${funnel.conversion_pct[1]}% dona RM ${fmt(funnel.mean_gift_rm)}; de RM ${fmt(low)} a ${fmt(high)} en el caso bajo y en el alto`) +
      stat('RM 0', 'de coste de alojamiento y de IA', `todo funciona en el navegador, hasta unos ${fmt(funnel.hosting.ceiling_users_rounded)} usuarios al mes`);
  });
}

/**
 * The animal at the top of the demo shelter's ranking, introduced by name, and the three that follow.
 * @param {object[]} waiting the animals still in the shelter, riskiest first
 */
export function renderHomePreview(waiting, goalOf) {
  const [first, ...rest] = waiting;
  $('#home-meet').innerHTML = first ? meet(first, goalOf(first))
    : `<div class="meet-body"><h3>Todos tienen ya un hogar</h3><p>Ya no espera ningún animal de la protectora de la demo. Para empezar de nuevo: ${resetControl()}.</p></div>`;
  $('#home-top').innerHTML = rest.slice(0, 3).map(pet => `<div class="row">${avatar(pet)}
    <span><b>${esc(pet.name)}</b> · ${ageText(pet.Age)}<div class="meter" style="margin-top:.3rem"><i style="width:${pet.risk * 100}%"></i></div></span>
    ${chip(pet.risk, `${Math.round(pet.risk * 100)}%`)}</div>`).join('');
}

function meet(pet, goal) {
  return `${portrait(pet, 'banner')}<div class="meet-body">
    <span class="eyebrow">Primero en la clasificación de esta semana</span>
    <h3>Te presentamos a ${esc(pet.name)}</h3>
    <p>Un ${pet.Type === 1 ? 'perro' : 'gato'} ${agedPhrase(pet.Age)} con un <b>${Math.round(pet.risk * 100)}%</b> de probabilidad de seguir esperando a los 100 días. RM ${fmt(goal)} cubren los cuidados extra y un impulso.</p></div>`;
}
