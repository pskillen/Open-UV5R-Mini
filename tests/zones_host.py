#!/usr/bin/env python3
"""The zone table reader (src/store/zones.c) on the PC, against tables made here.

    python tests/zones_host.py
"""
import ctypes
import json
import os
import struct
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FLASH = bytearray(b'\xFF' * 0x10000)


def crc16(b, crc=0):
    for x in b:
        crc ^= x << 8
        for _ in range(8):
            crc = (crc << 1 ^ 0x1021 if crc & 0x8000 else crc << 1) & 0xFFFF
    return crc


def table(zones):
    """zones: [(name, [channels, 0-based])]"""
    FLASH[0xC000:0xD000] = b'\xFF' * 0x1000
    head = bytearray(64)
    head[:6] = b'MMZ1' + bytes([1, len(zones)])
    struct.pack_into('<H', head, 8, 999)
    names = bits = b''
    for i, (name, members) in enumerate(zones):
        rec = name.encode().ljust(12, b'\0') + struct.pack('<HH', len(members), 0)
        m = bytearray(128)
        for n in members:
            m[n >> 3] |= 1 << (n & 7)
        FLASH[0xC200 + 16 * i:0xC210 + 16 * i] = rec
        FLASH[0xC400 + 128 * i:0xC480 + 128 * i] = m
        names += rec
        bits += bytes(m)
    struct.pack_into('<H', head, 62, crc16(head[:62] + names + bits))
    FLASH[0xC000:0xC040] = head


def channels(filled):
    FLASH[0:999 * 32] = b'\xFF' * (999 * 32)
    for n in filled:
        FLASH[32 * n:32 * n + 4] = bytes.fromhex('00502514')      # 145.25000 MHz


COUNT = 999


def apply_frames(frames):
    """W frames as program.c takes them: a W at 0xC000 blanks the sector first."""
    for f in frames:
        a, b = f['addr'], bytes.fromhex(f['hex'])
        if a == 0xC000:
            FLASH[0xC000:0xD000] = b'\xFF' * 0x1000
        FLASH[a:a + len(b)] = b


def slot_next(members, live, n, d):
    """The next live member of the zone from n in slot order, wrapping; -1 when none."""
    for k in range(1, COUNT + 1):
        m = (n + d * k) % COUNT
        if m in members and m in live:
            return m
    return -1


def vectors(lib, check):
    """The golden vectors of docs/ZONES-FORMAT.md (tests/vectors/, shared with the MM9PDY firmware): the frames Studio
    sends give the sector, and this reader loads the zones, names and members and steps through them. The MMZS and MMZO
    blocks are not read, so the reject sectors, which break only those, must still load the table."""
    for fname in ('mmz1', 'mmzs', 'mmzo'):
        d = json.load(open(os.path.join(ROOT, 'tests', 'vectors', fname + '-v1.json')))
        for name, v in d['vectors'].items():
            zones = v['zones']
            live = {n for z in zones for n in z['slots']}
            extra = next((n for n in range(COUNT) if n not in live), None)    # a filled channel outside every zone
            channels(sorted(live | ({extra} if extra is not None else set())))
            FLASH[0xC000:0xD000] = b'\xFF' * 0x1000
            apply_frames(v['frames'])
            if 'sector_hex' in v:
                sec = bytes.fromhex(v['sector_hex'])
                check('%s/%s: frames give the sector' % (fname, name), bytes(FLASH[0xC000:0xC000 + len(sec)]), sec)
            check('%s/%s: zones' % (fname, name), lib.ZONES_Check(), len(zones))
            if not zones:
                continue
            names = []
            for i in range(len(zones)):
                b = ctypes.create_string_buffer(13)
                lib.ZONES_Name(i, b)
                names.append(b.value.decode())
            check('%s/%s: names' % (fname, name), names, [z['name'] for z in zones])
            for i, z in enumerate(zones):
                mem = set(z['slots'])
                check('%s/%s: zone %d members' % (fname, name, i),
                      [n for n in range(COUNT) if lib.ZONES_Has(i, n) & 1], sorted(mem))
                probes = sorted(mem)[:3] + sorted(mem)[-2:] + ([extra] if extra is not None else []) + [-1]
                for p in probes:
                    for dr in (1, -1):
                        want = slot_next(mem, live, p if p >= 0 else (-1 if dr > 0 else 0), dr)
                        got = lib.ZONES_Next(i, p, dr)
                        if got != want:
                            check('%s/%s: zone %d Next(%d, %d)' % (fname, name, i, p, dr), got, want)
        for name, v in d.get('rejects', {}).items():
            zones = v['zones']
            channels(sorted({n for z in zones for n in z['slots']}))
            table([(z['name'], z['slots']) for z in zones])
            stream = bytes.fromhex(v['stream_hex'])
            for o, x in enumerate(stream):          # the scan block, which this reader does not read
                FLASH[0xC040 + o if o < 448 else 0xC380 + o - 448] = x
            check('%s: reject sector %s still loads the table' % (fname, name), lib.ZONES_Check(), len(zones))
    check('vectors: all three files ran', True, True)


def main():
    out = os.path.join(ROOT, 'build', 'host')
    os.makedirs(out, exist_ok=True)
    dll = os.path.join(out, 'zones.dll')
    subprocess.run(['gcc', '-std=c11', '-O1', '-Wall', '-Wextra', '-Werror', '-fPIC', '-shared', '-DCHANNELS_HOST_TEST',
                    '-DSETTINGS_ENABLE_SAVE=0', '-I', os.path.join(ROOT, 'src')]
                   + [os.path.join(ROOT, 'src', p) for p in ('store/zones.c', 'store/channels.c', 'radio/tones.c')]
                   + ['-o', dll], check=True)
    lib = ctypes.CDLL(dll)
    read = ctypes.CFUNCTYPE(None, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint32)
    lib.zones_host_read.argtypes = [read]
    reads = 0

    def read_flash(a, buf, n):
        nonlocal reads
        reads += 1
        ctypes.memmove(buf, bytes(FLASH[a:a + n]), n)

    cb = read(read_flash)
    lib.zones_host_read(cb)
    bad = 0

    def check(what, got, want):
        nonlocal bad
        bad += got != want
        print('%-40s %s %s' % (what, 'ok ' if got == want else 'BAD', '' if got == want else (got, want)))

    def name(z):
        b = ctypes.create_string_buffer(13)
        lib.ZONES_Name(z, b)
        return b.value

    channels([0, 5, 9, 500, 998])
    check('blank flash: no zones', lib.ZONES_Check(), 0)
    table([('HOME', [5, 500, 7]), ('TWELVE CHARS', [998]), ('EMPTY', [7])])
    check('three zones', lib.ZONES_Check(), 3)
    check('names', [name(0), name(1)], [b'HOME', b'TWELVE CHARS'])
    check('membership', [bool(lib.ZONES_Has(0, n) & 1) for n in (5, 9, 500)], [True, False, True])
    check('up through a zone, wrapping', [lib.ZONES_Next(0, n, 1) for n in (-1, 5, 500)], [5, 500, 5])
    check('down through a zone, wrapping', [lib.ZONES_Next(0, n, -1) for n in (500, 5)], [5, 500])
    check('from a channel outside the zone', [lib.ZONES_Next(0, 9, 1), lib.ZONES_Next(0, 9, -1)], [500, 5])
    check('one member: stays on it', [lib.ZONES_Next(1, 998, 1), lib.ZONES_Next(1, 998, -1)], [998, 998])
    check('no filled member: -1', [lib.ZONES_Next(2, 0, 1), lib.ZONES_Next(2, -1, -1)], [-1, -1])
    FLASH[0xC400] ^= 1
    check('a changed bitmap fails the CRC', lib.ZONES_Check(), 0)
    table([('HOME', [5])])
    FLASH[0xC200] = 0
    check('an empty name is refused', lib.ZONES_Check(), 0)
    table([('Z%d' % i, [i]) for i in range(24)])
    check('24 zones', lib.ZONES_Check(), 24)
    table([])
    check('a table with no zones', lib.ZONES_Check(), 0)
    vectors(lib, check)

    channels([0])
    table([('DELETED', range(1, 999))])
    check('zone with deleted members is valid', lib.ZONES_Check(), 1)
    reads = 0
    check('zone with only deleted members', lib.ZONES_Next(0, -1, 1), -1)
    check(f'zone lookup read budget ({reads:,} reads)', reads <= 2 * 999, True)
    print('ALL OK' if not bad else '%d FAILED' % bad)
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
