// Unit tests for the scorer the browser uses (docs/js/model.js). No browser needed:  node --test tests/
// The expected values come from the Python models (train/app_model_v2.py writes both fixtures).
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createModel, NO_PHOTO} from '../docs/js/model.js';

const json = path => JSON.parse(readFileSync(new URL(path, import.meta.url)));
const model = createModel({meta: json('../docs/model/model_meta.json'), trees: json('../docs/model/longstay_trees.json'), text: json('../docs/model/text_model.json'),
  week: json('../docs/model/home_week_trees.json'), month: json('../docs/model/home_month_trees.json')});
const listing = {Type: 1, name: 'Coco', Age: 24, Breed1: 307, Gender: 1, Color1: 1, MaturitySize: 2, FurLength: 1, Health: 1, Quantity: 1, Fee: 0,
  State: 41326, vacc_yes: 0, deworm_yes: 0, steril_yes: 0, photos: 1, videos: 0, rescuer_listings: 1, has_name: 1, desc: ''};

test('the tree scorer matches LightGBM on the fixture rows', () => {
  const {rows, risk, cols} = json('./fixtures/risk_scores.json');
  assert.deepEqual(cols, model.meta.cols);
  rows.forEach((row, i) => assert.ok(Math.abs(model.riskOfVector(row) - risk[i]) < 1e-5, `row ${i}: ${model.riskOfVector(row)} vs ${risk[i]}`));
});

test('the text score matches scikit-learn on made-up texts', () => {
  for (const {name, desc, score} of json('./fixtures/text_scores.json')) {
    assert.ok(Math.abs(model.textScore(name, desc) - score) < 1e-6, `${name}: ${model.textScore(name, desc)} vs ${score}`);
  }
});

test('words about the outcome are never read', () => {
  assert.equal(model.textScore('Lucky', 'A calm dog.'), model.textScore('Lucky (ADOPTED)', 'A calm dog. Update: adopted, rehomed, reserved.'));
});

test('a listing becomes one value per model column', () => {
  const row = model.vector({...listing, desc: 'Playful and toilet trained.'});
  const at = name => row[model.meta.cols.indexOf(name)];
  assert.equal(row.length, model.meta.cols.length);
  assert.equal(at('desc_words'), 4);
  assert.equal(at('kw_train'), 1);
  assert.equal(at('kw_play'), 1);
  assert.equal(at('pure_breed'), 0);
  assert.equal(at('photo_score'), NO_PHOTO);
});

test('monotone levers never raise the risk', () => {
  const base = model.risk(listing);
  assert.ok(base > 0 && base < 1);
  for (const edit of [{photos: 5}, {videos: 1}, {desc_words: 80}, {deworm_yes: 1}, {vacc_yes: 1}]) {
    assert.ok(model.risk({...listing, ...edit}) <= base + 1e-9, JSON.stringify(edit));
  }
});

test('the explanation compares with the typical listing of the same species', () => {
  const typical = model.meta.typical['1'];
  const same = model.explain({...typical, name: 'x', desc: '', desc_words: typical.desc_words, text_score: typical.text_score, photo_score: typical.photo_score});
  assert.ok(same.parts.every(part => Math.abs(part.delta) < 1e-9), 'a typical listing has nothing to explain');
  const old = model.explain({...listing, Age: 120});
  assert.ok(old.parts.find(part => part.label === 'Age').delta > 0, 'an old dog is riskier than a typical one');
  assert.ok(!old.parts.some(part => part.label === 'Cover photo'), 'no cover photo, so no cover photo bar');
});

test('a worse listing cannot raise the sponsorship goal', () => {
  const full = {...listing, photos: 5, videos: 1, desc: 'Gentle, playful boy. Toilet trained, great with kids. Vaccinated.', photo_score: 0.2};
  const stripped = {...listing, name: '', has_name: 0, photos: 0, videos: 0, desc: ''};
  assert.ok(model.risk(stripped) > model.risk(full), 'the listing risk does react to a stripped listing');
  assert.equal(model.needRisk(stripped), model.needRisk(full), 'the need behind the goal does not');
  assert.ok(model.needRisk({...listing, Age: 120}) > model.needRisk({...listing, Age: 2}), 'the need still follows the animal');
});

test('the waiting curve matches LightGBM, rises with time and gives days between 0 and 100', () => {
  const {rows, week, month, days} = json('./fixtures/risk_scores.json');
  rows.forEach((row, i) => {
    const c = model.curveOfVector(row);
    assert.ok(Math.abs(c.week - week[i]) < 1e-5 && Math.abs(c.month - Math.max(week[i], month[i])) < 1e-5, `row ${i}`);
    assert.ok(Math.abs(c.days - days[i]) < 1e-3, `row ${i}: ${c.days} vs ${days[i]}`);
    assert.ok(c.week <= c.month && c.month <= c.by90 && c.days >= 0 && c.days <= 100);
  });
});

test('an older dog is expected to wait longer than a puppy', () => {
  assert.ok(model.curve({...listing, Age: 96}).days > model.curve({...listing, Age: 2}).days);
});
