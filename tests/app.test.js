// node --test tests/app.test.js
const test = require('node:test');
const assert = require('node:assert');
const a = require('../site/app.js');

const NOW = Date.parse('2026-12-29T12:00:00Z');
const ago = (min) => new Date(NOW - min * 60000).toISOString().replace('.000', '');
const story = (o) => Object.assign({ id: 's' + Math.random(), tp: '', o: 5, n: 10, os: ['BBC News', 'NPR'], cat: 'world', sc: 'w', score: 3, first: ago(300), last: ago(10) }, o);

test('a story you have not seen is new, a seen one is not', () => {
  const s = story({ id: 'x' });
  assert.equal(a.storyState(s, {}), 'new');
  assert.equal(a.storyState(s, { x: { t: NOW, n: 10 } }), '');
});

test('a seen story comes back only when a lot was added since', () => {
  const s = story({ id: 'x', tp: 't', n: 20 });
  assert.equal(a.storyState(s, { t: { t: NOW - 3600000, n: 18 } }), '');
  assert.equal(a.storyState(s, { t: { t: NOW - 3600000, n: 12 } }), 'update');
  assert.equal(a.storyState(story({ id: 'x', tp: 't', n: 20, last: ago(120) }), { t: { t: NOW - 3600000, n: 12 } }), '', 'nothing new after it was read');
});

test('the brief is finite and leaves sport out unless asked', () => {
  const many = Array.from({ length: 30 }, (_, i) => story({ id: 'n' + i }));
  assert.equal(a.makeBrief(many, {}, 'all', [], false).fresh.length, 12);
  const sport = [story({ id: 'sp', cat: 'sports' })];
  assert.equal(a.makeBrief(sport, {}, 'all', [], false).fresh.length, 0);
  assert.equal(a.makeBrief(sport, {}, 'all', [], true).fresh.length, 1);
  assert.equal(a.makeBrief(sport, {}, 'sports', [], false).fresh.length, 1);
});

test('small stories stay out of the main brief but show in their section', () => {
  const s = [story({ id: 'i', sc: 'i', o: 2, score: 1.2 })];
  assert.equal(a.makeBrief(s, {}, 'all', [], false).fresh.length, 0);
  assert.equal(a.makeBrief(s, {}, 'i', [], false).fresh.length, 1);
  assert.equal(a.makeBrief(s, {}, 'w', [], false).fresh.length, 0);
});

test('a story only muted outlets wrote about is hidden', () => {
  const s = [story({ id: 'm', os: ['NPR'] })];
  assert.equal(a.makeBrief(s, {}, 'all', ['NPR'], false).fresh.length, 0);
});

test('following matches whole words in headlines', () => {
  const it = (id, title, cl) => ({ id, title, cl: cl || id, summary: '', source: 'BBC News', published: ago(5), cats: ['world'], lang: 'en' });
  const items = [it('1', 'Tata Steel to cut jobs in Wales', 'c1'), it('2', 'Batatas are cheap this year'), it('3', 'Thousands of jobs go at steel works', 'c1'), it('4', 'What the U.S. (and AT&T) said')];
  assert.deepEqual(a.follows(items, 'tata').map((i) => i.id), ['1', '3'], 'the word, plus the rest of that story');
  assert.deepEqual(a.follows(items, 'AT&T').map((i) => i.id), ['4']);
  assert.deepEqual(a.follows(items, '(and').map((i) => i.id), ['4'], 'no crash on special characters');
});

test('top stories: several outlets, biggest and freshest first', () => {
  const g = (id, n, min) => ({ id, sources: Array.from({ length: n }, (_, i) => 's' + i), at: ago(min) });
  assert.deepEqual(a.topGroups([g('one', 1, 1), g('small', 2, 5), g('big', 9, 60), g('old', 12, 60 * 40)], NOW).map((x) => x.id), ['big', 'small']);
});

test('government press releases only appear under Politics', () => {
  const x = { id: 'p', title: 'T', source: 'PIB', type: 'government', cats: ['politics'], scope: 'national', lang: 'en' };
  const f = (cat) => a.filterItems([x], { scope: 'national', cat }).length;
  assert.equal(f('all'), 0); assert.equal(f('politics'), 1);
});

test('time words', () => {
  assert.equal(a.away(59 * 60000), '59 minutes'); assert.equal(a.away(3600000), '1 hour'); assert.equal(a.away(50 * 3600000), '2 days');
  assert.equal(a.timeAgo(ago(0.5), NOW), 'just now'); assert.equal(a.timeAgo(ago(125), NOW), '2h ago');
});

test('only web links are ever opened', () => {
  assert.equal(a.safeUrl('javascript:alert(1)'), '#'); assert.equal(a.safeUrl('https://x.test/a'), 'https://x.test/a');
});

test('an alert finds its story again after the story got another number', () => {
  const stories = [story({ id: 'n1', tp: 'T' }), story({ id: 'x9' })];
  const items = [{ id: 'r1', cl: 'c1', tp: 'T' }, { id: 'r2', cl: 'x9', tp: '' }];
  assert.equal(a.findStory(stories, [], ['', 'x9']).id, 'x9');
  assert.equal(a.findStory(stories, items, ['', 'r1']).id, 'n1', 'it joined a bigger topic');
  assert.equal(a.findStory(stories, items, ['old', 'r2']).id, 'x9', 'it was merged into another story');
  assert.equal(a.findStory(stories, items, ['', 'gone']), undefined);
});

test('reading aloud never stops in the middle of a sentence', () => {
  assert.equal(a.wholeSentences('Short and complete.'), 'Short and complete.');
  assert.equal(a.wholeSentences('The president said the strike hit two ports near the capital. More could follow if the\u2026'), 'The president said the strike hit two ports near the capital.');
  assert.equal(a.wholeSentences('Zelensky says intelligence shows a new massive strike is planned this\u2026'), '');
});
