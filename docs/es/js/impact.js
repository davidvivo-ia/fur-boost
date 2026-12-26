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
const CROSS_VALIDATED = 'con validación cruzada';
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
  const x = v => `${v.toFixed(2)}×`, range = m => `de ${x(m.ci95[0])} a ${x(m.ci95[1])}`;
  const cv = h.cross_validated.reach20_x, lock = h.locked.reach20_x, first = h.published_check.model_meta_json.reach20_x;
  evidence = {
    locked: {lift: lock.value, name: 'Prudente', tag: 'con rescatadores que nunca vio'},
    cv: {lift: impact.within_shelter_lift_20, name: 'Validación cruzada', tag: CROSS_VALIDATED},   // the stored curve itself, so its scale is exactly 1
  };
  $('#imp').insertAdjacentHTML('beforeend', `<label>Evidencia <select name="v">${Object.entries(evidence).map(([key, e]) =>
    `<option value="${key}"${key === 'cv' ? ' selected' : ''}>${e.name} (${x(e.lift)})</option>`).join('')}</select></label>`);
  evidence.note = `Dos pruebas de la ganancia con un presupuesto del 20%. Prudente: ${x(lock.value)} (intervalo del 95%, ${range(lock)}) con rescatadores que el modelo nunca vio. ` +
    `Validación cruzada: ${x(cv.value)} (${range(cv)}), con las cuentas vinculadas siempre juntas. ` +
    'Con los rescatadores apartados solo se probó el presupuesto del 20%. Con otros presupuestos, la curva de la validación cruzada se escala con la misma proporción. ' +
    `La primera ejecución publicada dio ${x(first)}, con particiones que separaban cuentas vinculadas, sin semilla fija y con el número de anuncios del rescatador entre sus datos; aquí no se ofrece.`;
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
  const columns = ['Quién recibe los impulsos', 'Animales de larga espera alcanzados', 'Adopciones extra', 'Días de protectora ahorrados', 'Coste de cuidados ahorrado'];
  const tableRow = (name, hit) => `<tr>${[name, hit.toFixed(1), (hit * success).toFixed(1), fmt(hit * success * daysSaved), `RM ${fmt(hit * success * daysSaved * dayCost)}`]
    .map((cell, i) => `<td data-label="${columns[i]}"${i ? ' class="num"' : ''}>${cell}</td>`).join('')}</tr>`;

  $('#imp-lead').innerHTML = `<p class="lead-say">En una protectora de ${fmt(animals)} animales, ${plural(boosts, 'impulso')} ${boosts === 1 ? 'elegido' : 'elegidos'} por la clasificación ${boosts === 1 ? 'llega' : 'llegan'} a tantos de los ${longStayers.toFixed(0)} que esperarán 100 días o más:</p>
    <div class="hero-num">${withModel.toFixed(1)} <small>frente a ${atRandom.toFixed(1)} eligiendo al azar</small></div>
    <p class="note"><span class="tag">Simulado</span> una protectora de este tamaño. <span class="tag m">Medido</span> a quién llega la clasificación, con anuncios apartados.</p>`;
  $('#imp-out').innerHTML = `<p>Se espera que unos <b>${longStayers.toFixed(0)}</b> de ${fmt(animals)} animales esperen 100 días o más. Con <b>${boosts}</b> ${boosts === 1 ? 'impulso' : 'impulsos'} (RM ${fmt(spent)} aportados por quienes apadrinan), reciben uno tantos de ellos:</p>
    <p class="note" id="imp-rate">Por qué ${pct(impact.within_base_rate)} y no el ${pct(impact.base_rate)} de Inicio: el ${pct(impact.base_rate)} es la proporción entre todos los anuncios; el ${pct(impact.within_base_rate)} es la proporción dentro de las ${fmt(impact.shelters)} protectoras más grandes de los datos apartados, donde se midió la clasificación.</p>
    <div class="compare" role="img" aria-label="Animales de larga espera alcanzados: ${atRandom.toFixed(1)} eligiendo al azar, ${withModel.toFixed(1)} con la clasificación de Fur Boost, de ${longStayers.toFixed(0)}">${compareRow('Elección al azar', atRandom, 'ctx')}${compareRow('Clasificación de Fur Boost', withModel, '')}</div>
    <p class="note">Animales de larga espera alcanzados. Cada barra representa los ${longStayers.toFixed(0)} animales de larga espera previstos.</p>
    <div class="stats">
      <div class="stat"><b>${(liftAt(budget) * scale).toFixed(2)}×</b><span>más animales de larga espera alcanzados con el mismo dinero</span><small><span class="tag${measured ? ' m">Medido' : '">Escalado'}</span> ${chosen.tag}</small></div>
      <div class="stat"><b>RM ${fmt(spent / (withModel * success))}</b><span>por adopción extra con Fur Boost</span><small>RM ${fmt(spent / (atRandom * success))} eligiendo al azar</small></div>
      <div class="stat"><b>${fmt(withModel * success * daysSaved)}</b><span>días de protectora ahorrados</span><small>${fmt(atRandom * success * daysSaved)} eligiendo al azar</small></div>
    </div>
    <p class="note" id="imp-ev">${evidence.note ?? 'No se pudo cargar la prueba con rescatadores apartados. Esta es la cifra de validación cruzada del modelo en uso, con las cuentas vinculadas siempre juntas.'}</p>
    <details><summary>Ver los números en una tabla</summary><div class="scroll" tabindex="0" role="region" aria-label="Elección al azar frente a la clasificación de Fur Boost, tabla"><table class="cards" id="imp-table"><caption class="sr">Elección al azar frente a la clasificación de Fur Boost</caption><tr>${columns.map((name, i) => `<th scope="col"${i ? ' class="num"' : ''}>${name}</th>`).join('')}</tr>${tableRow('Elección al azar', atRandom)}${tableRow('Clasificación de Fur Boost', withModel)}</table></div></details>`;
  renderGainChart(budget);
  return `${plural(boosts, 'impulso')}: ${withModel.toFixed(1)} animales de larga espera alcanzados con la clasificación, ${atRandom.toFixed(1)} al azar.`;
}

/** The measured curve behind the calculator: long-stayers reached at every budget, against two simpler rules. */
function renderGainChart(budget) {
  const curve = table => Object.keys(table).map(Number).sort((a, b) => a - b).map(b => [100 * table[b][1], 100 * table[b][0]]);
  const model = curve(impact.within), oldest = curve(impact.within_oldest_first);
  const at20 = table => Math.round(100 * table[20][0]);
  lineChart($('#imp-chart'), {
    series: [
      {name: 'Clasificación de Fur Boost', cls: 'c-main', points: model},
      {name: 'Los de más edad primero', cls: 'c-alt', points: oldest},
      {name: 'Elección al azar', cls: 'c-ref', dashed: true, points: model.map(([x]) => [x, x])},
    ],
    x: {label: 'Animales con impulso', max: 50, ticks: [0, 10, 20, 30, 40, 50], format: v => `${Math.round(v)}%`},
    y: {label: 'Proporción de animales de larga espera alcanzados', max: 75, ticks: [0, 25, 50, 75], format: v => `${Math.round(v)}%`},
    marker: 100 * impact.within[budget][1], markerLabel: 'tu presupuesto',
    summary: `Proporción de animales de larga espera alcanzados con presupuestos de hasta el 50% de los animales. Con un presupuesto del 20%: ${at20(impact.within)}% con la clasificación de Fur Boost, ` +
      `${at20(impact.within_oldest_first)}% impulsando primero a los animales de más edad, 20% al azar.`,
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
  const cases = f.cases.map(c => ({name: es(c.name), share: c.share_pct, given: USERS * c.share_pct / 100 * gift, net: fromGifts(c.share_pct / 100), assumed: c.kind === 'assumption'}));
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

  $('#fun-lead').innerHTML = `<p class="lead-say">Por cada ${fmt(USERS)} usuarios al mes, esto es lo que llega cada mes a las protectoras solo con donativos, una vez descontadas las comisiones de pago:</p>
    <div class="hero-num">RM ${fmt(net)} <small>de RM ${fmt(gifts)} donados: el ${share(reaches)} llega a las protectoras</small></div>
    <p class="note"><span class="tag">Simulado</span> Aún no se ha hecho ningún donativo: cada porcentaje de abajo es un supuesto que puedes cambiar. No se cuenta el fondo de una empresa patrocinadora.</p>`;
  $('#fun-out').innerHTML = `<span class="eyebrow">Llega a las protectoras cada mes, solo con donativos</span>
    <div class="hero-num">RM ${fmt(net)}</div>
    <p id="fun-gifts">El <b>${share(reaches)}</b> de lo donado llega a las protectoras: ${donors.toFixed(0)} donativos de RM ${fmt(gift)}, menos la comisión de pago. Solo donativos: esta cifra no incluye ningún fondo de una empresa patrocinadora.</p>
    <p>Con eso se pagan unos <b>${plural(Math.round(boosts), 'impulso')}</b> de RM ${fmt(boostCost)}.</p>
    <p class="note" id="fun-point">${Math.round(net) === overview ? `La misma cifra que en Inicio, RM ${fmt(overview)}: el caso esperado de model/funnel.json, en el que el ${share(f.conversion_pct[1])} dona RM ${fmt(f.mean_gift_rm)} por FPX.`
      : `Este es el valor de la calculadora para estos datos exactos. Inicio muestra RM ${fmt(overview)}: el caso esperado, en el que el ${share(f.conversion_pct[1])} dona RM ${fmt(f.mean_gift_rm)} por FPX.`}</p>
    <table id="fun-sum"><caption class="sr">De dónde sale la cifra mensual</caption><tr><td>Donativos (${donors.toFixed(0)} donantes × RM ${fmt(gift)})</td><td class="num">RM ${fmt(gifts)}</td></tr>
    <tr><td>Comisiones de pago (${es(rail.label)})</td><td class="num">− RM ${fmt(fees)}</td></tr>
    <tr class="total"><td>Llega a las protectoras cada mes, solo con donativos</td><td class="num">RM ${fmt(net)}</td></tr></table>
    <span class="eyebrow">Si dona menos o más gente</span>
    <div class="stats" id="fun-cases" role="group" aria-label="Caso bajo, esperado y alto">${cases.map(c =>
      `<div class="stat"><span class="eyebrow">${c.name}: dona el ${share(c.share)}</span><b>RM ${fmt(c.net)}</b><span>llega a las protectoras, solo con donativos</span><small>${c.assumed ? 'Supuesto, sin fuente' : 'Referencia publicada'}: RM ${fmt(c.given)} donados</small></div>`).join('')}</div>
    <p class="note">Los tres porcentajes son los casos de model/funnel.json, cada uno con tu donativo y tu comisión. El esperado y el alto son la proporción de visitantes de una web que donan según el estudio M+R Benchmarks 2026: ${share(f.conversion_pct[1])} en bienestar animal, ${share(f.conversion_pct[2])} en todos los sectores. El bajo es un supuesto nuestro. Ninguna prueba piloto ha medido esta proporción en una web de anuncios de mascotas.</p>
    <div class="range" role="img" aria-label="Del caso bajo al alto: de RM ${low} a RM ${high}, esperado RM ${expected}. Con tus datos: RM ${fmt(net)}."><i style="left:${at(low)}%;width:${at(high) - at(low)}%"></i><i class="mid" style="left:${at(expected)}%"></i><b style="left:${at(net)}%"></b></div>
    <p class="range-key"><span class="band">Del caso bajo al alto: de RM ${low} a RM ${high}</span><span class="mid">Esperado: RM ${expected}</span><span class="yours">Con tus datos: RM ${fmt(net)}</span></p>
    <p class="note">La franja va del caso bajo al alto con un donativo medio de RM ${fmt(f.mean_gift_rm)} por esta vía de pago. Un mes no es igual al siguiente: en ${fmt(f.months_simulated)} meses simulados del caso esperado por FPX, nueve de cada diez quedan entre RM ${fmt(f.cases[1].simulated_month_rm.p5)} y RM ${fmt(f.cases[1].simulated_month_rm.p95)}.</p>
    <p class="note" id="fun-rail">${railName === 'covered'
      ? `<b>Cada ringgit de un donativo llega al animal.</b> <span class="tag">Supuesto</span> Ninguna marca lo ha aceptado. Cubrir las comisiones de estos ${donors.toFixed(0)} donativos le costaría a la marca unos RM ${fmt(feeOf(rails.fpx, gifts, donors))} al mes por FPX o ${rm2(feeOf(rails.qr, gifts, donors))} por QR. En un experimento de campo con 40,000 cartas, decir a los donantes que los costes ya estaban pagados subió la proporción de quienes donaron del 3.4% al 8.6% (Gneezy, Keenan y Gneezy, Science 2014). Esa subida no se cuenta aquí.`
      : `Un donativo de RM ${fmt(gift)} pierde el <b>${lost.toFixed(1)}%</b> con esta comisión de pago. ${railName === 'fpx' ? 'Una comisión fija castiga más a los donativos pequeños: prueba la vía QR.'
        : railName === 'qr' ? `Desde el 1 de enero de 2027 Touch 'n Go cobra el 0.5% y lo devuelve entero a un comercio que cobre RM ${fmt(rail.rebate_under_rm_per_month)} o menos al mes, así que una protectora pequeña se quedaría con cada ringgit.`
          : 'La tarjeta es la vía más cara, y la que necesita un compromiso que se cobra más tarde.'}`}</p>
    <p class="note" id="fun-pledge"><b>Compromisos.</b> Un compromiso que se cobra después de la adopción no puede ir por FPX: quien paga tiene que aprobar cada pago FPX en su banco. Hace falta una tarjeta guardada o un mandato electrónico FPX, o un enlace de recordatorio que la persona paga en ese momento. Con tarjeta (3% + RM 1), y si falla el ${share(p.failed_charge_pct)} de los cobros posteriores <span class="tag">Supuesto</span>, de un compromiso de RM ${fmt(p.pledge_rm)} llegan unos ${rm2(p.expected_to_arrive_rm)} (${share(p.share_of_pledge_arriving_pct)}).</p>
    <span class="eyebrow">Costes que no son una comisión de pago</span>
    <table id="fun-costs"><caption class="sr">Costes que no son una comisión de pago, por cada ${fmt(USERS)} usuarios al mes</caption>
    <tr><td>Devoluciones: el ${share(f.leakage.refund_pct)} de los donativos se devuelve y la comisión no se recupera <span class="tag">Supuesto</span></td><td class="num">− ${rm2(refunds)}</td></tr>
    <tr><td>Tiempo de la protectora para confirmar ${fmt(USERS * questRate)} acciones de Paw Quest, a ${fmt(lab.minutes_per_confirmation)} min cada una <span class="tag">Supuesto</span></td><td class="num">${moderation.toFixed(1)} h</td></tr>
    <tr><td>Responder a donantes: una pregunta por cada ${fmt(1 / lab.support_queries_per_gift)} donativos, a ${fmt(lab.minutes_per_query)} min cada una <span class="tag">Supuesto</span></td><td class="num">${support.toFixed(1)} h</td></tr>
    <tr><td>Esas ${hours.toFixed(1)} horas, si se pagaran a RM ${fmt(lab.rm_per_hour_if_paid)} la hora <span class="tag">Supuesto</span>. Hoy son tiempo no pagado de la protectora</td><td class="num">${rm2(paid)}</td></tr>
    <tr><td>Alojamiento e inferencia de IA: archivos estáticos, el modelo funciona en el navegador. Hasta unos ${fmt(host.ceiling_users_rounded)} usuarios al mes (ver más abajo)</td><td class="num">RM 0</td></tr></table>
    <p class="note">Confirmar una acción de cada ${lab.sampled_one_in} en vez de todas reduciría el tiempo a ${sampled.toFixed(1)} horas. Tras las devoluciones, el ${share(gifts ? 100 * (net - refunds) / gifts : 0)} de lo donado llega a las protectoras.</p>
    <span class="eyebrow">Economía por unidad</span>
    <div class="stats" id="fun-unit" role="group" aria-label="Economía por unidad">
      <div class="stat"><b>${boosts.toFixed(1)}</b><span>impulsos de RM ${fmt(boostCost)} por cada ${fmt(USERS)} usuarios al mes</span><small>solo con donativos</small></div>
      <div class="stat"><b>${rm2(perBoostFee)}</b><span>coste por impulso: las comisiones de pago de los ${rm2(boostCost + perBoostFee)} en donativos que requiere un impulso</span><small>${boosts > 0 ? `${rm2(perBoostFee + paid / boosts)} si las horas se pagaran` : 'no se paga ningún impulso'}</small></div>
      <div class="stat"><b>${breakEven ? fmt(breakEven) : 'Nunca'}</b><span>usuarios al mes para cubrir RM ${fmt(upkeep)} de mantenimiento mensual</span><small><span class="tag">Supuesto</span> el mantenimiento; nadie lo ha presupuestado</small></div>
    </div>
    <p class="note" id="fun-even">Punto de equilibrio: el alojamiento cuesta RM 0, así que lo que hay que recuperar es el mantenimiento fijo. Si mantener el modelo y la web en marcha cuesta RM ${fmt(upkeep)} al mes, las protectoras reciben más que eso cuando ${breakEven ? `unas ${fmt(breakEven)} personas usan` : 'nadie usa'} la web cada mes con estos datos.</p>
    <p class="note" id="fun-pool"><b>No se cuenta: el fondo de una empresa patrocinadora.</b> <span class="tag">Hipotético</span> Si una empresa pagara RM ${fmt(match)} por cada acción verificada de Paw Quest, aquí sumaría RM ${fmt(matched)} al mes. Ninguna empresa ha firmado. El fondo tiene un tope de RM ${fmt(pool.cap_rm_per_month)} al mes para toda la web. Con 100,000 usuarios equivale a RM ${fmt(pool.per_1000_users_at_100k_rm)} por cada 1,000 usuarios. Sin el tope, la empresa debería RM ${fmt(pool.sponsor_cost_uncapped_rm['100000'])} al mes.</p>
    <details id="fun-sources"><summary>Supuestos y fuentes</summary><div class="scroll" tabindex="0" role="region" aria-label="Supuestos y fuentes, tabla"><table class="cards"><caption class="sr">Cada porcentaje o precio del modelo de costes, con su fuente y el día en que se consultó</caption>
      <tr>${SOURCE_COLUMNS.map(name => `<th scope="col">${name}</th>`).join('')}</tr>
      ${f.assumptions.map(a => `<tr>${[es(a.what), es(a.value), KINDS[a.kind], es(a.source), a.read ? esDate(a.read) : 'No consultado en ningún sitio'].map((cell, i) => `<td data-label="${SOURCE_COLUMNS[i]}">${cell}</td>`).join('')}</tr>`).join('')}</table></div>
      <p class="note">${f.assumptions.filter(a => a.kind === 'assumption').length} de estos ${f.assumptions.length} datos son supuestos sin ninguna medición detrás. Todo lo calcula train/funnel.py (semilla ${f.seed}) y se guarda en model/funnel.json.</p></details>`;
  return `RM ${fmt(net)} llegan a las protectoras cada mes solo con donativos, unos ${plural(Math.round(boosts), 'impulso')}.`;
}

const SOURCE_COLUMNS = ['Dato', 'Valor', 'Qué es', 'Fuente', 'Consultado el'];
const KINDS = {source: 'Cifra publicada', measured: 'Medido aquí', assumption: 'Supuesto'};

/**
 * Spanish for the label text that arrives in English from model/funnel.json and model/impact.json (shared with the English
 * site): case names, payment rails, the rows of "Assumptions and sources" and the rules of the replay. Falls back to the original.
 */
const ES = {
  'Low': 'Bajo', 'Expected': 'Esperado', 'High': 'Alto',
  'FPX online banking, RM 1 per gift': 'Banca en línea FPX, RM 1 por donativo',
  "DuitNow QR / Touch 'n Go, 0.5% of the gift": "DuitNow QR / Touch 'n Go, 0.5% del donativo",
  'A partner brand pays the fees': 'Una marca colaboradora paga las comisiones',
  'Card, 3% + RM 1 per gift': 'Tarjeta, 3% + RM 1 por donativo',
  'Fur Boost ranking': 'Clasificación de Fur Boost', 'Oldest animals first': 'Los de más edad primero', 'Fewest photos first': 'Los de menos fotos primero',
  'Most photos first': 'Los de más fotos primero', 'Random choice': 'Elección al azar',
  'Share who give, low case': 'Proporción que dona, caso bajo', 'Share who give, expected case': 'Proporción que dona, caso esperado', 'Share who give, high case': 'Proporción que dona, caso alto',
  'Our own low case: no pilot has measured giving on a pet-listing site': 'Nuestro propio caso bajo: ninguna prueba piloto ha medido las donaciones en una web de anuncios de mascotas',
  'M+R Benchmarks 2026, share of website visitors who donate, Wildlife/Animal Welfare (mrbenchmarks.com). Those are visitors of US charity sites; that it transfers to a pet-listing site in Malaysia is an assumption':
    'M+R Benchmarks 2026, proporción de visitantes de una web que donan, Wildlife/Animal Welfare (mrbenchmarks.com). Son visitantes de webs de ONG de Estados Unidos; que valga para una web de anuncios de mascotas en Malasia es un supuesto',
  'M+R Benchmarks 2026, share of website visitors who donate, all sectors (mrbenchmarks.com)': 'M+R Benchmarks 2026, proporción de visitantes de una web que donan, todos los sectores (mrbenchmarks.com)',
  'Mean gift': 'Donativo medio',
  'The three buttons RM 10 / 20 / 50, pressed 45 / 40 / 15% of the time': 'Los tres botones RM 10 / 20 / 50, pulsados el 45 / 40 / 15% de las veces',
  'Fee, FPX': 'Comisión, FPX', 'RM 1 per gift': 'RM 1 por donativo',
  'toyyibPay pricing: RM 1.00 per transaction (B2C) (toyyibpay.com)': 'Tarifas de toyyibPay: RM 1.00 por transacción (B2C) (toyyibpay.com)',
  "Fee, DuitNow QR / Touch 'n Go": "Comisión, DuitNow QR / Touch 'n Go", '0.5% of the gift': '0.5% del donativo',
  "Touch 'n Go eWallet merchant rate for QR payments from 1 Jan 2027: 0.5%, rebated in full for a merchant taking RM 4,000 or less a month (lowyat.net). toyyibPay lists DuitNow QR through its gateway at 1.00% or RM 1.00 (toyyibpay.com)":
    "Tarifa de Touch 'n Go eWallet para comercios en pagos QR desde el 1 de enero de 2027: 0.5%, devuelto entero a un comercio que cobre RM 4,000 o menos al mes (lowyat.net). toyyibPay ofrece DuitNow QR por su pasarela al 1.00% o RM 1.00 (toyyibpay.com)",
  'Fee, card': 'Comisión, tarjeta', '3% + RM 1 per gift': '3% + RM 1 por donativo',
  'Stripe Malaysia pricing: 3% + MYR 1.00 per successful card charge (stripe.com/en-my/pricing)': 'Tarifas de Stripe Malaysia: 3% + MYR 1.00 por cada cobro con tarjeta realizado (stripe.com/en-my/pricing)',
  'A pledge charged later cannot run on FPX': 'Un compromiso que se cobra más tarde no puede ir por FPX', 'card on file or e-mandate': 'tarjeta guardada o mandato electrónico',
  'FPX needs the payer to authorise each payment at their bank, so a charge made later needs a card on file or an FPX e-mandate (xendit.co)':
    'FPX exige que quien paga autorice cada pago en su banco, así que un cobro posterior necesita una tarjeta guardada o un mandato electrónico FPX (xendit.co)',
  'Later charges that fail': 'Cobros posteriores que fallan', 'No source': 'Sin fuente',
  'Gifts refunded': 'Donativos devueltos', '1%, fee not returned': '1%, la comisión no se recupera',
  'Users with one verified Paw Quest action a month': 'Usuarios con una acción verificada de Paw Quest al mes',
  'Shelter time to confirm one action': 'Tiempo de la protectora para confirmar una acción', '1 minute': '1 minuto',
  'Donor questions': 'Preguntas de donantes', '1 for every 20 gifts, 5 minutes each': '1 por cada 20 donativos, a 5 minutos cada una',
  'An hour of labour, if it were paid': 'Una hora de trabajo, si se pagara',
  'Price of one boost': 'Precio de un impulso', 'The default of the calculator above; no shelter has set it': 'El valor por defecto de la calculadora de arriba; ninguna protectora lo ha fijado',
  'Fixed upkeep a month, for the break-even example': 'Mantenimiento fijo al mes, para el ejemplo del punto de equilibrio',
  'Sponsor matching pool': 'Fondo de una empresa patrocinadora', 'RM 2 per verified action, capped at RM 300 a month': 'RM 2 por acción verificada, con un tope de RM 300 al mes',
  'Hypothetical: no sponsor has signed. In no total': 'Hipotético: ninguna empresa ha firmado. No entra en ningún total',
  'Data served per user': 'Datos servidos por usuario', '0.36 MB, plus 26.3 MB with photos': '0.36 MB, más 26.3 MB con fotos',
  'Measured on a local copy of this site, text files compressed': 'Medido en una copia local de esta web, con los archivos de texto comprimidos',
  'Users who open the photo picker': 'Usuarios que abren el selector de fotos',
  'GitHub Pages limit': 'Límite de GitHub Pages', '100 GB a month (soft); not for sites handling transactions': '100 GB al mes (orientativo); no es para webs que gestionan transacciones',
  'GitHub Pages limits (docs.github.com)': 'GitHub Pages limits (docs.github.com)',
  'Cloudflare Pages, free plan': 'Cloudflare Pages, plan gratuito', 'files up to 25 MiB': 'archivos de hasta 25 MiB',
  'Cloudflare Pages limits (developers.cloudflare.com). Unmetered bandwidth: a third-party summary only (temps.sh)': 'Cloudflare Pages limits (developers.cloudflare.com). Ancho de banda sin medir: solo según un resumen de terceros (temps.sh)',
  'A paid CDN past the free limits': 'Una CDN de pago pasados los límites gratuitos', 'RM 0.40 per GB': 'RM 0.40 por GB', 'No source: not a quote': 'Sin fuente: no es un presupuesto',
};
const es = text => ES[text] ?? text;
const MONTHS = {Jan: 'ene', Feb: 'feb', Mar: 'mar', Apr: 'abr', May: 'may', Jun: 'jun', Jul: 'jul', Aug: 'ago', Sep: 'sep', Oct: 'oct', Nov: 'nov', Dec: 'dic'};
/** "24 Dec 2026" -> "24 dic 2026" */
const esDate = text => String(text).replace(/\b([A-Z][a-z]{2})\b/g, (whole, month) => MONTHS[month] ?? whole);

/** The payment select and the giving slider follow model/funnel.json: a card rail is added and the slider opens on the expected case. */
function setFundsDefaults() {
  const form = $('#fun'), rails = railsOf(funnel);
  form.r.innerHTML = Object.entries(rails).map(([key, rail]) => `<option value="${key}">${es(rail.label)}</option>`).join('');
  const slider = form.c, [, expected] = funnel.conversion_pct;
  slider.setAttribute('value', expected);   // the attribute too, so Reset comes back to the expected case
  slider.value = expected;
}

/**
 * A dated note: the data the site serves at three audience sizes, against the free hosts' published limits. The sizes
 * were measured and the limits read on the day stored in model/funnel.json; nothing here is a quote for a paid plan.
 */
function renderHosting() {
  const h = funnel.hosting, limit = h.pages_soft_limit_gb, read = esDate(h.read);
  const columns = ['Usuarios al mes', 'Datos servidos al mes', 'GitHub Pages, gratis', 'Cloudflare Pages, plan gratuito'];
  const pages = gb => (gb <= limit ? `RM 0: el ${Math.round(100 * gb / limit)}% de su límite orientativo` : gb < 10 * limit ? `${Math.round(gb / limit)} veces su límite orientativo` : 'No es viable');
  const rows = h.scales.map(({users, gb_per_month: gb}) => [fmt(users), `${gb < 10 ? gb.toFixed(1) : fmt(gb)} GB`, pages(gb), 'RM 0 según sus límites publicados']);
  $('#fun-out').insertAdjacentHTML('afterend', `<h3 class="section" id="host-title">Lo que cuesta el alojamiento a medida que crece el público</h3>
    <div class="card" id="host"><div class="scroll" tabindex="0" role="region" aria-labelledby="host-title"><table class="cards"><caption class="sr">Datos servidos al mes con tres tamaños de público, frente a dos alojamientos gratuitos</caption>
      <tr>${columns.map((name, i) => `<th scope="col"${i === 1 ? ' class="num"' : ''}>${name}</th>`).join('')}</tr>
      ${rows.map(row => `<tr>${row.map((cell, i) => `<td data-label="${columns[i]}"${i === 1 ? ' class="num"' : ''}>${cell}</td>`).join('')}</tr>`).join('')}</table></div>
    <p class="note">Nota con fecha, ${read}. Una primera visita descarga ${h.shell_mb} MB comprimidos, y el modelo de fotos añade ${h.photo_mb} MB para quien lo usa; las dos cifras están medidas en una copia local de esta web. <span class="tag">Supuesto</span> cada usuario del mes es una primera visita, y uno de cada diez abre el selector de fotos.</p>
    <p class="note" id="host-ceiling">El alojamiento cuesta RM 0 hasta unos ${fmt(h.ceiling_users_rounded)} usuarios al mes: GitHub Pages tiene un límite orientativo de ${limit} GB al mes (docs.github.com, GitHub Pages limits). El techo es de ${fmt(Math.floor(h.ceiling_users_no_photos / 1000) * 1000)} si nadie usa fotos y de ${fmt(Math.floor(h.ceiling_users_all_photos / 100) * 100)} si las usa todo el mundo.</p>
    <p class="note" id="host-pay">GitHub Pages no está pensado para transacciones comerciales, así que en esta página no se hace ningún pago. Un donativo real se paga en el proveedor de pagos y lo registra la plataforma; esta página es una demo y no cobra nada.</p>
    <p class="note">Pasado el techo, Cloudflare Pages admite archivos de hasta 25 MiB en su plan gratuito (developers.cloudflare.com, Pages limits); el modelo de fotos cabe. Que no mida el ancho de banda sale de un resumen de terceros, no de la página de Cloudflare. En una CDN de pago a RM ${h.cdn_rm_per_gb_assumed.toFixed(2)} por GB <span class="tag">Supuesto</span>, que no es un presupuesto, 100,000 usuarios costarían unos RM ${fmt(h.scales[1].paid_cdn_assumed_rm)} al mes y 1,000,000 unos RM ${fmt(h.scales[2].paid_cdn_assumed_rm)}. Todas las fuentes se consultaron el ${read}.</p></div>`);
}

/** A replay on held-out data: one animal in five gets a boost in every shelter, chosen by five different rules. */
function renderAllocation() {
  const rules = Object.entries(impact.allocation), top = Math.max(...rules.map(([, share]) => share));
  $('#alloc').setAttribute('role', 'img');
  $('#alloc').setAttribute('aria-label', rules.map(([name, share]) => `${es(name)}: RM ${Math.round(1000 * share)}`).join(', '));
  $('#alloc').innerHTML = rules.map(([name, share], i) =>
    `<div class="row"><span>${es(name)}</span><div class="meter${i ? ' ctx' : ''}"><i style="width:${share / top * 100}%"></i></div><span class="val">RM ${Math.round(1000 * share)}</span></div>`).join('');
  const [[, model], , , , [, random]] = rules;
  $('#alloc-note').textContent = `Repetido con ${fmt(impact.pets)} anuncios apartados de ${fmt(impact.shelters)} protectoras (validación cruzada, modelo en uso): cada protectora impulsa a uno de cada cinco animales. ` +
    `De cada RM 1,000, RM ${Math.round(1000 * model)} llegan a un animal que de verdad esperó más de 100 días cuando elige la clasificación, frente a RM ${Math.round(1000 * random)} al azar. ` +
    'El resto no se pierde: ayuda a un animal que habría encontrado hogar de todos modos.';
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
  $('#imp-n').textContent = `${fmt(impact.shelters)} protectoras, ${fmt(impact.pets)} animales`;
  $('#imp').insertAdjacentHTML('beforebegin', '<div id="imp-lead" class="card calc-lead"></div>');
  $('#fun').insertAdjacentHTML('beforebegin', '<div id="fun-lead" class="card calc-lead"></div>');
  $('#imp-np').textContent = `Sin fotos, el presupuesto del 20% sigue llegando a ${impact.within_shelter_lift_20_no_photo.toFixed(2)}× más que la elección al azar (validación cruzada).`;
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
