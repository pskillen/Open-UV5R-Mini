// Builds one of our apps (a clone of UV-5R-Mini-Apps next to this one, or UV5R_APPS) as the site does, with its WebAssembly toolchain
// (build/site) and this checkout's sources, and makes an external flash with apps in it for the emulator (emu/boot_chain.py --ext).
import { existsSync, mkdirSync, readFileSync, readdirSync, statSync, writeFileSync } from 'node:fs';
import { buildApp } from '../web/tools/nodebuild.mjs';
import { crc32 } from '../web/lib/patch.js';
import { codeOf } from '../web/lib/ours.js';
import { sectorsOf } from '../web/lib/userapp.js';

export const APPS_DIR = process.env.UV5R_APPS || '../UV-5R-Mini-Apps';
export const appNames = () => readdirSync(APPS_DIR).filter(n => existsSync(`${APPS_DIR}/${n}/manifest.json`));
const textOf = (name, f) => readFileSync(`${APPS_DIR}/${name}/${f}`, 'utf8').replace(/\r/g, '');
export const manifestOf = name => JSON.parse(textOf(name, 'manifest.json'));
// its sources, the main one first
export const sourcesOfApp = name => { const m = manifestOf(name); return m.sources || [m.source]; };
export const appCode = name => {
  const manifest = manifestOf(name);
  return codeOf(manifest.sources ? { manifest, files: manifest.sources.map(n => ({ name: n, text: textOf(name, n) })) } : { manifest, code: textOf(name, manifest.source) });
};

export function checkout() {
  const files = {};
  const walk = d => { for (const n of readdirSync(d)) { const p = `${d}/${n}`; if (statSync(p).isDirectory()) walk(p); else if (/\.(c|h|S|s|ld|inc|mk)$/.test(n)) files[p] = readFileSync(p, 'utf8').replace(/\r/g, ''); } };
  walk('src');
  for (const n of readdirSync('.')) if (n === 'Makefile' || n.endsWith('.mk')) files[n] = readFileSync(n, 'utf8').replace(/\r/g, '');
  return files;
}
export const buildCode = async (code, site = 'build/site') => {
  const m = await buildApp(site, checkout(), code);
  if (!m) throw new Error('it needs something this system has not');
  return m;
};
export const buildExtra = (name, site = 'build/site') => buildCode(appCode(name), site);

// a file with these apps on the shelf (src/module/shelf.h); ids 30, 31... unless an app has one of its own
// (base: the rest of it; data: each with the two sectors of its own bytes after it, as the Apps page puts it there, app/appdata.h)
export function extImage(mods, file = 'build/tmp/ext.bin', base = null, data = false) {
  const f = base ? Buffer.from(base) : Buffer.alloc(0x200000, 0xFF);
  let s = 1, id = 30;
  f.fill(0, 0x100000, 0x100010);
  f.write('UV5R-MINI APPS1', 0x100000);
  for (const m of mods) {
    const d = Buffer.from(m.data), at = 0x100000 + s * 0x1000, h = Buffer.alloc(44), big = d.readUInt32LE(8) >= 0x1E6B000, def = d.readUInt32LE(8) - (big ? 0x1E6B000 : 0x1E56000);
    if (m.id >= 30) d[32] = id++;
    h.write('XAP1', 0);
    h.writeUInt32LE(d.length, 4);
    h.writeUInt32LE(crc32(d), 8);
    h[12] = d[32]; h[13] = d[33] | (d[def + 21] ? 32 : 0) | (big ? 128 : 0); h[14] = sectorsOf(d.length) + (data ? 2 : 0);
    h.writeUInt16LE(m.ver, 16);
    h.writeUInt16LE(3, 18);
    h.writeUInt16LE(d.readUInt16LE(4), 20);
    h.writeUInt16LE(d.readUInt16LE(6), 22);
    h.write(m.name, 24);
    h.writeUInt32LE(crc32(h.subarray(0, 40)), 40);
    h.copy(f, at);
    d.copy(f, at + 256);
    if (data) f.fill(0xFF, at + sectorsOf(d.length) * 0x1000, at + h[14] * 0x1000);
    s += h[14];
  }
  mkdirSync('build/tmp', { recursive: true });
  writeFileSync(file, f);
  return file;
}
