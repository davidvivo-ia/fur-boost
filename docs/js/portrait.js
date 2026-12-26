/**
 * Drawn pet portraits. The demo never shows a real animal or a competition photo, so every pet gets a small
 * illustration built from its own listing: species, coat colour and age, and a handful of details picked from its
 * name (ears, markings, eyes, a collar, the backdrop), so the same pet always looks the same and two pets rarely do.
 */

/** Coat colours of the PetFinder.my colour table: [coat, shade for ears and patches, light for muzzle and bib]. */
const COATS = {
  1: ['#4f4640', '#2f2925', '#8a7d74'],   // black
  2: ['#9a6642', '#6f452b', '#e3c3a4'],   // brown
  3: ['#dc9a45', '#b67628', '#f8e2bd'],   // golden
  4: ['#ecc76c', '#cfa243', '#fbf0cf'],   // yellow
  5: ['#f0dcbb', '#d9bd92', '#fffaf0'],   // cream
  6: ['#a3a6ad', '#7c8088', '#e6e8ec'],   // gray
  7: ['#fbf6ef', '#e3d8ca', '#ffffff'],   // white
};
const BACKDROPS = ['#ffe1cc', '#d9f0e0', '#d8e8fd', '#fde3ec', '#fff0c2', '#e6e1fb'];
const COLLARS = ['#e4572e', '#2a9d8f', '#3a86c8', '#8e5bd0'], IRISES = ['#86b96a', '#e3a92f', '#6fa8dc'];
const INK = '#2b2420', BLUSH = '#f4978e', NOSE_PINK = '#e8857c';

/** A small stable hash of the pet's name: the same name always gives the same details. */
function seedOf(text) {
  let h = 2166136261;
  for (const ch of String(text)) h = Math.imul(h ^ ch.charCodeAt(0), 16777619);
  return h >>> 0;
}

/** A shape and its mirror image across the middle of the face. */
const pair = shape => `${shape}<g transform="matrix(-1 0 0 1 120 0)">${shape}</g>`;
const cheeks = y => pair(`<circle cx="35" cy="${y}" r="6" fill="${BLUSH}" opacity=".35"/>`);
const collar = (colour, y) => `<ellipse cx="60" cy="${y}" rx="25" ry="9" fill="${colour}"/><circle cx="60" cy="${y + 9}" r="4.2" fill="#f2c14e" stroke="${INK}" stroke-opacity=".25"/>`;

/** Eyes: 0 and 1 bright and round, 2 happily shut, 3 round under gentle brows. A cat's open eye has a coloured iris. */
function eyes(kind, y, dx, r, iris) {
  if (kind === 2) return pair(`<path d="M${60 - dx - r} ${y + 1} q${r} ${-r * 1.5} ${r * 2} 0" fill="none" stroke="${INK}" stroke-width="2.4" stroke-linecap="round"/>`);
  const ball = iris
    ? `<ellipse cx="${60 - dx}" cy="${y}" rx="${r}" ry="${r * 1.2}" fill="${iris}"/><ellipse cx="${60 - dx}" cy="${y}" rx="${r * .5}" ry="${r}" fill="${INK}"/>`
    : `<circle cx="${60 - dx}" cy="${y}" r="${r}" fill="${INK}"/>`;
  const brow = kind === 3 ? `<path d="M${60 - dx - r} ${y - r - 4} l${r * 1.6} -2.5" stroke="${INK}" stroke-width="1.8" stroke-linecap="round" opacity=".6"/>` : '';
  return pair(ball + brow) + [-dx, dx].map(x => `<circle cx="${60 + x + r * .35}" cy="${y - r * .4}" r="${r * .33}" fill="#fff"/>`).join('');
}

function dog([coat, shade, light], seed, age) {
  const ears = [
    `<path d="M34 30 L24 6 L52 22 Z" fill="${shade}"/>`,                                                             // upright
    `<path d="M31 26 C12 26 8 52 16 70 C22 78 32 72 33 60 Z" fill="${shade}"/>`,                                     // long and floppy
    `<path d="M36 32 L20 12 L52 20 Z" fill="${shade}"/><path d="M20 12 L40 15 L27 31 Z" fill="${INK}" opacity=".28"/>`,   // folded at the tip
    `<circle cx="33" cy="27" r="13" fill="${shade}"/><circle cx="33" cy="27" r="6.5" fill="${NOSE_PINK}" opacity=".55"/>`,   // small and round
  ][seed % 4];
  const mark = [
    '',
    `<ellipse cx="44" cy="52" rx="13" ry="14" fill="${shade}" opacity=".85"/>`,                                     // a patch over one eye
    `<path d="M60 18 C67 18 66 44 64 64 L56 64 C54 44 53 18 60 18 Z" fill="${light}"/>`,                             // a blaze down the nose
    pair(`<ellipse cx="45" cy="43.5" rx="4.2" ry="2.6" fill="${light}"/>`),                                         // eyebrow dots
    `<path d="M60 18 C86 18 94 38 94 58 C94 72 90 82 84 89 C68 80 61 56 60 18 Z" fill="${shade}" opacity=".7"/>`,   // half a mask
    '',
  ][(seed >>> 2) % 6];
  const freckles = (seed >>> 5) % 3 === 0 ? pair(`<path d="M48 78 h.01 M44 82 h.01 M50 84 h.01" stroke="${INK}" stroke-width="2" stroke-linecap="round" opacity=".4"/>`) : '';
  const tongue = (seed >>> 7) % 2 ? `<path d="M55 86 h10 v6 a5 5 0 0 1 -10 0 Z" fill="${BLUSH}"/>` : '';
  return `${(seed >>> 8) % 3 ? collar(COLLARS[(seed >>> 10) % 4], 96) : ''}${pair(ears)}
    <path d="M60 18 C86 18 94 38 94 58 C94 86 78 100 60 100 C42 100 26 86 26 58 C26 38 34 18 60 18 Z" fill="${coat}"/>${mark}
    <ellipse cx="60" cy="76" rx="20" ry="16" fill="${age >= 84 ? '#efebe6' : light}"/>${freckles}${cheeks(70)}${eyes((seed >>> 12) % 4, 54, 15, age <= 6 ? 5.6 : 4.6)}
    <path d="M52 68 h16 a3 3 0 0 1 2 5 l-7 7 a4 4 0 0 1 -6 0 l-7 -7 a3 3 0 0 1 2 -5 Z" fill="${INK}"/>
    <path d="M60 80 v5 M60 85 c-4 5 -10 4 -12 0 M60 85 c4 5 10 4 12 0" fill="none" stroke="${INK}" stroke-width="2.2" stroke-linecap="round"/>${tongue}`;
}

function cat([coat, shade, light], seed, age) {
  const pointed = (seed >>> 2) % 6 === 4;   // darker ears and mask, as on a Siamese
  const mark = [
    '',
    `<path d="M60 26 v12 M50 28 l2 10 M70 28 l-2 10" stroke="${shade}" stroke-width="4" stroke-linecap="round" fill="none"/>` +
      pair(`<path d="M24 60 l10 2 M25 68 l9 0" stroke="${shade}" stroke-width="3" stroke-linecap="round"/>`),                // tabby
    `<path d="M60 60 C74 60 82 76 78 92 C70 100 50 100 42 92 C38 76 46 60 60 60 Z" fill="${light}"/>`,                       // a white bib
    `<path d="M60 22 C40 22 26 34 23 52 C36 62 52 56 60 44 Z" fill="${shade}" opacity=".9"/><path d="M76 26 C90 32 97 46 98 58 C88 58 80 50 78 40 Z" fill="${NOSE_PINK}" opacity=".5"/>`,   // patches
    `<ellipse cx="60" cy="72" rx="19" ry="17" fill="${shade}" opacity=".55"/>`,                                              // a mask
    `<path d="M60 22 C66 22 65 48 63 66 L57 66 C55 48 54 22 60 22 Z" fill="${light}"/>`,                                     // a blaze
  ][(seed >>> 2) % 6];
  const ears = pair(`<path d="M27 46 L24 8 L52 26 Z" fill="${pointed ? shade : coat}"/><path d="M30 34 L29 17 L43 27 Z" fill="${NOSE_PINK}" opacity=".8"/>` +
    (seed % 3 === 0 ? `<path d="M24 8 l-3 -6 M24 8 l3 -7" stroke="${shade}" stroke-width="2" stroke-linecap="round"/>` : ''));   // tufts on some
  return `${(seed >>> 8) % 3 === 0 ? collar(COLLARS[(seed >>> 10) % 4], 95) : ''}${ears}
    <path d="M60 22 C88 22 98 42 98 62 C98 86 80 100 60 100 C40 100 22 86 22 62 C22 42 32 22 60 22 Z" fill="${coat}"/>${mark}
    <ellipse cx="60" cy="80" rx="15" ry="11" fill="${light}"/>${cheeks(74)}${eyes((seed >>> 12) % 4, 58, 16, age <= 6 ? 6.2 : 5.2, IRISES[(seed >>> 14) % 3])}
    <path d="M55 72 h10 l-5 6 Z" fill="${NOSE_PINK}"/>
    <path d="M60 78 v3 M60 81 c-3 4 -8 3 -9 0 M60 81 c3 4 8 3 9 0" fill="none" stroke="${INK}" stroke-width="2" stroke-linecap="round"/>
    ${pair(`<path d="M40 76 l-17 -4 M40 81 l-17 3" stroke="${INK}" stroke-width="1.4" stroke-linecap="round" opacity=".55"/>`)}`;
}

/**
 * The portrait of a pet as an SVG string. The backdrop is one group (class `bd`), which the dark theme dims.
 * @param {{name?: string, Type: number, Color1?: number, Age?: number}} pet `Age` in months; a puppy or kitten gets larger eyes, a senior dog a grey muzzle
 * @param {'round' | 'banner'} shape `round` is the small avatar, `banner` fills the top of a card
 */
export function portrait(pet, shape = 'round') {
  const seed = seedOf(pet.name || 'pet'), coat = COATS[pet.Color1] || COATS[seed % 7 + 1], age = pet.Age === undefined || pet.Age === '' ? 24 : +pet.Age;
  const back = BACKDROPS[seed % BACKDROPS.length], face = (+pet.Type === 2 ? cat : dog)(coat, seed >>> 3, age);
  if (shape === 'banner') {
    const scene = [
      '<circle cx="40" cy="20" r="34" fill="#fff" opacity=".35"/><circle cx="214" cy="104" r="46" fill="#fff" opacity=".3"/>',                   // bubbles
      '<ellipse cx="120" cy="150" rx="210" ry="62" fill="#fff" opacity=".4"/><circle cx="204" cy="28" r="16" fill="#fff" opacity=".45"/>',       // a hill and a sun
      '<path d="M-60 120 L60 -40 h44 L-16 120 Z M150 120 L270 -40 h30 L180 120 Z" fill="#fff" opacity=".28"/>',                                  // slanted light
    ][(seed >>> 16) % 3];
    return `<svg class="portrait banner" viewBox="0 0 240 120" aria-hidden="true">
      <g class="bd"><rect x="-2000" y="-2000" width="4240" height="4120" fill="${back}"/>${scene}</g>
      <g transform="translate(60 8)">${face}</g></svg>`;
  }
  return `<svg class="portrait" viewBox="0 0 120 120" aria-hidden="true"><circle class="bd" cx="60" cy="60" r="60" fill="${back}"/><g transform="translate(9 12) scale(.85)">${face}</g></svg>`;
}
