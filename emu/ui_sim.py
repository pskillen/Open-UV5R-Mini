#!/usr/bin/env python3
"""Our image in the emulator, with its screen and keypad in a browser.

    python emu/ui_sim.py --isa ../pi32v2-isa --tools <pi32v2-llvm>/bin [--port 8765] [--speed 1] [boot_chain options]

It runs emu/boot_chain.py --serve --lcd (build/fw must have been built) and serves a page on 127.0.0.1 with the
128x128 screen, the radio's keys, PTT-A and PTT-B, and a switch for a received signal. Other options (for example
--calib, --ext FILE) go to boot_chain.py. The keyboard works too: digits, * and #, the arrows for UP and DOWN, Enter for
MENU, Escape or Backspace for EXIT, A for A/B, V for V/M, L for the lamp, = for =, and the space bar held for PTT-A.

The emulated clock is held to the wall clock times --speed (0: as fast as it goes). It is the emulator's count of
SYSTEM_Ms calls, so timing proves nothing about a radio (docs/EMULATOR.md). A key is a short press: KEY holds it
for 60 key reads.
"""
import argparse
import collections
import http.server
import json
import os
import signal
import subprocess
import sys
import threading
import time
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))

PAGE = r"""<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>UV-5R Mini emulator</title>
<style>
  :root { color-scheme: dark; }
  body { margin: 0; font: 14px system-ui, sans-serif; background: #15171a; color: #ddd;
         display: flex; gap: 24px; padding: 24px; align-items: flex-start; flex-wrap: wrap; }
  .radio { background: #26292e; border-radius: 18px; padding: 18px; display: grid; gap: 14px;
           grid-template-columns: auto auto; box-shadow: 0 4px 20px #0008; }
  .side { display: flex; flex-direction: column; gap: 8px; padding-top: 30px; }
  .front { display: flex; flex-direction: column; gap: 14px; align-items: center; }
  canvas { width: 384px; height: 384px; image-rendering: pixelated; background: #000;
           border: 6px solid #0b0c0e; border-radius: 6px; }
  .keys { display: grid; grid-template-columns: repeat(4, 88px); gap: 8px; }
  button { background: #3a3e45; color: #eee; border: 0; border-radius: 8px; height: 40px;
           font: 600 14px system-ui, sans-serif; cursor: pointer; }
  button:hover { background: #474c54; }
  button.on, button:active { background: #2f6fd6; }
  .ptt { width: 64px; height: 70px; background: #4a3a3a; }
  .num { font-size: 18px; }
  .panel { flex: 1; min-width: 320px; display: flex; flex-direction: column; gap: 10px; }
  .row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
  input { background: #222; color: #eee; border: 1px solid #444; border-radius: 6px; padding: 8px; flex: 1; }
  pre { background: #0e0f11; padding: 10px; border-radius: 8px; height: 360px; overflow: auto; margin: 0;
        font: 12px ui-monospace, monospace; white-space: pre-wrap; }
  .muted { color: #888; }
</style></head><body>
<div class="radio">
  <div class="side">
    <button class="ptt" id="ptta" title="Space">PTT A</button>
    <button class="ptt" id="pttb">PTT B</button>
  </div>
  <div class="front">
    <canvas id="lcd" width="128" height="128"></canvas>
    <div class="keys" id="keys"></div>
  </div>
</div>
<div class="panel">
  <div class="row">
    <button id="rx" style="padding:0 14px">Signal: off</button>
    <span class="muted" id="stat">starting</span>
  </div>
  <div class="row">
    <input id="line" placeholder="a command line: KEY 5, RX 1, BATT 540, DTMF 123, or bytes for the cable">
    <button id="send" style="padding:0 14px">Send</button>
  </div>
  <pre id="log"></pre>
</div>
<script>
const KEYS = [
  ['MENU', 5, 'Enter'], ['▲', 6, 'ArrowUp'], ['▼', 7, 'ArrowDown'], ['EXIT', 8, 'Escape'],
  ['A/B', 3, 'a'], ['V/M', 2, 'v'], ['LAMP', 4, 'l'], ['=', 0, '='],
  ['1', 9, '1'], ['2', 10, '2'], ['3', 11, '3'], ['*', 12, '*'],
  ['4', 13, '4'], ['5', 14, '5'], ['6', 15, '6'], ['0', 16, '0'],
  ['7', 17, '7'], ['8', 18, '8'], ['9', 19, '9'], ['#', 20, '#'],
];
const byKey = {Backspace: 8};
const cmd = c => fetch('/cmd', {method: 'POST', body: c});
const pad = document.getElementById('keys');
for (const [label, code, k] of KEYS) {
  const b = document.createElement('button');
  b.textContent = label;
  if (/^[0-9*#]$/.test(label)) b.className = 'num';
  b.title = k.length === 1 ? k.toUpperCase() : k;
  b.onclick = () => cmd('KEY ' + code);
  pad.appendChild(b);
  byKey[k] = code;
}
let ptt = {a: false, b: false};
const sendPtt = () => cmd('PTT ' + ((ptt.a ? 'a' : '') + (ptt.b ? 'b' : '') || '-'));
for (const w of ['a', 'b']) {
  const b = document.getElementById('ptt' + w);
  const set = v => { if (ptt[w] !== v) { ptt[w] = v; b.classList.toggle('on', v); sendPtt(); } };
  b.onpointerdown = () => set(true);
  b.onpointerup = b.onpointerleave = () => set(false);
}
let rx = false;
document.getElementById('rx').onclick = e => {
  rx = !rx; e.target.textContent = 'Signal: ' + (rx ? 'on' : 'off'); e.target.classList.toggle('on', rx);
  cmd('RX ' + (rx ? 1 : 0));
};
const line = document.getElementById('line');
const sendLine = () => { if (line.value) { cmd(line.value); line.value = ''; } };
document.getElementById('send').onclick = sendLine;
line.onkeydown = e => { if (e.key === 'Enter') sendLine(); e.stopPropagation(); };
document.onkeydown = e => {
  if (e.key === ' ') { if (!e.repeat) document.getElementById('ptta').onpointerdown(); e.preventDefault(); return; }
  const k = e.key.length === 1 ? e.key.toLowerCase() : e.key;
  if (k in byKey && !e.repeat) { cmd('KEY ' + byKey[k]); e.preventDefault(); }
};
document.onkeyup = e => { if (e.key === ' ') document.getElementById('ptta').onpointerup(); };

const ctx = document.getElementById('lcd').getContext('2d');
const img = ctx.createImageData(128, 128);
let frame = -1, logAt = 0;
const logEl = document.getElementById('log'), stat = document.getElementById('stat');
async function poll() {
  try {
    const s = await (await fetch('/state?log=' + logAt)).json();
    stat.textContent = s.running ? 'emulated ' + (s.ms / 1000).toFixed(1) + ' s' : 'stopped';
    if (s.log.length) {
      logEl.textContent += s.log.join('\n') + '\n';
      logAt = s.logAt;
      logEl.scrollTop = logEl.scrollHeight;
    }
    if (s.frame !== frame) {
      const px = new Uint8Array(await (await fetch('/frame')).arrayBuffer());
      for (let i = 0; i < 128 * 128; i++) {
        const c = px[2 * i] << 8 | px[2 * i + 1];
        img.data[4 * i] = (c >> 11) * 255 / 31;
        img.data[4 * i + 1] = (c >> 5 & 63) * 255 / 63;
        img.data[4 * i + 2] = (c & 31) * 255 / 31;
        img.data[4 * i + 3] = 255;
      }
      ctx.putImageData(img, 0, 0);
      frame = s.frame;
    }
  } catch (e) { stat.textContent = 'no emulator'; }
  setTimeout(poll, 50);
}
poll();
</script></body></html>
"""


class Emu:
    """boot_chain.py --serve --lcd as a child: each '.' it prints wants a line, which is a queued command, LCD for
    a new picture, or an empty line to let it run."""

    def __init__(self, argv, speed):
        self.cmds = collections.deque()
        self.frame, self.frame_id, self.ms = bytes(128 * 128 * 2), 0, 0
        self.log, self.lock = [], threading.Lock()
        self.speed = speed
        self.proc = subprocess.Popen([sys.executable, os.path.join(HERE, 'boot_chain.py'), '--serve', '--lcd'] + argv,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1,
                                     encoding='latin1')
        threading.Thread(target=self.run, daemon=True).start()

    def send(self, line):
        self.cmds.append(line.replace('\n', ' ').strip())

    def run(self):
        p, last_lcd, t0 = self.proc, 0.0, None
        for line in p.stdout:
            if line == '.\n':
                now = time.monotonic()
                if self.cmds:
                    out = self.cmds.popleft()
                elif now - last_lcd > 0.04:
                    out, last_lcd = 'LCD', now
                else:
                    out = ''
                try:
                    p.stdin.write(out + '\n')
                    p.stdin.flush()
                except (BrokenPipeError, OSError):
                    break
            elif line.startswith('#lcd '):
                _, ms, data = line.split(' ', 2)
                self.ms = int(ms)
                if data.strip() != 'same':
                    self.frame = bytes.fromhex(data.strip())
                    self.frame_id += 1
                if self.speed > 0:               # hold the emulated clock to the wall clock
                    now = time.monotonic()
                    if t0 is None:
                        t0 = now - self.ms / 1000 / self.speed
                    ahead = self.ms / 1000 / self.speed - (now - t0)
                    if ahead > 0:
                        time.sleep(min(ahead, 0.5))
                    elif ahead < -1:                 # slower than real time: don't race to catch up later
                        t0 = now - self.ms / 1000 / self.speed
            else:
                with self.lock:
                    self.log.append(line.rstrip('\n'))
        with self.lock:
            self.log.append('(the emulator stopped, code %s)' % p.wait())


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--port', type=int, default=8765)
    ap.add_argument('--speed', type=float, default=1.0, help='emulated seconds per second; 0 for as fast as it goes')
    ap.add_argument('--no-open', action='store_true', help='do not open the browser')
    a, rest = ap.parse_known_args()
    emu = Emu(rest, a.speed)

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, body, kind):
            self.send_response(200)
            self.send_header('Content-Type', kind)
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def local(self):
            """Only the page itself, from this machine: a web page open in the browser must not reach the emulator
            (the serve line has EXT <file>, which writes a file), and a name that rebinds to 127.0.0.1 must not either."""
            ok = ('127.0.0.1:%d' % a.port, 'localhost:%d' % a.port)
            origin = self.headers.get('Origin')
            if self.headers.get('Host') not in ok or (origin is not None and origin not in ('http://' + h for h in ok)):
                self.send_error(403)
                return False
            return True

        def do_GET(self):
            if not self.local():
                return
            path, _, query = self.path.partition('?')
            if path == '/':
                self.reply(PAGE.encode(), 'text/html; charset=utf-8')
            elif path == '/frame':
                self.reply(emu.frame, 'application/octet-stream')
            elif path == '/state':
                try:
                    at = int(query.split('=')[1]) if query.startswith('log=') else 0
                except ValueError:
                    at = 0
                with emu.lock:
                    log = emu.log[at:]
                    n = len(emu.log)
                self.reply(json.dumps({'frame': emu.frame_id, 'ms': emu.ms, 'log': log, 'logAt': n,
                                       'running': emu.proc.poll() is None}).encode(), 'application/json')
            else:
                self.send_error(404)

        def do_POST(self):
            if not self.local():
                return
            if self.path == '/cmd':
                n = int(self.headers.get('Content-Length', 0))
                line = self.rfile.read(min(n, 4096)).decode('latin1')
                if line.lstrip().upper().startswith('EXT'):      # writes a file: from boot_chain's own stdin only
                    self.send_error(403)
                    return
                emu.send(line)
                self.reply(b'ok', 'text/plain')
            else:
                self.send_error(404)

    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt))
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', a.port), Handler)
    url = 'http://127.0.0.1:%d/' % a.port
    print('the emulator page: ' + url, flush=True)
    if not a.no_open:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        emu.proc.kill()
        emu.proc.wait()


if __name__ == '__main__':
    main()
