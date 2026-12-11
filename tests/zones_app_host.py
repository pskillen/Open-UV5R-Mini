#!/usr/bin/env python3
"""The ZONES app's reader (UV-5R-Mini-Apps/zones/zones.c) and src/store/zones.c ZONES_Check, on the same bytes.

Every golden vector in tests/vectors/ (the table, and the scan-set and order blocks the system does not read) and
the header mutations from the upstream comparison: byte 7, a byte in 10-61, the name flags, and the rejects.
The app's whole answer and ZONES_Check must agree on every case: the status (no table, a bad table, a good
one, or a good table with no zones), the count, and, when the table is good, every name and every member
bitmap. The three mutations his reader accepts (byte 7, byte 20, name flags) must be accepted by both; the
rest of that list must be refused by both. A count of 25 with valid names, a name byte of 0x1F, 0x7F or
0x80, an all-FF sector and a count of 0 are checked on their own, so a reader that only compares counts
cannot pass.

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
T_NO, T_NONE, T_BAD, T_OK = 0, 1, 2, 3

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
    lib.ZONES_Name.argtypes = [ctypes.c_uint, ctypes.c_char_p]
    lib.ZONES_Has.argtypes = [ctypes.c_uint, ctypes.c_uint]
    lib.ZONES_Has.restype = ctypes.c_bool

    def read_flash(a, buf, n):
        ctypes.memmove(buf, bytes(zh.FLASH[a:a + n]), n)

    system_lib.cb = read(read_flash)    # the callback has to stay alive for every ZONES_Check
    lib.zones_host_read(system_lib.cb)
    return lib


def app_read(exe, sec):
    s = Session(exe)
    s.q('sector ' + bytes(sec).hex())
    p = s.q('check').split()
    state, n = int(p[1]), int(p[2])
    zones = []
    for _ in range(n):
        name, bits = s.p.stdout.readline().split()[1:]
        zones.append((bytes.fromhex(name).decode('latin1'), bytes.fromhex(bits)))
    s.close()
    return state, zones


def expect_state(sec, sys_n):
    """ZONES_Check returns 0 for no table, a bad table and a count of 0. The header says which."""
    if sys_n:
        return T_OK
    h = bytes(sec[:64]).ljust(64, b'\xff')
    if h == b'\xff' * 64:
        return T_NONE
    slots = h[8] | (h[9] << 8)
    if h[:4] == b'MMZ1' and h[4] == 1 and h[5] == 0 and not h[6] and slots == 999 \
            and zh.crc16(h[:62]) == (h[62] | (h[63] << 8)):
        return T_NO
    return T_BAD


def sys_members(lib, z):
    m = bytearray(125)
    for n in range(999):
        if lib.ZONES_Has(z, n):
            m[n >> 3] |= 1 << (n & 7)
    return bytes(m)


def agree(exe, lib, what, sec, want=None):
    blob = bytes(sec)
    if len(blob) < 0x1000:
        blob = blob.ljust(0x1000, b'\xff')
    zh.FLASH[0xC000:0xC000 + len(blob)] = blob
    if len(blob) < 0x2000:
        zh.FLASH[0xC000 + len(blob):0xE000] = b'\xff' * (0x2000 - len(blob))
    sys_n = lib.ZONES_Check()
    state, zones = app_read(exe, blob)
    app_n = len(zones) if state == T_OK else 0
    want_state = expect_state(blob, sys_n)
    ok(app_n == sys_n and state == want_state and (want is None or sys_n == want),
       '%s: app %d (state %d, want state %d), system %d%s' % (
           what, app_n, state, want_state, sys_n, '' if want is None else ', want %d' % want))
    if state == T_OK and state == want_state:
        for i in range(sys_n):
            b = ctypes.create_string_buffer(13)
            lib.ZONES_Name(i, b)
            ok(i < len(zones) and zones[i][0] == b.value.decode('latin1') and zones[i][1] == sys_members(lib, i),
               '%s: zone %d name and members' % (what, i))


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

    for val, what in ((0x1F, 'name byte 0x1F'), (0x7F, 'name byte 0x7F'), (0x80, 'name byte 0x80')):
        fresh()
        zh.FLASH[0xC200] = val
        recrc()
        agree(exe, lib, 'mut: ' + what, zh.FLASH[0xC000:0xD000], 0)
    zh.FLASH[0xD000:0xE000] = b'\xff' * 0x1000
    zh.table([('Z%02d' % i, [i]) for i in range(25)])
    agree(exe, lib, 'mut: 25 zones, otherwise valid', bytes(zh.FLASH[0xC000:0xD080]), 0)

    agree(exe, lib, 'blank sector', b'\xff' * 0x1000, 0)
    zh.table([])
    agree(exe, lib, 'count 0', zh.FLASH[0xC000:0xD000], 0)
    print('ALL OK' if not fails else '%d FAILED' % fails)
    raise SystemExit(1 if fails else 0)


if __name__ == '__main__':
    main()
