#!/usr/bin/env python3
"""A system patch (src/patch/patch.h) from one firmware.bin to another, or the parts of one firmware.bin.

    python tools/mkpatch.py OLD.bin NEW.bin -o system.patch     the patch and a line about it
    python tools/mkpatch.py --full NEW.bin -o system.patch      the whole new system (from any old one)
    python tools/mkpatch.py --list NEW.bin                      the system and the modules in an image

firmware.bin is the whole app slot from 0x01E00100 (build/fw/firmware.bin). The web page makes the same patches
(web/lib/patch.js); tests/patch_host.py checks both.
"""
import argparse
import json
import pathlib
import shutil
import struct
import subprocess
import sys
import zlib

BASE = 0x01E00100
SYSTEM, SYSTEM_END = 0x01E06000, 0x01E52000
MODULES, MODULES_END = 0x01E52000, 0x01E69000
SECTOR = 0x1000
UNIT = 0x800
SYS_LEN = SYSTEM_END - SYSTEM
STAGE_LEN = 0x100000 - 0x0CA000     # in the external flash (map.h MAP_XSTAGE)
WBITS = 13
SYS_MAGIC, MOD_MAGIC = b'OUS1', b'MOD1'


def system_of(image):
    """The system area of a firmware.bin, as the radio has it (0xFF after the image)."""
    s = image[SYSTEM - BASE:SYSTEM_END - BASE]
    s = s + b'\xFF' * (SYS_LEN - len(s))
    if s[:4] != SYS_MAGIC:
        raise SystemExit('no system in this image (an older build, before patches?)')
    return s


def head_of(system):
    magic, layout, kind, entry, end, api = struct.unpack_from('<6I', system)
    return {'layout': layout, 'kind': kind, 'entry': entry, 'end': end, 'api': api,
            'build': system[24:64].split(b'\0')[0].decode('latin1')}


def modules_of(image):
    out = []
    a = MODULES
    unit = UNIT if head_of(system_of(image))['layout'] > 1 else SECTOR      # layout 1 had whole sectors
    while a < MODULES_END and a - BASE + 64 <= len(image):
        h = image[a - BASE:a - BASE + 64]
        if h[:4] != MOD_MAGIC:
            a += unit
            continue
        major, count, df, size = struct.unpack_from('<HHII', h, 4)
        mid, flags, units = h[32], h[33], h[34]
        body = image[a - BASE:a - BASE + size]
        name_ptr = struct.unpack_from('<I', body, df - a)[0]
        name = body[name_ptr - a:].split(b'\0')[0].decode('latin1')
        out.append({'at': a, 'id': mid, 'flags': flags, 'room': units * unit, 'size': size, 'crc': zlib.crc32(body),
                    'api': major << 16 | count, 'ver': h[40] | h[41] << 8, 'name': name, 'data': body})
        a += units * unit
    return out


def sector_sum(system):
    """PATCH_Sum: the CRC32 of the sectors' CRC32s."""
    return zlib.crc32(b''.join(struct.pack('<I', zlib.crc32(system[o:o + SECTOR])) for o in range(0, SYS_LEN, SECTOR)))


def varint(v):
    out = bytearray()
    while v > 0x7F:
        out.append(v & 0x7F | 0x80)
        v >>= 7
    out.append(v)
    return bytes(out)


def zigzag(v):
    return (v << 1) ^ (v >> 31)


K = 8


def index(old):
    idx = {}
    for p in range(0, len(old) - K + 1):
        key = old[p:p + K]
        if key == b'\xFF' * K or key == b'\0' * K:
            continue
        idx.setdefault(key, []).append(p)
    return idx


def steps(old, new, idx, order):
    """The stream, before deflate, writing the sectors in this order. idx None: new bytes only."""
    out = bytearray()
    ok = [True] * (SYS_LEN // SECTOR + 1)      # still the old sector
    ok[-1] = False
    for sec in order:
        base, j, lit, cur, said = sec * SECTOR, 0, 0, 0, 0
        out += struct.pack('<H', sec)

        def literals(upto):
            nonlocal out
            if upto > lit:
                out += varint((upto - lit - 1) << 2) + new[base + lit:base + upto]

        while j < SECTOR:
            best = (0, 0, 0)
            if idx is not None:
                cands = [cur] + [p - (base + j) for p in idx.get(new[base + j:base + j + K], ())[:24]]
                for c, d in enumerate(cands):
                    src = base + j + d
                    if src < 0 or src >= SYS_LEN or (c and d == cur):
                        continue
                    n = sc = bs = bl = 0
                    while n < SECTOR - j:
                        q = src + n
                        if q >= SYS_LEN or not ok[q >> 12]:
                            break
                        sc += 1 if old[q] == new[base + j + n] else -1
                        n += 1
                        if sc > bs:
                            bs, bl = sc, n
                        elif sc < bs - 24:
                            break
                    if bs > best[0] + (0 if c == 0 else 8):
                        best = (bs, bl, d)
            if best[0] >= 12 or (best[1] and j + best[1] == SECTOR and best[0] > 4):
                literals(j)
                n, d = best[1], best[2]
                diff = bytes((new[base + j + k] - old[base + j + d + k]) & 255 for k in range(n))
                kind = 2 if any(diff) else 1
                out += varint((n - 1) << 2 | kind) + varint(zigzag(d - said))
                if kind == 2:
                    out += diff
                said = cur = d
                j += n
                lit = j
            else:
                j += 1
        literals(SECTOR)
        ok[sec] = False
    return bytes(out)


def deflate(b):
    c = zlib.compressobj(9, zlib.DEFLATED, -WBITS, 9)
    return c.compress(b) + c.flush()


def deflate_hard(b):
    """smaller, with the web page's own packer (needs node); None without it"""
    node = shutil.which('node')
    if not node:
        return None
    js = ("import { deflate } from %s; const a = []; for await (const c of process.stdin) a.push(c);"
          "process.stdout.write(deflate(new Uint8Array(Buffer.concat(a)), true));"
          % json.dumps(pathlib.Path(__file__).resolve().parent.parent.joinpath('web/lib/patch.js').as_uri()))
    out = subprocess.run([node, '--input-type=module', '-e', js], input=b, stdout=subprocess.PIPE, check=True).stdout
    d = zlib.decompressobj(-WBITS)
    if d.decompress(out) + d.flush() != b:
        raise SystemExit('the packer is wrong')
    return out


def make(old, new, full=False):
    """old, new: system areas. -> (patch bytes, info). full: new bytes only (old is then only named by its sum)."""
    ho, hn = head_of(old), head_of(new)
    if ho['kind'] != hn['kind']:
        raise SystemExit('two kinds of radio (NRF / NRFB): no')
    if ho['layout'] != hn['layout']:
        raise SystemExit('another layout: a full cable update is needed')
    n = SYS_LEN // SECTOR
    change = [s for s in range(n) if old[s * SECTOR:(s + 1) * SECTOR] != new[s * SECTOR:(s + 1) * SECTOR]]
    if not change:
        raise SystemExit('nothing to change')
    idx = None if full else index(old)
    tries = [deflate(steps(old, new, idx, o)) for o in ((change,) if full else (change[::-1], change))]
    data = min(tries, key=len)
    if len(data) > STAGE_LEN:
        data = deflate_hard(steps(old, new, idx, change)) or data
    if len(data) > STAGE_LEN:
        raise SystemExit('the patch is too big (%d bytes): a full cable update is needed' % len(data))
    return data, {'len': len(data), 'crc': zlib.crc32(data), 'old': sector_sum(old), 'new': sector_sum(new),
                  'steps': len(change), 'kind': hn['kind'], 'layout': hn['layout'], 'build': hn['build']}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('images', nargs='+')
    ap.add_argument('--full', action='store_true')
    ap.add_argument('--list', action='store_true')
    ap.add_argument('-o', '--out')
    a = ap.parse_args()
    im = [open(p, 'rb').read() for p in a.images]
    if a.list:
        h = head_of(system_of(im[0]))
        print('system %s: %d bytes, kind %d, api %d.%d, sum %08X' % (h['build'], h['end'] - SYSTEM, h['kind'], h['api'] >> 16,
                                                                    h['api'] & 0xFFFF, sector_sum(system_of(im[0]))))
        for m in modules_of(im[0]):
            print('%08X  id %2d  %5d of %5d bytes  crc %08X  %s' % (m['at'], m['id'], m['size'], m['room'], m['crc'], m['name']))
        return 0
    new = system_of(im[-1])
    old = new if len(im) == 1 else system_of(im[0])
    if a.full and len(im) == 1:
        old = bytes(b ^ 1 if 64 <= i % SECTOR else b for i, b in enumerate(new))    # every sector differs
    data, info = make(old, new, a.full)
    print(' '.join('%s=%s' % (k, ('%08X' % v) if k in ('crc', 'old', 'new') else v) for k, v in info.items()))
    if a.out:
        open(a.out, 'wb').write(data)
    return 0


if __name__ == '__main__':
    sys.exit(main())
