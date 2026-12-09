// The Tools tab of remote.html: the connected radio's settings and its power-on picture. The rows come from the radio
// (lib/settings.js); the texts here only explain the ones we know. remote.js owns the link and calls connected(),
// disconnected() and shown().
import { readConf, readSection, readOptions, putSetting, readBoot, writeBoot, NoSettings } from './lib/settings.js';
import { PIC_BYTES, pictureFrom, drawRgb565, BLANK_PICTURE } from './lib/radio.js';
import { updating, hasApp } from './apps.js';

const $ = id => document.getElementById(id);
let link = null, conf = null, visible = false, loading = false, pic = null, job = false;
const opts = new Map();                  // a list's choices, by its name and how many there are

function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
function msg(t, kind = '') { $('smsg').textContent = t; $('smsg').className = 'msg ' + kind; }
function pmsg(t, kind = '') { $('bmsg').textContent = t; $('bmsg').className = 'msg ' + kind; }

// what is known about some of them; one not in here shows with the radio's own name
const HELP = {
  'FREQUENCY': 'The side in use.', 'CH NAME': 'The channel the radio is on.', 'STEP': 'What UP and DOWN move by.',
  'SCAN ADD': 'Whether scanning stops on this channel.', 'MODULATION': 'Auto uses AM on the airband.',
  'A/B': 'Which side is selected.', 'DUAL WATCH': 'Listen on both sides.',
  'SCAN MODE': 'What to do when a scan finds something.', 'TSCAN SAVE': 'Where a found tone goes.',
  'TX TIMEOUT': 'Longest transmission.', 'BUSY LOCK': 'No transmitting while the channel is in use.',
  'ROGER': 'A beep at the end of a transmission.', 'TAIL ELIM': 'Cuts the noise burst at the end of a transmission.',
  'RPT TAIL': 'Keeps the speaker off this long after you let go of PTT.', 'PTT ID': 'Sends your DTMF code at the start, the end, or both.',
  'VOX': 'Talking keys the radio.', 'DTMF HOLD': 'How long a received code stays on the screen.',
  'SHOW A AS': 'How side A shows a channel.', 'SHOW B AS': 'How side B shows a channel.',
  'BAT SAVE': 'The receiver sleeps part of the time when nothing happens.', 'SLEEP': 'Screen off after this long.', 'CHG SLEEP': 'Off: the radio stays awake while it charges, and sleeps again after you unplug it. It has to see the charger being plugged in.',
  'LOCK PTT': 'The key lock also locks PTT.', 'MENU EXIT': 'The menu closes by itself after this long.',
  '= PRESS': 'What the = key does on the main screen.', '= DOUBLE': 'Two quick presses of =.', '= HOLD': 'Holding =.',
  'LAMP PRESS': 'The flashlight key on the main screen. Everywhere else it is still the flashlight.',
  'A/B HOLD': 'Holding A/B on the main screen.', 'V/M HOLD': 'Holding V/M on the main screen.', 'MENU HOLD': 'Holding MENU on the main screen.',
  'APRS LATITUDE': 'Degrees. South is negative.', 'APRS LONGITUDE': 'Degrees. West is negative.',
  'APRS BEACON': 'Only while the APRS app is open.',
};
const ABBR = /^(A\/B|TX|RX|VOX|DTMF|PTT|ID|CH|FM|APRS|SSID|SQL|MHZ|BT|BLE|A|B|AS)$/;
function pretty(n) {                     // "TX TIMEOUT" -> "TX timeout"
  const t = n.split(' ').map(w => ABBR.test(w) ? (w === 'AS' ? 'as' : w) : w.toLowerCase()).join(' ');
  return t[0].toUpperCase() + t.slice(1);
}

function rowEl(sec, r) {
  const d = el('div', 'set'), l = el('label', 'set-name', pretty(r.name)), id = 'set-' + r.id;
  l.htmlFor = id;
  if (HELP[r.name]) l.append(el('span', 'set-help', HELP[r.name]));
  const c = el('div', 'set-ctl');
  if (r.kind === 'list' && r.a === 2 && r.value === (r.b ? 'ON' : 'OFF')) {
    const i = el('input', 'toggle'); i.type = 'checkbox'; i.id = id; i.checked = !!r.b;
    i.addEventListener('change', () => put(sec, r, i.checked ? 1 : 0));
    c.append(i);
  } else if (r.kind === 'list') {
    const s = el('select'); s.id = id;
    const known = opts.get(r.name + r.a);
    if (r.b < 0) s.append(new Option(r.value, -1));
    if (known) known.forEach((t, i) => s.append(new Option(t, i))); else if (r.b >= 0) s.append(new Option(r.value, r.b));
    s.value = r.b;
    s.disabled = !known;
    s.addEventListener('change', () => +s.value >= 0 && put(sec, r, s.value));
    c.append(s);
  } else if (r.kind === 'step') {
    const b = (t, v, label) => { const x = el('button', '', t); x.type = 'button'; x.setAttribute('aria-label', label + ' ' + pretty(r.name));
      x.addEventListener('click', () => put(sec, r, v)); return x; };
    const v = el('output', 'set-val', r.value); v.id = id;
    c.append(b('−', '-', 'Previous'), v, b('+', '+', 'Next'));
  } else {                               // text, num, dec: sent when you leave the field or press Enter
    const i = el('input'), unit = r.kind === 'text' ? '' : r.value.replace(/^-?[\d.]*\s*/, '');
    i.type = 'text'; i.id = id; i.autocomplete = 'off'; i.spellcheck = false;
    i.value = r.kind === 'text' ? r.value : r.value.replace(/\s.*$/, '');
    if (r.kind === 'text') { i.maxLength = r.a; i.autocapitalize = 'characters'; } else { i.inputMode = r.a < 0 ? 'text' : r.kind === 'num' ? 'numeric' : 'decimal'; i.title = `${r.a} to ${r.b}`; }
    const was = i.value;
    i.addEventListener('change', () => { if (i.value.trim() !== was) put(sec, r, r.kind === 'text' ? i.value : i.value.trim().replace(',', '.')); });
    c.append(i);
    if (unit) c.append(el('span', 'set-unit', unit === 'MHZ' ? 'MHz' : unit));
  }
  d.append(l, c);
  return d;
}

function renderSection(sec) {
  let g = $('sec-' + sec.id);
  if (!g) { g = el('section', 'set-group'); g.id = 'sec-' + sec.id; $('s-rows').append(g); }
  const focus = document.activeElement?.id;
  g.textContent = '';
  g.append(el('h3', 'sub-h', sec.name === 'APPS' ? 'Apps' : pretty(sec.name)));
  for (const r of sec.rows) g.append(rowEl(sec, r));
  g.hidden = !sec.rows.length;
  if (focus?.startsWith('set-')) $(focus)?.focus({ preventScroll: true });
}

async function fillOptions(l) {
  for (const sec of conf?.sections || []) {
    let got = false;
    for (const r of sec.rows) {
      if (r.kind !== 'list' || (r.a === 2 && r.value === (r.b ? 'ON' : 'OFF')) || opts.has(r.name + r.a)) continue;
      const o = await readOptions(l, r);
      if (link !== l || !conf) return;
      opts.set(r.name + r.a, o); got = true;
    }
    if (got && !$('sec-' + sec.id)?.contains(document.activeElement)) renderSection(sec);
    else if (got) for (const r of sec.rows) {   // in use: only the lists that were waiting
      const s = $('set-' + r.id), o = opts.get(r.name + r.a);
      if (s?.disabled && o) { s.textContent = ''; o.forEach((t, i) => s.append(new Option(t, i))); s.value = r.b; s.disabled = false; }
    }
  }
}

async function load() {
  if (!link || loading || !visible) return;
  if (updating()) return msg('Wait for the update.');
  const l = link;
  loading = true;
  $('s-again').disabled = true;
  msg('Reading the settings…');
  try {
    const c = await readConf(l);
    for (const s of c.sections) {
      s.rows = await readSection(l, s.id);
      if (link !== l) throw new Error('the link was closed');
    }
    conf = c;
    $('s-rows').textContent = '';
    for (const s of c.sections) renderSection(s);
    $('s-nosave').hidden = c.save;
    $('boot').hidden = !c.boot;
    $('s-old').hidden = true;
    $('s-off').hidden = true;
    msg('');
    await fillOptions(l);
  } catch (e) {
    if (link === l) {
      $('s-old').hidden = !(e instanceof NoSettings);
      msg(e instanceof NoSettings ? '' : 'Not read: ' + e.message, 'bad');
    }
  }
  loading = false;
  $('fh').hidden = !link || !hasApp(27);  // FIND HUB
  $('s-again').disabled = !link;
  buttons();
}

async function reread(l, secs) {
  const c = await readConf(l);
  for (const s of secs) {
    if (!c.sections.some(x => x.id === s.id)) s.rows = [];
    else s.rows = await readSection(l, s.id);
    if (link !== l) return;
    renderSection(s);
  }
  await fillOptions(l);
}

async function put(sec, r, value) {
  const l = link;
  if (!l || !conf) return;
  if (updating() || job) { renderSection(sec); return msg('Wait for the transfer.', 'bad'); }
  try {
    const now = await putSetting(l, r.id, value);
    msg(`${pretty(r.name)}: ${now?.value ?? 'changed'}`, 'good');
    // a change can move others: the frequency moves the bandwidth choices, A/B moves the whole channel section
    const at = conf.sections.indexOf(sec);
    await reread(l, at <= 1 ? conf.sections.slice(0, 2) : [sec]);
  } catch (e) {
    if (link !== l) return;
    msg(`${pretty(r.name)} not changed: ${e.message}`, 'bad');
    renderSection(sec);
  }
}

// --- the power-on picture
function buttons() {
  const ok = !!link && !!conf?.boot && !job;
  $('bt-up').disabled = !ok || !pic;
  $('bt-read').disabled = $('bt-off').disabled = !ok;
  $('bt-dl').disabled = !pic;
}
async function choose() {
  const f = $('bt-file').files[0];
  if (!f) return;
  pic = f.size === PIC_BYTES && /\.bin$/i.test(f.name) ? new Uint8Array(await f.arrayBuffer())
    : await pictureFrom(f, $('bt-fit').checked ? 'contain' : 'cover');
  drawRgb565($('bt-pic'), pic);
  pmsg('');
  buttons();
}
$('bt-file').addEventListener('change', () => choose().catch(() => pmsg('That is not a picture this browser can open.', 'bad')));
$('bt-fit').addEventListener('change', () => choose().catch(() => {}));
async function picJob(what, fn) {
  if (!link || job) return;
  if (updating()) return pmsg('Wait for the update.', 'bad');
  job = true; buttons();
  pmsg(what + '…'); $('bt-bar').hidden = false; $('bt-bar').value = 0;
  try { await fn(link); } catch (e) { pmsg(e.message, 'bad'); }
  job = false; $('bt-bar').hidden = true; buttons();
}
const progress = p => { $('bt-bar').value = p; };
$('bt-up').addEventListener('click', () => picJob('Uploading', async l => {
  await writeBoot(l, pic, { progress });
  pmsg('Saved. Restart the radio to see it.', 'good');
}));
$('bt-read').addEventListener('click', () => picJob('Reading', async l => {
  pic = await readBoot(l, { progress });
  drawRgb565($('bt-pic'), pic);
  pmsg(pic.every(x => x === 0xFF) ? 'The radio has no picture.' : 'The radio\'s picture. Download it to keep it.', 'good');
}));
$('bt-off').addEventListener('click', () => {
  if (!confirm('Remove the power-on picture? Download it first to keep a copy.')) return;
  picJob('Removing the picture', async l => {
    await writeBoot(l, BLANK_PICTURE(), { progress });
    pmsg('Removed. The radio starts on its main screen.', 'good');
  });
});
$('bt-dl').addEventListener('click', () => {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([pic])); a.download = 'boot-picture.bin'; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
});

// --- FIND HUB's key (src/app/findhub.c takes it while it is open)
function fmsg(t, kind = '') { $('fmsg').textContent = t; $('fmsg').className = 'msg ' + kind; }
$('fh-form').addEventListener('submit', async e => {
  e.preventDefault();
  const k = $('fh-key').value.replace(/[\s:]/g, ''), l = link;
  if (!l || job) return;
  if (!/^[0-9a-f]{40}$/i.test(k)) return fmsg(`A key is 40 digits, 0-9 and A-F (this is ${k.length}).`, 'bad');
  try {
    if (!/\bapp FIND_HUB\b/.test((await l.cmd('state')).join(' '))) return fmsg('Open FIND HUB on the radio first.', 'bad');
    await l.cmd('app key ' + k);
    $('fh-key').value = '';
    fmsg('The radio has the key.', 'good');
  } catch (err) { fmsg('The radio did not take it: ' + err.message, 'bad'); }
});

$('s-again').addEventListener('click', load);

// --- remote.js
export const busy = () => job;
export function connected(l) { link = l; conf = null; load(); }
export function disconnected() {
  link = conf = null;
  opts.clear();
  $('s-rows').textContent = '';
  $('boot').hidden = $('fh').hidden = $('s-old').hidden = $('s-nosave').hidden = true;
  $('s-off').hidden = false;
  $('s-again').disabled = true;
  msg('');
  fmsg('');
  $('fh-key').value = '';
  buttons();
}
export function shown(on) {
  visible = on;
  $('fh').hidden = !link || !hasApp(27);
  if (on && link && !conf) load();
}
