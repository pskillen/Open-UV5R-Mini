// Zones in the built image in the emulator: the system's hook and the ZONES app (UV-5R-Mini-Apps/zones) together. The
// external flash is seeded with channels and a zone table from the golden vectors (tests/vectors/mmzs-v1.json,
// two_kind1: ALPHA 0-9, BRAVO 10-19 with a scan set that skips three, CHARLIE 20 25 30, DELTA 100-115), ZONES on the
// shelf. The emulator fails the run on a write outside the allowed parts of the flash.
//   node tests/zones_emu.mjs        (needs make, build/fw, build/site and the apps checkout next to this one)
//
//   no record            UP and DOWN visit every channel as before; ZONES opened: NO ZONES without a table
//   the first opening    each side goes to the zone of its channel; the list shows the live counts
//   a pick               UP, DOWN and the channel scan stay in the zone (the scan set skips what the table says)
//   restart              the zone is back from the saved flash
//   another table        a table changed under the record: both sides in ALL CHANNELS until ZONES is opened
//   side B               picked in ZONES, then B's UP and DOWN stay in it (dual watch on)
import { spawn } from 'node:child_process';
import { createInterface } from 'node:readline';
import { existsSync, mkdirSync, readFileSync } from 'node:fs';
import { LineLink } from '../web/lib/remote.js';
import { readConf, readSection, readOptions, putSetting } from '../web/lib/settings.js';
import { APPS_DIR, buildExtra, extImage } from './userbuild.mjs';

if (!existsSync(`${APPS_DIR}/zones/zones.c`)) {
  console.log(`skip: no ZONES app at ${APPS_DIR}/zones (set UV5R_APPS)`);
  process.exit(0);
}
let bad = 0;
const check = (ok, what) => { bad += !ok; console.log((ok ? 'ok    ' : 'FAIL  ') + what); return ok; };
mkdirSync('build/tmp', { recursive: true });

class Emu extends LineLink {
  constructor(ext) {
    super();
    this.texts = [];
    this.p = spawn('python', ['emu/boot_chain.py', '--isa', '../pi32v2-isa', '--serve', '--texts', '--main-texts', '--ext', ext], { stdio: ['pipe', 'pipe', 'inherit'] });
    createInterface({ input: this.p.stdout }).on('line', l => {
      if (l.startsWith('EXT WRITE OUTSIDE')) check(false, l);
      else if (l.startsWith('#text ')) this.texts.push(l.slice(6).split(' ').slice(2).join(' ').trimEnd());
      else if (l !== '.' && l[0] !== '#') this.gotText(l + '\n');
    });
  }
  async write(b) { this.p.stdin.write(new TextDecoder().decode(b).replace(/\r\n/, '\n') + '\n\n'); }
  cmd(c) { return super.cmd(c, 300000); }
  async state() { return (await this.cmd('state'))[0]; }
  async up() { return Number(/up_ms (\d+)/.exec(await this.state())[1]); }
  async idle(n) { for (let i = 0; i < n; i++) await this.cmd('ping'); }
  async wait(ms) { const t = await this.up(); while (await this.up() - t < ms) await this.idle(30); }
  async key(k, ms = 70) { await this.cmd(`key ${k} ${ms}`); await this.wait(ms + 150); }
  async home() { for (let i = 0; i < 5 && !(await this.state()).includes('screen MAIN'); i++) await this.key('EXIT'); }
  async set(n, what) {
    const s = (await readConf(this)).sections.find(x => x.name === 'BUTTON MAP');
    const r = (await readSection(this, s.id)).find(x => x.name === n), o = await readOptions(this, r);
    return (await putSetting(this, r.id, o.indexOf(what))).value === what;
  }
  async row(n) { for (const s of (await readConf(this)).sections) { const r = (await readSection(this, s.id)).find(x => x.name === n); if (r) return r; } return null; }
  async mr() { const m = / MR (\d+)/.exec(await this.state()); return m ? Number(m[1]) : -1; }   // the side's channel, 0-based; -1: VFO mode
  async save(file) { this.p.stdin.write(`EXT ${file}\n`); await this.idle(3); }
  end() { this.p.stdin.write('QUIT\n'); this.p.kill(); }
}

// ----------------------------------------------------------------------------------- the seed
const bcd = v => { const o = Buffer.alloc(4); for (let i = 0; i < 4; i++) { const two = v % 100; o[i] = (Math.floor(two / 10) << 4) | (two % 10); v = Math.floor(v / 100); } return o; };
const range = (a, b) => Array.from({ length: b - a + 1 }, (_, i) => a + i);
const BRAVO = range(10, 19), BRAVO_SCAN = BRAVO.filter((_, i) => ![1, 4, 9].includes(i));   // the vector skips members 1, 4 and 9
const ALPHA = range(0, 9), CHARLIE = [20, 25, 30], DELTA = range(100, 115), OUTSIDE = [200, 300];
const vec = JSON.parse(readFileSync('tests/vectors/mmzs-v1.json', 'utf8')).vectors.two_kind1;
check(JSON.stringify(vec.zones.map(z => z.name)) === '["ALPHA","BRAVO","CHARLIE","DELTA"]' && JSON.stringify(vec.zones[1].slots) === JSON.stringify(BRAVO), 'the vector is the zones this test expects');

function seed(withTable) {
  const f = Buffer.alloc(0x200000, 0xFF);
  for (const n of [...ALPHA, ...BRAVO, ...CHARLIE, ...DELTA, ...OUTSIDE]) {
    const r = Buffer.alloc(32);
    bcd(14600000 + n * 1250).copy(r, 0);
    r.fill(0xFF, 4, 8);                          // no transmit frequency
    f.fill(0, n * 32, n * 32 + 32);
    r.copy(f, n * 32);
  }
  if (withTable) for (const fr of vec.frames) Buffer.from(fr.hex, 'hex').copy(f, fr.addr - 0xC000 + 0xC000);
  return f;
}

const zones = await buildExtra('zones');
check(zones.name === 'ZONES', `ZONES builds: ${zones.size} bytes`);
let n = 0;
const boot = async (img, file) => {
  const e = new Emu(extImage([zones], file || `build/tmp/zones_ext${n++}.bin`, img));
  await e.cmd('ping');
  await e.home();
  return e;
};
const shows = (e, re) => e.texts.some(t => re.test(t));
async function open(e) {                          // ZONES from the = key, once its channels are read
  e.texts.length = 0;
  await e.key('EQ');
  await e.wait(1500);
}
const visits = async (e, key, count) => {          // the channels a key goes through
  const seen = [];
  for (let i = 0; i < count; i++) { await e.key(key); seen.push(await e.mr()); }
  return seen;
};
const within = (a, z) => a.length > 0 && a.every(x => z.includes(x));

// ----------------------------------------------------------------------------------- no record: as before, and a pick
let r = await boot(seed(true));
check(await r.set('= PRESS', 'ZONES'), 'ZONES on the = key');
await r.key('VM');
check(await r.mr() === 0, 'channel mode: channel 1 (slot 0)');
let seen = await visits(r, 'DOWN', 1);
check(seen[0] === 300, `no record, the table not yet seen: DOWN from the first channel goes to the last one as before (${seen})`);
await r.key('UP');
check(await r.mr() === 0, 'and UP comes back');

await open(r);
check((await r.state()).includes('screen APP app ZONES'), 'ZONES opens');
const rowText = (star, z, name, live) => z ? `${star ? '*' : ' '} ${z} ${name}`.padEnd(18) + String(live).padStart(3) : `${star ? '*' : ' '} ALL CHANNELS`;
for (const t of [rowText(false, 0), rowText(true, 1, 'ALPHA', 10), rowText(false, 2, 'BRAVO', 10), rowText(false, 3, 'CHARLIE', 3), rowText(false, 4, 'DELTA', 16)]) {
  check(shows(r, new RegExp(`^${t.replace(/\*/g, '\\*')}$`)), `the list has "${t}"`);
}
check(shows(r, /^B: ALL CHANNELS$/), 'side B (in VFO mode) is in ALL CHANNELS, shown on row 7');
// pick BRAVO for A: the cursor starts on ALPHA (A's zone, from A's channel); A is on slot 0, so it moves to BRAVO's first channel
await r.key('DOWN');
r.texts.length = 0;
await r.key('MENU');
await r.wait(1000);
check((await r.state()).includes('screen MAIN'), 'MENU on BRAVO goes to the main screen');
check(await r.mr() === 10, `A stands on BRAVO's first channel: ${await r.mr()}`);
check(shows(r, /^ZONE A: BRAVO$/), 'the note after a pick is drawn on the main screen, in the bottom line: ' + [...new Set(r.texts)].filter(t => /ZONE|SAVED/.test(t)).join(' | '));
await r.wait(4000);                            // 5.5 s after the pick: the autosave has run, and must not have replaced the 8 s note
check(!shows(r, /^SAVED$/), 'the autosave after the pick leaves the note: SAVED is not drawn over ZONE A within 5 s: ' + [...new Set(r.texts)].filter(t => /ZONE|SAVED/.test(t)).join(' | '));
seen = await visits(r, 'UP', 12);
check(within(seen, BRAVO) && new Set(seen).size === 10, `UP 12 times: only BRAVO's 10 channels (${seen})`);
seen = await visits(r, 'DOWN', 12);
check(within(seen, BRAVO) && new Set(seen).size === 10, `DOWN 12 times: only BRAVO (${seen})`);
await r.key('UP');
seen = [];
await r.key('*', 800);                         // held: the channel scan
for (let i = 0; i < 60; i++) { await r.wait(250); seen.push(await r.mr()); }
const scanned = [...new Set(seen)].sort((a, b) => a - b);
check(scanned.length >= 3 && scanned.every(x => BRAVO_SCAN.includes(x)), `the channel scan visits BRAVO's scan set only, not the 3 members the table skips (${scanned})`);
await r.key('EXIT');                               // any key ends the scan
await r.wait(500);
await r.key('EXIT');
await r.save('build/tmp/zones_saved.bin');
await r.idle(3);
r.end();

// ----------------------------------------------------------------------------------- restart from the saved flash
const saved = readFileSync('build/tmp/zones_saved.bin');
check(saved.subarray(0xA920, 0xA922).toString('latin1') === 'Z\x01' && saved[0xA922] === 2, `the record is in the saved flash: zone ${saved[0xA922]} for A`);
r = await boot(saved);
await r.key('VM');
if (await r.mr() < 0) await r.key('VM');
seen = await visits(r, 'UP', 12);
check(within(seen, BRAVO), `after a restart the zone is back: UP stays in BRAVO (${seen})`);
r.end();

// ----------------------------------------------------------------------------------- a table changed under the record
const other = Buffer.from(saved);
// the same zones, BRAVO renamed: the table CRC changes, the record's stamp no longer matches
const crc16 = (b, c = 0) => { for (const x of b) { c ^= x << 8; for (let i = 0; i < 8; i++) c = (c & 0x8000 ? (c << 1) ^ 0x1021 : c << 1) & 0xFFFF; } return c; };
other.write('BRAVA', 0xC200 + 16, 'latin1');
const tn = other[0xC005];
const parts = [other.subarray(0xC000, 0xC000 + 62)];
for (let i = 0; i < tn; i++) parts.push(other.subarray(0xC200 + 16 * i, 0xC210 + 16 * i));
for (let i = 0; i < tn; i++) parts.push(other.subarray(0xC400 + 128 * i, 0xC480 + 128 * i));
other.writeUInt16LE(crc16(Buffer.concat(parts)), 0xC03E);
check(other.readUInt16LE(0xC03E) !== saved.readUInt16LE(0xC03E), 'the table changed: another CRC');
r = await boot(other);
await r.key('VM');
if (await r.mr() < 0) await r.key('VM');
seen = await visits(r, 'DOWN', 14);
check(new Set(seen).size > 10 && !within(seen, BRAVO), `a table changed under the record: both sides are in ALL CHANNELS, DOWN leaves BRAVO (${seen.slice(0, 12)})`);
await open(r);
check(shows(r, /^ {2}2 BRAVA/) || shows(r, /^\* 2 BRAVA/), 'ZONES opened shows the new table');
check(shows(r, /^\* /), 'and one zone is starred again: each side goes to the zone of its channel');
await r.key('EXIT');
await r.wait(500);
check((await r.state()).includes('screen MAIN'), 'EXIT leaves, nothing picked');
r.end();

// ----------------------------------------------------------------------------------- no table at all
r = await boot(seed(false));
await r.set('= PRESS', 'ZONES');
await r.key('VM');
seen = await visits(r, 'DOWN', 3);
check(seen.join() === '300,200,115', `an image without a table: DOWN goes through every channel (${seen})`);
await open(r);
check(shows(r, /^NO ZONES$/) && shows(r, /^WRITE ZONES FROM$/) && shows(r, /^CODEPLUG STUDIO$/), 'ZONES says NO ZONES, WRITE ZONES FROM CODEPLUG STUDIO');
await r.key('MENU');
await r.wait(300);
check((await r.state()).includes('screen APP app ZONES'), 'MENU does nothing there');
await r.key('EXIT');
r.end();

// ----------------------------------------------------------------------------------- side B
r = await boot(seed(true));
await r.set('= PRESS', 'ZONES');
check((await putSetting(r, (await r.row('DUAL WATCH')).id, 1)).value === 'ON', 'dual watch on');
await r.key('VM');
await r.key('AB');
await r.key('VM');
check(await r.mr() >= 0, `side B in channel mode: ${await r.state()}`);
await open(r);                                     // B is the selected side: the list sets B
check(shows(r, /^B$/), 'the list starts on side B, the selected one (the title says B)');
await r.key('4');                                  // the cursor on DELTA
r.texts.length = 0;
await r.key('MENU');
await r.wait(1000);
check((await r.state()).includes('screen MAIN'), 'MENU for side B goes to the main screen');
check(shows(r, /^ZONE B: DELTA$/), 'the note names side B');
seen = await visits(r, 'UP', 8);
check(within(seen, DELTA) && true, `side B in DELTA: UP stays in 100-115 (${seen})`);
await r.key('AB');
seen = await visits(r, 'UP', 4);
check(within(seen, ALPHA), `side A went to ALPHA when ZONES was first opened, and UP on A stays in it (${seen})`);
r.end();

console.log(bad ? `FAIL: ${bad}` : 'zones_emu: all passed');
process.exit(bad ? 1 : 0);
