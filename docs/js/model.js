/**
 * The long-stay risk model, scored on the device.
 *
 * This file has no DOM code, so the browser and the Node tests (tests/model.test.mjs) run the very same functions.
 * Three pieces, all exported by train/app_model_v2.py:
 *   - 400 gradient-boosted trees (model/longstay_trees.json) that read 29 form inputs and two scores;
 *   - a text score: logistic model on a 2,000-term TF-IDF of the name and description (model/text_model.json);
 *   - a photo score, computed by the photo picker (photo.js) and passed in as `photo_score`.
 */

/** Value of photo_score when the listing has no scored cover photo. */
export const NO_PHOTO = -1;

/** Breed code of "Mixed Breed" in the PetFinder.my breed table. */
const MIXED_BREED = 307;

/** Tokens of the text model: runs of two or more letters or digits, lower-cased (same pattern as train/listing.py). */
const TOKEN = /[a-z0-9]{2,}/g;

/**
 * Parts of a listing the explanation groups together. Each entry: [label, columns swapped for their typical values].
 * The species is not a group: a listing is compared with the typical listing of its own species.
 * Second breed and extra colours are left out because the form does not ask for them.
 */
const GROUPS = [
  ['Age', ['Age']],
  ['Breed', ['Breed1', 'pure_breed']],
  ['Colour, size and fur', ['Color1', 'MaturitySize', 'FurLength']],
  ['Gender and group size', ['Gender', 'Quantity']],
  ['Health and care', ['Health', 'vacc_yes', 'deworm_yes', 'steril_yes']],
  ['Fee', ['Fee']],
  ['State', ['State']],
  ['Photos and videos', ['photos', 'videos']],
  ['Description', ['desc_words', 'kw_vacc', 'kw_train', 'kw_play', 'kw_gentle', 'kw_urgent', 'kw_kids', 'text_score']],
  ['Name', ['has_name']],
  ['Cover photo', ['photo_score']],
  ['Listings by this shelter', ['rescuer_listings']],
];

/**
 * Everything a rescuer can change by editing the listing rather than by caring for the animal. A sponsorship goal must
 * not depend on these: otherwise deleting the photos or the description would raise the money a listing can ask for.
 */
const LISTING_EFFORT = ['photos', 'videos', 'desc_words', 'kw_vacc', 'kw_train', 'kw_play', 'kw_gentle', 'kw_urgent', 'kw_kids',
  'text_score', 'has_name', 'photo_score', 'rescuer_listings'];

const sigmoid = z => 1 / (1 + Math.exp(-z));
const wordCount = text => (text.trim() ? text.trim().split(/\s+/).length : 0);

/**
 * Builds the scorer from the three model files.
 * @param {{meta: object, trees: object, text: object}} files parsed JSON of model_meta, longstay_trees and text_model
 */
export function createModel({meta, trees, text, week, month}) {
  const column = new Map(meta.cols.map((name, i) => [name, i]));
  const termIndex = new Map(text.terms.map((term, i) => [term, i]));
  const outcomeWords = new Set(text.drop);   // "adopted", "rehomed"...: written once the outcome is known, so never read
  const keywords = Object.entries(meta.kw).map(([name, pattern]) => [name, new RegExp(pattern)]);
  const forestOf = t => ({
    roots: t.roots,
    feature: Int8Array.from(t.f),      // column tested at each node, or -1 at a leaf
    value: Float32Array.from(t.t),     // threshold at a node, or the leaf's contribution
    yes: Int32Array.from(t.y),         // next node when value <= threshold (or the value is missing)
    no: Int32Array.from(t.n),
  });
  const forest = forestOf(trees);
  const soon = week && month ? {week: forestOf(week), month: forestOf(month)} : null;   // "home within a week / a month"

  /** Chance (0 to 1) that the text of a listing belongs to a long-stayer, read from the words alone. */
  function textScore(name, description) {
    const tokens = (`${name || ''} . ${description || ''}`.toLowerCase().match(TOKEN) || []).filter(t => !outcomeWords.has(t));
    const counts = new Map();
    const count = term => {
      const j = termIndex.get(term);
      if (j !== undefined) counts.set(j, (counts.get(j) || 0) + 1);
    };
    tokens.forEach((token, i) => {
      count(token);
      if (i + 1 < tokens.length) count(`${token} ${tokens[i + 1]}`);
    });
    // Sublinear term frequency times idf, L2-normalised: the same weighting as scikit-learn's TfidfVectorizer.
    let dot = 0, norm = 0;
    for (const [j, n] of counts) {
      const weight = (1 + Math.log(n)) * text.idf[j];
      dot += weight * text.coef[j];
      norm += weight * weight;
    }
    return sigmoid(text.b + (norm ? dot / Math.sqrt(norm) : 0));
  }

  /**
   * Turns a listing into the model's input row. Fields a caller sets explicitly (desc_words, kw_*, text_score,
   * photo_score) win over the ones derived from the text, which is how "what if" edits are scored.
   */
  function vector(listing) {
    const description = (listing.desc || '').toLowerCase();
    const row = {
      ...listing,
      Breed2: 0, Color2: 0, Color3: 0,
      desc_words: listing.desc_words ?? wordCount(description),
      pure_breed: +listing.Breed1 !== MIXED_BREED ? 1 : 0,
      photo_score: listing.photo_score ?? NO_PHOTO,
      text_score: listing.text_score ?? textScore(listing.name, listing.desc),
    };
    for (const [name, pattern] of keywords) row[name] = listing[name] ?? (pattern.test(description) ? 1 : 0);
    return meta.cols.map(name => +row[name] || 0);
  }

  /** Chance (0 to 1) of waiting 100+ days for one input row; with another forest, the chance that forest was trained on. */
  function riskOfVector(row, {roots, feature, value, yes, no} = forest) {
    const x = Float32Array.from(row);
    let sum = 0;
    for (let node of roots) {
      while (feature[node] >= 0) {
        const v = x[feature[node]];
        node = v <= value[node] || Number.isNaN(v) ? yes[node] : no[node];
      }
      sum += value[node];
    }
    return sigmoid(sum);
  }

  const risk = listing => riskOfVector(vector(listing));

  /**
   * Which parts of a listing move its estimate, compared with the typical listing of the same species.
   * Each part is swapped for its typical values, one at a time, and the change in the estimate is read off.
   * @returns {{typicalRisk: number, parts: {label: string, delta: number}[]}} delta > 0 raises the risk
   */
  function explain(listing) {
    const typical = meta.typical[String(listing.Type)];
    const row = vector(listing), base = riskOfVector(row);
    const hasCover = row[column.get('photo_score')] !== NO_PHOTO;
    const parts = [];
    for (const [label, cols] of GROUPS) {
      if (label === 'Cover photo' && !hasCover) continue;   // nothing was read, so there is nothing to explain
      const swapped = [...row];
      for (const name of cols) swapped[column.get(name)] = typical[name];
      parts.push({label, delta: base - riskOfVector(swapped)});
    }
    parts.sort((a, b) => Math.abs(b.delta) - Math.abs(a.delta));
    return {typicalRisk: riskOfVector(meta.cols.map(name => typical[name])), parts};
  }

  /**
   * Long-wait risk read from the animal alone (species, age, breed, size, health, care, fee, state): how the listing
   * is written is replaced by the typical listing of the species. Sponsorship goals are priced from this number.
   */
  function needRisk(listing) {
    const typical = meta.typical[String(listing.Type)], row = vector(listing);
    for (const name of LISTING_EFFORT) row[column.get(name)] = typical[name];
    return riskOfVector(row);
  }

  /**
   * The waiting curve of one input row: chance of being home by day 7, 30 and 90, and the expected days of waiting
   * counted up to day 100. The curve is forced to rise, as in train/app_model_v2.py.
   */
  function curveOfVector(row) {
    const {mid, first_week_days: firstWeek} = meta.curve;
    const week = riskOfVector(row, soon.week), month = Math.max(week, riskOfVector(row, soon.month));
    const by90 = Math.max(month, 1 - riskOfVector(row));
    const days = week * firstWeek + (month - week) * mid[2] + (by90 - month) * mid[3] + (1 - by90) * mid[4];
    return {week, month, by90, days};
  }

  const curve = listing => curveOfVector(vector(listing));

  return {meta, textScore, vector, riskOfVector, risk, needRisk, explain, curve, curveOfVector};
}

/**
 * Fetches the model files and builds the scorer.
 * @param {(name: string) => Promise<object>} getJson loads model/<name>.json
 */
export async function loadModel(getJson) {
  const [meta, trees, text, week, month] = await Promise.all(['model_meta', 'longstay_trees', 'text_model', 'home_week_trees', 'home_month_trees'].map(getJson));
  return createModel({meta, trees, text, week, month});
}
