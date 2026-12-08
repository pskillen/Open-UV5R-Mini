// Builds a version with the site's WebAssembly toolchain in Node, as the page does: for mkmarket.mjs and
// tests/web_build.mjs. site: the folder mksite.py makes; sha: one of its versions/.
import { layoutOf } from '../lib/patch.js';
import { readFileSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';
import { cpus } from 'node:os';
import { Worker } from 'node:worker_threads';
import { makePlan, SDK_LIBS, BUILTINS } from '../lib/plan.js';
import { buildUser, hasNeeds, HEADER } from '../lib/userapp.js';
import { sourcesOf } from '../lib/appfiles.js';
import { baseFS, compile, link } from '../lib/buildcore.js';

let module = null;

export async function build(site, sha, switches, fwBuild, goal = 'all', log = console.log) {
  const rd = p => new Uint8Array(readFileSync(`${site}/${p}`));
  module = module || await WebAssembly.compile(gunzipSync(readFileSync(`${site}/toolchain/llvm.wasm.gz`)));
  const ver = JSON.parse(readFileSync(`${site}/versions/${sha}.json`, 'utf8'));
  const inc = JSON.parse(readFileSync(`${site}/toolchain/clang-include.json`, 'utf8'));
  const files = { ...ver.files, [SDK_LIBS[0]]: rd('sdk/cpu.a'), [SDK_LIBS[1]]: rd('sdk/media.a'),
    [SDK_LIBS[2]]: rd('sdk/btctrler.a'), [BUILTINS]: rd('toolchain/libclang_rt.builtins.a') };
  const plan = makePlan(ver.files, switches, fwBuild, goal);

  // the page's worker pool, with Node's workers running the same buildcore.compile
  const code = `
import { parentPort, workerData } from 'node:worker_threads';
import { baseFS, compile } from '${new URL('../lib/buildcore.js', import.meta.url).href}';
const fs = baseFS(workerData.files, workerData.inc);
parentPort.on('message', job => { const r = compile(workerData.module, fs, job); parentPort.postMessage(r); });`;
  const n = Math.min(cpus().length, 8);
  const workers = Array.from({ length: n }, () => new Worker(new URL('data:text/javascript,' + encodeURIComponent(code)),
    { workerData: { module, files, inc } }));
  const queue = plan.compile.slice(), objs = {};
  let failed = '';
  const t = Date.now();
  await Promise.all(workers.map(async w => {
    while (queue.length && !failed) {
      const job = queue.shift();
      const r = await new Promise(res => { w.once('message', res); w.postMessage(job); });
      for (const l of r.log) log('  ' + l);
      if (r.code) { failed = `${job.src} (exit ${r.code})`; break; }
      objs[job.obj] = r.obj;
    }
  }));
  workers.forEach(w => w.terminate());
  if (failed) throw new Error('compile FAILED: ' + failed);
  const r = link(module, baseFS(files, inc), plan, objs);
  for (const l of r.log) log('  ' + l);
  if (r.code) throw new Error(`link FAILED (exit ${r.code})`);
  log(`${sha.slice(0, 7)} ${goal}: ${plan.compile.length} files, ${r.bin.length} bytes in ${((Date.now() - t) / 1000).toFixed(1)} s`);
  return r.bin;
}

// One app for the external flash, against a version's sources; null: that system doesn't have what it needs. files: as in
const shelfOf = files => {
  const L = layoutOf(+/#define MAP_LAYOUT\s+(\d+)u/.exec(files['src/module/map.h'] || '')?.[1]);
  return { run: L.run, len: 0x4000, free: 255, of: 255, max: 32, big: L.big, blen: 0xC000 };
};
// versions/<sha>.json. A pretend radio with an empty shelf takes it, so its id is the first free one.
export async function buildApp(site, files, code, shelf = shelfOf(files)) {
  const rd = p => new Uint8Array(readFileSync(`${site}/${p}`));
  module = module || await WebAssembly.compile(gunzipSync(readFileSync(`${site}/toolchain/llvm.wasm.gz`)));
  if (!files[HEADER] || !hasNeeds(files, code)) return null;
  const inc = JSON.parse(readFileSync(`${site}/toolchain/clang-include.json`, 'utf8')), libs = {}, log = [];
  for (const k of SDK_LIBS) libs[k] = new Uint8Array(0);
  libs[BUILTINS] = rd('toolchain/libclang_rt.builtins.a');
  const fs = baseFS({ ...files, ...libs, ...sourcesOf(code) }, inc);
  return buildUser({ files, code, have: { mods: [], ext: [], all: [], shelf }, log: l => log.push(l),
    compile: async job => compile(module, fs, job), link: async (plan, objs) => link(module, fs, plan, objs) })
    .catch(e => { throw new Error(e.message + ' ' + log.join(' | ')); });
}
