// The page's data layer (web/data.js) against sites the build wrote, run in Node as the page runs it, with `window`
// and a `fetch` that answers from a directory as GitHub Pages does: a file as it is on disk, 404 for one that is not
// there. tests/test_data_js.py builds them: TAU_SITE, the fixture's site as the build writes it; TAU_SITE_BEFORE, the
// same as a build from before 2026-12-08 wrote it (only the module files packed, and no `packed` in meta.json); and
// TAU_SITE_PLAIN, every file plain while meta.json still says which are packed, a page and a build that disagree.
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
