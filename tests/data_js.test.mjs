// The page's data layer (web/data.js) against sites the build wrote, run in Node as the page runs it, with `window`
// and a `fetch` that answers from a directory as GitHub Pages does: a file as it is on disk, 404 for one that is not
// there. tests/test_data_js.py builds them: TAU_SITE, the fixture's site as the build writes it; TAU_SITE_BEFORE, the
// same as a build from before 2026-12-08 wrote it (only the module files packed, no `packed` in meta.json, and none
// of the library's examples, which builds read from 2026-12-09); and TAU_SITE_PLAIN, every file plain while
// meta.json still says which are packed, a page and a build that disagree.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, existsSync, statSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';

const HERE = dirname(fileURLToPath(import.meta.url));
const SOURCE = readFileSync(join(HERE, '..', 'web', 'data.js'), 'utf8');
const {TAU_SITE: SITE, TAU_SITE_BEFORE: BEFORE, TAU_SITE_PLAIN: PLAIN} = process.env;

/* data.js in a fresh context, its fetch answering from `root`; `asked` records each name asked for and its status. */
function load(root, {hide = []} = {}) {
  const asked = [];
  const fetch = async url => {
    const path = String(url).replace(/^data\//, '');
    const file = join(root, 'data', path);
    const there = !hide.some(re => re.test(path)) && existsSync(file) && statSync(file).isFile();
    asked.push([path, there ? 200 : 404]);
    return there ? new Response(readFileSync(file), {status: 200}) : new Response('Not Found', {status: 404});
  };
  const window = {};
  vm.runInContext(SOURCE, vm.createContext({window, fetch, Response, Blob, TextDecoder, DecompressionStream,
                                           Uint8Array, Math, Promise, Map, Set, JSON, Error, Object}));
  return {data: window.TauData, asked};
}

/* Everything a page reads, through TauData, as the pages ask for it. */
async function readAll(data) {
  const meta = await data.meta();
  assert.ok(meta.shards && meta.counts);
  const d = await data.decl('Fixture.triple_pos');
  assert.equal(d.node.name, 'Fixture.triple_pos');
  assert.ok(d.entry && d.entry.name === 'Fixture.triple_pos' && Array.isArray(d.module.decls));
  const modules = await data.modules();
  const m = await data.moduleByName(modules[0][0]);
  assert.ok(m && m.file && Array.isArray(m.file.decls));
  const out = {search: await data.search(), titles: await data.titles(), reviewed: await data.reviewed(),
               activity: await data.activity(), upstream: await data.upstream(), named: await data.named(), modules,
               node: await data.node(await data.idOf('Fixture.triple')), standard: await data.standard('Fixture.triple')};
  assert.ok(out.search.length > 0 && out.titles.length === out.search.length && out.standard && out.standard.text);
  return out;
}

test('the sites are given', () => {
  for (const s of [SITE, BEFORE, PLAIN]) assert.ok(s && existsSync(join(s, 'data', 'meta.json')), s);
});

test('as the build writes it: the packed files are asked for packed, and every one is there', async () => {
  const {data, asked} = load(SITE);
  await readAll(data);
  assert.deepEqual(asked.filter(([, status]) => status !== 200), []);
  for (const family of [/^nodes\//, /^names\//, /^search\.json/, /^titles\.json/, /^m\//]) {
    assert.ok(asked.some(([p]) => family.test(p) && p.endsWith('.gz')), String(family));
  }
  assert.ok(asked.some(([p]) => p.startsWith('standard/') && p.endsWith('.json')), 'the standard reviews stay plain');
});

test('the examples of a declaration, from the shard of its id, packed', async () => {
  const {data, asked} = load(SITE);
  const id = await data.idOf('Fixture.double');
  const ex = await data.examples(id);
  assert.equal(ex.commit, (await data.meta()).library.commit);
  assert.equal(ex.n, 2);
  assert.deepEqual(ex.list.map(x => [x.file, x.line, x.end, x.statement]),
                   [['Fixture/Uses.lean', 28, 29, 'example : double 3 = 6'],
                    ['Fixture/Uses.lean', 32, 33, 'example (n : Nat) (h : IsDouble n (double n)) :\n    double n + n = triple n']]);
  assert.equal(ex.list[0].doc, '*test_double_three*: the double of three.');
  // the roadmap Check it carries the tag of, its targets, and those targets' tagged Checks
  assert.deepEqual(ex.list[0].checks.map(c => [c.tag, c.roadmap, c.target]), [['test_double_three', 'Doubling', '1.1 The double of a number']]);
  assert.deepEqual(ex.targets, ['TauCetiRoadmap/Doubling/README.md#L8']);
  const checks = await data.checks();
  assert.deepEqual(checks.targets[ex.targets[0]].checks.map(c => [c.tag, c.state]),
                   [['test_double_three', 'passes'], ['test_double_zero', 'missing'], ['Double.test_small', 'passes'], ['test_twelve', 'passes']]);
  assert.ok(asked.some(([p, status]) => p === 'checks.json' && status === 200));
  assert.ok(asked.some(([p, status]) => p === 'examples/0.json.gz' && status === 200));
  assert.equal(await data.examples(await data.idOf('Fixture.triple_pos')), null, 'a declaration with none');
  assert.equal(await data.examples(null), null);
  assert.deepEqual(asked.filter(([, status]) => status !== 200), []);
});

test('the examples of a build that has none: none, and nothing asked for', async () => {
  const {data, asked} = load(BEFORE);
  assert.equal(await data.examples(await data.idOf('Fixture.double')), null);
  assert.equal(await data.checks(), null);
  assert.deepEqual(asked.filter(([p]) => p.startsWith('examples/') || p.startsWith('checks')), []);
  // and of a build whose shard cannot be had (the data moved on between two requests): none, and the page goes on
  const none = load(SITE, {hide: [/^checks\.json/]});
  assert.equal(await none.data.checks(), null, 'checks.json not there: none');
  const gone = load(SITE, {hide: [/^examples\//]});
  assert.equal(await gone.data.examples(await gone.data.idOf('Fixture.double')), null);
  assert.ok(gone.asked.some(([p, status]) => p.startsWith('examples/') && status === 404));
  const plain = load(PLAIN);
  assert.equal((await plain.data.examples(await plain.data.idOf('Fixture.double'))).n, 2);
});

test('as a build from before wrote it: the same answers, and nothing asked for that is not there', async () => {
  const before = load(BEFORE), now = load(SITE);
  assert.equal(JSON.stringify(await readAll(before.data)), JSON.stringify(await readAll(now.data)));
  assert.deepEqual(before.asked.filter(([, status]) => status !== 200), []);
  assert.ok(before.asked.some(([p]) => /^nodes\/\d+\.json$/.test(p)));
});

test('a page and a build that disagree: each file not there is read under its other name', async () => {
  const plain = load(PLAIN), now = load(SITE);
  assert.equal(JSON.stringify(await readAll(plain.data)), JSON.stringify(await readAll(now.data)));
  assert.ok(plain.asked.some(([p, status]) => /^nodes\/\d+\.json\.gz$/.test(p) && status === 404));
  assert.ok(plain.asked.some(([p, status]) => /^nodes\/\d+\.json$/.test(p) && status === 200));
});

test('a file that is in neither form is an error, and is asked for again the next time', async () => {
  const {data, asked} = load(SITE, {hide: [/^reviewed\.json/]});
  await assert.rejects(data.reviewed(), /reviewed\.json/);
  await assert.rejects(data.reviewed(), /reviewed\.json/);
  assert.equal(asked.filter(([p]) => p === 'reviewed.json').length, 2);
});
