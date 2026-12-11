// ZONES in the built image: the zone table and the ZONES app (UV-5R-Mini-Apps/zones) together. The external
// flash is seeded from tests/vectors/mmzs-v1.json (two_kind1: ALPHA 0-9, BRAVO 10-19, CHARLIE 20 25 30,
// DELTA 100-115). The emulator fails the run on a write outside the allowed parts of the flash.
//   node tests/zones_app_emu.mjs     (needs make, build/fw, build/site and UV5R_APPS)
//
//   the title names the selected side
//   a pick moves the side into the zone; UP and DOWN stay in it; the choice is in MODE_REC after a restart
//   screen 2 lists the members and MENU puts the side on one
//   on a VFO the pick is refused
//   with no table the app says so
//   a table that fails a check says ZONE TABLE IS BAD
//   a pick on side B moves side B and leaves side A as it was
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
  async mr() { const m = / MR (\d+)/.exec(await this.state()); return m ? Number(m[1]) : -1; }
  async save(file) { this.p.stdin.write(`EXT ${file}\n`); await this.idle(3); }
  end() { this.p.stdin.write('QUIT\n'); this.p.kill(); }
}

const bcd = v => { const o = Buffer.alloc(4); for (let i = 0; i < 4; i++) { const two = v % 100; o[i] = (Math.floor(two / 10) << 4) | (two % 10); v = Math.floor(v / 100); } return o; };
const range = (a, b) => Array.from({ length: b - a + 1 }, (_, i) => a + i);
const ALPHA = range(0, 9), BRAVO = range(10, 19), CHARLIE = [20, 25, 30], DELTA = range(100, 115);
const vec = JSON.parse(readFileSync('tests/vectors/mmzs-v1.json', 'utf8')).vectors.two_kind1;
check(JSON.stringify(vec.zones.map(z => z.name)) === '["ALPHA","BRAVO","CHARLIE","DELTA"]', 'the vector is the zones this test expects');

function seed(withTable) {
  const f = Buffer.alloc(0x200000, 0xFF);
  const names = { 0: 'CITY', 10: 'RPTR' };
  for (const n of [...ALPHA, ...BRAVO, ...CHARLIE, ...DELTA]) {
    const r = Buffer.alloc(32);
    bcd(14600000 + n * 1250).copy(r, 0);
    r.fill(0xFF, 4, 8);
    if (names[n]) r.write(names[n], 20);
    f.fill(0, n * 32, n * 32 + 32);
    r.copy(f, n * 32);
  }
  if (withTable) for (const fr of vec.frames) Buffer.from(fr.hex, 'hex').copy(f, fr.addr);
  return f;
}

const zones = await buildExtra('zones');
check(zones.name === 'ZONES' && (zones.ver >> 8) === 2, `ZONES 2.0 builds: ${zones.size} bytes`);
let n = 0;
const boot = async (img, file) => {
  const e = new Emu(extImage([zones], file || `build/tmp/zones_app_ext${n++}.bin`, img));
  await e.cmd('ping');
  await e.home();
  return e;
};
const shows = (e, re) => e.texts.some(t => re.test(t));
async function until(e, re, ms = 20000) {
  const t = await e.up();
  while (await e.up() - t < ms) {
    if (shows(e, re)) return true;
    await e.idle(20);
  }
  return false;
}
async function open(e) {
  e.texts.length = 0;
  await e.key('EQ');
}
const visits = async (e, key, count) => {
  const seen = [];
  for (let i = 0; i < count; i++) { await e.key(key); seen.push(await e.mr()); }
  return seen;
};
const within = (a, z) => a.length > 0 && a.every(x => z.includes(x));

// ----------------------------------------------------------------------------------- title, and a VFO refuses the pick
let r = await boot(seed(true));
check(await r.set('= PRESS', 'ZONES'), 'ZONES on the = key, from BUTTON MAP');
await open(r);
check(await until(r, /^SIDE A ZONE$/), 'the title names side A, the selected side: ' + [...new Set(r.texts)].slice(0, 6).join(' | '));
await r.key('EXIT');
check((await r.state()).includes('screen MAIN'), 'EXIT during the read leaves, nothing set');
await r.key('AB');
await open(r);
check(await until(r, /^SIDE B ZONE$/), 'after A/B the title names side B');
await r.key('EXIT');
await r.key('AB');

await open(r);
check(await until(r, /ALL CHANNELS/), 'the list is up');
r.texts.length = 0;
await r.key('MENU');
await r.wait(400);
check(shows(r, /^SIDE A IS ON VFO$/), 'on a VFO, MENU sets nothing and says so: ' + [...new Set(r.texts)].filter(t => /VFO|ZONE/.test(t)).join(' | '));
check((await r.state()).includes('screen APP app ZONES') && await r.mr() < 0, 'still in ZONES, still on VFO');
await r.key('EXIT');

// ----------------------------------------------------------------------------------- a pick, and UP / DOWN stay in the zone
await r.key('VM');
check(await r.mr() === 0, 'channel mode: channel 1');
await open(r);
check(await until(r, /ALL CHANNELS/), 'the list again, in channel mode');
await r.key('DOWN');
await r.key('DOWN');                       // ALL, ALPHA, BRAVO
r.texts.length = 0;
await r.key('MENU');
await r.wait(800);
check((await r.state()).includes('screen MAIN'), 'MENU on BRAVO leaves');
check(await r.mr() === 10, `the side stands on BRAVO's first channel: ${await r.mr()}`);
let seen = await visits(r, 'UP', 12);
check(within(seen, BRAVO) && new Set(seen).size === 10, `UP stays in BRAVO (${seen})`);
seen = await visits(r, 'DOWN', 12);
check(within(seen, BRAVO) && new Set(seen).size === 10, `DOWN stays in BRAVO (${seen})`);
await r.wait(500);
await r.save('build/tmp/zones_app_saved.bin');
r.end();

// ----------------------------------------------------------------------------------- the choice survives a restart
const saved = readFileSync('build/tmp/zones_app_saved.bin');
check(saved[0xA90E] === 2 && saved[0xA910] === 0x5A, `MODE_REC keeps zone 2 for A (${saved[0xA90E]}, mark ${saved[0xA910]})`);
r = await boot(saved);
await r.set('= PRESS', 'ZONES');
await r.key('VM');
if (await r.mr() < 0) await r.key('VM');
seen = await visits(r, 'UP', 12);
check(within(seen, BRAVO), `after a restart UP stays in BRAVO (${seen})`);

// ----------------------------------------------------------------------------------- screen 2: the members, MENU on one
await open(r);
check(await until(r, /^\* 2 BRAVO/), 'the list marks BRAVO, the side\'s zone: ' + [...new Set(r.texts)].filter(t => /BRAVO|ALL/.test(t)).slice(0, 4).join(' | '));
await r.key('VM');
await r.key('0');
await r.key('1');
await r.key('1');                        // channel 011, slot 10
check(await until(r, /^011 RPTR$/), 'screen 2 lists BRAVO\'s channels: ' + [...new Set(r.texts)].filter(t => /^\d/.test(t)).slice(0, 8).join(' | '));
await r.key('MENU');
await r.wait(500);
check((await r.state()).includes('screen MAIN') && await r.mr() === 10, `MENU on 011 RPTR leaves on that channel (${await r.mr()})`);
seen = await visits(r, 'UP', 4);
check(within(seen, BRAVO), `still in BRAVO (${seen})`);
r.end();

// ----------------------------------------------------------------------------------- no table
r = await boot(seed(false));
await r.set('= PRESS', 'ZONES');
await open(r);
check(await until(r, /^NO ZONES$/) && shows(r, /^WRITE ZONES WITH THE$/) && shows(r, /^CPS OR CODEPLUG$/),
  'no table: NO ZONES, WRITE ZONES WITH THE, CPS OR CODEPLUG');
await r.key('EXIT');
check((await r.state()).includes('screen MAIN'), 'EXIT leaves the message');
r.end();

// ----------------------------------------------------------------------------------- a bad table
const broken = seed(true);
broken[0xC03E] ^= 1;
r = await boot(broken);
await r.set('= PRESS', 'ZONES');
await open(r);
check(await until(r, /^ZONE TABLE IS BAD$/) && shows(r, /^WRITE IT AGAIN$/),
  'a bad table: ZONE TABLE IS BAD, WRITE IT AGAIN: ' + [...new Set(r.texts)].filter(t => /ZONE|WRITE|BAD/.test(t)).join(' | '));
await r.key('EXIT');
check((await r.state()).includes('screen MAIN'), 'EXIT leaves the bad table');
r.end();

// ----------------------------------------------------------------------------------- a pick on side B, side A unchanged
r = await boot(seed(true));
await r.set('= PRESS', 'ZONES');
await r.key('AB');
await r.key('VM');
check(await r.mr() === 0, 'side B is in channel mode');
await open(r);
check(await until(r, /^SIDE B ZONE$/), 'the title is SIDE B ZONE');
check(await until(r, /ALL CHANNELS/), 'side B\'s list is up');
await r.key('DOWN');
await r.key('DOWN');
await r.key('DOWN');                       // ALL, ALPHA, BRAVO, CHARLIE
await r.key('MENU');
await r.wait(800);
check((await r.state()).includes('screen MAIN') && await r.mr() === 20,
  `MENU on CHARLIE leaves side B on its first channel (${await r.mr()})`);
await r.wait(500);
await r.save('build/tmp/zones_app_sideb.bin');
const sideb = readFileSync('build/tmp/zones_app_sideb.bin');
check(sideb[0xA90E] === 0 && sideb[0xA90F] === 3 && sideb[0xA910] === 0x5A,
  `zone A is unchanged and zone B is CHARLIE (${sideb[0xA90E]}, ${sideb[0xA90F]}, mark ${sideb[0xA910]})`);
await r.key('AB');
check(await r.mr() < 0, `side A is still on VFO (${await r.mr()})`);
r.end();

console.log(bad ? `FAIL: ${bad}` : 'zones_app_emu: all passed');
process.exit(bad ? 1 : 0);
