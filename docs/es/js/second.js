/**
 * Second Look: a Paw Quest mission where a volunteer goes through the photos of a long-stayer and says which one should lead.
 *
 * Why this mission: when the cover, the second and the third photo of the same animal are scored at once, the cover's score
 * predicts the wait better than the second photo's (3.9 points, se 1.3), and the second no better than the third
 * (notebook/fur-boost-cover-swap.ipynb). Only about one listing in three leads with the animal's best-scoring photo. So the
 * cheapest useful action is not a new photo but a better choice among the ones the listing already has.
 *
 * The photos are checked on the device by the same network as the photo picker, with three tests a script cannot pass by
 * clicking: at least two of them can be judged (photographs, not too dark, blurry or small), most of them clearly show the
 * animal's species (a photo the network cannot place does not count as one), and they are different pictures that were not
 * handed in before on this device. One hand-in a day counts for each animal. The device cannot tell whether it is the
 * right animal, so the paws still wait for the shelter, like every other action.
 *
 * The card opens on the animal most at risk, which is often a dog. Until the volunteer chooses an animal, that is only a
 * proposal: photos that clearly show the other species are handed in for the animal of that species most at risk, and the
 * result says so. An animal the volunteer chose is never changed.
 *
 * The demo animals are made up, so there are no listing photos to show: the volunteer asks the shelter for them or takes new ones.
 */
import {$, $$, ageText, esc, icon, store} from './dom.js';
import {resetControl} from './reset.js';
import {portrait} from './portrait.js';
import {coverAdvice, coverStanding, failureText, isPhotoFile, photoModelNote, progressView, releasePhotos, scorePhotos, samePicture, stopUnwantedDownload, swapSource} from './photo.js';
import {addChecked, capReached, checkedToday, clearChecked, setQuestPets, CAP_TEXT, STORAGE_TEXT} from './quest.js';

const PAWS = 40;
const KEPT = 12;            // embeddings of handed-in photos remembered on this device
const OFFERED = 4;          // animals a volunteer can choose between
const MAX_PHOTOS = 6;

let swap, pet = null, offered = [];
let picked = false;         // the volunteer chose the animal on the card; false while it is only the one proposed
let runs = 0;               // only the latest hand-in renders
let shown = [];             // the photos whose thumbnails are on the card

/** A remembered photo embedding: a list of numbers. */
const isEmbedding = value => Array.isArray(value) && value.length > 0 && value.every(Number.isFinite);

/**
 * The animals most at risk among those still waiting whose listing has at least two photos to choose from; the first is
 * proposed, and again whenever the animal on the card has gone home.
 * @param {object[]} waiting the animals still in the shelter
 */
export function setSecondLookPets(waiting) {
  const eligible = waiting.filter(p => p.photos >= 2).sort((a, b) => b.risk - a.risk);
  // Two dogs and two cats, so a volunteer who can only reach one kind of animal still has a mission.
  offered = [1, 2].flatMap(type => eligible.filter(p => p.Type === type).slice(0, OFFERED / 2)).sort((a, b) => b.risk - a.risk);
  const picks = $$('[data-second]', $('#second')).map(button => button.textContent).join();
  const changed = !offered.includes(pet) || picks !== offered.map(pickLabel).join();
  if (!offered.includes(pet)) { pet = offered[0] ?? null; picked = false; }
  if (changed || !$('#second').innerHTML) render();   // an unchanged card keeps the result it is showing
  setQuestPets([...waiting].sort((a, b) => b.risk - a.risk).slice(0, OFFERED));   // the other missions are for the animals most at risk
}

const speciesOf = p => p.Type === 1 ? 'dog' : 'cat';
/** The words of this screen for the species keys ('dog', 'cat') that the photo model and the code compare. */
const WORD = {dog: 'perro', cat: 'gato'};
const pickLabel = p => `${p.name} · ${WORD[speciesOf(p)]}`;

/**
 * Draws the card. `photos` are the scored photos whose thumbnails `result` shows; the ones it replaces are freed.
 * The card is rebuilt, so keyboard focus that was inside it is put back (on the chosen animal's chip, or on the file field),
 * and the result is repeated in a status node that outlives the rebuild, because a screen reader says nothing about a
 * region that arrives already filled.
 */
function render(result = '', photos = []) {
  if (!swap) return;
  const card = $('#second'), held = card.contains(document.activeElement) && (document.activeElement.matches('[data-second]') ? '[data-second].on' : '#second-in');
  card.innerHTML = pet ? mission(result)
    : `<h3>Second Look</h3><p class="empty">Ningún animal que siga esperando tiene dos fotos entre las que elegir, así que esta semana no hay misión de fotos. Para recuperar los animales de la demo: ${resetControl()}.</p>`;
  releasePhotos(shown);
  shown = photos;
  // What was checked and what follows, without the tests that were skipped.
  $('#second-live').textContent = result ? $$('li:not(.skip), p', $('#second-out')).map(node => node.textContent.replace(/\s+/g, ' ').trim()).join('. ') : '';
  if (held) $(held, card)?.focus();
  if (!pet) return;
  photoModelNote().then(text => { const note = $('#second-size'); if (note) note.textContent = text; });
  $('#second-in').addEventListener('change', e => check([...e.target.files]));
  for (const button of $$('[data-second]', $('#second'))) button.onclick = () => { pet = offered[+button.dataset.second]; picked = true; runs++; render(); };
}

function mission(result) {
  const measured = swap.long_stay_score, name = esc(pet.name);
  return `<div class="second-head">${portrait(pet, 'banner')}
    <div><span class="eyebrow">Tarea de la semana · +${PAWS} huellas</span><h3>Second Look: elige la foto de portada de ${name}</h3>
    <p>${name} es un ${WORD[speciesOf(pet)]} de ${ageText(pet.Age)} con un <b>${Math.round(pet.risk * 100)}%</b> de probabilidad de esperar más de 100 días, y su anuncio tiene ${pet.photos} fotos.
    En los anuncios reales, la puntuación de la portada predice la espera mejor que la de la segunda foto, y solo el ${Math.round(100 * measured.cover_is_own_best_share)}% lleva primero la foto del animal con mejor puntuación.</p>
    <div class="second-pick" role="group" aria-label="Animales con más riesgo que tienen fotos entre las que elegir">${offered.map((p, i) =>
      `<button class="ghost${p === pet ? ' on' : ''}" data-second="${i}" aria-pressed="${p === pet}">${esc(pickLabel(p))}</button>`).join('')}</div></div></div>
    <p class="second-source">Pide a la protectora sus otras fotos de ${name}, o haz fotos nuevas cuando vayas. Esta demo no puede enseñar las fotos del anuncio, porque sus animales son inventados.</p>
    <p class="q-cap" id="second-cap" ${capReached() ? '' : 'hidden'}>${icon('alert')} ${CAP_TEXT} Las fotos que añadas ahora se comprueban y se ordenan igual, pero hoy no dan huellas.</p>
    <label class="drop" for="second-in"><input type="file" id="second-in" accept="image/*" multiple><b>${icon('camera')} Añade las fotos de ${name}, con la portada actual primero</b><span>De 2 a ${MAX_PHOTOS} fotos. Se comprueban en este dispositivo y no se suben nunca. De cada una se guarda en este navegador una huella numérica para detectar repeticiones; «Reiniciar la demo» la borra.</span></label>
    <p class="note second-tip" id="second-size"></p>
    <p class="note second-tip">Una foto nueva también cuenta. Sirve cualquier móvil y cualquier fondo: en una prueba con 680 personas, el fondo de la foto de un perro de protectora no cambió quién hacía clic (Lamb y otros, PLOS ONE 2021); lo que cuenta es el animal, de cerca y bien iluminado.</p>
    <div id="second-out">${result}</div>`;
}

const RANK = {
  lead: 'Pon esta primero.',
  unjudged: 'No se ha podido valorar',
  close: 'Casi tan buena portada como la primera.',
  weaker: 'Peor portada que la primera.',
  'much weaker': 'Mucho peor portada que la primera.',
};

/** Every photo of a hand-in from the best cover down, with a word on each, so the volunteer sees why one leads. */
function ranking(photos, lead, current) {
  const order = [...photos].sort((a, b) => (a.warnings.length > 0) - (b.warnings.length > 0) || a.risk - b.risk);
  return `<div class="second-rank"><span class="eyebrow">Cómo quedan tus fotos como portada</span><ol>${order.map(p => {
    const standing = coverStanding(p, lead);
    return `<li><img src="${p.image.src}" alt=""><span><b>${esc(p.name)}</b>${p === current ? ' · portada actual' : ''}<br>${RANK[standing]}${standing === 'unjudged' ? `: ${p.warnings.map(esc).join('; ')}.` : ''}</span></li>`;
  }).join('')}</ol></div>`;
}

async function check(all) {
  const files = all.filter(isPhotoFile).slice(0, MAX_PHOTOS);
  if (!all.length) return;
  if (!files.length) return render('<p>No cuenta: ninguno de estos archivos es una foto. Añade fotos JPEG o PNG.</p>');
  if (checkedToday(pet.name)) {
    clearChecked();
    return render(`<p>No cuenta: hoy ya se ha entregado desde este dispositivo una portada para ${esc(pet.name)}, y por cada animal cuenta una al día. Elige otro animal, o vuelve mañana.</p>`);
  }
  // The animal is fixed before the wait: a result for an animal the volunteer has left, or for an older selection, is dropped.
  const token = ++runs, unread = [], wanted = () => token === runs && pet === target;
  let target = pet;
  let box, view;   // the card can be redrawn while photos are scored (an animal went home): progress follows the box that is on the page
  // Cancel: the hand-in goes stale, a download nobody else waits for stops, and the focus moves to the file field as the button goes.
  const cancel = () => {
    runs++;
    stopUnwantedDownload();
    $('#second-in').focus();
    render('<p>Cancelado: no se ha comprobado ninguna foto y no se ha contado nada.</p>');
  };
  const progress = (text, fraction) => {
    if (!wanted() || !$('#second-out')) return;
    if (box !== $('#second-out')) { box = $('#second-out'); view = progressView(box, $('#second-live'), cancel); }
    view(text, fraction);
  };
  progress('Preparándolo en tu dispositivo');
  let photos;
  try { photos = await scorePhotos(files, {onProgress: progress, onSkip: name => unread.push(name), stale: () => !wanted()}); }
  catch (error) {
    if (!wanted()) return;
    console.warn(error);
    clearChecked();
    render(`<p>${icon('alert')} ${failureText(error)} No se ha contado nada.</p><p><button type="button" class="ghost" id="second-retry">Reintentar</button></p>`);
    $('#second-retry').onclick = () => { $('#second-in').focus(); check(all); };   // the button is about to go: focus moves to the file field
    return;
  }
  if (!wanted()) return releasePhotos(photos);
  const left = unread.length ? `<p class="skipped">${icon('alert')} Este navegador no ha podido abrir ${unread.map(esc).join(', ')}, así que ${unread.length === 1 ? 'se ha dejado' : 'se han dejado'} fuera. Usa JPEG o PNG.</p>` : '';
  if (!photos.length) { clearChecked(); return render(`${left}<p>No cuenta: no se ha podido abrir ninguno de estos archivos.</p>`); }
  const seen = store.list('fbes_second', isEmbedding), judged = photos.filter(p => !p.warnings.length);
  // Different pictures only: a photo that repeats an earlier one in the same batch gives no choice.
  const distinct = judged.filter((p, i) => !judged.slice(0, i).some(q => samePicture(q.embedding, p.embedding)));
  const aside = photos.filter(p => p.warnings.length).map(p => `${esc(p.name)} (${p.warnings.map(esc).join('; ')})`);
  // The species head answers only when it is clear, and a hand-in passes only when most of its photos are clearly the
  // right animal. Photos it cannot place (several animals, people, no head on this device) are not counted here: the
  // shelter, which sees the animal, can still take them in person.
  const count = species => judged.filter(p => p.species === species).length, most = ['dog', 'cat'].find(species => count(species) > judged.length / 2);
  // The proposed animal is of the other species than the photos: the photos decide, as long as the volunteer has not chosen.
  const match = !picked && most && most !== speciesOf(target) && offered.find(p => speciesOf(p) === most && !checkedToday(p.name));
  if (match) pet = target = match;
  const moved = match ? `<p>Parecen fotos de ${WORD[most]}, así que se han comprobado para ${esc(target.name)}, el ${WORD[most]} con más riesgo de esta lista. Si son de otro animal, elígelo arriba y añade las fotos otra vez.</p>` : '';
  const kind = speciesOf(target), other = kind === 'dog' ? 'cat' : 'dog';
  const tests = [
    {good: judged.length >= 2, pass: 'Al menos dos fotos se pueden valorar',
      fail: `Hacen falta al menos dos fotos que se puedan valorar: ${aside.length ? `${aside.join(', ')} ${aside.length === 1 ? 'se ha apartado' : 'se han apartado'}` : 'con una sola foto no hay nada entre lo que elegir'}`},
    {good: count(kind) > judged.length / 2, pass: `Parecen fotos de ${WORD[kind]}`,
      fail: count(other) > judged.length / 2 ? `Parecen fotos de ${WORD[other]}; ${esc(target.name)} es un ${WORD[kind]}`
        : `No hemos podido ver un ${WORD[kind]} en estas fotos; la protectora aún puede aceptarlas en persona`},
    {good: distinct.length >= 2 && !judged.some(p => seen.some(old => samePicture(old, p.embedding))), pass: 'Son imágenes distintas y no se habían entregado antes',
      fail: `Tienen que ser imágenes distintas y no entregadas antes: ${distinct.length < 2 ? 'estas son casi la misma imagen' : 'hay una casi igual a otra ya entregada'}`},
  ];
  const failed = tests.findIndex(test => !test.good);
  const list = `<ul class="second-tests">${tests.map(({good, pass, fail}, i) => failed >= 0 && i > failed ? `<li class="skip">${pass}</li>` :
    `<li class="${good ? 'yes' : 'no'}">${icon(good ? 'check' : 'alert')} ${good ? pass : fail}</li>`).join('')}</ul>`;
  if (failed >= 0) {
    clearChecked();   // an earlier "+40 paws are waiting" no longer describes the last hand-in
    const next = failed === 2 ? 'Entrega fotos distintas.'
      : failed === 1 ? (count(other) > judged.length / 2 ? `Añade fotos de ${esc(target.name)}, o elige el animal al que pertenecen estas fotos.`
        : `Añade fotos en las que se vea a ${esc(target.name)} a solas, de cerca y con buena luz.`)
      : photos.length < 2 ? `Añade al menos una foto más de ${esc(target.name)}: la misión es elegir entre ellas.`
      : 'Añade fotos con la cara visible, buena luz y el animal ocupando el encuadre.';
    return render(`${left}${moved}<div class="second-result"><img src="${photos[0].image.src}" alt="${esc(photos[0].name)}"><div>${list}
      <p>No cuenta. ${next}</p></div></div>`, photos);
  }
  const {lead, current, points, clear} = coverAdvice(photos);
  const credited = addChecked(PAWS, `Second Look: +${PAWS} huellas esperan a que la protectora confirme que es ${esc(target.name)} y ponga la portada.`, target.name, 'portada entregada');
  // Remembered also when the daily limit stopped the paws, so the same photos cannot be handed in again.
  store.set('fbes_second', [...seen, ...judged.map(p => Array.from(p.embedding, v => +v.toFixed(3)))].slice(-KEPT));
  const verdict = !current ? `La portada actual no se puede valorar. Pon primero <b>${esc(lead.name)}</b>.`
    : lead === current ? `La portada actual ya es la foto de ${esc(target.name)} con mejor puntuación. Déjala.`
    : !clear ? `<b>${esc(lead.name)}</b> y la portada actual puntúan casi igual. Cualquiera puede ir primero.`
    : `Pon primero <b>${esc(lead.name)}</b>: va unido a unos <b>${points.toFixed(1)} puntos</b> menos de probabilidad de que ${esc(target.name)} espere 100 días, sin coste.`;
  render(`${left}${moved}<div class="second-result"><img src="${lead.image.src}" alt="${esc(lead.name)}"><div>${list}
    <p>${verdict} ${credited ? 'Enviado a la protectora para un último vistazo.' : `Esta vez no hay huellas: ${capReached() ? CAP_TEXT : STORAGE_TEXT}`}</p>
    <p class="note">${swapSource()}</p></div></div>${ranking(photos, lead, current)}`, photos);
}

/** @param {object} coverSwap model/cover_swap.json: what the cover slot is worth, measured on the listings */
export function initSecondLook(coverSwap) {
  swap = coverSwap;
  $('#second').insertAdjacentHTML('afterend', '<p class="ph-live" id="second-live" role="status"></p>');
  // The daily limit can be reached, or lifted by a new day, by the other missions: say so before any photo is added.
  document.addEventListener('fb-quest', () => { const note = $('#second-cap'); if (note) note.hidden = !capReached(); });
}
