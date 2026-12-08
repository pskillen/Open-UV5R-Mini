#!/usr/bin/env node
// Run Codeplug Studio's own, unchanged UV-5R Mini radio-io code against our programming mode (src/app/program.c)
// on the PC, the way tests/chirp_host.py runs CHIRP's driver.
//
//   node tests/studio_host.mjs [--studio PATH_TO_CODEPLUG_STUDIO_CHECKOUT]
//
// Needs a checkout of Codeplug Studio with `npm ci` done (default: ../codeplug-studio next to this repo, or the
// STUDIO environment variable), node 20+ and a host gcc. Nothing in the Studio checkout is changed: its TypeScript
// is bundled into build/host with the esbuild it already has, using its own tsconfig paths.
//
// What runs: Studio's Uv5rMiniProtocol (the stock target, radio-io-uv5r-mini): connect (ident + F/M/SEND! magics,
// model check for 5RMINI), download, firmware detection, decode, encode over the prior image, upload. The radio is
// tests/studio_host.c: program.c built for the PC behind a byte stream, with chirp_host.c's fake external flash.
// Time is real, because Studio's timers (session idle, ACK waits) are real; the session cases run side by side.
//
// Checks: Read equals the flash; model and stock detection; an unchanged Write erases and changes nothing; an
// edited Write lands in flash and nothing at or past 0xB000 (calibration 0xF000) changes; a second Read returns what
// was written; the zones sector (setZoneIntent, then a Write puts Studio's table at 0xC000: write verify passes, the
// flash holds the encoded table, a shorter table leaves no stale bytes, nothing else changes; then the system's zones
// code (tests/zones_host.c) on that flash: the stamp, a saved zone restored, Up and Down and the scan map in the zone, a
// rewritten table not covered by the old record); and the re-handshake timing of docs/TESTING.md (Studio re-handshakes after its layout's
// sessionEndedAfterMs, Open ends its session after 3 s of quiet; the expectation is derived from both).
import { spawn, execFileSync } from 'node:child_process';
import { createRequire } from 'node:module';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = dirname(dirname(fileURLToPath(import.meta.url)));
const OUT = join(ROOT, 'build', 'host');
const FLASH = 0x200000;

function arg(name) {
  const i = process.argv.indexOf(name);
  return i >= 0 ? process.argv[i + 1] : undefined;
}

const studio = resolve(arg('--studio') ?? process.env.STUDIO ?? join(dirname(ROOT), 'codeplug-studio'));
const R = join(studio, 'src', 'integrations', 'radio-io');
if (!existsSync(join(R, 'radios', 'uv5r-mini', 'protocol.ts')) || !existsSync(join(studio, 'node_modules', 'esbuild'))) {
  console.log(`SKIPPED: no Codeplug Studio checkout with node_modules at ${studio} (git clone, npm ci; or --studio PATH)`);
  process.exit(0);
}

// ---------------------------------------------------------------------------------------------- build
mkdirSync(OUT, { recursive: true });
const exe = join(OUT, 'studio_host');
const src = (...p) => join(ROOT, 'src', ...p);
execFileSync('gcc', ['-std=gnu11', '-O1', '-Wall', '-Wextra', '-Werror', '-pthread', '-DPROGRAM_HOST_TEST',
  '-DCHANNELS_HOST_TEST', '-DSETTINGS_ENABLE_SAVE=1', '-DPROGRAM_BT=0', '-I', join(ROOT, 'src'), '-o', exe,
  join(ROOT, 'tests', 'studio_host.c'), src('app', 'program.c'), src('app', 'serial.c'), src('app', 'serialguard.c'),
  src('store', 'settings.c'), src('radio', 'tones.c')], { stdio: 'inherit' });

// The system's part of zones (tests/zones_host.c): zones.c and channels.c on the flash a Studio write left.
const zonesExe = join(OUT, 'zones_host');
execFileSync('gcc', ['-std=c11', '-O1', '-Wall', '-Wextra', '-Werror', '-DCHANNELS_HOST_TEST', '-DSETTINGS_ENABLE_SAVE=1',
  '-I', join(ROOT, 'src'), '-o', zonesExe, join(ROOT, 'tests', 'zones_host.c'), src('app', 'zones.c'), src('store', 'channels.c'),
  src('radio', 'tones.c')], { stdio: 'inherit' });

const esbuild = createRequire(join(studio, 'package.json'))('esbuild');
const bundle = join(OUT, 'studio_radio_io.mjs');
await esbuild.build({
  stdin: {
    contents: `
export { Uv5rMiniProtocol } from '${R}/radios/uv5r-mini/protocol.ts';
export { UV5R_MINI_LAYOUT } from '${R}/radios/uv17pro-family/layout.ts';
export { uv5rMiniProfileIdForDetection } from '${R}/radios/uv5r-mini/firmwareDetect.ts';
export { createRealisticPriorImage } from '${R}/radios/uv5r-mini/__fixtures__/realisticPriorImage.ts';
export { memoryMapFromBytes } from '${R}/kit/memoryMap.ts';
export { RadioTimeoutError } from '${R}/kit/errors.ts';
export { encodeUv5rMiniZoneWrite } from '${R}/radios/uv5r-mini/modData/encode.ts';
export { decodeUv5rMiniZoneRead } from '${R}/radios/uv5r-mini/modData/zoneRead.ts';
`,
    resolveDir: studio,
    loader: 'ts',
  },
  bundle: true, platform: 'node', format: 'esm', outfile: bundle, tsconfig: join(studio, 'tsconfig.app.json'),
  logLevel: 'warning', define: { __BUILD_ENV__: '"test"' },
});
const S = await import(bundle);
const layout = S.UV5R_MINI_LAYOUT;

// ---------------------------------------------------------------------------------------------- the fake radio
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let seq = 0;

/** One radio process: the serial port Studio sees (BytePipe) and the test's control line. */
class Radio {
  constructor(flashImage) {
    const file = join(OUT, `studio_host_${process.pid}_${seq++}.flash`);
    writeFileSync(file, flashImage);
    this.child = spawn(exe, ['--flash', file, '--seed'], { stdio: ['pipe', 'pipe', 'inherit', 'pipe'] });
    this.buf = Buffer.alloc(0);
    this.waiters = [];
    this.sent = 0;
    this.received = 0;
    this.child.stdout.on('data', (d) => {
      this.buf = Buffer.concat([this.buf, d]);
      this.received += d.length;
      this.waiters.splice(0).forEach((w) => w());
    });
    this.ctlBuf = '';
    this.ctlWait = null;
    this.child.stdio[3].on('data', (d) => {
      this.ctlBuf += d;
      const nl = this.ctlBuf.indexOf('\n');
      if (nl >= 0 && this.ctlWait) {
        const line = this.ctlBuf.slice(0, nl);
        this.ctlBuf = this.ctlBuf.slice(nl + 1);
        this.ctlWait(line);
      }
    });
    this.dumpFile = file + '.dump';
  }

  // BytePipe, as Studio's Web Serial pipe: writes go out, readExact waits up to the timeout.
  async write(data) {
    this.sent += data.length;
    this.child.stdin.write(Buffer.from(data));
  }

  async readExact(n, timeoutMs) {
    const end = Date.now() + timeoutMs;
    while (this.buf.length < n) {
      const left = end - Date.now();
      if (left <= 0) throw new S.RadioTimeoutError(`needed ${n}, have ${this.buf.length}`);
      await new Promise((res) => {
        const t = setTimeout(res, left);
        this.waiters.push(() => { clearTimeout(t); res(); });
      });
    }
    const out = new Uint8Array(this.buf.subarray(0, n));
    this.buf = this.buf.subarray(n);
    return out;
  }

  async flush() { this.buf = Buffer.alloc(0); }
  async close() {}

  /** { erases, programs, refused, bad, sessions, flash } from the radio process. */
  async state() {
    const line = await new Promise((res) => {
      this.ctlWait = res;
      this.child.stdio[3].write(`dump ${this.dumpFile}\n`);
    });
    const [erases, programs, refused, bad, sessions] = line.trim().split(' ').map(Number);
    return { erases, programs, refused, bad, sessions, flash: readFileSync(this.dumpFile) };
  }

  /** Close the session by sending END, as a friendly client would, and wait until the radio has left it. */
  async endSession() {
    const n = (await this.state()).sessions;
    await this.write(Uint8Array.of(0x45));
    for (let i = 0; i < 100; i++) {
      if ((await this.state()).sessions > n) return;
      await sleep(50);
    }
    throw new Error('session did not end');
  }

  kill() { this.child.kill(); }
}

// ---------------------------------------------------------------------------------------------- the data
const prior = S.createRealisticPriorImage();          // Studio's synthetic image: channels and DTMF, no real radio's bytes
const REGIONS = layout.memStarts.map((start, i) => ({
  start, size: layout.memSizes[i], packed: layout.memSizes.slice(0, i).reduce((a, b) => a + b, 0),
}));
const CH = REGIONS[0], SET = REGIONS[1], DTMF = REGIONS[2];   // 0x0000-0x803F (channels + VFOs), 0x9000, 0xA000

function startFlash() {
  const f = Buffer.alloc(FLASH, 0xff);
  f.set(prior.subarray(0, 0x8000), 0);                 // channels; the VFO and settings logs come from the seeding
  f.set(prior.subarray(DTMF.packed, DTMF.packed + DTMF.size), DTMF.start);
  for (let a = 0xf000; a < 0x10000; a++) f[a] = ((a * 7) % 253) + 1;   // stand-in for the calibration: 1..253, never 0x00 or 0xFF, so a leaked program or erase at any byte shows
  f.fill(0xa5, 0xc000, 0xd000);                        // a stale zones table: a Write of a shorter one must leave none of it
  return f;
}

/** The current slot of a stock log (settings.h): the last slot that is not all FF. */
function currentSlot(flash, first, size, max) {
  let cur = -1;
  for (let i = 0; i < max; i++) if (flash.subarray(first + i * size, first + i * size + size).some((b) => b !== 0xff)) cur = i;
  return cur;
}

const fails = [];
function check(name, ok, detail = '') {
  console.log(`${name.padEnd(62)} ${ok ? 'ok' : 'FAILED'} ${detail}`);
  if (!ok) fails.push(name);
}
const eq = (a, b) => Buffer.compare(Buffer.from(a), Buffer.from(b)) === 0;
const diffAt = (a, b, base = 0, max = 6) => {
  const d = [];
  for (let i = 0; i < Math.min(a.length, b.length) && d.length < max; i++) if (a[i] !== b[i]) d.push('0x' + (base + i).toString(16));
  return d.join(', ');
};

async function connect(radio) {
  const proto = new S.Uv5rMiniProtocol();
  await proto.connect(radio, {});                      // ident, F/M/SEND! magics, the 5RMINI model check
  return proto;
}

async function readAll(radio) {
  const proto = await connect(radio);
  const image = await proto.download({});
  const detection = await proto.detectFirmware();
  return { proto, image, detection };
}

// ---------------------------------------------------------------------------------------------- Read, Write
async function readWrite() {
  console.log('--- Read and Write (stock target radio-io-uv5r-mini)');
  const radio = new Radio(startFlash());
  try {
    const f0 = (await radio.state()).flash;
    const t0 = Date.now();
    const { proto, image, detection } = await readAll(radio);
    check(`Read (${((Date.now() - t0) / 1000).toFixed(1)} s): model 5RMINI accepted by the handshake`, true);
    check('firmware detection: stock', detection.kind === 'stock' &&
      S.uv5rMiniProfileIdForDetection(detection) === 'radio-io-uv5r-mini', JSON.stringify(detection));
    check('Read: channels = flash 0x0000-0x7FFF', eq(image.bytes.subarray(0, 0x8000), f0.subarray(0, 0x8000)));
    check('Read: DTMF and ANI = flash 0xA000-0xA1BF',
      eq(image.bytes.subarray(DTMF.packed, DTMF.packed + DTMF.size), f0.subarray(0xa000, 0xa1c0)));
    const sset = currentSlot(f0, 0x9010, 0x60, 41), svfo = currentSlot(f0, 0x8010, 0x42, 60);
    check('Read: settings = current slot of the settings log',
      sset >= 0 && eq(image.bytes.subarray(SET.packed, SET.packed + 64), f0.subarray(0x9010 + sset * 0x60, 0x9010 + sset * 0x60 + 64)),
      `slot ${sset}`);
    const vfoRead = Buffer.from(image.bytes.subarray(0x8000, 0x8040));
    const vfoSlot = f0.subarray(0x8010 + svfo * 0x42, 0x8010 + svfo * 0x42 + 64);
    check('Read: VFOs = current slot of the VFO log (Open re-encodes them)', svfo >= 0 && eq(vfoRead, vfoSlot),
      eq(vfoRead, vfoSlot) ? `slot ${svfo}` : `slot ${svfo}, differs at ${diffAt(vfoRead, vfoSlot)}`);
    const st = await radio.state();
    check('Read: writes nothing', eq(st.flash, f0) && st.erases === 0 && st.programs === 0);

    // Write 1: the library as read, unchanged. Studio encodes over the prior image and uploads at once (live session).
    const live = proto.decodeChannels(image).filter((c) => !c.empty);
    check('decode: the synthetic image gives 11 channels', live.length === 11, `${live.length}`);
    const same = proto.encodeChannels(image, live);
    check('encode of the unchanged library = the prior image', eq(same.bytes, image.bytes));
    const e0 = (await radio.state());
    await proto.upload(same, {});
    await radio.endSession();
    const st2 = await radio.state();
    check('unchanged Write: no erase', st2.erases === e0.erases, `${st2.erases - e0.erases} erases, ${st2.programs - e0.programs} programs`);
    check('unchanged Write: flash identical', eq(st2.flash, f0), diffAt(st2.flash, f0));
    check('unchanged Write: nothing refused or badly programmed', st2.refused === 0 && st2.bad === 0);

    // Write 2: one channel edited, one added.
    const { proto: p2, image: img2 } = await readAll(radio);
    const lib = p2.decodeChannels(img2).filter((c) => !c.empty);
    const edited = lib.map((c) => (c.slotIndex === 2 ? { ...c, rxHz: 145_625_000, wireName: 'EDITED' } : c));
    edited.push({ ...lib[0], slotIndex: 10, wireName: 'NEW TEN', rxHz: 145_312_500, txHz: 145_312_500 });
    const up = p2.encodeChannels(img2, edited);
    const before = (await radio.state());
    await p2.upload(up, {});
    await radio.endSession();
    const after = await radio.state();
    check('edited Write: channels in flash = uploaded image', eq(after.flash.subarray(0, 0x8000), up.bytes.subarray(0, 0x8000)),
      diffAt(after.flash.subarray(0, 0x8000), up.bytes.subarray(0, 0x8000)));
    check('edited Write: DTMF in flash = uploaded image',
      eq(after.flash.subarray(0xa000, 0xa1c0), up.bytes.subarray(DTMF.packed, DTMF.packed + DTMF.size)));
    check('edited Write: nothing at or past 0xB000 changed (calibration 0xF000)', eq(after.flash.subarray(0xb000), before.flash.subarray(0xb000)));
    const sectors = new Set();
    for (let a = 0; a < 0x8000; a++) if (before.flash[a] !== after.flash[a]) sectors.add(a >> 12);
    check('edited Write: one erase per changed channel sector', after.erases - before.erases === sectors.size,
      `${after.erases - before.erases} erases for ${sectors.size} changed sector(s)`);
    check('edited Write: nothing refused or badly programmed', after.refused === 0 && after.bad === 0);
    const sset2 = currentSlot(after.flash, 0x9010, 0x60, 41), svfo2 = currentSlot(after.flash, 0x8010, 0x42, 60);
    check('edited Write: settings and VFO logs keep their slot', sset2 === sset && svfo2 === svfo, `settings ${sset}->${sset2}, VFO ${svfo}->${svfo2}`);

    // Read again: what Studio wrote comes back.
    const { image: img3 } = await readAll(radio);
    check('second Read = the uploaded image (channels and DTMF)',
      eq(img3.bytes.subarray(0, 0x8000), up.bytes.subarray(0, 0x8000)) &&
      eq(img3.bytes.subarray(DTMF.packed), up.bytes.subarray(DTMF.packed)));
    const back = new S.Uv5rMiniProtocol().decodeChannels(img3).filter((c) => !c.empty);
    const c2 = back.find((c) => c.slotIndex === 2), c10 = back.find((c) => c.slotIndex === 10);
    check('channels 2 and 10 read back as edited', c2?.rxHz === 145_625_000 && c2.wireName === 'EDITED' &&
      c10?.rxHz === 145_312_500 && c10.wireName === 'NEW TEN');
    await radio.endSession();
  } finally {
    radio.kill();
  }
}

// ---------------------------------------------------------------------------------------------- re-handshake timing
/** Read, hold the session idle for holdMs, then Write: Studio re-handshakes (after sessionEndedAfterMs) if it has to. */
async function s2(holdMs) {
  const radio = new Radio(startFlash());
  try {
    const f0 = (await radio.state()).flash;
    const { proto, image } = await readAll(radio);
    const live = proto.decodeChannels(image).filter((c) => !c.empty);
    const same = proto.encodeChannels(image, live);
    await sleep(holdMs);
    const t0 = Date.now();
    const r0 = radio.received;
    let error;
    try {
      await proto.upload(same, {});
    } catch (e) {
      error = e;
    }
    const secs = (Date.now() - t0) / 1000;
    const st = await radio.state();
    const replyBytes = radio.received - r0;
    const unchanged = eq(st.flash, f0) && st.erases === 0 && st.programs === 0;
    let recovered = false;
    if (error) {
      // The radio leaves the half command after 3 s of quiet; a new Studio connection must then work.
      await sleep(3300);
      try {
        await connect(radio);
        recovered = true;
      } catch {
        recovered = false;
      }
    }
    return { holdMs, ok: !error, error: error && `${error.constructor.name}: ${error.message}`, secs, unchanged,
      replyBytes, recovered, refused: st.refused };
  } finally {
    radio.kill();
  }
}

async function s2all() {
  const OPEN_SESSION_MS = 3000;
  const idleMs = layout.sessionIdleMs;
  const endedMs = layout.sessionEndedAfterMs ?? idleMs ?? 0;
  console.log(`--- Studio re-handshake after sessionEndedAfterMs ${endedMs} ms against Open's ${OPEN_SESSION_MS} ms session (real time, cases side by side)`);
  console.log(`    Studio: sessionIdleMs ${idleMs}, sessionEndedAfterMs ${layout.sessionEndedAfterMs}, identTimeoutMs ${layout.identTimeoutMs}; Open: ${OPEN_SESSION_MS} ms`);
  const holds = [1700, 2800, 3200, 4000];
  const results = await Promise.all(holds.map((h) => s2(h)));
  for (const r of results) {
    // Studio sends the ident at max(hold, sessionEndedAfterMs) when the hold is over sessionIdleMs, and none when it
    // reuses the live session. An ident that lands while Open's session lasts is read as a picture block and fails.
    const identAt = idleMs !== undefined && r.holdMs <= idleMs ? null : Math.max(r.holdMs, endedMs);
    const expectFail = identAt !== null && identAt < OPEN_SESSION_MS;
    const when = `idle ${(r.holdMs / 1000).toFixed(1)} s (${identAt === null ? 'session reused' : `ident at ${(identAt / 1000).toFixed(1)} s`})`;
    console.log(`    ${when}: ${r.ok ? 'Write ok' : r.error}; after ${r.secs.toFixed(1)} s; radio sent ${r.replyBytes} bytes; ` +
      `flash ${r.unchanged ? 'unchanged' : 'CHANGED'}${r.ok ? '' : `; reconnect afterwards ${r.recovered ? 'works' : 'FAILS'}`}`);
    if (expectFail) {
      check(`re-handshake ${when}: ident gets no ACK, Write stops`, !r.ok && /ident failed/.test(r.error));
      check(`re-handshake ${when}: no flash write, no reply bytes`, r.unchanged && r.replyBytes === 0 && r.refused === 0);
      check(`re-handshake ${when}: a new connection works afterwards`, r.recovered);
    } else {
      check(`re-handshake ${when}: Write completes`, r.ok);
      check(`re-handshake ${when}: the unchanged Write leaves the flash as it was`, r.unchanged && r.refused === 0);
    }
  }
}

// ---------------------------------------------------------------------------------------------- zones sector
/** Run the system's zones code (tests/zones_host.c) on a flash file; answers one line per command. */
function zonesHost(flashFile, commands) {
  const out = execFileSync(zonesExe, ['--flash', flashFile], { input: commands.join('\n') + '\n' }).toString().split('\n');
  return out.slice(0, commands.length);
}

/** Slot n is a channel as store/channels.c reads it: not FF, an RX frequency in BCD that is not zero. */
function liveSlot(flash, n) {
  const r = flash.subarray(n * 32, n * 32 + 4);
  if (r[0] === 0xff) return false;
  let v = 0;
  for (let i = 3; i >= 0; i--) {
    const hi = r[i] >> 4, lo = r[i] & 15;
    if (hi > 9 || lo > 9) return false;
    v = v * 100 + hi * 10 + lo;
  }
  return v !== 0;
}

/** The 32-byte zones record (app/zones.c): 'Z', 1, zone A, zone B, the stamp, scan values 0xFFFF, a check byte. */
function zonesRecord(a, b, stamp) {
  const r = Buffer.alloc(32);
  r[0] = 0x5a; r[1] = 1; r[2] = a; r[3] = b;
  r.writeUInt32LE(stamp, 4);
  r.writeUInt16LE(0xffff, 8); r.writeUInt16LE(0xffff, 10);
  r[31] = (0x5a + r.subarray(0, 31).reduce((x, y) => x + y, 0)) & 0xff;
  return r;
}

async function zonesWrite() {
  console.log('--- zones sector: Uv5rMiniProtocol.setZoneIntent then upload writes the table at 0xC000');
  const radio = new Radio(startFlash());
  try {
    const f0 = (await radio.state()).flash;
    const proto = await connect(radio);
    const image = await proto.download({});
    const live = proto.decodeChannels(image).filter((c) => !c.empty);
    const same = proto.encodeChannels(image, live);
    const intent = { zones: [
      { name: 'ZONE ONE', slotIndexes: [0, 1, 2, 3] },
      { name: 'ZONE TWO', slotIndexes: [2, 5, 7, 9, 10] },
      { name: 'THIRD', slotIndexes: [1, 4] },
      { name: 'FOURTH', slotIndexes: [3] },
      { name: 'FIFTH', slotIndexes: [8] } ] };
    proto.setZoneIntent(intent);
    const enc = S.encodeUv5rMiniZoneWrite(intent);
    console.log('    frames', enc.frames.length, 'addresses', enc.frames.map((f) => f.address.toString(16)).slice(0, 8).join(' '), '...');
    const before = await radio.state();
    await proto.upload(same, {});
    // Studio's own read-back in the same live session (pending sector)
    const live1 = await proto.readBlocks(enc.frames.map((f) => f.address), {});
    check('zones: Write completes, same-session read-back of every frame = frame', enc.frames.every((f) => eq(live1.get(f.address), f.bytes)));
    const tbl = await proto.readZoneTable({});
    check('zones: readZoneTable in the live session = encoded sector (blank past the table)', eq(tbl, enc.sector));
    await radio.endSession();
    const after = await radio.state();
    check('zones: flash 0xC000-0xCFFF = encoded sector', eq(after.flash.subarray(0xc000, 0xd000), enc.sector), diffAt(after.flash.subarray(0xc000, 0xd000), enc.sector, 0xc000));
    check('zones: nothing outside 0x0000-0xAFFF and 0xC000-0xCFFF changed', eq(after.flash.subarray(0xb000, 0xc000), before.flash.subarray(0xb000, 0xc000)) && eq(after.flash.subarray(0xd000), before.flash.subarray(0xd000)));
    check('zones: nothing refused or badly programmed', after.refused === 0 && after.bad === 0, `refused ${after.refused} bad ${after.bad}`);
    check('zones: channels unchanged by an unchanged channel image', eq(after.flash.subarray(0, 0x8000), f0.subarray(0, 0x8000)));
    console.log('    erases', after.erases - before.erases, 'programs', after.programs - before.programs);
    // fresh session read
    const p3 = await connect(radio);
    const t3 = await p3.readZoneTable({});
    check('zones: a fresh session reads the table back', eq(t3, enc.sector));
    // the system's side, on the flash Studio left: the app's stamp (the table's CRC fields), a saved zone, a restart
    {
      const slotsOf = intent.zones.map((z) => new Set(z.slotIndexes));
      const live = [...Array(999).keys()].filter((n) => liveSlot(after.flash, n));
      const members = (zone) => live.filter((n) => slotsOf[zone - 1].has(n));
      const stampLine = zonesHost(radio.dumpFile, ['stamp'])[0].split(' ');
      const stamp = Number(stampLine[1]);
      const tableCrc = after.flash[0xc03e] | after.flash[0xc03f] << 8;
      const scanCrc = after.flash[0xc04e] | after.flash[0xc04f] << 8;
      check('zones hook: the stamp is the table CRC (low half) and the scan block CRC (high half) the write left', stamp === ((scanCrc << 16) | tableCrc) >>> 0, `stamp ${stamp}`);
      const first = (zone, from, dir) => {
        const m = members(zone);
        if (!m.length) return null;
        return dir > 0 ? (m.find((n) => n > from) ?? m[0]) : ([...m].reverse().find((n) => n < from) ?? m[m.length - 1]);
      };
      const r = zonesHost(radio.dumpFile, ['load', 'get 0', 'set 0 2 65535 ' + stamp, 'set 1 4 65535 ' + stamp, 'load', 'get 0', 'get 1',
        'next 0 -1 1', 'next 0 5 1', 'next 0 5 -1', 'next 1 -1 1', 'scan 0', 'get 0']);
      check('zones hook: with no record both sides are in ALL CHANNELS', r[1] === 'get 0 0', r[1]);
      check('zones hook: ZONE TWO and FOURTH saved, then restored after a load', r[5] === 'get 2 ' + stamp && r[6] === 'get 4 ' + stamp, r[5] + ' / ' + r[6]);
      const z2 = members(2);
      check('zones hook: the live channels of ZONE TWO are among Studio\'s slots 2 5 7 9 10', z2.every((n) => [2, 5, 7, 9, 10].includes(n)), `live members ${z2}`);
      if (z2.length) {
        check('zones hook: Up from nowhere lands on ZONE TWO\'s first live member', r[7] === `next ${first(2, -1, 1)}`, r[7]);
        check('zones hook: Up and Down from channel 6 step inside ZONE TWO', r[8] === `next ${first(2, 5, 1)}` && r[9] === `next ${first(2, 5, -1)}`, r[8] + ' / ' + r[9]);
        const sc = r[11].split(' ');
        check('zones hook: the scan map of ZONE TWO holds its live members', sc[1] === '1' && sc[2].length === 250, sc.slice(0, 2).join(' '));
      }
      const m4 = members(4);
      if (m4.length) check('zones hook: side B in FOURTH steps to its member', r[10] === `next ${m4[0]}`, r[10]);
      else check('zones hook: side B in FOURTH with no live member answers the next channel', Number(r[10].split(' ')[1]) === live[0], r[10]);
      // a Write with another table changes the stamp: the saved zones are not applied to it
      const otherTable = S.encodeUv5rMiniZoneWrite({ zones: [{ name: 'OTHER', slotIndexes: [2, 5] }] });
      const f2 = Buffer.from(after.flash);
      f2.set(otherTable.sector, 0xc000);
      const f2file = radio.dumpFile + '.other';
      writeFileSync(f2file, f2);
      const r2 = zonesHost(f2file, ['w 0xA920 ' + Buffer.from(zonesRecord(2, 4, stamp)).toString('hex'), 'load', 'get 0', 'get 1']);
      check('zones hook: a table Studio rewrote differently is not covered by the old record: ALL CHANNELS', r2[2].startsWith('get 0 ') && r2[3].startsWith('get 0 '), r2[2] + ' / ' + r2[3]);
    }
    const z = S.decodeUv5rMiniZoneRead(t3);
    console.log('    decoded:', JSON.stringify(z).slice(0, 200));
    // a second, shorter table over the first
    const intent2 = { zones: [{ name: 'ONLY', slotIndexes: [0] }] };
    p3.setZoneIntent(intent2);
    const img3 = await p3.download({});
    const live3 = p3.decodeChannels(img3).filter((c) => !c.empty);
    await p3.upload(p3.encodeChannels(img3, live3), {});
    await radio.endSession();
    const enc2 = S.encodeUv5rMiniZoneWrite(intent2);
    const a2 = await radio.state();
    check('zones: a shorter table over the first leaves no stale bytes', eq(a2.flash.subarray(0xc000, 0xd000), enc2.sector), diffAt(a2.flash.subarray(0xc000, 0xd000), enc2.sector, 0xc000));
  } finally { radio.kill(); }
}

// ---------------------------------------------------------------------------------------------- run
try {
  await readWrite();
  await zonesWrite();
  await s2all();
} finally {
  // radios are killed in their own finally blocks
}
console.log(fails.length ? `FAILED: ${fails.join('; ')}` : 'ALL OK');
process.exit(fails.length ? 1 : 0);
