#!/usr/bin/env python3
"""The ZONES app's reader (UV-5R-Mini-Apps/zones/zones.c) and src/store/zones.c ZONES_Check, on the same bytes.

Every golden vector in tests/vectors/ (the table, and the scan-set and order blocks the system does not read) and
the header mutations from the upstream comparison: byte 7, a byte in 10-61, the name flags, and the rejects.
The app's usable count and ZONES_Check's count must be the same on every case. The three mutations his reader
accepts (byte 7, byte 20, name flags) must be accepted by both; the rest of that list must be refused by both.

Skips when the apps checkout is not there (UV5R_APPS, or ../UV-5R-Mini-Apps next to this repo).

    python tests/zones_app_host.py
"""
import ctypes
import json
import os
import struct
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tests'))
import zones_host as zh  # noqa: E402

APPS = os.environ.get('UV5R_APPS') or os.path.join(os.path.dirname(ROOT), 'UV-5R-Mini-Apps')
APP = os.path.join(APPS, 'zones')
VEC = os.path.join(ROOT, 'tests', 'vectors')
T_OK = 3

fails = 0


def ok(cond, what):
    global fails
    print('%s %s' % ('ok  ' if cond else 'FAIL', what))
    if not cond:
        fails += 1


class Session:
    def __init__(self, exe):
        self.p = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)

    def q(self, cmd):
        self.p.stdin.write(cmd + '\n')
        self.p.stdin.flush()
        line = self.p.stdout.readline().rstrip('\n')
        if not line or line.startswith('FAIL'):
            raise SystemExit('zones_app_host: %r -> %r' % (cmd[:40], line))
        return line

    def close(self):
        self.p.stdin.close()
        self.p.wait(10)


def build():
    if not os.path.isfile(os.path.join(APP, 'zones.c')):
        print('skip: no ZONES app at %s (set UV5R_APPS)' % APP)
        raise SystemExit(0)
    out = os.path.join(ROOT, 'build', 'host')
    os.makedirs(out, exist_ok=True)
    exe = os.path.join(out, 'zones_app_host' + ('.exe' if os.name == 'nt' else ''))
    r = subprocess.run(['gcc', '-std=c11', '-O1', '-Wall', '-Wextra', '-Werror',
                        '-I', os.path.join(ROOT, 'src'), '-I', APP,
                        os.path.join(ROOT, 'tests', 'zones_app_host.c'), '-o', exe],
                       capture_output=True, text=True)
    if r.returncode:
        sys.stdout.write(r.stderr)
        raise SystemExit('FAIL: tests/zones_app_host.c builds with the app')
    return exe


def system_lib():
    out = os.path.join(ROOT, 'build', 'host')
    os.makedirs(out, exist_ok=True)
    dll = os.path.join(out, 'zones_app_sys.so' if os.name != 'nt' else 'zones_app_sys.dll')
    subprocess.run(['gcc', '-std=c11', '-O1', '-Wall', '-Wextra', '-Werror', '-fPIC', '-shared',
                    '-DCHANNELS_HOST_TEST', '-DSETTINGS_ENABLE_SAVE=0', '-I', os.path.join(ROOT, 'src')]
                   + [os.path.join(ROOT, 'src', p) for p in ('store/zones.c', 'store/channels.c', 'radio/tones.c')]
                   + ['-o', dll], check=True)
    lib = ctypes.CDLL(dll)
    read = ctypes.CFUNCTYPE(None, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint32)
    lib.zones_host_read.argtypes = [read]
    lib.ZONES_Check.restype = ctypes.c_uint

    def read_flash(a, buf, n):
        ctypes.memmove(buf, bytes(zh.FLASH[a:a + n]), n)

    system_lib.cb = read(read_flash)    # the callback has to stay alive for every ZONES_Check
    lib.zones_host_read(system_lib.cb)
    return lib


def app_count(exe, sec):
    s = Session(exe)
    s.q('sector ' + bytes(sec).hex())
    p = s.q('check').split()
    s.close()
    state, n = int(p[1]), int(p[2])
    return (n if state == T_OK else 0), state


def agree(exe, lib, what, sec, want=None):
    zh.FLASH[0xC000:0xD000] = bytes(sec).ljust(0x1000, b'\xff')[:0x1000]
    sys_n = lib.ZONES_Check()
    app_n, state = app_count(exe, zh.FLASH[0xC000:0xD000])
    ok(app_n == sys_n and (want is None or sys_n == want),
       '%s: app %d (state %d), system %d%s' % (what, app_n, state, sys_n,
                                                '' if want is None else ', want %d' % want))


def recrc():
    n = zh.FLASH[0xC005]
    body = (bytes(zh.FLASH[0xC000:0xC03E]) + bytes(zh.FLASH[0xC200:0xC200 + 16 * n])
            + bytes(zh.FLASH[0xC400:0xC400 + 128 * n]))
    struct.pack_into('<H', zh.FLASH, 0xC03E, zh.crc16(body))


def main():
    exe = build()
    lib = system_lib()
    for fname in ('mmz1', 'mmzs', 'mmzo'):
        d = json.load(open(os.path.join(VEC, fname + '-v1.json')))
        for name, v in d['vectors'].items():
            zh.FLASH[0xC000:0xD000] = b'\xFF' * 0x1000
            zh.apply_frames(v['frames'])
            agree(exe, lib, '%s/%s' % (fname, name), zh.FLASH[0xC000:0xD000], len(v['zones']))
        for name, v in d.get('rejects', {}).items():
            zones = v['zones']
            zh.table([(z['name'], z['slots']) for z in zones])
            stream = bytes.fromhex(v['stream_hex'])
            for o, x in enumerate(stream):
                zh.FLASH[0xC040 + o if o < 448 else 0xC380 + o - 448] = x
            agree(exe, lib, '%s/reject %s' % (fname, name), zh.FLASH[0xC000:0xD000], len(zones))

    d = json.load(open(os.path.join(VEC, 'mmz1-v1.json')))
    base = d['vectors']['one']

    def fresh():
        zh.FLASH[0xC000:0xD000] = b'\xFF' * 0x1000
        zh.apply_frames(base['frames'])

    fresh()
    agree(exe, lib, 'mut: base table', zh.FLASH[0xC000:0xD000], 1)
    # report 33: his reader accepts byte 7, byte 20 and the name flags, and refuses the rest
    muts = [
        ('flags byte 6 = 1', 0xC006, 1, 0),
        ('byte 7 = 1', 0xC007, 1, 1),
        ('byte 20 = 1', 0xC014, 1, 1),
        ('version 2', 0xC004, 2, 0),
        ('N = 25', 0xC005, 25, 0),
        ('slot count 1000', 0xC008, 0xE8, 0),
        ('name flags = 1', 0xC20E, 1, 1),
        ('name byte after 00', 0xC20B, 0x41, 0),
        ('bitmap pad bit', 0xC47C, 0x80, 0),
        ('bitmap flipped, CRC not fixed', 0xC400, None, 0),
    ]
    for what, addr, val, want in muts:
        fresh()
        if val is None:
            zh.FLASH[addr] ^= 1
        else:
            zh.FLASH[addr] = zh.FLASH[addr] | val if addr == 0xC47C else val
            recrc()
        agree(exe, lib, 'mut: ' + what, zh.FLASH[0xC000:0xD000], want)

    agree(exe, lib, 'blank sector', b'\xff' * 0x1000, 0)
    zh.table([])
    agree(exe, lib, 'count 0', zh.FLASH[0xC000:0xD000], 0)
    print('ALL OK' if not fails else '%d FAILED' % fails)
    raise SystemExit(1 if fails else 0)


if __name__ == '__main__':
    main()
