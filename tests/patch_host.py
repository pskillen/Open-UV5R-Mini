#!/usr/bin/env python3
"""System patches on the PC: the maker (tools/mkpatch.py, web/lib/patch.js) and the radio's real copier
(src/patch/patch.c) with the power cut at every flash write.

    python tests/patch_host.py [OLD.bin NEW.bin] [--stride 1]

Without images: made-up systems (code inserted, removed, moved). Needs a host gcc, and node for the web part. Also
checks that the layout numbers agree in map.h, the linker scripts, mkapi.py, mkpatch.py and patch.js.
"""
import argparse
import os
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import mkpatch as P  # noqa: E402

fails = 0


def check(cond, what):
    global fails
    if not cond:
        fails += 1
    print('%-70s %s' % (what, 'ok' if cond else 'FAIL'))


def layout():
    txt = lambda *p: open(os.path.join(ROOT, *p), encoding='utf-8').read()
    m = dict((k, int(v, 16)) for k, v in re.findall(r'#define MAP_(\w+)\s+0x([0-9A-Fa-f]+)u', txt('src', 'module', 'map.h')))
    api = txt('tools', 'mkapi.py')
    check((m['SYSTEM'], m['SYSTEM_END'], m['MODULES'], m['MODULES_END']) == (P.SYSTEM, P.SYSTEM_END, P.MODULES, P.MODULES_END),
          'map.h = mkpatch.py')
    xs = dict((k, int(v, 16)) for k, v in re.findall(r'#define MAP_(\w+)\s+0x([0-9A-Fa-f]+)u', txt('src', 'module', 'map.h')))
    check(xs['STAGE_END'] - xs['XSTAGE'] == P.STAGE_LEN, 'stage length')
    check('MODS, MODS_END = 0x%08X, 0x%08X' % (m['MODULES'], m['MODULES_END']) in api
          and 'API_FN, API_FN_END = 0x%08X' % (m['SYSTEM'] + 0x80) in api, 'map.h = mkapi.py')
    fw = txt('src', 'firmware.ld')
    check('ORIGIN = 0x%08X, LENGTH = 0x%X' % (m['SYSTEM'], m['SYSTEM_END'] - m['SYSTEM']) in fw, 'map.h = firmware.ld')
    lay = re.search(r'#define MAP_LAYOUT\s+(\d+)u', txt('src', 'module', 'map.h')).group(1)
    check('LONG(0x3153554F) LONG(%s)' % lay in fw and 'BYTE(0) LONG(%s)' % lay in txt('src', 'module', 'module.ld'), 'the layout number is the same everywhere')
    core = txt('src', 'core', 'core.ld')
    check('ORIGIN = 0x%08X, LENGTH = 0x%X' % (m['CORE'], m['SYSTEM'] - m['CORE']) in core, 'map.h = core.ld')
    img = txt('src', 'module', 'image.ld')
    check('.core 0x%08X' % m['CORE'] in img and '.system 0x%08X' % m['SYSTEM'] in img
          and '<= 0x%X, "the core' % (m['SYSTEM'] - m['CORE']) in img
          and '<= 0x%X, "the system' % (m['SYSTEM_END'] - m['SYSTEM']) in img, 'map.h = image.ld')
    check(m['END'] <= 0x01E00100 + 0x77AC8 and m['JOURNAL'] == m['MODULES_END'] and m['SPARE'] == m['JOURNAL'] + 0x1000
          and m['BIG'] == m['SPARE'] + 0x1000 and m['BIG'] + m['BIG_LEN'] == m['END'], 'the areas follow on and end inside the stock app slot')
    js = os.path.join(ROOT, 'web', 'lib', 'patch.js')
    if os.path.exists(js):
        t = open(js, encoding='utf-8').read()
        check(all('0x%08X' % m[k] in t for k in ('SYSTEM', 'SYSTEM_END', 'MODULES', 'MODULES_END')),
              'map.h = patch.js')
    import mkflashimg
    import mkufw
    check(m['FLASH'] == mkflashimg.FLASH_BIN_AT + mkufw.APP_AREA, 'map.h: the app area is where the flash image has it')
    for kind in ('nrf', 'nrfb'):
        want = 'writes=%X-%X,' % (m['SYSTEM'] - 0x01E00000 + 0x4000, m['END'] - 0x01E00000 + 0x4000)
        check(want in txt('src', 'variant', kind + '.c'), '%s marker starts above the core' % kind)


def made_up(seed):
    """an old and a new system: code-like bytes, then functions inserted, removed and changed all over"""
    r = random.Random(seed)
    words = [bytes(r.randrange(256) for _ in range(r.choice((2, 4, 4, 6)))) for _ in range(900)]
    body = bytearray()
    while len(body) < 150000:
        body += r.choice(words)
    new = bytearray(body)
    for _ in range(r.randrange(1, 12)):
        at = r.randrange(len(new))
        k = r.randrange(4)
        if k == 0:
            new[at:at] = b''.join(r.choice(words) for _ in range(r.randrange(1, 400)))
        elif k == 1:
            del new[at:at + r.randrange(1, 900)]
        elif k == 2:
            n = r.randrange(1, 3000)
            chunk = new[at:at + n]
            del new[at:at + n]
            new[r.randrange(len(new)):0] = chunk
        else:
            for i in range(at, min(len(new), at + 4000), 24):
                new[i] = r.randrange(256)

    def sys_(b):
        h = struct.pack('<6I', 0x3153554F, 2, 1, P.SYSTEM + 0x100, P.SYSTEM + 64 + len(b), 0x10001) + b'test'.ljust(40, b'\0')
        s = h + bytes(b)
        return s + b'\xFF' * (P.SYS_LEN - len(s))
    return sys_(body), sys_(new)


def node_patch(d, old, new, full):
    node = shutil.which('node')
    js = os.path.join(ROOT, 'web', 'lib', 'patch.js')
    if not node or not os.path.exists(js):
        return None
    o, n, q = (os.path.join(d, x) for x in ('o.bin', 'n.bin', 'q.bin'))
    open(o, 'wb').write(old)
    open(n, 'wb').write(new)
    script = os.path.join(d, 'run.mjs')
    open(script, 'w').write(
        "import { makePatch, sectorSum } from %r;\nimport fs from 'fs';\n"
        "const o=new Uint8Array(fs.readFileSync(%r)), n=new Uint8Array(fs.readFileSync(%r));\n"
        "const r=await makePatch(o,n,%s); fs.writeFileSync(%r, r.data);\n"
        "console.log(JSON.stringify({len:r.data.length,crc:r.crc,old:r.old,new:r.new,steps:r.steps}));\n"
        % ('file:///' + js.replace(os.sep, '/'), o, n, 'true' if full else 'false', q))
    r = subprocess.run([node, script], capture_output=True, text=True)
    if r.returncode:
        print(r.stderr)
        return None
    import json
    return open(q, 'rb').read(), json.loads(r.stdout)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('images', nargs='*')
    ap.add_argument('--stride', type=int, default=7)
    ap.add_argument('--made-up', type=int, default=4)
    a = ap.parse_args()
    layout()
    d = tempfile.mkdtemp(prefix='patch-')
    exe = os.path.join(d, 'patch_host.exe')
    subprocess.run(['gcc', '-std=gnu11', '-O2', '-Wall', '-Wextra', '-I', os.path.join(ROOT, 'src'),
                    os.path.join(ROOT, 'tests', 'patch_host.c'), os.path.join(ROOT, 'src', 'patch', 'patch.c'), '-o', exe], check=True)
    pairs = []
    if a.images:
        im = [P.system_of(open(p, 'rb').read()) for p in a.images]
        pairs += [('%s -> %s' % (os.path.basename(a.images[i]), os.path.basename(a.images[i + 1])), im[i], im[i + 1])
                  for i in range(len(im) - 1)]
    pairs += [('made up %d' % s,) + made_up(s) for s in range(a.made_up)]
    for name, old, new in pairs:
        for full in (False, True):
            runs = []
            data, info = P.make(old, new, full)
            runs.append(('mkpatch.py', data, info))
            j = node_patch(d, old, new, full)
            if j:
                runs.append(('patch.js', j[0], {**j[1]}))
                check((j[1]['old'], j[1]['new'], j[1]['steps']) == (info['old'], info['new'], info['steps']), '  patch.js: the same sums')
            for who, data, info in runs:
                files = [os.path.join(d, x) for x in ('old', 'new', 'patch')]
                for f, b in zip(files, (old, new, data)):
                    open(f, 'wb').write(b)
                r = subprocess.run([exe] + files + ['%X' % info['old'], '%X' % info['new'], str(info['steps']), '%X' % info['crc'],
                                                    str(a.stride * (5 if full else 1)), '1'], capture_output=True, text=True)
                print(r.stdout.strip())
                check(r.returncode == 0, '%s, %s%s: %d bytes' % (name, who, ', whole' if full else '', len(data)))
    shutil.rmtree(d, ignore_errors=True)
    print('FAIL' if fails else 'all ok')
    return fails != 0


if __name__ == '__main__':
    sys.exit(main())
