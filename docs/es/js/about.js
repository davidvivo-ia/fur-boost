/** How it works: the model's headline numbers, its calibration chart and the tables of checks behind them, with a contents list to move between them. */
import {$, $$, esc} from './dom.js';
import {lineChart} from './charts.js';

const auc = value => value.toFixed(3);

/** One decimal with halves rounded up, so a standard error of 1.95 reads 2.0 and not 1.9 (toFixed alone would cut it). */
const oneDecimal = value => (Math.round(value * 10 + 1e-9) / 10).toFixed(1);

/**
 * Words that mark a figure of the first published run wherever one is shown. That run had no fixed seed, folds grouped by
 * rescuer only, and read the rescuer's listing count. Only ladder.json (the full offline model), tried.json and the note of
 * the headline table still hold figures of it; model_meta.json, impact.json and within.json are the shipped model.
 */
const FIRST = 'primera ejecución publicada';

/**
 * Spanish for the labels that arrive in English from the files of ../model (shared with the English site): group and
 * split names, model names, the rungs of the leakage check, the ideas tried, the rows of the cover checks. The code
 * still matches and looks things up by the English text; es() is applied only where a label is shown. Falls back to the original.
 */
const ES = {
  // headline.json: fairness and calibration groups; model_meta.json: subgroups
  'Species': 'Especie', 'Dogs': 'Perros', 'Cats': 'Gatos',
  'Age': 'Edad', 'Under 3 months': 'Menos de 3 meses', '3 to 11 months': '3 a 11 meses', '1 to 2 years': '1 a 2 años', '3 years or older': '3 años o más',
  'Fee': 'Tarifa de adopción', 'Paid': 'De pago', 'Free': 'Gratis',
  'Breed': 'Raza', 'Mixed breed (Breed1 = 307)': 'Mestizo (Breed1 = 307)', 'Not mixed': 'No mestizo',
  'Health': 'Salud', 'Has a health issue (Health > 1)': 'Con un problema de salud (Health > 1)', 'Healthy': 'Sano',
  'State': 'Estado', 'Colour': 'Color', 'Black (Color1 = 1)': 'Negro (Color1 = 1)', 'Other colours': 'Otros colores',
  'Listings by the same rescuer': 'Anuncios del mismo rescatador', '1 to 3': '1 a 3', '4 to 20': '4 a 20', '21 or more': '21 o más',
  'Cover photo': 'Foto de portada', 'Has one': 'Tiene', 'None': 'Ninguna',
  // headline.json: simpler models (the number of form inputs is put back by esModel)
  'Base rate only (long-stay rate of the training folds)': 'Solo la tasa base (tasa de larga espera de las particiones de entrenamiento)',
  'Base rate only (long-stay rate of the rescuers outside the lock)': 'Solo la tasa base (tasa de larga espera de los rescatadores no apartados)',
  'Age alone (logistic on log age)': 'Solo la edad (logística sobre el logaritmo de la edad)',
  'Rescuer listing count alone (logistic on log count; an input the app model does not read)': 'Solo el número de anuncios del rescatador (logística sobre el logaritmo del número; un dato que el modelo de la app no lee)',
  'Logistic regression on the # form inputs, codes as numbers (as train/baseline.py)': 'Regresión logística con los # datos del formulario, códigos como números (como train/baseline.py)',
  'Logistic regression on the # form inputs, categories one-hot': 'Regresión logística con los # datos del formulario, categorías en one-hot',
  'LightGBM on the # form inputs (monotone)': 'LightGBM con los # datos del formulario (monótono)',
  'App model, photo hidden': 'Modelo de la app, con la foto oculta',
  'App model: form + description score + cover photo score': 'Modelo de la app: formulario + puntuación de la descripción + puntuación de la foto de portada',
  // leakage.json
  'Random folds, rescuer identity as an input': 'Particiones al azar, con la identidad del rescatador como dato',
  'Random folds, form inputs only': 'Particiones al azar, solo los datos del formulario',
  'Folds grouped by rescuer, form inputs only': 'Particiones agrupadas por rescatador, solo los datos del formulario',
  // tried.json
  'five questions per view instead of three': 'cinco preguntas por vista en lugar de tres',
  'plus a small neural net and nearest neighbours on the photos': 'más una pequeña red neuronal y vecinos más cercanos sobre las fotos',
  'three seeds averaged': 'media de tres semillas',
  'extra-random trees, more of them': 'árboles extra aleatorios, y más cantidad',
  'blend with a model of the full 0 to 4 speed scale': 'mezcla con un modelo de la escala completa de rapidez, de 0 a 4',
  // cover_check.json
  'score fitted on covers': 'puntuación ajustada con portadas', 'score fitted on the other photos': 'puntuación ajustada con las otras fotos',
  'two or more photos: cover against the mean of the others': 'dos o más fotos: la portada frente a la media de las demás',
  'exactly two photos: cover against the second': 'exactamente dos fotos: la portada frente a la segunda',
  // cover_slot.json
  'covers': 'portadas', 'second photos': 'segundas fotos', 'third photos': 'terceras fotos',
  'the mean score of the listing\'s photos 4 and later': 'la puntuación media de las fotos cuarta y siguientes del anuncio',
  'private Kaggle GPU run of notebook/fur-boost-cover-swap.ipynb, section 3 (version 2, 8,709 s, finished 23 Dec 2026); figures typed from its log':
    'ejecución privada en GPU de Kaggle de notebook/fur-boost-cover-swap.ipynb, sección 3 (versión 2, 8,709 s, terminada el 23 dic 2026); cifras copiadas a mano de su registro',
  // levers.json
  'a yes or no for every primary breed': 'un sí o no por cada raza principal',
  'every primary breed, age bands, state, colour and group size': 'cada raza principal, tramos de edad, estado, color y tamaño del grupo',
};
const es = text => ES[text] ?? text;
/** A model name of headline.json: the count of form inputs is taken out for the lookup and put back. */
const esModel = name => {
  const count = name.match(/\d+(?= form inputs)/)?.[0];
  return count ? es(name.replace(`${count} form inputs`, '# form inputs')).replace('#', count) : es(name);
};
/** "State 41336" -> "Estado 41336"; every other group by the lookup. */
const esGroup = group => es(group).replace(/^State (\d+)$/, 'Estado $1');
const capital = text => text[0].toUpperCase() + text.slice(1);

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
  $('#cal').textContent = `previsto ${pred[middle].toFixed(2)} → observado ${obs[middle].toFixed(2)} en un décimo intermedio, ${pred[last].toFixed(2)} → ${obs[last].toFixed(2)} en el décimo de más riesgo`;
  const percent = v => `${Math.round(v)}%`;
  lineChart($('#cal-chart'), {
    series: [
      {name: 'Modelo de Fur Boost', cls: 'c-main', dots: true, points: pred.map((p, i) => [100 * p, 100 * obs[i]])},
      {name: 'Calibración perfecta', cls: 'c-ref', dashed: true, points: pred.map(p => [100 * p, 100 * p])},
    ],
    x: {label: 'Probabilidad prevista de una larga espera', max: 80, ticks: [0, 20, 40, 60, 80], format: percent},
    y: {label: 'Proporción que de verdad esperó 100 días o más', max: 80, ticks: [0, 20, 40, 60, 80], format: percent},
    height: 260, maxWidth: 560, endLabels: false,
    summary: `Calibración: los anuncios ordenados en diez grupos según el riesgo previsto. En cada grupo la proporción que de verdad esperó queda cerca de la previsión, ` +
      `desde ${percent(100 * pred[0])} previsto y ${percent(100 * obs[0])} observado hasta ${percent(100 * pred[last])} previsto y ${percent(100 * obs[last])} observado.`,
  });
}

/**
 * The app model's own figures with their 95% intervals, cross-validated and on the locked rescuers, next to simpler models on
 * the same folds; then who a 20% budget reaches, by group (docs/model/headline.json).
 */
function renderHeadline(h) {
  const x = v => `${v.toFixed(2)}×`, pct = v => `${Math.round(100 * v)}%`, count = n => n.toLocaleString('en-US');
  const range = ([low, high], f) => `${f(low)} a ${f(high)}`, withRange = (m, f) => `<span>${f(m.value)} <span class="ci">(${range(m.ci95, f)})</span></span>`;
  const cv = h.cross_validated, lock = h.locked, published = h.published_check.model_meta_json, cells = values => values.map(v => `<td class="num">${v}</td>`).join('');
  const tested = (label, r, gap, cls = '') => `<tr${cls}><td>${label}</td>${cells([withRange(r.auc, auc), withRange(r.same_shelter_auc, auc), withRange(r.brier, auc), withRange(r.reach20_x, x), gap])}</tr>`;
  const signed3 = v => `${v < 0 ? '−' : '+'}${Math.abs(v).toFixed(3)}`, signedX = v => `${v < 0 ? '−' : '+'}${Math.abs(v).toFixed(2)}×`;
  // The app model minus the one-hot logistic regression: every gap with its paired interval, and in the last cell which gaps are clear of zero.
  const GAPS = [['auc', 'AUC', signed3], ['same_shelter_auc', 'AUC dentro de la misma protectora', signed3], ['brier', 'puntuación de Brier', signed3], ['reach20_x', 'alcance', signedX]];
  const verdict = d => {
    const clear = GAPS.filter(([key]) => !d[key].interval_includes_zero).map(([, name]) => name), not = GAPS.filter(([key]) => d[key].interval_includes_zero).map(([, name]) => name);
    return (clear.length ? `El intervalo no incluye el cero: ${clear.join(', ')}. ` : '') + (not.length ? `El intervalo incluye el cero: ${not.join(', ')}.` : '');
  };
  const paired = (label, d) => `<tr><td>${label}</td>${cells([...GAPS.map(([key, , f]) => withRange(d[key], f)), verdict(d)])}</tr>`;
  const LOCKED_ROWS = [/^Age alone/, /^Logistic regression on the \d+ form inputs, categories one-hot/, /^LightGBM on the \d+ form inputs/];
  // The earlier model, which also read the rescuer's listing count: its own figures and, in the last cell, the shipped model minus it (paired).
  const earlier = h.with_rescuer_count_not_shipped, cost = earlier?.shipped_minus_this;
  const notShipped = earlier ? '<tr class="group"><th colspan="6" scope="rowgroup">Con el número de anuncios del rescatador (no incluido): el modelo anterior, conservado para mostrar lo que costó quitar ese dato</th></tr>' +
    tested('Con el número de anuncios del rescatador (no incluido), 5 particiones', earlier.cross_validated, `el modelo en uso menos este: ${withRange(cost.cross_validated.auc, signed3)}`) +
    tested('Con el número de anuncios del rescatador (no incluido), rescatadores apartados', earlier.locked, `el modelo en uso menos este: ${withRange(cost.locked.auc, signed3)}`) : '';
  const baseline = b => `<tr><td>${esc(esModel(b.model))}</td>${cells([auc(b.auc), auc(b.same_shelter_auc), auc(b.brier), x(b.reach20_x), b.app_minus_this_auc ? withRange(b.app_minus_this_auc, auc) : 'no puede ordenar'])}</tr>`;
  $('#headline').innerHTML = '<tr><th>Modelo y prueba</th><th class="num">AUC</th><th class="num">AUC dentro de la misma protectora</th><th class="num">Puntuación de Brier (mejor cuanto más baja)</th><th class="num">Alcance, presupuesto del 20%</th><th class="num">AUC del modelo de la app menos el de este</th></tr>' +
    '<tr class="group"><th colspan="6" scope="rowgroup">El modelo de la app, probado de dos maneras (intervalo del 95% entre paréntesis)</th></tr>' +
    tested('<b>5 particiones, con los rescatadores vinculados juntos</b>', cv, 'el propio modelo de la app', ' class="here"') +
    tested('Uno de cada cinco rescatadores, apartado antes de las cifras finales', lock, 'otra prueba, no se calcula diferencia') +
    '<tr class="group"><th colspan="6" scope="rowgroup">Modelos más simples con las mismas 5 particiones</th></tr>' + h.baselines.slice(0, -1).map(baseline).join('') +
    '<tr class="group"><th colspan="6" scope="rowgroup">Modelos más simples con los rescatadores apartados (cada uno entrenado con los demás rescatadores)</th></tr>' +
    h.locked_baselines.filter(b => LOCKED_ROWS.some(name => name.test(b.model))).map(baseline).join('') + notShipped +
    '<tr class="group"><th colspan="6" scope="rowgroup">Modelo de la app menos la regresión logística one-hot, remuestreando los mismos rescatadores para los dos (intervalo del 95%)</th></tr>' +
    paired('Con las 5 particiones', h.app_minus_onehot_logistic.cross_validated) + paired('Con los rescatadores apartados', h.app_minus_onehot_logistic.locked);
  const logistic = h.baselines.find(b => b.model.includes('one-hot')), pairs = h.app_minus_onehot_logistic;
  const zero = (d, name) => `${name} ${signed3(d.value)} (${range(d.ci95, signed3)}), un intervalo que ${d.interval_includes_zero ? 'incluye el cero' : 'no incluye el cero'}`;
  const zeroX = d => `alcance ${signedX(d.value)} (${range(d.ci95, signedX)}), un intervalo que ${d.interval_includes_zero ? 'incluye el cero' : 'no incluye el cero'}`;
  const straddle = h.cv_rescuer_folds_as_first_published, inputs = logistic.model.match(/(\d+) form inputs/)[1];
  const lost = d => `${auc(Math.abs(d.value))} (${range(d.ci95, signed3)})`;
  const removed = earlier ? `El modelo de la app no lee nada sobre quién publica. Una versión anterior leía también cuántos anuncios tenía el rescatador en la web (no incluida): AUC ${auc(earlier.cross_validated.auc.value)} con validación cruzada y ` +
    `${auc(earlier.locked.auc.value)} con los rescatadores apartados, con un alcance de ${x(earlier.cross_validated.reach20_x.value)} y ${x(earlier.locked.reach20_x.value)}. ` +
    'Ese número se quitó porque un rescatador nuevo o que publica una sola vez no tiene historial, y un modelo que se apoya en quién publica es menos justo y menos trasladable. ' +
    `Quitarlo costó ${lost(cost.cross_validated.auc)} de AUC con validación cruzada y ${lost(cost.locked.auc)} con los rescatadores apartados; el alcance cambió en ${signedX(cost.cross_validated.reach20_x.value)} y ${signedX(cost.locked.reach20_x.value)}. ` +
    'Los modelos más simples tampoco leen ese número (la fila del número por sí solo es una referencia), así que todas las comparaciones son entre iguales. ' : '';
  $('#headline-note').textContent = `Con los rescatadores apartados el modelo es más débil: AUC ${auc(lock.auc.value)} (intervalo del 95%, ${range(lock.auc.ci95, auc)}) frente a ${auc(cv.auc.value)} con validación cruzada, ` +
    `AUC dentro de la misma protectora ${auc(lock.same_shelter_auc.value)} (${range(lock.same_shelter_auc.ci95, auc)}) frente a ${auc(cv.same_shelter_auc.value)}, y un alcance de ${x(lock.reach20_x.value)} (${range(lock.reach20_x.ci95, x)}) frente a ${x(cv.reach20_x.value)}. ` +
    `La cifra dentro de la misma protectora con los rescatadores apartados es incierta porque en esa quinta parte solo caen ${lock.shelters_10plus} protectoras con 10 anuncios o más. ` +
    `Una regresión logística sencilla con los ${inputs} datos del formulario recorre casi todo el camino: AUC ${auc(logistic.auc)}, así que el modelo de la app añade ${auc(logistic.app_minus_this_auc.value)} (${range(logistic.app_minus_this_auc.ci95, auc)}). ` +
    `Remuestreando los mismos rescatadores para los dos modelos, el modelo de la app menos esa regresión da ${zero(pairs.cross_validated.auc, 'AUC')}, y ${zeroX(pairs.cross_validated.reach20_x)}, con las 5 particiones; ` +
    `con los rescatadores apartados da ${zero(pairs.locked.auc, 'AUC')}, y ${zeroX(pairs.locked.reach20_x)}. ` +
    'Donde el intervalo incluye el cero, estos datos no muestran que el modelo de la app llegue a más animales de larga espera que la regresión sencilla. ' + removed +
    `La ${FIRST} dio AUC ${auc(published.auc)}, AUC dentro de la misma protectora ${auc(published.same_shelter_auc)} y un alcance de ${x(published.reach20_x)}. Sus particiones se agrupaban solo por rescatador, así que ${count(straddle.listings_in_linked_groups_that_straddle_folds)} anuncios estaban en ` +
    `${straddle.linked_groups_that_straddle_folds} grupos de cuentas vinculadas que caían a los dos lados de una partición, y no fijaba ninguna semilla. Además leía el número de anuncios del rescatador. La primera fila mantiene juntas las cuentas vinculadas, fija la semilla, no lee nada sobre el rescatador y la sustituye. ` +
    'La quinta parte de los rescatadores se apartó antes de las cifras finales; la red de fotos se había elegido antes usando todos los rescatadores, así que es una comprobación más estricta, no una perfectamente intacta, y no es un prerregistro. Intervalos: remuestreo de rescatadores enteros.';

  const fair = h.fairness, groups = fair.subgroups, first = groups.filter(g => g.split === groups[0].split), total = key => first.reduce((sum, g) => sum + g[key], 0);
  const state = name => esGroup(name.replace(/^State (\d+)$/, (whole, code) => $(`select[name=State] option[value="${code}"]`)?.textContent ?? whole));
  const reached = (g, key) => `${pct(g[key])} (${range(g[`${key}_ci95`], pct)})`;
  let split = '';
  $('#fair').innerHTML = '<tr><th>Grupo</th><th class="num">Alcanzados, un solo presupuesto para todos los anuncios</th><th class="num">Alcanzados, presupuesto dentro de cada protectora</th><th class="num">Animales de larga espera reales (en protectoras con 10 o más)</th></tr>' +
    `<tr class="here"><td><b>Todos los anuncios</b></td>${cells([pct(fair.overall.reached_one_budget), pct(fair.overall.reached_inside_shelter), `${count(total('long_stayers'))} (${count(total('long_stayers_in_shelters_10plus'))})`])}</tr>` +
    groups.map(g => (g.split === split ? '' : `<tr class="group"><th colspan="4" scope="rowgroup">${esc(es(split = g.split))}</th></tr>`) +
      `<tr><td>${esc(state(g.group))}</td>${cells([reached(g, 'reached_one_budget'), reached(g, 'reached_inside_shelter'), `${count(g.long_stayers)} (${count(g.long_stayers_in_shelters_10plus)})`])}</tr>`).join('');
  const one = name => pct(groups.find(g => g.group.startsWith(name)).reached_one_budget);
  const slope = c => `${c.slope.toFixed(2)} (${c.slope_ci95[0].toFixed(2)} a ${c.slope_ci95[1].toFixed(2)})`, cal = h.calibration;
  const flagged = cal.subgroups.filter(c => c.flag).map(c => {
    const group = esGroup(c.group).toLowerCase(), kind = es(c.split).toLowerCase();
    return `${group.includes(kind) ? '' : kind + ' '}${group.replace(/ \(breed1 = \d+\)/, '')}, ${slope(c)}${c.slope_interval_excludes_1 ? '' : ', un intervalo que todavía incluye el 1'}`;
  });
  $('#fair-note').textContent = `La proporción de los animales de larga espera reales de cada grupo que están entre el ${fair.budget_percent}% de puntuaciones más altas, con intervalos del 95%. ` +
    `La clasificación atiende de menos a los animales de menos de 3 meses (${one('Under 3 months')} alcanzados, frente al ${pct(fair.overall.reached_one_budget)} general), a los gatos (${one('Cats')}; perros, ${one('Dogs')}) y a los no mestizos (${one('Not mixed')}; mestizos, ${one('Mixed breed')}). ` +
    'Estos grupos esperan con menos frecuencia, así que el modelo les da una puntuación baja, y una protectora que solo impulse desde lo alto de la clasificación dejaría pasar a la mayoría de sus animales de larga espera: míralos por separado. ' +
    `Pendiente de calibración (1 es lo ideal): ${slope(cal.overall)} en general${flagged.length ? `; señalados por una pendiente fuera de 0.85 a 1.15: ${flagged.join('; ')}` : '; ningún subgrupo queda señalado'}.`;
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
  const networks = name => name.replace('(shipped)', '(en uso)');
  $('#more-download').innerHTML = '<tr><th>Quién lee la foto de portada</th><th class="num">Descarga extra</th><th class="num">AUC, 5 particiones</th><th class="num">Ganancia sobre el modelo en uso (±1 EE)</th>' +
    '<th class="num">AUC, rescatadores apartados</th><th class="num">Ganancia sobre el modelo en uso (±1 EE)</th></tr>' +
    row('<b>En uso</b>: una red (DINO ViT-S/16)', 'ninguna', auc(cv.auc.value), 'el modelo en uso', auc(lock.auc.value), 'el modelo en uso', ' class="here"') +
    (more ? more.options.map(o => row(`No incluido: ${esc(networks(o.photo_networks))}`, `+${o.extra_download_mb.toFixed(1)} MB`, auc(o.cross_validated.auc), gain(o.gain_auc_cross_validated),
      auc(o.locked.auc), gain(o.gain_auc_locked))).join('') : '');
  $('#more-download-note').textContent = more
    ? 'Lo que se ganaría con más descarga. Ninguna de las dos filas está incluida: es un experimento con las mismas particiones, los mismos rescatadores apartados y la misma semilla, con la foto de portada leída por dos o tres redes de imágenes pequeñas en vez de una. ' +
      `Las ganancias son pequeñas al lado de la descarga: ${more.options.map(o => `+${o.extra_download_mb.toFixed(1)} MB para un AUC de ${auc(o.cross_validated.auc)}`).join(', ')}. ` +
      'Las ganancias se comparan por pares con la receta en uso (remuestreando los mismos rescatadores para las dos). Se calcularon con embeddings en coma flotante; un navegador usaría redes de 8 bits, algo que no se midió para estas, así que léelas como una estimación máxima. EE: error estándar.'
    : 'No se pudo cargar el experimento con una descarga mayor.';
}

/**
 * The measured steps from the form-only model to the full offline model. The first two rows are the shipped recipe
 * (model_meta.json: linked-group folds, fixed seed, no rescuer input); the full offline model is the first published run
 * (train/full_model.py writes ladder.json) and says so.
 */
function renderLadder({meta}, ladder, h) {
  const app = meta.results['form + text + cover photo'], full = ladder.ladder.at(-1), splits = Object.values(ladder.summary).at(-1);
  const history = Object.values(ladder.history).map(v => v.auc).sort(), inputs = meta.cols.length - 2;
  const off = h?.full_model_offline, between = m => `${auc(m.value)} (intervalo del 95%, ${auc(m.ci95[0])} a ${auc(m.ci95[1])})`;
  const fullNote = off ? `. Repetido en un portátil: AUC ${between(off.cross_validated.auc)}; con los rescatadores apartados: ${between(off.locked.auc)}` : ' (solo con validación cruzada)';
  const row = (name, r, cls = '') => `<tr${cls}><td>${name}</td><td class="num">${auc(r.auc)}</td><td class="num">${auc(r.within_auc)}</td><td class="num">${r.reach20.toFixed(2)}×</td></tr>`;
  $('#ladder').innerHTML = '<tr><th>Modelo</th><th class="num">AUC</th><th class="num">AUC dentro de la misma protectora</th><th class="num">Alcance, presupuesto del 20%</th></tr>' +
    row(`Solo el formulario (${inputs} datos, nada sobre el rescatador)`, meta.results['form only (version 1)']) +
    row('<b>Esta app</b>: formulario + descripción + foto de portada, calculado en tu navegador', app, ' class="here"') +
    row(`Modelo completo, sin conexión, ${FIRST}: una red de imágenes grande sobre cada foto, perfil de la protectora, dos modelos de boosting` + fullNote, full) +
    `<tr><td>Escenario: la plataforma añade cómo acabaron los demás anuncios de cada rescatador</td><td class="num">${history[0].toFixed(2)} a ${history[1].toFixed(2)}</td><td class="num">sin ganancia</td><td class="num">sin ganancia</td></tr>`;
  $('#ladder-note').textContent = 'Las dos primeras filas son el modelo que usa esta app, probado con las cuentas vinculadas juntas y una semilla fija: las mismas cifras que en la tabla de la cifra principal, más arriba. ' +
    `El modelo completo sin conexión es de la ${FIRST}: 5 particiones agrupadas solo por rescatador, sin semilla fija, y lee el número de anuncios del rescatador y el perfil de la protectora, cosa que esta app no hace. Su fila no es comparable de igual a igual con las dos de arriba. ` +
    'El AUC dentro de la misma protectora compara solo animales de la misma protectora, que es lo que necesita la clasificación de una protectora. ' +
    `Dividido de tres maneras distintas, el modelo completo da de media un AUC de ${auc(splits.auc.mean)} (${auc(splits.auc.min)} a ${auc(splits.auc.max)}). ` +
    'Su red de imágenes sabe leer, así que una prueba aparte comprobó que no está leyendo palabras como "ADOPTED" escritas sobre las fotos: solo 95 de 58,311 fotos llevan alguna. ' +
    'La última fila es un escenario, no una prueba: los datos no tienen fechas, así que los anuncios de cada rescatador se dividieron al azar en dos mitades y cada animal solo vio cómo acabó la otra mitad. ' +
    'La cifra más baja deja fuera a los probables hermanos de camada. Solo PetFinder.my tiene ese historial.';
}

/** How much the same-shelter numbers rest on a few shelters: weights, shelter bootstrap, without the five largest (train/within.py). */
function renderWithin(w, h) {
  const p = w.point, ci = w.interval_95, d5 = w.without_five_largest, rm = v => `RM ${Math.round(1000 * v)}`, x = v => `${v.toFixed(2)}×`;
  const row = (label, key, f) => `<tr><td>${label}</td><td class="num">${f(p[key])}</td><td class="num">${f(ci[key][0])} a ${f(ci[key][1])}</td><td class="num">${f(d5[key])}</td></tr>`;
  $('#within').innerHTML = '<tr><th scope="col">Dentro de la misma protectora</th><th scope="col" class="num">Modelo de la app</th><th scope="col" class="num">Intervalo del 95%, remuestreo de protectoras enteras</th><th scope="col" class="num">Sin las cinco protectoras más grandes</th></tr>' +
    row('<b>AUC dentro de la misma protectora</b>: cada pareja cuenta una vez', 'within_auc', auc).replace('<tr>', '<tr class="here">') +
    row('AUC dentro de la misma protectora, cada anuncio cuenta una vez', 'auc_listing_weighted', auc) + row('AUC dentro de la misma protectora, cada protectora cuenta una vez', 'auc_mean_of_shelters', auc) +
    row('<b>Alcance con un presupuesto del 20%</b>, frente a la elección al azar', 'reach20', x) +
    row('De RM 1,000 en impulsos, llega a un animal de larga espera: esta clasificación', 'ranking', rm) + row('De RM 1,000: los de más edad primero', 'oldest_first', rm) +
    row('De RM 1,000: elección al azar', 'random', rm) + row('De RM 1,000: esta clasificación menos los de más edad primero', 'ranking_minus_oldest', rm);
  const pct = v => `${Math.round(100 * v)}%`, n = v => v.toLocaleString('en-US');
  $('#within-note').textContent = `Las cifras dentro de la misma protectora salen de las ${n(w.shelters)} protectoras con 10 anuncios o más (${n(w.listings)} anuncios), y juntan todas las parejas formadas por un animal de larga espera y otro animal de la misma protectora. ` +
    `Por eso dominan las protectoras grandes que tienen animales de los dos tipos: una protectora aporta el ${pct(w.pairs.largest_shelter_share)} de las parejas y cinco aportan el ${pct(w.pairs.largest_five_share)}, tanto peso como unas ${Math.round(w.pairs.effective_shelters)} protectoras iguales, ` +
    `mientras que ${w.shelters_with_one_outcome} protectoras (${n(w.listings_in_them)} anuncios) solo tienen animales de larga espera o ninguno y no dicen nada sobre el orden. ` +
    `Contando cada anuncio una vez el AUC es ${auc(p.auc_listing_weighted)}, y contando cada protectora una vez ${auc(p.auc_mean_of_shelters)}, así que una protectora típica debería esperar menos que el ${auc(p.within_auc)} de la cifra principal. ` +
    `El alcance de ${x(p.reach20)} podría estar en cualquier punto entre ${x(ci.reach20[0])} y ${x(ci.reach20[1])}. Lo que sí se mantiene en todo el remuestreo es el orden de las reglas: la clasificación supera a «los de más edad primero» por ` +
    `entre ${rm(ci.ranking_minus_oldest[0])} y ${Math.round(1000 * ci.ranking_minus_oldest[1])} por cada RM 1,000. Puntuaciones: las previsiones del modelo en uso sobre anuncios apartados, con las cuentas vinculadas juntas, como en la tabla de la cifra principal.` +
    (h ? ` Allí el AUC dentro de la misma protectora es ${auc(h.cross_validated.same_shelter_auc.value)}, ${auc(h.cross_validated.same_shelter_auc_unweighted_shelter_mean)} contando cada protectora una vez, y el alcance ${x(h.cross_validated.reach20_x.value)}.` : '');
}

/** The app model's held-out predictions split by species, age, rescuer size and cover photo (train/app_model_v2.py writes meta.subgroups). */
function renderSubgroups({meta}) {
  const percent = v => `${(100 * v).toFixed(1)}%`, groups = meta.subgroups;
  const weakest = [...groups].sort((a, b) => a.auc - b.auc).slice(0, 2);
  const gap = g => Math.abs(g.predicted - g.observed);
  const phrase = {
    'Species': g => `los ${es(g.group).toLowerCase()}`,
    'Age': g => `los animales de ${es(g.group).toLowerCase()}`,
    'Listings by the same rescuer': g => `los rescatadores con ${es(g.group).toLowerCase()} anuncios`,
    'Cover photo': g => g.group === 'None' ? 'los anuncios sin foto de portada' : 'los anuncios con foto de portada',
  };
  const name = g => (phrase[g.split] || (x => `${es(x.split).toLowerCase()}: ${es(x.group).toLowerCase()}`))(g);
  let split = '';
  $('#subgroups').innerHTML = '<tr><th>Grupo</th><th class="num">Anuncios</th><th class="num">Esperaron 100 días o más</th><th class="num">Previsto</th><th class="num">AUC</th></tr>' +
    groups.map(g => (g.split === split ? '' : `<tr class="group"><th colspan="5" scope="rowgroup">${esc(es(split = g.split))}</th></tr>`) +
      `<tr><td>${esc(es(g.group))}</td><td class="num">${g.n.toLocaleString('en')}</td><td class="num">${percent(g.observed)}</td><td class="num">${percent(g.predicted)}</td><td class="num">${auc(g.auc)}</td></tr>`).join('');
  // The model reads nothing about the rescuer, so it cannot know that large rescuers rehome faster: that split is reported on its own.
  const BY_RESCUER = 'Listings by the same rescuer', sized = groups.filter(g => g.split === BY_RESCUER), others = groups.filter(g => g.split !== BY_RESCUER);
  const widestOther = others.reduce((a, b) => gap(b) > gap(a) ? b : a), both = g => `${percent(g.predicted)} previsto frente a ${percent(g.observed)} observado`;
  $('#subgroups-note').textContent = 'Las previsiones del modelo en uso sobre anuncios apartados, divididas de cuatro maneras. ' +
    `Por especie, edad y foto de portada la estimación se mantiene cerca de la realidad: la mayor diferencia es de ${(100 * gap(widestOther)).toFixed(1)} puntos, en ${name(widestOther)}. ` +
    (sized.length ? `Por el tamaño del rescatador no, y ese es el precio de no leer nada sobre quién publica: para ${name(sized[0])} da ${both(sized[0])}, y para ${name(sized.at(-1))} ${both(sized.at(-1))}. ` +
      'Al animal de un rescatador que publica una sola vez se le estima de menos y al de una protectora grande, de más; dentro de una misma protectora la clasificación no se ve afectada. ' : '') +
    `El orden es más débil en ${name(weakest[0])} (AUC ${auc(weakest[0].auc)}) y en ${name(weakest[1])} (AUC ${auc(weakest[1].auc)}), ` +
    'así que dentro de esos grupos la clasificación separa peor a los animales. ' +
    `Y es una clasificación, no un veredicto: de los anuncios colocados en el tercio más bajo, el ${Math.round(100 * meta.thirds[0])}% siguió esperando a los 100 días, frente al ${Math.round(100 * meta.thirds[2])}% en el tercio más alto.`;
}

/**
 * Two checks that the published score is not flattering: the same model tested with random folds (train/leakage.py writes
 * leakage.json) and the listings that share a cover photo with a listing of another rescuer (meta.duplicates).
 */
function renderChecks({meta}, leakage) {
  const dup = meta.duplicates, count = n => n.toLocaleString('en'), ours = leakage.rungs.length - 1;
  $('#checks').innerHTML = '<tr><th>Cómo se prueba el modelo que solo usa el formulario</th><th class="num">AUC</th></tr>' +
    leakage.rungs.map((r, i) => `<tr${i === ours ? ' class="here"' : ''}><td>${i === ours ? `<b>${esc(es(r.name))}</b>: el tipo de prueba que este proyecto publica; la tabla de la cifra principal además mantiene las cuentas vinculadas en una misma partición` : esc(es(r.name))}</td><td class="num">${auc(r.auc)}</td></tr>`).join('');
  $('#checks-note').textContent = `Un mismo rescatador suele publicar muchos animales. Si los anuncios se dividen al azar, el ${Math.round(100 * leakage.seen_share)}% de los anuncios de prueba son de un rescatador que el modelo ya ha visto, ` +
    `así que puede aprender quién publicó, y el mismo modelo parece ${(leakage.rungs[1].auc - leakage.rungs[ours].auc).toFixed(2)} mejor de lo que será para una protectora nueva. ` +
    `Una segunda comprobación buscó la misma foto de portada en dos anuncios: ${count(dup.listings)} de ${count(dup.covers)} anuncios comparten una, y ${count(dup.listings_two_rescuers)} de ellos los publicaron dos rescatadores distintos, ` +
    `así que podían quedar a los dos lados de una división agrupada solo por rescatador. Sin ellos el AUC del modelo de la app es ${auc(dup.auc_without)}, frente a ${auc(dup.auc)} con todos los anuncios. ` +
    'Las particiones que hay detrás de cada cifra del modelo de la app mantienen juntas las cuentas vinculadas de esta manera. ' +
    'La tabla de arriba se calculó con los datos del formulario del modelo anterior, que incluían el número de anuncios del rescatador; muestra el tamaño de la fuga, no la puntuación de esta app.';
}

/**
 * Five attacks on the full model's headline number (train/audit.py writes audit.json) and the cover-photo finding
 * recomputed without the photos the two starter datasets share (train/photo_twins.py writes twins.json).
 */
function renderAudit(audit, twins, h) {
  const FULL = 'full model: slower LightGBM + CatBoost, ranks averaged', TEXT = '+ description text';
  const run = name => audit.runs[name].rungs[FULL], count = n => n.toLocaleString('en');
  const rows = [
    ['as published', '<b>Tal como se publicó</b>: 5 particiones agrupadas por rescatador'],
    ['linked rescuers', `Los rescatadores que comparten una foto de portada o una descripción copiada se mantienen juntos (${audit.links.rescuers_linked} rescatadores, ${count(audit.links.listings_linked)} anuncios)`],
    ['nothing on rescuer', 'Al modelo no se le dice nada sobre el rescatador: ni número de anuncios ni perfil de la protectora'],
    ['photos shuffled', 'Control: cada anuncio recibe las fotos de otro anuncio elegido al azar'],
    ['locked rescuers', `Uno de cada cinco rescatadores, elegido con un hash y apartado antes de las cifras finales (${count(audit.holdout.listings)} anuncios)`],
  ];
  $('#audit').innerHTML = '<tr><th>Qué se cambió</th><th class="num">AUC</th><th class="num">AUC dentro de la misma protectora</th></tr>' +
    rows.map(([key, label], i) => `<tr${i ? '' : ' class="here"'}><td>${label}</td><td class="num">${auc(run(key).auc)}</td><td class="num">${auc(run(key).within_auc)}</td></tr>`).join('');
  const [low, high] = audit.interval_published, [lockLow, lockHigh] = audit.interval_locked, noPhoto = audit.runs['as published'].rungs[TEXT].auc;
  const t = Object.values(twins.runs), points = r => `${r.points.toFixed(1).replace('-', '−')} puntos`, earlier = h?.with_rescuer_count_not_shipped;
  $('#audit-note').textContent = 'Una puntuación por encima de 0.80 con rescatadores que el modelo nunca ha visto merece sospecha, así que el modelo completo se repitió desde cero de cinco maneras. ' +
    `Remuestrear rescatadores enteros 1,000 veces sitúa el AUC publicado entre ${auc(low)} y ${auc(high)}; con los rescatadores apartados está entre ${auc(lockLow)} y ${auc(lockHigh)}. La quinta parte apartada se separó antes de las cifras finales; la red de fotos se había elegido antes usando todos los rescatadores, así que es una comprobación más estricta, no una perfectamente intacta. ` +
    `Con las fotos barajadas la puntuación vuelve a caer a ${auc(run('photos shuffled').auc)}, el nivel del modelo sin fotos (${auc(noPhoto)}), así que la ganancia viene de lo que hay en las imágenes. ` +
    `No saber nada del rescatador cuesta ${(run('as published').auc - run('nothing on rescuer').auc).toFixed(3)}: el número de anuncios se cuenta sobre toda la tabla, y una plataforma real solo lo conocería hasta hoy. ` +
    (earlier ? `El modelo de esta app ya no lee ese dato. Quitarlo costó ${Math.abs(earlier.shipped_minus_this.cross_validated.auc.value).toFixed(3)} de AUC con validación cruzada ` +
      `(${auc(h.cross_validated.auc.value)} sin él, ${auc(earlier.cross_validated.auc.value)} con él) y ${Math.abs(earlier.shipped_minus_this.locked.auc.value).toFixed(3)} con los rescatadores apartados ` +
      `(${auc(h.locked.auc.value)} frente a ${auc(earlier.locked.auc.value)}), y nada dentro de una protectora, donde el alcance es ${h.cross_validated.reach20_x.value.toFixed(2)}× sin él y ${earlier.cross_validated.reach20_x.value.toFixed(2)}× con él. ` : '') +
    `Por último, ${count(twins.covers_with_twin)} fotos de portada aparecen también entre las fotos de Pawpularity con las que se entrena la puntuación de atractivo. Reentrenada sin ellas, una portada más atractiva sigue yendo unida a ` +
    `${points(t[1])} de riesgo de larga espera dentro del mismo rescatador (${points(t[0])} antes), y a ${points(t[2])} cuando también se dejan fuera esos anuncios.`;
}

/** Ideas that were tried on the same folds and not adopted, each with its gain and the noise of that gain. */
function renderTried(tried) {
  const signed = v => (v < 0 ? '−' : '+') + Math.abs(v).toFixed(3);
  $('#tried').innerHTML = '<tr><th scope="col">Idea</th><th scope="col">AUC</th><th scope="col">Ganancia</th><th scope="col">Ruido (1 EE)</th><th scope="col">Se conservó</th></tr>' +
    tried.tried.map(t => `<tr><td>${esc(capital(es(t.change)))}</td><td>${t.auc.toFixed(3)}</td><td>${signed(t.gain)}</td><td>${t.se.toFixed(3)}</td><td>${t.adopted ? 'Sí' : 'No'}</td></tr>`).join('');
  $('#tried-note').textContent = `Cada idea se ejecutó una vez con las particiones de la primera ejecución publicada y se comparó con el mismo modelo sin ella (AUC ${tried.base_auc.toFixed(3)} para un solo LightGBM). ` +
    'El ruido (un error estándar, EE) sale de remuestrear rescatadores enteros 300 veces. La regla se fijó antes de mirar: conservar una idea solo si gana más del doble de su ruido. ' +
    `${tried.tried.filter(t => t.adopted).length} de ${tried.tried.length} la superaron, así que el modelo publicado se queda como está y aquí no se eligió ningún número por ser el que mejor quedaba.`;
}

/** Page views or the picture: the listings whose real Pawpularity is known, inside the same rescuer (train/traffic.py). */
function renderTraffic(traffic) {
  const signed = e => `${e.points < 0 ? '−' : '+'}${Math.abs(e.points).toFixed(1)} puntos (±${e.se.toFixed(1)})`, per = traffic.per_10_points;
  $('#traffic').innerHTML = '<tr><th scope="col">Diez puntos más de</th><th scope="col">Se mantiene fijo</th><th scope="col">Probabilidad de esperar 100 días o más</th></tr>' +
    `<tr><td>popularidad real (visitas a la página)</td><td>el rescatador y el animal</td><td>${signed(per.animal_fixed)}</td></tr>` +
    `<tr><td>popularidad real (visitas a la página)</td><td>el rescatador, el animal y el aspecto de la foto</td><td>${signed(per.animal_and_photo_fixed)}</td></tr>` +
    `<tr><td>lo bien que le parece la foto al modelo</td><td>el rescatador, el animal y la popularidad real</td><td>${signed(per.look_of_the_photo)}</td></tr>`;
  const n = traffic.noise, sel = traffic.long_stay, pct = v => `${Math.round(100 * v)}%`, minus = v => v.toFixed(1).replace('-', '−');
  $('#traffic-note').textContent = `${traffic.twins.toLocaleString('en-US')} fotos de portada están también en los datos de Pawpularity, así que se conoce su puntuación real de popularidad, que PetFinder.my calcula a partir de las visitas a la página. ` +
    `En bruto, la quinta parte menos popular espera 100 días o más el ${pct(traffic.lowest_fifth.long_stay)} de las veces y la quinta parte más popular el ${pct(traffic.highest_fifth.long_stay)}. ` +
    `Comparando dentro del mismo rescatador y con el animal fijo (${traffic.listings.toLocaleString('en-US')} anuncios, ${traffic.rescuers} rescatadores), la puntuación real no muestra una relación clara con la espera, y no añade nada cuando el aspecto de la foto entra en la comparación. ` +
    'Eso no demuestra que las visitas no importen. Estos datos no pueden separar las visitas de la imagen, por las razones de la segunda tabla, y no es un experimento: una espera larga puede sumar visitas por sí misma. ' +
    'Lo que los datos sí respaldan es más limitado: el aspecto de la foto predice la espera, y la puntuación real de visitas, que tiene mucho ruido, no añade nada más. ' +
    'Aquí un impulso empieza por la foto de portada porque es la parte que tiene evidencia y no cuesta nada; si la promoción acorta la espera está sin probar. La sección siguiente pregunta si es la imagen o solo el animal que sale en ella.';
  $('#traffic-limits').innerHTML = '<tr><th scope="col">Por qué la tabla de arriba no puede zanjarlo</th><th scope="col">Qué se midió</th></tr>' +
    `<tr><td>Los anuncios con puntuación conocida no son una muestra típica</td><td>el ${pct(sel.with_twin)} de ellos esperó 100 días o más, frente al ${pct(sel.others)} de los demás anuncios</td></tr>` +
    `<tr><td>La puntuación real tiene ruido: la misma imagen aparece dos veces en los datos de Pawpularity con dos puntuaciones</td><td>${n.pairs} parejas así; sus puntuaciones tienen una correlación de ${n.correlation.toFixed(2)} (intervalo del 95%, ${n.correlation_95[0].toFixed(2)} a ${n.correlation_95[1].toFixed(2)}) y difieren en ${Math.round(n.mean_gap_points)} puntos de media</td></tr>` +
    `<tr><td>El ruido acerca la primera fila a cero, así que su intervalo se queda corto sobre lo que podrían hacer las visitas</td><td>tal como se midió admite hasta ${minus(n.lower_bound_95)} puntos por cada diez; corregido por ese ruido, hasta ${minus(n.lower_bound_95_disattenuated)}; ` +
    `y más dentro de un rescatador, donde solo queda el ${pct(n.variance_left_within)} de la variación de la puntuación</td></tr>` +
    `<tr><td>La puntuación del aspecto de la foto se entrena para predecir la puntuación real, así que con las dos en la comparación a la real le queda poco más que su ruido</td><td>las dos tienen una correlación de ${traffic.corr_real_predicted.toFixed(2)}; la segunda fila queda cerca de cero casi por construcción</td></tr>` +
    `<tr><td>La primera fila depende de mantener fijo el animal</td><td>sin eso, diez puntos más van unidos a ${minus(n.without_animal.points)} puntos (±${n.without_animal.se.toFixed(1)})</td></tr>`;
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
    rows.push(`<tr class="group"><th colspan="5" scope="rowgroup">Características de ${esc(network)}</th></tr>`);
    for (const [head, samples] of Object.entries(heads)) for (const [sample, v] of Object.entries(samples)) {
      all.push(v.cover_minus_others);
      rows.push(`<tr><td>${esc(capital(es(head)))}</td><td>${esc(es(sample))} (${v.listings.toLocaleString('en-US')} anuncios)</td><td>${signed(v.cover)}</td><td>${signed(v.others)}</td><td>${signed(v.cover_minus_others)}</td></tr>`);
    }
  }
  $('#cover-check').innerHTML = '<tr><th scope="col">Puntuación de la foto</th><th scope="col">Qué se compara</th><th scope="col">Portada</th><th scope="col">Otras fotos</th><th scope="col">Portada menos las demás</th></tr>' + rows.join('');
  const clear = all.filter(e => Math.abs(e.points) > 2 * e.se).length;
  $('#cover-check-note').textContent = 'Una comprobación anterior y más débil, con las características guardadas en un portátil: el embedding de cada portada y el embedding medio de las demás fotos del anuncio. ' +
    'La puntuación de larga espera de la foto se ajustó dos veces, con portadas (como en la app) y con las otras fotos, y cada versión puntuó las dos. Un puesto especial favorecería a la portada fueran cuales fueran las fotos con las que se entrenó la puntuación. ' +
    'El resultado es mixto. Frente a la media de las demás fotos, la portada no tiene ventaja con ninguna de las dos puntuaciones. Con exactamente dos fotos, una contra una, la portada va por delante cuando la puntuación se ajusta con portadas, y menos o nada cuando se ajusta con las otras fotos. ' +
    `${clear ? `${clear} de estas ${all.length} diferencias ${clear === 1 ? 'supera' : 'superan'} claramente su ruido` : `Ninguna de estas ${all.length} diferencias supera claramente su ruido`}, así que esta comprobación por sí sola no zanja ninguna de las dos cosas. La prueba más grande de la tabla siguiente descarta dos explicaciones que esta no podía descartar: el ajuste con portadas y una medición más limpia de la portada. Puntos de riesgo de larga espera por desviación estándar, dentro del mismo rescatador.`;
}

/**
 * The slot test (notebook/fur-boost-cover-swap.ipynb, section 3): the scoring head fitted on each of the first three slots in turn,
 * and how well each slot's score agrees with the listing's later photos.
 */
function renderCoverSlot(slot) {
  const signed = e => `${e.points < 0 ? '−' : '+'}${Math.abs(e.points).toFixed(2)} (±${e.se.toFixed(2)})`, count = n => n.toLocaleString('en-US');
  const heads = Object.entries(slot.heads), {slots, listings} = slot.reliability, against = es(slot.reliability.against), by = slot.heads;
  const agreement = s => `${s.r.toFixed(3)} (${s.low.toFixed(3)} a ${s.high.toFixed(3)})`;
  $('#cover-slot').innerHTML = '<tr><th scope="col">Cabezal de puntuación ajustado con</th><th scope="col">Portada</th><th scope="col">Segunda foto</th><th scope="col">Tercera foto</th><th scope="col">Portada menos segunda</th><th scope="col">Segunda menos tercera</th></tr>' +
    heads.map(([name, v]) => `<tr><td>Cabezal ajustado con ${esc(es(name))}</td><td>${signed(v.cover)}</td><td>${signed(v.second)}</td><td>${signed(v.third)}</td><td><b>${signed(v.cover_minus_second)}</b></td><td>${signed(v.second_minus_third)}</td></tr>`).join('') +
    `<tr class="group"><th colspan="6" scope="rowgroup">Lo bien que se mide cada puesto (${count(listings)} anuncios con cuatro fotos o más)</th></tr>` +
    `<tr><td>Correlación de la puntuación del puesto con ${esc(against)} (intervalo del 95%)</td><td>${agreement(slots.cover)}</td><td>${agreement(slots.second)}</td><td>${agreement(slots.third)}</td><td colspan="2">no es un peso, así que no se calcula diferencia</td></tr>`;
  const gaps = heads.map(([, v]) => v.cover_minus_second.points.toFixed(2)), r = Object.values(slots).map(s => s.r.toFixed(2));
  $('#cover-slot-note').textContent = `Una prueba más grande de la misma pregunta, con los ${count(slot.listings)} anuncios que tienen tres fotos o más. El cabezal de puntuación se ajustó tres veces, con portadas, con segundas fotos y con terceras fotos, y cada versión puntuó los tres puestos. ` +
    `La diferencia entre portada y segunda foto se queda cerca de ${Math.round(by['second photos'].cover_minus_second.points)} puntos sea cual sea el puesto con el que se ajustó el cabezal (${gaps[0]}, ${gaps[1]} y ${gaps[2]}), así que la diferencia no viene de ajustar el cabezal con portadas. ` +
    `Los tres puestos se miden además más o menos igual de bien: las puntuaciones de la portada, la segunda y la tercera foto tienen una correlación de ${r[0]}, ${r[1]} y ${r[2]} con ${against}, así que la diferencia no viene de una medición más limpia de la portada. ` +
    `Un detalle: con el cabezal ajustado con terceras fotos, el peso de la propia tercera foto sube a ${by['third photos'].third.points.toFixed(1)}, desde ${by.covers.third.points.toFixed(1)} y ${by['second photos'].third.points.toFixed(1)} con los otros dos cabezales, ` +
    `como es de esperar cuando un cabezal se prueba con las fotos con las que se ajustó. Por la misma razón, es probable que el peso de la portada con el cabezal ajustado con portadas (${by.covers.cover.points.toFixed(2)}) también esté algo inflado; ` +
    `la diferencia medida con el cabezal ajustado con segundas fotos (${gaps[1]}) no tiene ese problema para la portada. ` +
    'Sigue siendo una comparación, no un experimento: los rescatadores eligen su portada, así que una portada puede diferir de las demás fotos en cosas que ninguna puntuación ve. ' +
    'Solo el experimento propuesto, poner primero la foto con mejor puntuación en una mitad de los anuncios elegida al azar, puede mostrar si llevar una foto al primer puesto acorta la espera. ' +
    `Puntos de riesgo de larga espera por desviación estándar de la puntuación de la foto, dentro del mismo rescatador, ± un error estándar. Fuente: ${es(slot.source)}.`;
}

/** The cover slot: each animal's cover against its own second and third photo (notebook/fur-boost-cover-swap.ipynb). */
function renderCover(c, baseRate) {
  const signed = e => `${e.points < 0 ? '−' : '+'}${Math.abs(e.points).toFixed(2)} puntos (±${e.se.toFixed(2)})`, clear = e => Math.abs(e.points) > 2 * e.se;
  const risk = c.long_stay_score, appeal = c.appeal_score, r = risk.three_plus, a = appeal.three_plus;
  const row = (label, key, expected) => `<tr><td>${label}</td><td>${signed(r[key])}</td><td>${signed(a[key])}</td><td>${expected}</td></tr>`;
  $('#cover').innerHTML = '<tr><th scope="col">Una desviación estándar peor en</th><th scope="col">Puntuación de larga espera de la foto</th><th scope="col">Puntuación de atractivo (mejor cuanto más alta)</th><th scope="col">Lo que se escribió antes de la ejecución</th></tr>' +
    row('la foto de portada', 'cover', 'la mayor') + row('la segunda foto', 'second', 'menor') + row('la tercera foto', 'third', 'como la segunda') +
    row('<b>portada menos segunda</b>', 'cover_minus_second', clear(r.cover_minus_second) ? 'distintas: se ve aquí' : 'distintas: no se ve aquí') +
    row('<b>segunda menos tercera</b>', 'second_minus_third', clear(r.second_minus_third) ? 'iguales: no se ve aquí' : 'iguales: se ve aquí');
  // A swap moves the better score into the cover slot and the worse one out, so it is worth (cover minus second) x the gap.
  const per = r.cover_minus_second.points, typical = per * risk.short_quantiles_sd[50], mean = per * risk.short_mean_sd;
  const [lowRatio, highRatio] = ratioInterval(r);
  const perArm = gain => Math.round(2 * (1.96 + 0.84) ** 2 * baseRate * (1 - baseRate) / (gain / 100) ** 2 / 1000) * 1000;
  $('#cover-note').textContent = `Una portada que le gusta al modelo va unida a una espera más corta, pero eso podría deberse al animal y no a la imagen. Así que se puntuaron todas las fotos de todos los anuncios (${c.photos.toLocaleString('en-US')} fotos), ` +
    `y en los ${r.listings.toLocaleString('en-US')} anuncios con tres fotos o más se pusieron la portada, la segunda y la tercera en la misma comparación, dentro del mismo rescatador (${r.rescuers.toLocaleString('en-US')} rescatadores). ` +
    'Si solo importara el animal y todas las fotos lo mostraran igual de bien, las tres contarían lo mismo; si las fotos simplemente importaran menos cuanto más abajo están, la segunda ganaría a la tercera. ' +
    `La puntuación de la portada es la que mejor predice: se diferencia de la segunda en ${r.cover_minus_second.points.toFixed(1)} puntos (±${r.cover_minus_second.se.toFixed(1)}), y la segunda cuenta como la tercera. ` +
    `Cuánto mejor es incierto: la razón es ${(r.cover.points / r.second.points).toFixed(1)}, con un intervalo del 95% de ${lowRatio.toFixed(1)} a ${Math.round(highRatio)}; con la puntuación de atractivo el patrón es más débil; ` +
    `y en los ${risk.two_plus.listings.toLocaleString('en-US')} anuncios con dos fotos o más la portada (${risk.two_plus.cover.points.toFixed(1)}) cuenta lo mismo que la media de las demás fotos (${risk.two_plus.others.points.toFixed(1)}). ` +
    'Por sí sola, esta tabla no puede distinguir un primer puesto especial de una puntuación que se ajustó con portadas o de una portada que simplemente mide mejor al animal. Las dos tablas de abajo lo comprueban. ' +
    `Solo el ${Math.round(100 * risk.cover_is_own_best_share)}% de los anuncios lleva en portada su foto con mejor puntuación. Si lo que importa es el puesto, llevarla al primer lugar vale como mucho la cifra de portada menos segunda multiplicada por la diferencia entre las dos fotos: ` +
    `unos ${typical.toFixed(1)} puntos para el anuncio mediano y ${mean.toFixed(1)} de media. Es poco, no cuesta nada, y es una estimación máxima por partida doble: la mejor de varias puntuaciones con ruido siempre parece ir más por delante de lo que va, y si la diferencia refleja cómo eligen los rescatadores su portada y no el puesto, la ganancia es nula. ` +
    `Es una comparación, no un experimento, y solo un experimento puede zanjarlo. A PetFinder.my le saldría barato hacerlo: entre los anuncios cuya portada no es su foto con mejor puntuación, poner esa foto la primera en una mitad elegida al azar y comparar quién sigue esperando a los 100 días. ` +
    `Con un ${Math.round(100 * baseRate)}% que espera tanto, una ganancia de ${mean.toFixed(1)} puntos necesita unos ${perArm(mean).toLocaleString('en-US')} anuncios en cada mitad para verse cuatro veces de cada cinco, y una ganancia de 1 punto unos ${perArm(1).toLocaleString('en-US')}.`;
}

/** Everything a rescuer or a sponsor can change on a listing, compared inside the same rescuer (train/levers.py), plus the cover slot. */
function renderLevers(l, c) {
  const signed = e => `${e.points < 0 ? '−' : '+'}${Math.abs(e.points).toFixed(1)} puntos (±${oneDecimal(e.se)})`;
  const SHORTER = 'Va unido a una espera más corta';
  const verdict = e => Math.abs(e.points) <= 2 * e.se ? 'No se ve diferencia' : e.points < 0 ? SHORTER : 'Va unido a una espera más larga';
  const fragile = (e, text) => e === l.levers.free && text === SHORTER ? 'Va unido a una espera más corta, pero se apoya en pocos rescatadores (mira la comprobación de abajo)' : text;
  const v = l.levers, swap = c.long_stay_score.three_plus.cover_minus_second;
  const rows = [
    ['Sin tarifa de adopción', v.free, 'frente a un anuncio que pide una tarifa'], ['Vacunado', v.vacc, 'frente a no vacunado'], ['Desparasitado', v.deworm, 'frente a no desparasitado'],
    ['Esterilizado', v.steril, 'frente a no esterilizado'], ['Anunciado en grupo', v.group, 'frente a un animal por anuncio'], ['Tiene nombre', v.named, 'frente a sin nombre'],
    ['Más fotos', v.lphotos, 'por cada 2.7 veces más'], ['Tiene vídeo', v.video, 'frente a ninguno'], ['Descripción más larga', v.lwords, 'por cada 2.7 veces más palabras'],
  ];
  $('#levers').innerHTML = '<tr><th scope="col">Qué se puede cambiar</th><th scope="col">Qué se compara</th><th scope="col">Probabilidad de esperar 100 días o más</th><th scope="col">Lectura</th></tr>' +
    rows.map(([name, e, how]) => `<tr><td>${name}</td><td>${how}</td><td>${signed(e)}</td><td>${fragile(e, verdict(e))}</td></tr>`).join('') +
    `<tr><td>Una foto con mejor puntuación en el puesto de portada</td><td>por desviación estándar, frente a la misma foto en segundo lugar</td><td>${signed({points: -swap.points, se: swap.se})}</td><td>${SHORTER}</td></tr>`;
  const f = l.fee, halves = Object.values(f.halves), band = f.paid_bands_vs_free;
  $('#levers-note').textContent = `Un impulso debería pagar lo que lleva antes a un animal a casa, y estos anuncios solo pueden mostrar qué va unido a una espera más corta. Así que todo lo que un rescatador o quien apadrina puede cambiar se comparó dentro del mismo rescatador, manteniendo fijos la edad, la especie, si es mestizo o no, el sexo, el color, el tamaño, el pelo y la salud del animal ` +
    `(${l.listings.toLocaleString('en-US')} anuncios, ${l.rescuers.toLocaleString('en-US')} rescatadores). Dos cosas van unidas a una espera más corta: la puntuación de la foto que va primero y que la adopción sea gratis. De ninguna está demostrado que sea la causa. La vacunación, la desparasitación, un nombre, un vídeo y un texto más largo no muestran nada. ` +
    'Los animales esterilizados esperan más, y es más probable que eso tenga que ver con qué animales esteriliza un rescatador que con la operación. Así que la atención veterinaria es cuidado: vale la pena pagarla por el animal, y no es lo que lo lleva antes a casa. ' +
    `Por eso aquí quien apadrina puede cubrir la tarifa de adopción, que se cobra 14 días después de la adopción si no devuelven al animal. Los límites: el ${Math.round(100 * f.paid_share)}% de los anuncios pide una tarifa (mediana, RM ${f.median_fee_rm}); las tarifas pequeñas, de hasta RM 50, no marcan una diferencia clara ` +
    `(${signed(band.up_to_50)}) y las más altas sí (${signed(band['51_to_150'])} de RM 51 a 150); y al dividir en la mitad de menor y la de mayor riesgo previsto, la diferencia mantiene el signo pero deja de ser clara ` +
    `(${halves.map(signed).join(' y ')}). Son comparaciones, no experimentos: puede que un rescatador quite la tarifa a animales que de todos modos se habrían ido rápido.`;
  renderFeeCheck(l);
}

/** How much weight the fee result can carry: jackknife, the rescuers it rests on, permutation, many levers tested (train/levers.py). */
function renderFeeCheck(l) {
  const f = l.fee.robustness, est = e => `${e.points < 0 ? '−' : '+'}${Math.abs(e.points).toFixed(1)} puntos (±${oneDecimal(e.se)})`, count = n => n.toLocaleString('en-US');
  const controls = Object.entries(f.more_controls), top = Object.entries(f.without_most_informative_rescuers);
  $('#fee-check').innerHTML = '<tr><th scope="col">Comprobación del resultado de la tarifa</th><th scope="col">Sin tarifa de adopción, probabilidad de esperar 100 días o más</th></tr>' +
    `<tr class="here"><td><b>Tal como se publicó</b>: mismo rescatador, con el animal fijo</td><td>${est({points: f.points, se: f.se_clustered})}</td></tr>` +
    `<tr><td>Error estándar al dejar fuera un rescatador cada vez</td><td>±${oneDecimal(f.se_jackknife)}</td></tr>` +
    controls.map(([name, e]) => `<tr><td>Añadiendo también ${esc(es(name))}</td><td>${est(e)}</td></tr>`).join('') +
    top.map(([k, e]) => `<tr><td>Sin los ${esc(k)} rescatadores que sostienen la mayor parte de la comparación (el ${Math.round(100 * e.share_of_identifying_variation)}% de ella)</td><td>${est(e)}</td></tr>`).join('') +
    `<tr><td>Probabilidad de un resultado así de fuerte si la tarifa se barajara entre los anuncios de cada rescatador (${count(f.permutations)} barajados)</td><td>p = ${f.permutation_p.toFixed(3)}</td></tr>` +
    `<tr><td>Lo mismo, teniendo en cuenta las ${f.levers_tested} cosas que se probaron en esta regresión (Holm)</td><td>p = ${f.p_holm.toFixed(2)}</td></tr>`;
  const last = top.at(-1)[1];
  $('#fee-check-note').textContent = `El resultado de la tarifa se mantiene igual con más controles y supera la prueba de barajar, pero se apoya en pocos rescatadores. Solo ${f.rescuers_with_both} de ${count(l.rescuers)} anuncian animales gratis y de pago a la vez, ` +
    `y la comparación los pondera como si fueran unos ${Math.round(f.effective_rescuers)}. Sin los ${top.at(-1)[0]} que sostienen la mayor parte, la estimación es ${est(last)}: más pequeña, y su intervalo todavía incluye la cifra publicada, ` +
    `así que esto muestra qué pocos rescatadores la deciden, no que la diferencia no exista. La tarifa fue una de las ${f.levers_tested} cosas que se probaron a la vez; teniéndolo en cuenta, ya no supera la línea habitual del 5% (la esterilización sí). ` +
    'En la tabla de arriba, «raza» es un único sí o no para mestizo; un sí o no aparte por cada raza principal deja el resultado donde estaba. Léelo como una pista que merece un experimento, no como un efecto medido.';
}

/** Three findings from studies on other platforms, repeated on these listings inside the same rescuer (train/outside.py). */
function renderOutside(o) {
  const signed = (points, se) => `${points < 0 ? '−' : '+'}${Math.abs(points).toFixed(1)} puntos (±${se.toFixed(1)})`, w = o.words.families;
  const verdict = (points, se) => Math.abs(points) > 2 * se ? 'Se ve aquí' : 'No se ve aquí';
  const rows = [
    ['Las palabras de restricción ("no kids", "only pet") van unidas a una espera más larga', signed(w.restriction.points, w.restriction.se), verdict(w.restriction.points, w.restriction.se)],
    ['Las palabras de riesgo ("protective", "shy", "aggressive") van unidas a una espera más larga', signed(w.risk.points, w.risk.se), verdict(w.risk.points, w.risk.se)],
    ['Decir con quién se lleva bien el animal va unido a una espera más corta', signed(w.compatibility.points, w.compatibility.se), verdict(w.compatibility.points, w.compatibility.se)],
    ['Un anuncio sin tarifa de adopción espera menos', signed(o.fee.free_points, o.fee.free_se), verdict(o.fee.free_points, o.fee.free_se)],
    ['Los animales negros esperan más', signed(o.colour.black_points, o.colour.black_se), verdict(o.colour.black_points, o.colour.black_se)],
  ];
  $('#outside').innerHTML = '<tr><th scope="col">Lo que se ha publicado en otros sitios</th><th scope="col">Probabilidad de esperar 100 días o más, aquí</th><th scope="col">Veredicto</th></tr>' +
    rows.map(r => `<tr><td>${r[0]}</td><td>${r[1]}</td><td>${r[2]}</td></tr>`).join('');
  const m = o.colour.model, pc = v => `${Math.round(100 * v)}%`;
  $('#outside-note').textContent = `Estudios de protectoras de Australia y Estados Unidos recogen cada una de estas cosas; ninguno es de Malasia, así que cada una se repitió con los anuncios de PetFinder.my, ` +
    `comparando animales del mismo rescatador y con el animal fijo (${o.fee.listings.toLocaleString('en-US')} anuncios, ${o.fee.rescuers.toLocaleString('en-US')} rescatadores; las filas de palabras usan los ${o.words.listings.toLocaleString('en-US')} que tienen descripción en inglés). ` +
    `Los resultados sobre las palabras no se repiten aquí, así que Revisar anuncio no vigila esas palabras. La tarifa sí: ${o.fee.rescuers_with_both} rescatadores anuncian animales gratis y de pago a la vez, y los gratis esperan 100 días o más con menos frecuencia, ` +
    `y por eso un impulso puede ofrecer cubrir la tarifa de adopción de un anuncio de pago. Los animales negros esperan un poco más, y el modelo ya lo ve: prevé un ${(100 * m.black.predicted).toFixed(1)}% para ellos frente a un ${(100 * m.black.observed).toFixed(1)}% observado, ` +
    `y un presupuesto de uno de cada cinco llega al ${pc(m.black.long_stayers_reached)} de sus animales de larga espera, frente al ${pc(m.other.long_stayers_reached)} del resto (puntuaciones del modelo en uso sobre anuncios apartados). La cifra de la tarifa aquí difiere un poco de la de la tabla de más arriba solo porque las dos regresiones mantienen fijas cosas algo distintas (esta no tiene términos para el nombre, el vídeo, el color ni las respuestas «no estoy seguro», y codifica el tamaño y el pelo con menos detalle); las comprobaciones bajo aquella tabla valen para las dos. Son comparaciones, no experimentos: puede que un rescatador quite la tarifa a otro tipo de animal.`;
}

/**
 * Three later findings, each from its own file: the same number of boosts spent at listing or at day 30 (train/timing.py),
 * accounts with a single listing against the rest (train/onetime.py), and the listings a real test would need
 * (train/pilot_design.py). All three are counts or arithmetic on the same table: none measures what a boost does.
 */
const pc1 = value => `${value.toFixed(1)}%`, points1 = value => `${value < 0 ? '−' : '+'}${Math.abs(value).toFixed(1)} puntos`, whole = n => n.toLocaleString('en-US');
const between1 = e => `${e.ci95[0].toFixed(1)} a ${e.ci95[1].toFixed(1)}`;

function renderTiming(t) {
  const cell = v => `<td class="num">${v}</td>`, wait = t.still_waiting_at_day_30, in20 = t.budgets[20], inside = t.inside_shelters_10_plus_at_20, split = t.decomposition_at_20;
  const row = (name, b, cls = '') => `<tr${cls}><td>${name}</td>${cell(pc1(b.reach_at_listing.pct))}${cell(pc1(b.reach_at_day_30.pct))}${cell(`${points1(b.gap.pct)} <span class="ci">(${between1(b.gap)})</span>`)}${cell(pc1(b.random_pick_at_day_30.pct))}</tr>`;
  $('#timing').innerHTML = '<tr><th>Impulsos, como proporción de todos los anuncios</th><th class="num">Animales de larga espera alcanzados, clasificando al publicar</th><th class="num">Alcanzados, clasificando el día 30 entre los que siguen esperando</th>' +
    '<th class="num">Diferencia (intervalo del 95%)</th><th class="num">Elección al azar el día 30, sin modelo</th></tr>' +
    Object.entries(t.budgets).map(([budget, b]) => row(`${budget}% de los anuncios`, b, budget === '20' ? ' class="here"' : '')).join('') +
    row(`20%, dentro de cada una de las ${whole(inside.shelters)} protectoras con 10 anuncios o más`, inside);
  $('#timing-note').textContent = `Los datos tienen clases, no fechas, así que el día 30 revela un solo hecho: el anuncio sigue abierto. Eso pasa en el ${pc1(wait.share_of_listings_pct)} de los anuncios, y el ${pc1(wait.of_them_long_stayers_pct)} de ellos acaba esperando más de 100 días. ` +
    `Con impulsos para el 20% de los anuncios, clasificar al publicar llega al ${pc1(in20.reach_at_listing.pct)} de los animales de larga espera; el mismo número el día 30, entre los que siguen esperando, llega al ${pc1(in20.reach_at_day_30.pct)} ` +
    `(diferencia de ${in20.gap.pct.toFixed(1)} puntos, ${between1(in20.gap)}; dentro de las protectoras con 10 anuncios o más, ${pc1(inside.reach_at_listing.pct)} frente a ${pc1(inside.reach_at_day_30.pct)}). ` +
    `La ganancia es mecánica: las adopciones tempranas ya han salido del grupo, y una elección al azar el día 30 ya llega al ${pc1(in20.random_pick_at_day_30.pct)} sin ningún modelo. ` +
    `La puntuación añade ${split.score_over_random_at_listing_pct.toFixed(1)} puntos sobre una elección al azar al publicar y ${split.score_over_random_at_day_30_pct.toFixed(1)} el día 30. ` +
    `El precio es que la ayuda empieza ${t.cost_of_waiting.delay_days} días más tarde. Observacional: en estos datos nunca se dio ningún impulso, así que esto cuenta dónde caerían los impulsos, no lo que hacen. Intervalos: remuestreo de rescatadores enteros.`;
}

function renderOneTime(o) {
  const cell = v => `<td class="num">${v}</td>`, withRange = e => `${pc1(e.pct)} <span class="ci">(${between1(e)})</span>`, c = o.counts;
  const row = (name, key) => `<tr><td>${name}</td>${cell(withRange(o[key].one_time))}${cell(withRange(o[key].repeat))}</tr>`;
  const later = o.adopted_by_day_90_if_waiting_at_day_30, adjusted = o.adjusted.adopted_by_day_90_if_waiting_at_day_30_difference;
  $('#onetime').innerHTML = '<tr><th>En esta tabla (intervalo del 95%)</th><th class="num">Cuentas con un solo anuncio</th><th class="num">Cuentas con dos o más</th></tr>' +
    `<tr><td>Cuentas</td>${cell(whole(c.one_time.accounts))}${cell(whole(c.repeat.accounts))}</tr>` +
    row('Proporción de todos los anuncios', 'share_of_listings') + row('Proporción de todos los animales de larga espera', 'share_of_long_stayers') + row('Sus anuncios que esperan 100 días o más', 'long_stay_rate') +
    row('Siguen esperando el día 30: adoptados antes del día 90', 'adopted_by_day_90_if_waiting_at_day_30');
  $('#onetime-note').textContent = `${whole(c.one_time.accounts)} de las ${whole(o.rescuers)} cuentas aparecen una sola vez en la tabla. Tienen el ${pc1(o.share_of_listings.one_time.pct)} de los anuncios y el ${pc1(o.share_of_long_stayers.one_time.pct)} de los animales de larga espera ` +
    `(${between1(o.share_of_long_stayers.one_time)}). Su tasa de larga espera es del ${pc1(o.long_stay_rate.one_time.pct)}, frente al ${pc1(o.long_stay_rate.repeat.pct)} de las cuentas con dos anuncios o más. ` +
    `Entre los animales que siguen esperando el día 30, el ${pc1(later.one_time.pct)} de los suyos se adopta antes del día 90, frente al ${pc1(later.repeat.pct)} de quienes publican más de una vez; con los rasgos del animal fijos, la diferencia es de ` +
    `${Math.abs(adjusted.pct).toFixed(1)} puntos (${Math.abs(adjusted.ci95[1]).toFixed(1)} a ${Math.abs(adjusted.ci95[0]).toFixed(1)}). ` +
    'Una lista privada para quienes administran una protectora no llega a estas cuentas, y el modelo no lee nada sobre quién publica, así que tampoco puede señalarlas. ' +
    'Observacional: la tabla no puede distinguir un anuncio abandonado de una espera larga, ni saber si volvieron a publicar más tarde.';
}

function renderPilot(p) {
  const cell = v => `<td class="num">${v}</td>`, fresh = p.populations.new_listings, waiting = p.populations.waiting_at_day_30, effect = fresh.design_effect, cover = p.cover_test_check;
  $('#pilot').innerHTML = '<tr><th>Bajada de la tasa de larga espera que se quiere detectar</th><th class="num">Anuncios por grupo, sorteando anuncios</th><th class="num">Anuncios por grupo, sorteando rescatadores enteros</th></tr>' +
    Object.entries(fresh.effects).map(([size, e]) => `<tr><td>${size} puntos: de ${pc1(e.from_pct)} a ${pc1(e.to_pct)}</td>${cell(whole(e.listing_level.per_arm))}` +
      `${cell(`${whole(e.rescuer_level.per_arm_simulated_design_effect)} a ${whole(e.rescuer_level.per_arm)}`)}</tr>`).join('');
  const sizes = population => Object.values(population.effects).map(e => whole(e.listing_level.per_arm));
  const list = values => `${values.slice(0, -1).join(', ')} o ${values.at(-1)}`;
  $('#pilot-note').textContent = `La prueba que PetFinder.my podría hacer: tamaños para una prueba con dos grupos con una potencia del ${Math.round(100 * p.power)}% y un nivel bilateral del ${Math.round(100 * p.alpha_two_sided)}%. ` +
    `Sorteando anuncios, una bajada de la tasa de larga espera del ${pc1(fresh.base_rate_pct)} en ${list(p.effects_points)} puntos necesita ${list(sizes(fresh))} anuncios por grupo. ` +
    `Los resultados dentro de un mismo rescatador se parecen entre sí (correlación intraclase de ${fresh.icc_by_rescuer.value.toFixed(3)}; un anuncio típico está en una cuenta de ${Math.round(fresh.cluster_size.seen_by_a_random_listing)}), ` +
    `así que sortear rescatadores enteros multiplica esos tamaños por entre unas ${Math.round(effect.simulated)} veces (repitiendo el sorteo sobre la tabla) y ${Math.round(effect.formula)} (fórmula). ` +
    `Para los animales que siguen esperando el día 30, una subida en los mismos puntos del ${pc1(waiting.base_rate_pct)} que se adopta antes del día 90 necesita ${list(sizes(waiting))} por grupo. ` +
    `La prueba de la portada de más arriba (de ${cover.from_pct.toFixed(1)}% a ${cover.to_pct.toFixed(1)}%) necesita ${whole(cover.listing_level_per_arm)} por mitad solo si se sortean anuncios. ` +
    'Los efectos son datos de partida, no resultados. La tabla no tiene fechas, así que no se puede calcular el número de semanas; falta el volumen mensual de la plataforma.';
}

/**
 * Finishes a filled table: a caption (the name of its scroll region), a scope on every header cell, and on every
 * cell the name of its column, which the stacked phone layout shows before the value.
 */
function finishTable(table) {
  const columns = [...table.rows[0].cells].map(th => th.textContent);
  table.insertAdjacentHTML('afterbegin', `<caption class="sr">${esc(table.closest('.scroll').getAttribute('aria-label').replace(/, (tabla|table)$/, ''))}</caption>`);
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
    $(`#${name}-note`).textContent = 'No se pudo cargar esta comprobación. Recarga la página para verla.';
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
  $('#cover-check-note').insertAdjacentHTML('afterend', '<div class="scroll" tabindex="0" role="region" aria-label="El puesto de portada con la puntuación ajustada con cada puesto, tabla">' +
    '<table id="cover-slot" class="cards"></table></div><p class="note" id="cover-slot-note"></p>');
  fetch('../model/cover_slot.json')
    .then(response => response.ok ? response.json() : Promise.reject(new Error(`../model/cover_slot.json: HTTP ${response.status}`)))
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
  Object.assign(button, {type: 'button', className: 'link more-note', textContent: 'Ver la nota completa', hidden: true});
  button.setAttribute('aria-expanded', 'false');
  button.setAttribute('aria-controls', note.id);
  note.after(button);
  button.addEventListener('click', () => {
    const open = !note.classList.toggle('clamp');
    button.setAttribute('aria-expanded', open);
    button.textContent = open ? 'Ver menos de la nota' : 'Ver la nota completa';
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
