/**
 * Paw Quest: small community actions that earn "paws" and release money from a corporate matching pool.
 * Each mission is a small task that this device can check where that is possible (a share that completed, a text that
 * is not empty, a word list or a copy, a foster offer with real dates); a mission it cannot check says so. An honest hand-in
 * is never refused for its style: every action is only pending until the shelter accepts it. Three layers keep rewards honest:
 *   1. a timing check (presses that follow each other faster than a person can go from task to task are paused; where a
 *      button was pressed is not read, because touch screens, switch access and voice control press the exact centre);
 *   2. a daily cap per device, by the local date and re-checked on every action;
 *   3. pay-out only after the action is verified (a friend opens the link, the shelter confirms).
 * Everything is simulated in this demo. The state lives in this browser's storage: it is read again before every check and
 * every write, so two tabs add to the same counters, and a write the browser refuses is said, not counted. A visitor who
 * edits the storage or the clock cannot be stopped here; in production the counters live on the server.
 */
import {$, $$, esc, fmt, icon, isAmount, isRecord, isText, store} from './dom.js';

/**
 * What each mission earns, what confirms it, how long it takes a volunteer (our estimate, not measured) and what the
 * shelter has once it is confirmed. Second Look is checked in second.js and counted through addChecked.
 */
const MISSIONS = {
  share: {paws: 10, title: 'Comparte un animal de larga espera', icon: 'share', until: 'un amigo abra tu enlace', time: 'Más o menos 1 minuto', gets: 'una persona más que ve a un animal de larga espera'},
  photoday: {paws: 30, title: 'Apúntate a un día de fotos', icon: 'camera', until: 'la protectora te marque como presente ese día', time: '2 minutos ahora, 2 horas ese día', gets: 'una persona más para hacer fotos de portada nuevas'},
  rewrite: {paws: 20, title: 'Escribe una descripción más completa', icon: 'edit', until: 'la protectora acepte el texto', time: 'Unos 5 minutos', gets: 'un texto más completo para un anuncio flojo'},
  foster: {paws: 50, title: 'Ofrece acogida un fin de semana', icon: 'home', until: 'la protectora confirme las fechas', time: 'Unos 2 minutos', gets: 'un fin de semana en una casa para un animal'},
};
/** Where a mission stands on this device, by the newest entries of the feed: its words, and the class that colours them. */
const STATES = {
  todo: () => 'Por hacer',
  waiting: mission => (mission === 'share' ? 'Esperando a un amigo' : 'Esperando a la protectora'),
  counted: () => 'Contada',
};
const DAILY_CAP = 5;       // actions per device per day
const MATCH_RM = 2;        // RM released from the matching pool per verified action
const WINDOW = 6;          // the timing check reads the last six presses
const MIN_CLICKS = 4;      // and needs at least four to say anything
const FAST_GAP_MS = 300;   // presses typically closer together than this cannot be a person going from task to task
const MIN_TASK_MS = 3000;  // a task handed in from the keyboard sooner than this after its fields were first touched, or after the last action that counted, was not done by a person
const PAUSE_S = 10;        // after a pause nothing counts for this long
const SHARES_A_DAY = 2;
const SHARE_GAP_S = 20;    // a share that follows another sooner than this was not sent to anyone
const PHOTO_DAYS = 3;      // coming photo days offered for sign-up
const MIN_WORDS = 15;      // a description shorter than this adds too little to hand in
const MIN_DISTINCT = 0.4;  // share of the words that must differ: below it the same few words come back again and again
const MAX_NONWORDS = 0.5;  // share of the words that may be neither known nor shaped like a word; names, Malay and typos stay far below it
const MIN_SMALL = 0.1;     // share of small words ("the", "is", "dan", "yang") below which a text is a list of words
const LIST_TRAITS = 4;     // a list of words is still a listing when it holds this many different listing words ("Dewormed, vaccinated, spayed, calm.")
const MIN_NEW_WORDS = 8;   // different words a text must add to the current one
const COPY_SHARE = 0.8;    // share of an earlier hand-in's words found again (or of this text's words found in it) that makes a copy
const MAX_NIGHTS = 14;     // a foster offer longer than this is not a weekend any more
const MAX_AHEAD_MONTHS = 12;   // a foster offer further ahead than this cannot be planned by the shelter
const FEED_KEPT = 12;      // actions remembered for the "What happened next" list
const FEED_SHOWN = 6;
const LOG_KEPT = 200;      // hand-ins remembered, so the same one is not counted twice
const DAY_MS = 86400000;

/**
 * What a listing says about a shelter animal, in English and Malay. The words are in base form (English endings are taken
 * off before the lookup). They are used to tell a terse listing from a list of dictionary words, and to say in the thanks
 * what a text covers. No text is refused for leaving a trait out.
 */
const TRAITS = {
  'carácter': new Set(('calm gentle playful shy friendly quiet curious loving sweet brave clever smart loyal affectionate energetic lively timid nervous'
    + ' confident cuddly patient independent cheerful happy relaxed active social trusting bold cautious easygoing soft kind mild lazy silly funny'
    + ' stubborn sensitive obedient alert character nature temper goofy cheeky chatty fearful anxious greedy'
    + ' manja jinak mesra pemalu penyayang aktif tenang garang penakut lincah bijak nakal peramah periang setia'
    + ' tranquilo cariñoso carinoso juguetón jugueton juguetona tímido timido dulce sociable curioso alegre valiente listo leal activo nervioso miedoso'
    + ' independiente paciente obediente bueno noble mimoso simpático simpatico inquieto dócil docil sensible travieso carácter caracter asustadizo'
    + ' afectuoso confiado vago perezoso glotón glotona enérgico energico vivaz atento receloso bonachón tozudo cabezota charlatán manso amable').split(' ')),
  salud: new Set(('health healthy vet vaccinate vaccination neuter spay deworm sterilise sterilize microchip medical medicine medication treatment injury ill'
    + ' sick blind deaf diet allergy castrate desex chip vaksin divaksin dimandulkan mandul kembiri dikembiri cacing sihat sakit ubat rawatan klinik buta pekak cedera'
    + ' salud sano vacunado vacuna esterilizado castrado desparasitado microchip veterinario enfermo ciego sordo dieta alergia tratamiento medicación'
    + ' medicacion herida lesión lesion operado cojo leishmania positivo negativo testado revisión cartilla').split(' ')),
  'el hogar que necesita': new Set(('home house flat apartment garden yard family child children kid couple visitor alone indoors outdoors balcony household retired'
    + ' condo landed gate toddler adult rumah keluarga taman kanak budak halaman pangsapuri kondo'
    + ' casa piso jardín jardin hogar familia niño nino terraza patio finca campo pareja adulto visita balcón balcon interior exterior chalet hijo bebé'
    + ' jubilado apartamento vivienda').split(' ')),
  'edad o tamaño': new Set(('old young age year month puppy kitten senior small medium large big tiny size kilo kg grown umur tahun bulan kecil besar sederhana tua muda dewasa'
    + ' edad año ano mes cachorro gatito mayor joven pequeño pequeno mediano grande tamaño tamano kilo anciano viejo peso pesa talla').split(' ')),
};
/** Plain English a volunteer is likely to use, in base form (endings are taken off before the lookup). */
const COMMON = new Set(('the be to of and a in that have i it for not on with he as you do at this but his by from they we say her she or an will my one'
  + ' all would there their what so up out if about who get which go me when make can like time no just him know take into year your good some could'
  + ' them see other than then now look only come its over think also back after use two how our work first well way even new want because any these'
  + ' give day most us is are was were been being has had does did am very much more many few each every both own same such too still again always'
  + ' often never sometimes usually already soon once here where why while until before during around near next between under along through without'
  + ' within across beside behind since ago old young little small big large long short high low right left best better great full early late last'
  + ' half enough real sure quite rather almost though although however maybe perhaps really please thank need love enjoy prefer keep let help start'
  + ' stop try find feel seem become live stay leave bring show tell ask meet learn move turn put set hold carry call name girl boy lady male female'
  + ' month week hour thing lot bit sort place room door floor car water hand head eye ear tail paw fur coat nose face body leg colour color black'
  + ' white brown grey gray ginger orange golden spotted striped health healthy vet vaccinate neuter spay deworm clean strong weight medical care'
  + ' adopt adoption adopter shelter rescue found street stray foster forever chance ready hope dog puppy cat kitten animal breed mix nice easy hard'
  + ' warm cold sound noise loud stranger man men woman women friend human gets got goes went came made took gave knew saw felt kept left met ran sat'
  + ' slept ate lost born life world heart side end part three four five six seven eight nine ten walk play eat sleep sit run fetch purr bark chase'
  + ' nap cuddle greet wait follow climb jump lead leash toy ball treat food bowl litter tray train brush groom bath morning evening night lap sofa'
  + ' bed window habit routine owner company pet space people person someone weigh suit should must those fine total fully house toilet staff kennel'
  + ' volunteer everywhere everything belly rub scratch handsome beautiful pretty lovely adore dislike watch join ideal ideally suitable thrive settle'
  + ' pace trust quickly slowly once nicely afternoon energy plenty secure property rather share motivated command know roughly approximately mixed').split(' '));
/** Plain Malay a volunteer is likely to use. */
const MALAY = new Set(('yang dan di ke dari untuk dengan ini itu dia saya kami kita mereka anda awak sangat amat sudah telah belum akan sedang masih juga atau'
  + ' tetapi tapi kerana sebab jika kalau bila apabila semasa selepas sebelum pada dalam luar atas bawah tidak tak bukan ada ialah adalah seekor ekor kucing'
  + ' anjing haiwan suka gemar bermain main makan minum tidur duduk lari jalan berjalan lebih kurang satu dua tiga empat lima enam tujuh lapan sembilan sepuluh'
  + ' sesuai mempunyai punya boleh perlu perlukan memerlukan mahu hendak sila hubungi tolong terima kasih bola orang lain baru baharu lama cepat selalu kadang'
  + ' sering setiap hari minggu pagi petang malam jantan betina bulu warna hitam putih oren kelabu coklat mata kaki badan cantik comel baik manis sayang jaga'
  + ' menjaga dijaga diselamatkan selamat jumpa dijumpai ditemui tepi longkang kedai pasar dilatih terlatih tandas pasir manusia tuan pemilik mencari cari'
  + ' harap semoga dapat mendapat diberi beri memberi peluang hidup bersama sama semua lagi sahaja saja pun lah nya banyak sedikit agak cukup paling sekali'
  + ' betul memang kepada daripada oleh serta seperti macam tinggal tempat kawan berkawan rakan bayi anak rumah diam senyap takut bising dukung peluk belai'
  + ' doktor pergi datang balik bawa membawa lihat tengok tahu kenal nama umur berumur kira').split(' '));
/** Plain Spanish a volunteer is likely to use: the common forms as they are written, with their accents. */
const SPANISH = new Set(('el la los las un una unos unas y e o u pero porque aunque de del al a en con por para sin sobre entre hasta hacia según tras durante ante bajo'
  + ' contra es son está están estar ser era eran fue fueron ha han he hemos había hay tiene tienen tener tenía hace hacen hacer hizo puede pueden poder quiere'
  + ' quieren querer necesita necesitan necesitar busca buscan buscar buscamos vive viven vivir lleva llevan llevar llegó llegar llega encanta gusta gustan'
  + ' adora disfruta sabe saber aprende aprender camina pasea pasear paseo juega jugar duerme dormir come comer corre correr ladra ladrar ronronea maúlla'
  + ' sube salta sienta espera esperando esperar sigue seguir viene venir va ir vino dio dar da darle dejar deja queda quedar pide pedir acerca acercarse'
  + ' coge coger confía confiar cuesta tarda merece ofrece ofrecer comparte compartir convive convivir adapta adaptarse recogido rescatado encontrado'
  + ' abandonado adoptar adopción adoptante acogida protectora refugio calle perrera se le lo les me te nos su sus mi mis tu tus nuestro que quien quienes'
  + ' cual como cuando donde mientras si no ni sí muy más menos mucho poco todo otro mismo cada algo alguien nadie nada también tampoco ya aún todavía'
  + ' siempre nunca veces vez ahora antes después luego pronto tarde hoy día semana mañana noche tiempo momento rato primer primero último solo sólo bien'
  + ' mal mejor peor tan tanto así casi bastante demás además este esta estos estas ese esa esos esas esto eso aquel él ella ellos ellas nosotros yo tú'
  + ' usted uno dos tres cuatro cinco seis siete ocho nueve diez perro gato animal mascota persona gente humano dueño amigo compañero compañía hombre mujer'
  + ' chico macho hembra pelo pelaje color blanco negro marrón gris naranja atigrado canela manto ojos orejas cola rabo pata cabeza cara hocico nariz barriga'
  + ' cuerpo corazón vida mundo lugar sitio cama sofá manta ventana puerta coche agua comida pienso premio juguete pelota correa arnés collar arenero'
  + ' rascador cepillo baño ruido fuerte voz mimos caricias brazos regazo cariño confianza miedo calma energía ejercicio rutina paciencia oportunidad'
  + ' segundo historia nuevo buen gran largo corto alto feliz contento precioso guapo bonito ideal perfecto especial fácil difícil rápido despacio junto'
  + ' cerca lejos dentro fuera encima debajo aquí allí queremos esperamos ojalá gracias favor ayuda ayudar necesidad cuidado cuidar convivencia compatible'
  + ' apto acostumbrado educado limpio suelto atado viajar responsable serio seguro estable definitivo temporal conocer contacta contactar escribe pregunta'
  + ' preguntar hueco suyo propio entero desconocido extraño principio enseguida lleno tenemos lleve está estaba vivía quedó trajeron llegaron apareció').split(' '));
/** The small words that hold sentences together, in English, Malay and Spanish. A list of dictionary words has almost none. */
const SMALL = new Set(('the a an and or but of to in on at for with from by as is are was were be been am has have had do does did will would can could'
  + ' should must not no he she it they him her his its their this that these those who which when where while if so very also too than then there'
  + ' here i you we me my our your yang dan di ke dari untuk dengan ini itu dia saya kami kita mereka sangat sudah telah akan juga atau tetapi tapi kerana'
  + ' jika kalau pada dalam tidak tak ada ialah adalah seekor lebih kurang'
  + ' el la los las un una unos unas y o pero de del al en con por para sin sobre es son está están era fue ha han se le lo les su sus mi tu que quien'
  + ' cuando donde si ni muy más también como ya este esta estos estas ese esa eso esto él ella ellos nosotros yo tú te nos hay tiene porque aunque').split(' '));
const SPECIES_WORDS = {dog: ['dog', 'dogs', 'puppy', 'pup', 'anjing', 'perro', 'perra', 'perros', 'perras', 'cachorro', 'cachorra'],
  cat: ['cat', 'cats', 'kitten', 'kitty', 'kucing', 'gato', 'gata', 'gatos', 'gatas', 'gatito', 'gatita']};
/** Letter pairs that occur in the words above. A word that is not listed but is built from these pairs is taken for a name, a rarer word or a typo. */
const PAIRS = new Set([COMMON, MALAY, SPANISH, SMALL, ...Object.values(TRAITS)].flatMap(words => [...words]).flatMap(word => [...word].slice(1).map((letter, i) => word[i] + letter)));

/**
 * What the shelter told us about each demo animal that is not in its record: temperament and the home it needs. Made up,
 * like the animals, so that a volunteer has something true to the demo to write about. Keyed by the demo names (sponsor.js).
 */
const TOLD = {
  Mochi: ['Tímido la primera hora; luego sigue a la gente a todas partes', 'Un hogar tranquilo; se lleva bien con niños mayores y cuidadosos'],
  Bobby: ['Saluda a todo el mundo en la puerta y le encanta la pelota', 'Una casa con patio vallado y alguien en casa casi todo el día'],
  Coco: ['Tranquila, le gusta sentarse junto a la gente por la tarde', 'Un piso le vale; prefiere ser la única mascota'],
  Lucky: ['Nerviosa con los ruidos fuertes, dulce cuando coge confianza', 'Un hogar de adultos, sin niños pequeños'],
  Oreo: ['Juguetona y curiosa, se sube a todas partes', 'Un hogar con otro animal joven con el que jugar'],
  Milo: ['De buen carácter, pasea bien con correa', 'Una familia con tiempo para dos paseos al día'],
  Kiki: ['Habladora y cariñosa, pide que la cojan en brazos', 'Solo interior; se lleva bien con los niños'],
  Snowy: ['Callada y algo tímida con los desconocidos', 'Una casa tranquila y alguien con paciencia'],
  Brownie: ['Enérgica, aprende rápido a cambio de un premio', 'Una familia activa con jardín'],
  Tiger: ['Independiente, viene a por mimos cuando quiere', 'Una casa con salida segura al exterior'],
  Lily: ['Dulce y paciente, se lleva bien con los gatitos y cachorros de la protectora', 'Cualquier hogar tranquilo, con o sin otras mascotas'],
  Max: ['Segura y fuerte, necesita una mano firme con la correa', 'Alguien con experiencia, sin niños pequeños'],
  Putih: ['Dulce y confiado, se duerme en cualquier regazo', 'Un piso o una casa; se lleva bien con las visitas'],
  Comel: ['Alegre y glotona, hace lo que sea por comida', 'Una familia capaz de mantenerle la dieta'],
  Ginger: ['Curiosa y atrevida, la primera en llegar a la puerta', 'Un hogar con balcón o jardín seguro'],
  Rocky: ['Leal a una sola persona, receloso con los demás al principio', 'Una persona sola o una pareja, sin otros perros ni gatos'],
  Bella: ['Cariñoso y tranquilo, le gusta que lo cepillen', 'Una pareja jubilada o una familia tranquila'],
  Tompok: ['Perezoso de día, juguetón de noche', 'Interior, con alguien que esté en casa por la tarde'],
  Luna: ['Tímido, al principio se esconde y sale si le hablan bajito', 'Un hogar de adultos tranquilo, con tiempo para ganarse su confianza'],
  Bujang: ['Simpática con la gente, mandona con otros animales', 'Única mascota, en una casa con patio'],
  Choco: ['Feliz y payasa, le encanta el agua', 'Una familia con niños mayores'],
  Leo: ['Valiente y vivaz, necesita jugar todos los días', 'Un hogar activo; se lleva bien con otro animal'],
  Mimi: ['Suave y tímido, ronronea o se arrima en cuanto lo acarician', 'Un piso tranquilo, sin niños pequeños'],
  Sandy: ['Obediente y atento, sabe «sienta» y «quieto»', 'Una casa con jardín y un paseo diario'],
};

export const CAP_TEXT = 'Límite diario alcanzado: vuelve mañana.';
export const STORAGE_TEXT = 'No se ha guardado: el almacenamiento de este navegador está lleno o bloqueado (navegación privada). No se ha contado nada.';
const NAME_MAX = 40, CONTACT_MAX = 80;     // characters of a volunteer's first name and contact, in the fields and when read back
const WHO_MAX = 60, TEXT_MAX = 200;        // characters of a stored feed entry: its heading, and what was done or gained
const ISO_DAY = /^\d{4}-\d{2}-\d{2}$/;      // a day as it is stored, 2026-12-24
const clip = (text, max = TEXT_MAX) => (text.length > max ? `${text.slice(0, max)}…` : text);
const CONTACT_KEY = 'fbes_quest_contact';   // first name and contact of a volunteer, for the shelter; read and written only by the two sign-up cards

let bot;                   // the pause level and the results of the simulated attacks (model/botfilter.json)
let state;                 // counters, persisted in fb_quest
let feed = [];             // this device's own actions and what became of them, persisted in fb_quest_feed
let pets = [];             // the animals a mission can be done for
let log = [];              // what was handed in on this device, so it is not counted twice: keys, dates and number codes of a text's words, never the text (fb_quest_done)
let pausedUntil = 0;       // end of the wait after a pause, on the performance.now() clock
let lastScore = null;      // timing score of the visitor's latest presses, shown to judges only
let checkedShown = false;  // the status card holds a message of addChecked
let rehearsal = false;     // the script demo for judges is running: nothing is read from storage or written to it
let lastCounted = -Infinity;   // when the last action that counted was handed in, on the performance.now() clock
const began = {};          // per mission: when its fields were first touched since its last hand-in, on the same clock
const presses = [];        // when the mission buttons were last pressed for something that could count

const two = n => String(n).padStart(2, '0');
/** The date on the visitor's own calendar, as 2026-12-24: a day ends at their midnight, not at midnight UTC. */
const localDay = (date = new Date()) => `${date.getFullYear()}-${two(date.getMonth() + 1)}-${two(date.getDate())}`;
const dayOf = text => { const [y, m, d] = text.split('-').map(Number); return new Date(y, m - 1, d); };
const shortDate = text => dayOf(text).toLocaleDateString('es-ES', {day: 'numeric', month: 'short', year: 'numeric'});
const longDate = text => dayOf(text).toLocaleDateString('es-ES', {weekday: 'long', day: 'numeric', month: 'short'});
/** "perro", "perra", "gato", "gata": the species with the animal's gender. */
const kind = pet => (pet.Type === 1 ? (pet.Gender === 2 ? 'perra' : 'perro') : pet.Gender === 2 ? 'gata' : 'gato');
/** "8 meses", "1 año", "2,1 años": whole months below a year, then years with at most one decimal. */
export function edad(months) {
  if (months < 12) return `${months} ${months === 1 ? 'mes' : 'meses'}`;
  const years = +(months / 12).toFixed(1);
  return `${String(years).replace('.', ',')} ${years === 1 ? 'año' : 'años'}`;
}
const segundos = n => `${n} ${n === 1 ? 'segundo' : 'segundos'}`;
/** The words of a text, in lower case. A contraction is one word ("he's", "doesn't"). */
const wordsOf = text => text.toLowerCase().match(/[\p{L}\p{N}]+(?:['’]\p{L}+)*/gu) ?? [];
const capital = text => text[0].toUpperCase() + text.slice(1);

/**
 * How much the recent presses look like a script, from 0 to 1, or null when there are too few to judge. Timing only: the
 * score reaches the pause level of 0.5 when the last presses typically follow each other faster than FAST_GAP_MS, however
 * regular they are. Where a button was pressed and how the pointer moved are not read: a tap in the exact centre with no
 * pointer movement is what a touch screen, switch access, voice control and the keyboard produce.
 */
function botScore(history) {
  const recent = history.slice(-WINDOW);
  if (recent.length < MIN_CLICKS) return null;
  const gaps = recent.slice(1).map((t, i) => t - recent[i]).sort((a, b) => a - b);
  return 1 / (1 + (gaps[Math.floor(gaps.length / 2)] / FAST_GAP_MS) ** 2);
}

/** A photo day or a foster offer is remembered until its last day; everything else for good. */
const dated = done => done.key.startsWith('photoday:') || done.key.startsWith('foster:');
const stillOpen = done => !dated(done) || done.until >= localDay();
const handedIn = key => log.some(done => done.key === key);
const sharesToday = () => log.filter(done => done.key.startsWith('share:') && done.day === state.day);

/**
 * Reads the counters, the feed and the hand-ins from storage, leaving out what is damaged or of an older shape. The daily
 * counter is kept only when it was stored today, by the local date; photo days and foster offers that have passed are forgotten.
 */
function load() {
  const saved = store.get('fbes_quest', {}, isRecord), day = localDay();
  const amount = value => (isAmount(value) && Number.isInteger(value) ? value || 0 : 0);   // a counter that is missing or not a whole number starts at zero
  state = {day, today: saved.day === day ? Math.min(amount(saved.today), DAILY_CAP) : 0, confirmed: amount(saved.confirmed), pending: amount(saved.pending),
    pendingActions: amount(saved.pendingActions), pool: amount(saved.pool)};
  feed = store.list('fbes_quest_feed', entry => isRecord(entry) && Number.isFinite(entry.id) && isText(entry.who) && isText(entry.what)
    && isText(entry.mission) && Object.hasOwn(FEED_END, entry.status) && (entry.gain === undefined || isText(entry.gain)))
    .map(entry => ({...entry, who: clip(entry.who, WHO_MAX), what: clip(entry.what), gain: entry.gain && clip(entry.gain)}));
  const optional = (value, valid) => value === undefined || valid(value);
  const last = lastFosterDay(), isDay = text => isText(text) && ISO_DAY.test(text) && text <= last;
  log = store.list('fbes_quest_done', done => isRecord(done) && Number.isFinite(done.id) && isText(done.key) && isText(done.day)
    && optional(done.at, at => Number.isFinite(at) && at <= Date.now()) && optional(done.said, said => Array.isArray(said) && said.every(Number.isFinite))
    && (done.key.startsWith('foster:') ? isDay(done.from) && isDay(done.until) && done.from <= done.until : optional(done.from, isText))
    && (isDay(done.until) || !dated(done))).filter(stillOpen);
}

/**
 * Brings this tab up to date with storage before anything is checked or written, so that what another tab counted is
 * added to, never overwritten. A new local day opens the dates again.
 */
function refresh() {
  if (rehearsal) return;
  const day = state?.day;
  load();
  if (!day || day === state.day) return;
  save();                  // the new day and its empty counter
  if ($('#q-days')) renderMissions();   // the dates on offer and the earliest foster day move with the calendar
}

/** Writes the three records. @returns {boolean} false when the browser refused one of them (storage full, or blocked in private mode) */
const save = () => rehearsal || [store.set('fbes_quest', state), store.set('fbes_quest_feed', feed), store.set('fbes_quest_done', log)].every(Boolean);

/**
 * Makes a change to the counters, the feed or the hand-ins and stores it. When the browser refuses, the change is taken
 * back, here and in what was half written, so the screen never shows paws that a reload would lose.
 * @returns {boolean} whether the change was stored
 */
function commit(change) {
  const before = JSON.stringify({state, feed, log});
  change();
  if (save()) return true;
  ({state, feed, log} = JSON.parse(before));
  save();
  return false;
}

/**
 * Counts one action as waiting, writes it in the feed and remembers its key so that it is not counted twice.
 * @param {{key: string, who: string, what: string, gain?: string, record?: object}} action `gain` is what the animal has once the
 *   action is confirmed; `record` is what else to remember with the key
 * @returns {boolean} false when the browser could not store it, so nothing was counted
 */
function count(mission, paws, {key, who, what, gain, record = {}}) {
  const id = Math.max(0, ...feed.map(entry => entry.id), ...log.map(done => done.id)) + 1;
  return commit(() => {
    state.today++; state.pending += paws; state.pendingActions++;
    feed = [...feed, {id, mission, who, what, gain, paws, status: 'waiting'}].slice(-FEED_KEPT);
    log = [...log, {id, key, day: state.day, ...record}].slice(-LOG_KEPT);
  });
}

/**
 * The timing check on a press that is about to count. A pause stops what comes next for PAUSE_S seconds and nothing else:
 * what was handed in before stays, because a wrong pause must not cost an honest volunteer earlier work.
 * @param {number} t when the press was made  @returns {{paused: boolean, score: number | null}}
 */
function judge(t) {
  presses.push(t);
  const score = botScore(presses), paused = score !== null && score >= bot.threshold;
  if (paused) presses.length = 0;   // the next try is judged on its own presses
  return {paused, score};
}

/**
 * How many seconds too early a press comes to count, or 0. From the keyboard (or a script, which looks the same) a task
 * counts only MIN_TASK_MS after its own fields were first touched and after the last action that counted, because no task
 * that needs typing or choosing is done sooner. Any other press only has to come FAST_GAP_MS after the last action that counted.
 */
function tooEarly(mission, {t, keyed}) {
  const since = keyed ? MIN_TASK_MS - (t - Math.max(lastCounted, began[mission] ?? -Infinity)) : FAST_GAP_MS - (t - lastCounted);
  return Math.max(0, Math.ceil(since / 1000));
}

/** True when no more actions count today. Safe to call before the screen has started. */
export function capReached() {
  if (!state) return false;
  refresh();
  return state.today >= DAILY_CAP;
}

/**
 * An action checked elsewhere (the Second Look photo mission): it obeys the daily limit and waits for the shelter like the others.
 * @param {string} text the message for the status card  @param {string} who the animal  @param {string} what what was done, for the feed
 * @returns {boolean} false when the daily limit stopped it, or when the browser could not store it (see capReached)
 */
export function addChecked(paws, text, who, what) {
  const capped = capReached();
  const counted = !capped && count('second', paws, {key: `second:${who}`, who, what, gain: `el anuncio de ${who} abre con su mejor foto`});
  paint();
  say(capped ? CAP_TEXT : counted ? text : STORAGE_TEXT);
  checkedShown = counted;
  return counted;
}

/** True when a Second Look hand-in for this animal already counted today on this device: one a day counts for each animal. */
export function checkedToday(who) {
  refresh();
  return log.some(done => done.key === `second:${who}` && done.day === state.day);
}

/** Takes the message of an earlier addChecked off the status card, when what it said no longer describes the last hand-in. */
export function clearChecked() {
  if (checkedShown) say('');
}

/** The animals a mission can be done for: those most at risk of a long wait (second.js passes them on). */
export function setQuestPets(list) {
  const changed = list.map(pet => pet.name).join() !== pets.map(pet => pet.name).join();
  pets = list;
  if (changed && state) renderMissions();
}

function verify() {
  refresh();
  if (!state.pending) return 'Aún no hay nada que verificar. Haz primero una tarea.';
  const released = MATCH_RM * (state.pendingActions || 1), paws = state.pending, gains = [];
  const stored = commit(() => {
    state.confirmed += paws; state.pool += released; state.pending = 0; state.pendingActions = 0;
    for (const entry of feed) {
      if (entry.status !== 'waiting') continue;
      entry.status = 'confirmed';
      if (entry.gain) gains.push(entry.gain);
    }
  });
  if (!stored) return STORAGE_TEXT.replace('contado', 'verificado');
  const gained = gains.length ? ` Lo que ha cambiado: ${esc(gains.slice(-3).join('; '))}${gains.length > 3 ? `; y ${gains.length - 3} más, abajo` : ''}.` : '';
  return `Verificado. ${fmt(paws)} huellas confirmadas, y el fondo de contrapartida del patrocinador ha liberado RM ${released} para la protectora (simulado).${gained}`;
}

/**
 * Evenly spaced presses 120 ms apart: what a cheap script looks like. It runs on a blank copy of the counters that never
 * reaches storage, and the visitor's own paws, actions and press history are put back afterwards.
 */
function simulateScript() {
  const kept = JSON.stringify({state, feed, log}), keptPresses = presses.splice(0), keptCounted = lastCounted, start = performance.now();
  rehearsal = true;
  state = {...state, today: 0};
  lastCounted = -Infinity;
  let result = {paused: false, score: null}, made = 0, counted = 0;
  while (made < WINDOW && !result.paused) {
    const t = start + made * 120;
    result = judge(t);
    if (!result.paused && !tooEarly('share', {t, keyed: false}) && count('share', MISSIONS.share.paws, {key: `script:${made}`, who: `script ${made}`, what: 'pulsación de un script'})) {
      lastCounted = t;
      counted++;
    }
    made++;
  }
  ({state, feed, log} = JSON.parse(kept));
  presses.splice(0, presses.length, ...keptPresses);
  lastCounted = keptCounted;
  rehearsal = false;
  return result.paused
    ? `${icon('stop')} En pausa en la pulsación ${made} del script: pulsaciones cada 120 ms son más rápidas de lo que una persona pasa de una tarea a otra (puntuación de bot ${result.score.toFixed(2).replace('.', ',')}). De sus ${made} pulsaciones, contaron como pendientes: ${counted}. Una pausa nunca borra lo anterior, para que una pausa equivocada no le cueste nada a un voluntario honrado. El límite diario y la confirmación de la protectora paran el resto. Se ha ejecutado sobre una copia en blanco de los contadores: tus huellas y tus acciones siguen como estaban.`
    : `${icon('alert')} El script hizo ${made} pulsaciones sin que la comprobación de tiempos lo pusiera en pausa. Lo que lo para es el límite diario y la confirmación de la protectora.`;
}

/** On a phone the status card can be off screen when a mission is handed in: repeat the message where it is seen. */
let toastTimer;
function toast(message) {
  const el = $('#toast'), card = $('#qmsg').getBoundingClientRect();
  if (!message || (card.top >= 0 && card.bottom <= innerHeight)) return el.classList.remove('on');
  const plain = document.createElement('p');
  plain.innerHTML = message;       // the same markup as the card, read back as text: no icon, no escapes
  el.textContent = plain.textContent.trim();
  el.classList.add('on');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('on'), 4000);
}
export const hideToast = () => $('#toast').classList.remove('on');

/** Writes the status card (and the toast when the card is out of view). The card is a live region that stays in the page. */
function say(message) {
  checkedShown = false;
  $('#qmsg').innerHTML = message;
  toast(message);
}

/** Has a screen reader speak a line that is shown inside a mission card. The node stays in the page, so every change is announced. */
function announce(text) {
  const live = $('#q-live');
  live.textContent = text && text === live.textContent ? `${text}\u00a0` : text;   // the same line twice is spoken twice
}

const FEED_END = {
  waiting: entry => (entry.mission === 'share' ? 'a la espera de que un amigo abra el enlace' : 'a la espera de la protectora'),
  confirmed: entry => `confirmado, RM ${MATCH_RM} liberados para la protectora${entry.gain ? `. ${capital(entry.gain)}.` : ''}`,
};

/** The status strip, the daily-limit notices and the feed: everything that follows the counters. */
function paint() {
  refresh();
  const item = (value, label) => `<div class="stat"><b>${value}</b><span>${label}</span></div>`;
  $('#q-strip').innerHTML = item(`<span id="pts">${fmt(state.confirmed)}</span>`, 'huellas confirmadas') + item(fmt(state.pending), 'huellas pendientes')
    + item(`${state.today} de ${DAILY_CAP}`, 'acciones hoy') + item(`RM ${fmt(state.pool)}`, 'liberados del fondo de contrapartida');
  $('#q-cap').hidden = state.today < DAILY_CAP;
  const shown = feed.slice(-FEED_SHOWN).reverse();
  $('#q-feed-list').innerHTML = shown.length ? shown.map(entry =>
    `<li class="${entry.status}">${icon(entry.status === 'confirmed' ? 'check' : 'paw')} <span><b>${esc(entry.who)}</b>: ${esc(entry.what)}, ${esc(FEED_END[entry.status](entry))}</span></li>`).join('')
    : '<li class="none">Aún nada. Aquí aparece lo que hagas en este dispositivo y lo que la protectora haya hecho con ello.</li>';
  showStates();
  $('#q-score').textContent = lastScore === null ? 'aún faltan pulsaciones (hacen falta cuatro)' : lastScore.toFixed(2).replace('.', ',');
  document.dispatchEvent(new CustomEvent('fb-quest'));
}

/** Writes on each mission card whether it is still to do, waiting, or counted. An action that waits is shown before one that counted. */
function showStates() {
  for (const mission of Object.keys(MISSIONS)) {
    const mine = feed.filter(entry => entry.mission === mission), chip = $(`#q-${mission}-state`);
    const state = mine.some(entry => entry.status === 'waiting') ? 'waiting' : mine.length ? 'counted' : 'todo';
    chip.textContent = STATES[state](mission);
    chip.dataset.state = state;
  }
}

const chosen = select => pets.find(pet => pet.name === $(select).value);
/** The link of a share opens the Sponsor tab; the animal it names gets the focus there (see followShareLink). */
export const shareLink = pet => `${location.origin}${location.pathname}?pet=${encodeURIComponent(pet.name)}#sponsor`;
/** The two states the demo shelter lists its animals in (sponsor.js). */
const PLACES = {41326: 'Selangor', 41401: 'Kuala Lumpur'};
/** "vaccinated", "not yet dewormed", "spayed": the care flags a record has, in words. */
const careOf = pet => [['vacc_yes', 'vacunad', 'vacunar'], ['deworm_yes', 'desparasitad', 'desparasitar'], ['steril_yes', 'esterilizad', 'esterilizar']].filter(([flag]) => flag in pet)
  .map(([flag, done, todo]) => (pet[flag] ? `${done}${pet.Gender === 2 ? 'a' : 'o'}` : `sin ${todo}`));
/**
 * The caption of a share, written the way Malaysian rescuers post: the animal first, then what adopters ask about (age,
 * sex, place, vaccination and neutering), its temperament and "serious adopters only". It is put together from the
 * app's own record of the animal, never from stored text, and it says that the animal is made up.
 */
export function caption(pet) {
  const place = PLACES[pet.State], [temperament] = TOLD[pet.name] ?? [];
  const care = careOf(pet).sort((a, b) => a.startsWith('sin ') - b.startsWith('sin '));   // what is done first: "Desparasitado, sin vacunar"
  return [`${pet.name} sigue esperando un hogar definitivo.`,
    `${capital(kind(pet))} de ${edad(pet.Age)}${place ? `, en ${place}` : ''}.`,
    care.length ? `${capital(care.join(', '))}.` : '', temperament ? `${temperament}.` : '',
    'Solo adoptantes serios, por favor. Compartir también ayuda.', `(Demo de Fur Boost: ${pet.name} es un animal inventado.)`].filter(Boolean).join(' ');
}
/** A plain link that opens WhatsApp with the caption and the link ready to send. No script of WhatsApp's is loaded. */
export const whatsappLink = pet => `https://wa.me/?text=${encodeURIComponent(`${caption(pet)} ${shareLink(pet)}`)}`;
/** The demo animals have no written listing, so the weak text to improve is put together from their fields. */
const weakText = pet => `${pet.name}, ${kind(pet)}, ${edad(pet.Age)}. En adopción.`;
const shareLabel = pet => `${pet.name} · ${kind(pet)}${handedIn(`share:${pet.name}`) ? ' · ya compartido' : ''}`;

/** The shelter's coming photo days: the next Saturdays after today (made up for the demo, like the shelter). */
function photoDays() {
  const days = [], date = dayOf(localDay());
  while (days.length < PHOTO_DAYS) {
    date.setDate(date.getDate() + 1);
    if (date.getDay() === 6) days.push(localDay(date));
  }
  return days;
}

/** The dates to sign up for. One the volunteer already has is shown as such and cannot be chosen again. */
function showPhotoDays() {
  $('#q-days').innerHTML = `<legend>Elige una fecha</legend>${photoDays().map(date => {
    const signed = handedIn(`photoday:${date}`);
    return `<label class="q-day"><input type="radio" name="q-day" id="q-day-${date}" value="${date}" required${signed ? ' disabled' : ''}>
      <span>${esc(capital(longDate(date)))}, de 10:00 a 12:00${signed ? ' · ya te has apuntado' : ''}</span></label>`;
  }).join('')}`;
}

/** Draws the mission cards. What was typed or chosen in them, and the keyboard focus, survive a new list of animals. */
function renderMissions() {
  const holder = $('#q-missions'), active = document.activeElement;
  const focus = !holder.contains(active) ? '' : active.id ? `#${active.id}` : active.dataset.mission ? `[data-mission=${active.dataset.mission}]` : '#q-missions';
  const typed = $$('select, textarea, input', holder).map(field => [field.id, field.type === 'radio' ? field.checked : field.value]);
  const card = (key, body) => { const {title, paws, icon: iconName, time, gets} = MISSIONS[key]; return `<form class="card quest" id="q-${key}" novalidate aria-labelledby="q-${key}-title">
    <div class="q-head"><span class="icon" aria-hidden="true">${icon(iconName)}</span>
      <div><b class="t" id="q-${key}-title">${title}</b><span class="q-meta">${time} <span class="pill">+${paws} huellas</span></span></div>
      <span class="q-state" id="q-${key}-state"></span></div>
    <p class="q-gets"><span>La protectora consigue</span> ${gets}.</p>
    ${body}<p class="q-note" id="q-${key}-note"></p></form>`; };
  /** The small print of a card, folded: how the device checks the task and what it keeps. */
  const how = text => `<details class="q-how"><summary>Cómo se comprueba</summary><small>${text}</small></details>`;
  const firstUnshared = pets.find(pet => !handedIn(`share:${pet.name}`));
  // A field in its own box: when it is refused, the error line is put into the box, directly under the field.
  const field = body => `<div class="q-field">${body}</div>`;
  const pick = (id, label, preferred) => field(`<label>${label} <select id="${id}" aria-describedby="${id.replace('-pet', '-note')}">${pets.map(pet =>
    `<option value="${esc(pet.name)}"${pet === preferred ? ' selected' : ''}>${esc(id === 'q-share-pet' ? shareLabel(pet) : `${pet.name} · ${kind(pet)}`)}</option>`).join('')}</select></label>`);
  const none = '<small>Ahora mismo no hay ningún animal en espera, así que no hay para quién hacerlo.</small>';
  const who = key => `<div class="q-who">${field(`<label>Nombre <input id="q-${key}-name" autocomplete="given-name" maxlength="${NAME_MAX}" required aria-describedby="q-${key}-note q-${key}-kept"></label>`)}
      ${field(`<label>Teléfono o correo <input id="q-${key}-contact" autocomplete="tel" maxlength="${CONTACT_MAX}" required aria-describedby="q-${key}-note q-${key}-kept"></label>`)}</div>
      <small id="q-${key}-kept">Para que la protectora pueda localizarte. En la demo se guarda solo en este navegador, se borra al reiniciar la demo y no se muestra en ningún otro sitio.</small>`;
  const today = localDay(), last = lastFosterDay();
  holder.innerHTML = card('share', pets.length ? `${pick('q-share-pet', 'Animal', firstUnshared)}
      <p class="q-quote" id="q-share-text"></p>
      <button class="act" data-mission="share">${icon(navigator.share ? 'share' : 'copy')} ${navigator.share ? 'Compartir' : 'Copiar texto y enlace'}</button>
      <div class="q-more"><a class="ghost wa" id="q-share-wa" data-via="whatsapp" target="_blank" rel="noopener noreferrer">${icon('share')} Compartir por WhatsApp</a>
        ${navigator.share ? `<button type="button" class="ghost" data-via="copy">${icon('copy')} Copiar texto</button>` : ''}</div>
      ${how(`Se comprueba en este dispositivo: cuenta cuando se completa el envío o la copia, o cuando se abre WhatsApp desde aquí, una vez por animal y dos veces al día como máximo, con ${SHARE_GAP_S} segundos entre una y otra. Las huellas esperan después hasta que ${MISSIONS.share.until}.`)}` : none)
    + card('photoday', `
      <fieldset class="q-days" id="q-days" role="radiogroup" aria-required="true" aria-describedby="q-photoday-note"></fieldset>
      ${who('photoday')}
      <button class="act" data-mission="photoday">Apuntarme</button>
      <small>Tu dispositivo no puede comprobar que has ido: las huellas solo cuentan cuando ${MISSIONS.photoday.until}.</small>
      ${how('Una inscripción por fecha. Las fechas son inventadas para la demo, como la protectora.')}`)
    + card('rewrite', pets.length ? `${pick('q-rewrite-pet', 'Animal')}
      <p class="q-quote" id="q-rewrite-old"></p>
      <div class="q-facts" id="q-rewrite-facts"></div>
      ${field(`<label>Tu descripción más completa <textarea id="q-rewrite-text" rows="5" required aria-describedby="q-rewrite-note q-rewrite-count" placeholder="Carácter, salud, el hogar que le iría bien, edad o tamaño…"></textarea></label>`)}
      <small id="q-rewrite-count"></small>
      <button class="act" data-mission="rewrite">Enviar descripción</button>
      <small>Escríbela a tu manera, en español (también vale en inglés o malayo). La protectora lee cada texto antes de que cuente.</small>
      ${how(`Valen frases, una lista o líneas como «Edad: 3 años». Este dispositivo solo rechaza lo que claramente no es una descripción: unas pocas palabras, las mismas palabras una y otra vez, letras tecleadas al azar, una lista de palabras sueltas sin relación o una copia. No puede saber si un texto es verdad ni si habla de este animal. En este navegador se guardan códigos numéricos de tus palabras para detectar una copia, nunca el texto. Aquí no se usa el modelo de descripciones de la aplicación. Las huellas esperan hasta que ${MISSIONS.rewrite.until}.`)}` : none)
    + card('foster', `<div class="q-dates">${field(`<label>Desde <input type="date" id="q-foster-from" min="${today}" max="${last}" required aria-describedby="q-foster-note"></label>`)}
      ${field(`<label>Hasta <input type="date" id="q-foster-to" min="${today}" max="${last}" required aria-describedby="q-foster-note"></label>`)}</div>
      <label>Puedo acoger <select id="q-foster-type"><option>un perro</option><option>un gato</option><option>un perro o un gato</option></select></label>
      ${who('foster')}
      <button class="act" data-mission="foster">Enviar la oferta</button>
      ${how(`Se comprueba en este dispositivo: fechas dentro de los próximos ${MAX_AHEAD_MONTHS} meses, de 1 a ${MAX_NIGHTS} noches, una sola oferta abierta a la vez. La oferta queda pendiente hasta que ${MISSIONS.foster.until}.`)}`);
  showPhotoDays();
  for (const [id, value] of typed) {
    const field = id && document.getElementById(id);
    if (!field) continue;
    if (field.type === 'radio') field.checked = value && !field.disabled;
    else if (field.tagName !== 'SELECT' || [...field.options].some(option => option.value === value)) field.value = value;
  }
  showContact();
  if (pets.length) { showShareText(); showRewritePet(); showWordCount(); }
  showStates();
  if (focus) ($(focus, holder.parentElement) ?? holder).focus();
}

/** The caption and link of the animal chosen for a share, as they will be sent; the WhatsApp link carries the same words. */
function showShareText() {
  const pet = chosen('#q-share-pet');
  $('#q-share-text').textContent = `${caption(pet)} ${shareLink(pet)}`;
  $('#q-share-wa').href = whatsappLink(pet);
}

const SIZES = ['pequeño', 'mediano', 'grande'], FUR = ['corto', 'de largo medio', 'largo'];
/**
 * What an honest volunteer can write about a demo animal: its record (sex, age, size, coat, health and care, as far as the
 * record has them) and what TOLD adds on temperament and home. All of it is made up, and the card says so.
 * @returns {[string, string][]} label and fact
 */
function factsOf(pet) {
  const [temperament, home] = TOLD[pet.name] ?? [], sex = {1: 'Macho', 2: 'Hembra'}[pet.Gender], size = SIZES[pet.MaturitySize - 1], fur = FUR[pet.FurLength - 1];
  const health = [{1: pet.Gender === 2 ? 'sana' : 'sano', 2: 'una lesión leve en tratamiento', 3: 'una lesión grave en tratamiento'}[pet.Health], ...careOf(pet)].filter(Boolean);
  return [['Sobre', [sex, edad(pet.Age), size && `tamaño ${size}`, fur && `pelo ${fur}`].filter(Boolean).join(', ')], ['Carácter', temperament],
    ['Salud', health.length ? capital(health.join(', ')) : ''], ['El hogar que necesita', home]].filter(([, fact]) => fact);
}

/** The animal chosen for a description: its current text, and what the shelter told us about it. */
function showRewritePet() {
  const pet = chosen('#q-rewrite-pet');
  $('#q-rewrite-old').textContent = `Texto actual (inventado para la demo, como el animal): «${weakText(pet)}»`;
  $('#q-rewrite-facts').innerHTML = `<span class="eyebrow">Lo que la protectora nos ha contado de ${esc(pet.name)} (inventado para la demo)</span>
    <ul>${factsOf(pet).map(([label, fact]) => `<li><span>${label}:</span> ${esc(fact)}</li>`).join('')}</ul>`;
}
const showWordCount = () => { $('#q-rewrite-count').textContent = `${wordsOf($('#q-rewrite-text').value).length} palabras · mínimo ${MIN_WORDS}`; };

/** Puts text on the clipboard; throws when the browser allows neither the clipboard API nor the older copy command. */
export async function copy(text) {
  try { await navigator.clipboard.writeText(text); }
  catch {
    const area = document.createElement('textarea'), focused = document.activeElement;
    area.value = text; area.setAttribute('aria-hidden', 'true'); area.className = 'q-copy';
    document.body.append(area);
    area.select();
    const copied = document.execCommand('copy');
    area.remove();
    focused?.focus();        // selecting the text took the focus away
    if (!copied) throw new Error('copy refused');
  }
}

/** A contraction with and without what follows its apostrophe: "he's" may be "he", "doesn't" may be "does". */
const formsOf = word => [word, word.replace(/n['’]t$/, ''), word.replace(/['’].*$/, '')];
/** The forms a word may be an ending of: "sitting" may be "sit", "loves" may be "love", "vaccinated" may be "vaccinate". */
const stemsOf = word => formsOf(word).flatMap(form => [form, form.replace(/s$/, ''), form.replace(/es$/, ''),
  form.replace(/ies$/, 'y'), form.replace(/ily$/, 'y'), form.replace(/(ed|ing|ly|er|est)$/, ''), form.replace(/(ed|ing|er|est)$/, 'e'),
  form.replace(/(.)\1(ed|ing|er|est)$/, '$1'), form.replace(/d$/, ''),
  form.replace(/(a|os|as)$/, 'o'), form.replace(/(ito|ita|itos|itas)$/, 'o'), form.replace(/mente$/, '')]);   // Spanish: "tranquila", "vacunados", "perrita" may be "tranquilo", "vacunado", "perro"
/** The trait a word speaks of ("vaccinated" speaks of health), or undefined. */
const traitOf = word => Object.keys(TRAITS).find(trait => stemsOf(word).some(form => TRAITS[trait].has(form)));
const isSmall = word => formsOf(word).some(form => SMALL.has(form));
/**
 * True for what is neither a known word nor shaped like one: no vowel, or a pair of letters that no word above has
 * ("sd", "qw", "zx"). Names, rarer words, Malay and most typos are shaped like words; a number or a measure ("12kg") is fine too.
 */
function isNonWord(word) {
  if (/\p{N}/u.test(word) || traitOf(word) || stemsOf(word).some(form => COMMON.has(form) || MALAY.has(form) || SPANISH.has(form) || SMALL.has(form))) return false;
  const letters = word.replace(/['’]/g, '');
  return !/[aeiouáéíóúü]/.test(letters) || [...letters].slice(1).some((letter, i) => !PAIRS.has(letters[i] + letter));
}
/** "a, b and c" */
const listOf = items => items.join(', ').replace(/, ([^,]+)$/, ' y $1');
/** A number code of a word (FNV-1a). The codes of a handed-in text's words are what is kept of it, so a copy is recognised without storing the text. */
function codeOf(word) {
  let hash = 0x811c9dc5;
  for (const letter of word) hash = Math.imul(hash ^ letter.codePointAt(0), 0x01000193);
  return hash >>> 0;
}

/**
 * Reads a description the way the device can, and refuses only the cheapest junk: nothing or very little, the same words
 * over and over, keyboard mash, a list of dictionary words that says nothing a listing says, and a copy of the current
 * text or of an earlier hand-in. Style is not judged: contractions, lists, "Age: 3 years." lines, long sentences, Malay
 * and typos all pass, and so does a well-formed text that is off the subject. Whether a text is true, kind and about this
 * animal is for the shelter, which reads every text before it counts.
 * @returns {{problem: string} | {words: number, said: number[], praise: string}} one line on what is wrong, or what to keep and to say
 */
function readRewrite(text, pet) {
  const words = wordsOf(text), unique = [...new Set(words)];
  if (words.length < MIN_WORDS) return {problem: `Demasiado corta para ayudar: ${words.length} de un mínimo de ${MIN_WORDS} palabras.`};
  if (unique.length < words.length * MIN_DISTINCT) return {problem: `Se repiten las mismas palabras una y otra vez. Cuenta algo nuevo sobre ${pet.name}.`};
  const odd = words.filter(isNonWord).length;
  if (odd > words.length * MAX_NONWORDS) return {problem: `${odd} de estas ${words.length} palabras no parecen palabras. Escribe lo que sabes de ${pet.name}, en español (también vale en inglés o malayo).`};
  const covered = Object.keys(TRAITS).filter(trait => unique.some(word => traitOf(word) === trait));
  if (words.filter(isSmall).length < words.length * MIN_SMALL && unique.filter(traitOf).length < LIST_TRAITS) {
    return {problem: `Esto parece una lista de palabras que no dice nada de lo que dice un anuncio. Escribe lo que sabes de ${pet.name}: ${Object.keys(TRAITS).join(', ')}.`};
  }
  const old = new Set(wordsOf(weakText(pet)));
  if (unique.filter(word => !old.has(word)).length < MIN_NEW_WORDS) return {problem: 'Se parece demasiado al texto actual. Añade lo que le falta.'};
  // What the text says beyond whose it is and its small words: the same description under another animal's name is still a copy.
  const whose = [...wordsOf(pet.name), ...Object.values(SPECIES_WORDS).flat()], said = unique.filter(word => !whose.includes(word) && !isSmall(word)).map(codeOf);
  const shared = earlier => earlier.filter(code => said.includes(code)).length;
  if (log.some(done => done.said?.length && shared(done.said) >= COPY_SHARE * Math.min(done.said.length, said.length))) {
    return {problem: 'Repite casi toda una descripción ya enviada desde este dispositivo. La protectora ya la tiene: escribe una nueva con tus palabras.'};
  }
  if (log.some(done => done.key === `rewrite:${pet.name}` && done.day === state.day)) {
    return {problem: `Cuenta una descripción al día por animal, y ${pet.name} ya tiene la de hoy. Elige otro animal.`};
  }
  return {words: words.length, said, praise: `${words.length} palabras${covered.length ? ` sobre ${listOf(covered)}` : ''}`};
}

/** The last day a foster offer can reach: MAX_AHEAD_MONTHS from today. */
function lastFosterDay() {
  const date = dayOf(localDay());
  date.setMonth(date.getMonth() + MAX_AHEAD_MONTHS);
  return localDay(date);
}

/** Why a foster offer is not sent (with the field to correct), or null when its dates make sense and no other offer is open. */
function fosterProblem(from, to) {
  const open = log.find(done => done.key.startsWith('foster:'));
  if (open) return {problem: `Tienes una oferta abierta del ${shortDate(open.from)} al ${shortDate(open.until)}. Solo una oferta a la vez: la siguiente se puede enviar cuando pasen esas fechas.`};
  if (!from) return {problem: 'Elige el primer día.', field: 'q-foster-from'};
  if (!to) return {problem: 'Elige el último día.', field: 'q-foster-to'};
  const last = lastFosterDay(), isDay = text => ISO_DAY.test(text) && text <= last;
  if (from < localDay()) return {problem: 'El primer día ya ha pasado.', field: 'q-foster-from'};
  for (const [day, field] of [[from, 'q-foster-from'], [to, 'q-foster-to']]) {
    if (!isDay(day)) return {problem: `Elige fechas dentro de los próximos ${MAX_AHEAD_MONTHS} meses, hasta el ${shortDate(last)}.`, field};
  }
  const nights = Math.round((dayOf(to) - dayOf(from)) / DAY_MS);
  if (nights < 1) return {problem: 'El último día tiene que ser posterior al primero.', field: 'q-foster-to'};
  return nights > MAX_NIGHTS ? {problem: `Son ${nights} noches. Una oferta cubre ${MAX_NIGHTS} como máximo.`, field: 'q-foster-to'} : null;
}

/** What the two sign-up cards know of the volunteer: a first name and a contact for the shelter, kept in this browser only. */
const savedContact = () => (({name = '', contact = ''}) => ({name: name.slice(0, NAME_MAX), contact: contact.slice(0, CONTACT_MAX)}))(
  store.get(CONTACT_KEY, {}, value => isRecord(value) && isText(value.name) && isText(value.contact)));
const contactOf = mission => ({name: $(`#q-${mission}-name`).value.trim(), contact: $(`#q-${mission}-contact`).value.trim()});

/** The contact field takes a phone number or an email address: the browser is asked for the one that is being typed, a phone number at first. */
const hintContact = field => { field.autocomplete = /[@\p{L}]/u.test(field.value) ? 'email' : 'tel'; };

/** Fills the name and contact fields that are still empty with what was given at an earlier sign-up. */
function showContact() {
  const {name, contact} = savedContact();
  for (const mission of ['photoday', 'foster']) {
    $(`#q-${mission}-name`).value ||= name;
    $(`#q-${mission}-contact`).value ||= contact;
    hintContact($(`#q-${mission}-contact`));
  }
}

/** Why a sign-up cannot reach the volunteer (with the field to correct), or null when it has a first name and a phone number or an email address. */
function contactProblem(mission) {
  const {name, contact} = contactOf(mission);
  if (!/\p{L}{2}/u.test(name)) return {problem: 'Añade tu nombre, para que la protectora sepa a quién espera.', field: `q-${mission}-name`};
  const reachable = /^\S+@\S+\.\S+$/.test(contact) || (contact.match(/\d/g) ?? []).length >= 7;
  return reachable ? null : {problem: 'Añade un teléfono o un correo electrónico que la protectora pueda usar.', field: `q-${mission}-contact`};
}

/** Keeps the name and contact of a sign-up that counted, for the other sign-up card and the next visit. */
function keepContact(mission) {
  store.set(CONTACT_KEY, contactOf(mission));
  showContact();
}

/**
 * The task of each mission: checks what the device can check, and returns what to count (see `count`, plus `praise` for
 * the thanks and `done` to tidy the card), or one line on why not and the field to correct (`{problem, field}`).
 * Nothing is counted here.
 */
const TASKS = {
  /** @param {'sheet' | 'copy' | 'whatsapp'} via the device's share sheet where it has one, the clipboard, or the WhatsApp link, which the browser opens by itself */
  async share(via = navigator.share ? 'sheet' : 'copy') {
    const pet = chosen('#q-share-pet'), text = caption(pet), url = shareLink(pet), key = `share:${pet.name}`, earlier = sharesToday();
    if (pets.every(each => handedIn(`share:${each.name}`))) {
      return {problem: 'Ya has compartido todos los animales de esta lista, y compartir cuenta una vez por animal. Aquí aparecerán animales nuevos cuando estos encuentren hogar. Mientras tanto puedes escribir una descripción, apuntarte a un día de fotos, ofrecer acogida o elegir una foto de portada.'};
    }
    if (handedIn(key)) return {problem: `El anuncio de ${pet.name} ya se compartió desde este dispositivo, y compartir cuenta una vez por animal. Elige otro animal.`, field: 'q-share-pet'};
    if (earlier.length >= SHARES_A_DAY) return {problem: `Al día cuentan ${SHARES_A_DAY} envíos, para que cada uno llegue a alguien a quien le pueda importar. El anuncio de ${pet.name} se puede compartir mañana.`};
    const wait = Math.ceil(SHARE_GAP_S - (Date.now() - Math.max(0, ...earlier.map(done => done.at))) / 1000);
    if (wait > 0) return {problem: `Envía primero a alguien lo último que has compartido. El siguiente envío cuenta dentro de ${segundos(wait)}.`};
    try {
      if (via === 'sheet') await navigator.share({title: 'Fur Boost', text, url});
      else if (via === 'copy') await copy(`${text} ${url}`);
    } catch (error) {
      return {problem: error.name === 'AbortError' ? 'Envío cancelado: no se ha contado nada.'
        : 'Este navegador no ha podido compartir ni copiar. Puedes copiar a mano el texto de arriba, pero eso no se puede comprobar, así que no cuenta.'};
    }
    return {key, who: pet.name, what: {sheet: 'compartido', copy: 'texto y enlace copiados', whatsapp: 'WhatsApp abierto con el texto'}[via], record: {at: Date.now()},
      gain: `un amigo abrió tu enlace al anuncio de ${pet.name}`, praise: `El texto de ${pet.name} ya está en camino.`,
      done: () => { $('#q-share-pet').selectedOptions[0].textContent = shareLabel(pet); }};
  },
  photoday() {
    const days = photoDays().filter(date => !handedIn(`photoday:${date}`)), picked = $('#q-days input:checked:not(:disabled)');
    if (!days.length) return {problem: 'Ya te has apuntado a todos los próximos días de fotos. Aparecerán fechas nuevas cuando pasen estas.'};
    if (!picked || !days.includes(picked.value)) return {problem: 'Elige primero una de las fechas.', field: `q-day-${days[0]}`};
    const date = picked.value;
    return contactProblem('photoday') ?? {key: `photoday:${date}`, who: 'Día de fotos', what: `inscripción para el ${longDate(date)}`, record: {until: date},
      gain: `el día de fotos del ${shortDate(date)} tuvo una persona más para hacer portadas nuevas`, praise: `Nos vemos el ${longDate(date)}.`,
      done: () => { showPhotoDays(); keepContact('photoday'); }};
  },
  rewrite() {
    const pet = chosen('#q-rewrite-pet'), read = readRewrite($('#q-rewrite-text').value, pet);
    if (read.problem) return {problem: read.problem, field: 'q-rewrite-text'};
    return {key: `rewrite:${pet.name}`, who: pet.name, what: `descripción nueva enviada (${read.words} palabras)`, record: {said: read.said, words: read.words},
      gain: `el anuncio de ${pet.name} tiene una descripción más completa`, praise: `Enviado: ${read.praise}. La protectora lo lee antes de que cuente.`,
      done: () => { $('#q-rewrite-text').value = ''; showWordCount(); }};
  },
  foster() {
    const from = $('#q-foster-from').value, to = $('#q-foster-to').value, type = $('#q-foster-type').value;
    return fosterProblem(from, to) ?? contactProblem('foster') ?? {key: `foster:${from}:${to}`, who: 'Acogida de fin de semana', what: `oferta para ${type}, del ${shortDate(from)} al ${shortDate(to)}`,
      record: {from, until: to}, gain: `${type} puede pasar del ${shortDate(from)} al ${shortDate(to)} en una casa en vez de en una jaula`,
      praise: `La protectora ya tiene tus fechas, del ${shortDate(from)} al ${shortDate(to)}.`, done: () => keepContact('foster')};
  },
};

/**
 * Shows why a mission was not counted and has a screen reader say it. An error that belongs to a field is put directly
 * under that field, which is marked invalid, takes the focus and names the error in its aria-describedby; any other
 * error stays at the foot of the card.
 */
function refuse(mission, problem, fieldId) {
  const note = $(`#q-${mission}-note`), field = fieldId && document.getElementById(fieldId);
  note.textContent = problem;
  say('');                 // an earlier "Thanks" no longer describes the last press
  announce(problem);
  if (!field) return;
  const group = field.closest('[role=radiogroup]');
  if (group) group.after(note); else field.closest('.q-field').append(note);
  (group ?? field).setAttribute('aria-invalid', 'true');
  field.focus();
}

/** Takes the last refusal off a mission card, and its line back to the foot of the card. */
function clearRefusal(mission) {
  const note = $(`#q-${mission}-note`);
  note.textContent = '';
  $(`#q-${mission}`).append(note);
  for (const field of $$(`#q-${mission} [aria-invalid]`)) field.removeAttribute('aria-invalid');
}

const tooFast = seconds => `${icon('stop')} Demasiados clics rápidos. Espera ${segundos(seconds)}.`;

/**
 * Runs a mission's task after its button is pressed, then counts it if the timing check, the daily limit and the
 * browser's storage allow. A press that comes too early (see tooEarly) or during a pause loses nothing: it is told how
 * long to wait, and what was handed in before stays.
 * @param {{t: number, keyed: boolean}} press when the button was pressed, and whether from the keyboard
 * @param {string} [via] for a share: which of the card's ways to share was pressed (see TASKS.share)
 */
async function hand(mission, press, via) {
  const button = $(`[data-mission=${mission}]`);
  clearRefusal(mission);
  if (capReached()) return say(CAP_TEXT);
  const wait = Math.ceil((pausedUntil - press.t) / 1000);
  if (wait > 0) return say(tooFast(wait));
  const known = new Set(log.map(done => done.id)), task = await TASKS[mission](via);
  if (task.problem) return refuse(mission, task.problem, task.field);
  refresh();               // a share sheet can stay open for a while: another tab may have counted the same thing since
  if (log.some(done => done.key === task.key && !known.has(done.id))) return refuse(mission, 'Esto se acaba de enviar desde otra pestaña de este navegador, así que no cuenta dos veces.');
  const early = tooEarly(mission, press), {paused, score} = judge(press.t);
  lastScore = score;
  if (paused) pausedUntil = press.t + PAUSE_S * 1000;
  const allowed = !paused && !early && !capReached(), counted = allowed && count(mission, MISSIONS[mission].paws, task);
  if (counted) {
    lastCounted = press.t;
    delete began[mission];
    task.done?.();
  }
  paint();
  say(paused ? `${tooFast(PAUSE_S)} Lo que habías enviado antes se conserva.`
    : early ? tooFast(early)
    : !allowed ? CAP_TEXT
    : !counted ? STORAGE_TEXT
    : `¡Gracias! ${esc(task.praise)} +${MISSIONS[mission].paws} huellas esperan hasta que ${MISSIONS[mission].until}.`);
  if (!document.activeElement || document.activeElement === document.body) button.focus();   // the field that had the focus was redrawn
}

const FOLLOW_TRIES = 40, FOLLOW_EVERY_MS = 100;   // how long a share link waits for its card to be shown: four seconds
/**
 * A share link names its animal (?pet=Name#sponsor). Once the Sponsor tab has drawn its cards, that animal's card takes
 * the focus and scrolls into view. A card that is drawn but not shown yet cannot take the focus, so it is tried again.
 */
function followShareLink(tries = FOLLOW_TRIES) {
  const name = new URLSearchParams(location.search).get('pet');
  const card = name && location.hash === '#sponsor' && $$('#sp-list .pet').find(each => $('.pet-head b', each)?.textContent === name);
  if (!card) return;
  card.focus();
  if (document.activeElement !== card && tries) setTimeout(followShareLink, FOLLOW_EVERY_MS, tries - 1);
}

/** The labels of model/botfilter.json, which the English site shares, in Spanish. A label that is not listed is shown as it is. */
const BOT_ES = {
  'A script loop': 'A: script en bucle', 'B jittered timer': 'B: temporizador con variación', 'C automation framework': 'C: herramienta de automatización',
  'D stealth (unseen)': 'D: sigiloso (no visto antes)', 'E 3x replay (unseen)': 'E: repetición ×3 (no vista antes)',
  'No control': 'Sin control', 'Behaviour filter': 'Filtro de comportamiento',
  'Filter + cap of 5 actions per device per day': 'Filtro + límite de 5 acciones por dispositivo y día',
  'Filter + cap + pay-out only on verified actions (assumes 90% of fake ones fail)': 'Filtro + límite + pago solo por acciones verificadas (supone que el 90 % de las falsas no pasa)',
};

/** How an earlier, stricter check did on simulated attacks, and why it was taken out. */
function renderTestResults() {
  const bar = (label, share, digits) => `<div class="row"><span>${esc(BOT_ES[label] ?? label)}</span><div class="meter"><i style="width:${100 * share}%"></i></div><span class="val">${(100 * share).toFixed(digits).replace('.', ',')}%</span></div>`;
  $('#q-test').innerHTML = `<h3>Lo que aportaba una comprobación más estricta</h3>
    <p>No hay registros públicos de clics de PetFinder.my, así que una comprobación anterior se puso a prueba con sesiones simuladas. Era un modelo que leía también dónde se pulsaba un botón y cómo se movía el puntero. Ya no se usa: ponía en pausa a personas honradas cuyos toques caen justo en el centro, y solo cazaba los scripts que la comprobación de tiempos y los límites de abajo paran igualmente.</p>
    <span class="eyebrow">Atacantes simulados que cazaba el modelo anterior</span>
    <div class="rows">${Object.entries(bot.families).map(([family, result]) => bar(family, result.caught, 0)).join('')}</div>
    <p>A los scripts cuidadosos nunca se los cazó por su comportamiento. El dinero lo protegen el límite diario y el pago solo después de que la protectora confirme:</p>
    <span class="eyebrow">Parte del fondo de contrapartida que llega a los bots, en esa simulación</span>
    <div class="rows">${Object.entries(bot.pool_leak).map(([defence, leak]) => bar(capital(defence), leak, 1)).join('')}</div>
    <p class="note">Escenario: 1.000 cuentas, un 5 % de bots que intentan 200 acciones al día, 1 de cada 5 sigiloso. Los umbrales hay que recalibrarlos con registros reales antes del lanzamiento.</p>`;
}

/** Lays out the tab: status first, then the missions, the feed, and the bot demo folded away for those who look for it. */
function build() {
  $('#second').before($('#q-log'));
  $('#q-log').innerHTML = `<div class="q-strip" id="q-strip" role="group" aria-label="Tu estado en Paw Quest"></div>
    <p class="note q-paw">Una huella cuenta ayuda confirmada. Las huellas confirmadas liberan para la protectora el dinero de contrapartida del patrocinador (RM ${MATCH_RM} por acción, aquí simulado). Una huella no compra nada y no es un premio.</p>
    <div id="qmsg" class="card" role="status"></div><p id="q-live" class="q-live" role="status"></p>`;
  $('#quests').innerHTML = `<p class="wide q-cap" id="q-cap" hidden>${icon('alert')} ${CAP_TEXT} Cuentan hasta ${DAILY_CAP} acciones por dispositivo y día; lo que hagas ahora no cuenta.</p>
    <div id="q-missions" class="wide grid" tabindex="-1"></div>`;
  $('#quests').insertAdjacentHTML('afterend', `<div class="card" id="q-feed"><h3>Qué pasó después</h3>
      <ul id="q-feed-list" class="q-feed"></ul>
      <div class="demo"><span class="eyebrow">Control de la demo: haz de protectora</span><button class="ghost" id="q-verify">Simular la verificación</button></div></div>
    <details class="card" id="q-judges"><summary>Para el jurado: cómo se cazan los clics falsos</summary>
      <p>Estas comprobaciones del dispositivo solo paran la basura descuidada y los scripts rápidos; las copias recortadas de una foto, las capturas de una galería y un reloj del dispositivo cambiado pasan aquí, y se cazarían en el servidor comparando con las fotos guardadas y la hora del servidor.</p>
      <p>Cada botón de misión registra cuándo se pulsó, y nada más. Las pulsaciones que llegan una tras otra más rápido de lo que una persona pasa de una tarea a la siguiente (normalmente con menos de ${FAST_GAP_MS} ms entre ellas) se ponen en pausa ${PAUSE_S} segundos. No se lee dónde se pulsó un botón: un toque justo en el centro es lo que producen las pantallas táctiles, los pulsadores de accesibilidad y el control por voz. Una pausa nunca borra lo que se envió antes.</p>
      <p>Desde el teclado, una tarea solo cuenta ${MIN_TASK_MS / 1000} segundos después de que se tocaran por primera vez sus campos y después de la última acción que contó: nadie escribe ni elige más rápido. Una pulsación prematura no pierde nada y recibe el tiempo que hay que esperar. Cada acción queda pendiente hasta que la protectora la confirma, y el límite diario frena lo que se cuele.</p>
      <p>Lo que esta demo no puede parar: en la demo los contadores viven en este navegador; en producción viven en el servidor. Quien edite el almacenamiento del navegador los cambia aquí.</p>
      <p>Puntuación de tiempos de tus últimas pulsaciones: <b id="q-score"></b>. Las pulsaciones se ponen en pausa a partir de ${String(bot.threshold).replace('.', ',')}.</p>
      <div class="demo"><span class="eyebrow">Haz de atacante: pulsaciones regulares, cada 120 ms</span><button class="ghost" id="q-bot">Simular un script</button></div>

      <p id="q-bot-out" role="status"></p></details>`);
  $('#q-judges').append($('#q-test'));
  $('#q-test').classList.remove('card');
}

/** @param {object} botModel parsed model/botfilter.json */
export function initQuest(botModel) {
  bot = botModel;
  load();
  build();
  renderMissions();
  paint();
  document.addEventListener('visibilitychange', () => { if (!document.hidden) paint(); });   // a tab left open overnight starts a new day
  // Another tab of this browser counted, verified or reset something: show it here at once.
  addEventListener('storage', e => { if (e.key === null || e.key.startsWith('fbes_quest')) { refresh(); renderMissions(); paint(); } });
  // The toast repeats the status card while the card is out of view; once the card is seen, the same words twice are one too many.
  new IntersectionObserver(entries => { if (entries.at(-1).isIntersecting) hideToast(); }, {threshold: 1}).observe($('#qmsg'));
  setTimeout(followShareLink);   // the Sponsor tab draws its cards after this screen has started
  $('#quests').addEventListener('change', e => {
    if (e.target.id === 'q-share-pet') showShareText();
    if (e.target.id === 'q-rewrite-pet') showRewritePet();
  });
  $('#quests').addEventListener('input', e => {
    began[e.target.closest('.quest').id.slice(2)] ??= performance.now();   // the work on this task starts here
    if (e.target.id === 'q-rewrite-text') showWordCount();
    if (e.target.id.endsWith('-contact')) hintContact(e.target);
    (e.target.closest('[role=radiogroup]') ?? e.target).removeAttribute('aria-invalid');   // the field is being corrected
  });
  $('#quests').addEventListener('submit', e => e.preventDefault());   // Enter in a field presses the card's button, which is handled below
  $('#quests').addEventListener('click', e => {
    const button = e.target.closest('[data-mission]'), other = e.target.closest('[data-via]'), press = {t: performance.now(), keyed: e.detail === 0};   // a keyboard activation has no click count
    if (button) hand(button.dataset.mission, press);
    else if (other) hand('share', press, other.dataset.via);   // the WhatsApp link opens by itself; here it is counted by the rules of a share
  });
  $('#q-verify').onclick = () => { const message = verify(); paint(); say(message); };
  $('#q-bot').onclick = () => { $('#q-bot-out').innerHTML = simulateScript(); paint(); };
  renderTestResults();
}
