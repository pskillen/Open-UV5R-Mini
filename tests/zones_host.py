#!/usr/bin/env python3
r"""Test the system's part of zones (src/app/zones.c) on the PC, against the golden vectors of the zone table
(tests/vectors/mmz1-v1.json, mmzs-v1.json, mmzo-v1.json; docs/ZONES-FORMAT.md).

The real zones.c and store/channels.c run on a fake external flash (tests/zones_host.c). This script writes the table
and the channels into it, sets and restores each side's zone, and compares what ZONES_Next, ZONES_ScanMap, ZONES_Get,
ZONES_Set and ZONES_Read answer with a model written here from the design:

  - no table, a stale record, a bad record: ZONES_Next equals CHANNEL_Next and ZONES_ScanMap says no;
  - in a zone: stepping visits the zone's live members in slot order, from a channel outside the zone it lands on the
    nearest member, with no live member left the side falls back to ALL CHANNELS;
  - the scan map for every kind of scan value: every member, the bits of the MMZS block (the vectors' skipped lists are
    the truth), and no scan sets (SCAN ADD, else every live member);
  - the record at 0xA920: byte for byte, restored only for the stamp it was saved with, and ZONES_Set touching nothing
    else in the sector;
  - a MMZO block (zone order) in the sector changes nothing: this system visits in slot order.

Needs a host gcc (MSYS2 mingw64 on Windows: put C:\msys64\mingw64\bin on PATH).

    python tests/zones_host.py
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VEC = os.path.join(ROOT, 'tests', 'vectors')
COUNT = 999
NONE, ALL = 0xFFFF, 0xFFFE      # ZONE_SCAN_NONE, ZONE_SCAN_ALL (app/zones.h)

fails = 0


def ok(cond, what):
    global fails
    print('%s %s' % ('ok  ' if cond else 'FAIL', what))
    if not cond:
        fails += 1


def crc16(data):
    c = 0
    for b in data:
        c ^= b << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
    return c


# ------------------------------------------------------------------------------------ the table, as Studio writes it
def encode_table(zones):
    """zones: [(name, [slots])] -> the 4 KB sector (FF where nothing is written), after the format's header, names and bitmaps."""
    sec = bytearray(b'\xff' * 4096)
    head = bytearray(64)
    head[0:4] = b'MMZ1'
    head[4] = 1
    head[5] = len(zones)
    head[8:10] = COUNT.to_bytes(2, 'little')
    names, maps = bytearray(), bytearray()
    for name, slots in zones:
        rec = bytearray(16)
        rec[0:len(name)] = name.encode()
        rec[12:14] = len(slots).to_bytes(2, 'little')
        names += rec
        bm = bytearray(128)
        for n in slots:
            bm[n >> 3] |= 1 << (n & 7)
        maps += bm
    crc = crc16(bytes(head[:62]) + bytes(names) + bytes(maps))
    head[62:64] = crc.to_bytes(2, 'little')
    sec[0:64] = head
    for i in range(len(zones)):
        sec[0x200 + 16 * i:0x210 + 16 * i] = names[16 * i:16 * i + 16]
        sec[0x400 + 128 * i:0x480 + 128 * i] = maps[128 * i:128 * i + 128]
    return sec


def generation(sec):
    c = int.from_bytes(sec[62:64], 'little')
    return 1 if c == 0 else 0xFFFE if c == 0xFFFF else c


def stamp_of(sec):
    """The stamp the app saves: the table's CRC field in the low half, the scan block's in the high half."""
    return int.from_bytes(sec[0x3E:0x40], 'little') | int.from_bytes(sec[0x4E:0x50], 'little') << 16


def stream_set(sec, frames):
    for f in frames:
        a = f['addr'] - 0xC000
        b = bytes.fromhex(f['hex'])
        sec[a:a + len(b)] = b


def sector_of(vec):
    sec = bytearray(b'\xff' * 4096)
    stream_set(sec, vec['frames'])
    return sec


# ------------------------------------------------------------------------------------ the channels
def bcd(v):
    out = bytearray()
    for _ in range(4):
        two = v % 100
        out.append((two // 10) << 4 | two % 10)
        v //= 100
    return bytes(out)


def chrec(n, scan):
    r = bytearray(b'\x00' * 32)
    r[0:4] = bcd(14600000 + n)
    r[4:8] = b'\xff\xff\xff\xff'
    r[15] = 0x04 if scan else 0
    return bytes(r)


def chnext(live, n, d):
    for k in range(1, COUNT + 1):
        m = (n + d * k) % COUNT
        if live[m]:
            return m
    return -1


def ref_next(live, members, z, n, d):
    """(result, zone after) of ZONES_Next for a side in zone z (0 ALL)."""
    first = chnext(live, n, d)
    if not z:
        return first, 0
    m = first
    while m >= 0:
        if m in members:
            return m, z
        m = chnext(live, m, d)
        if m == first:
            break
    return first, 0


def bytes_of_map(slots):
    m = bytearray(125)
    for n in slots:
        m[n >> 3] |= 1 << (n & 7)
    return bytes(m)


# ------------------------------------------------------------------------------------ the host program
def build():
    out = os.path.join(ROOT, 'build', 'host')
    os.makedirs(out, exist_ok=True)
    exe = os.path.join(out, 'zones_host' + ('.exe' if os.name == 'nt' else ''))
    subprocess.run(['gcc', '-std=c11', '-O1', '-Wall', '-Wextra', '-Werror', '-DCHANNELS_HOST_TEST',
                    '-DSETTINGS_ENABLE_SAVE=1', '-I', os.path.join(ROOT, 'src'),
                    os.path.join(ROOT, 'tests', 'zones_host.c'), os.path.join(ROOT, 'src', 'app', 'zones.c'),
                    os.path.join(ROOT, 'src', 'store', 'channels.c'), os.path.join(ROOT, 'src', 'radio', 'tones.c'),
                    '-o', exe], check=True)
    return exe


class Flash:
    """The commands for one run of the host program; run() answers one line per command."""

    def __init__(self, exe):
        self.exe = exe
        self.cmds = []

    def w(self, addr, data):
        self.cmds.append('w 0x%X %s' % (addr, bytes(data).hex()))

    def channels(self, live, scan=None):
        for n in range(COUNT):
            if live[n]:
                self.w(n * 32, chrec(n, scan is not None and scan[n]))

    def sector(self, sec):
        for off in range(0, 4096, 1024):
            if any(b != 0xFF for b in sec[off:off + 1024]):
                self.w(0xC000 + off, sec[off:off + 1024])

    def add(self, cmd):
        self.cmds.append(cmd)
        return len(self.cmds) - 1

    def run(self):
        r = subprocess.run([self.exe], input='\n'.join(self.cmds) + '\n', capture_output=True, text=True)
        lines = r.stdout.split('\n')[:-1]
        if r.returncode or len(lines) != len(self.cmds):
            print(r.stdout[-400:], r.stderr[-400:])
            raise SystemExit('zones_host: %d answers for %d commands (exit %d)' % (len(lines), len(self.cmds), r.returncode))
        return lines


ALL_LIVE = [True] * COUNT
HOLES = [n % 5 != 3 for n in range(COUNT)]                 # every fifth slot empty
SPARSE = [n % 37 in (0, 5, 6, 20) for n in range(COUNT)]   # 4 in 37, at both ends too
THREE = [n in (0, 500, 998) for n in range(COUNT)]
ONE = [n == 123 for n in range(COUNT)]
NONE_LIVE = [False] * COUNT
LAYOUTS = [('all live', ALL_LIVE), ('holes', HOLES), ('sparse', SPARSE), ('three', THREE), ('one', ONE),
           ('none', NONE_LIVE)]
SAMPLE = [-1, 0, 1, 4, 5, 6, 37, 122, 123, 124, 498, 499, 500, 501, 600, 996, 997, 998]


# ------------------------------------------------------------------------------------ the record
def record(za, zb, stamp, sa=NONE, sb=NONE, version=1, tag=b'Z'):
    r = bytearray(32)
    r[0:1] = tag
    r[1] = version
    r[2], r[3] = za, zb
    r[4:8] = stamp.to_bytes(4, 'little')
    r[8:10] = sa.to_bytes(2, 'little')
    r[10:12] = sb.to_bytes(2, 'little')
    r[31] = (0x5A + sum(r[:31])) & 0xFF
    return bytes(r)


REC = 0xA920


def parse(line, kind):
    p = line.split()
    assert p[0] == kind, line
    return p[1:]


# ------------------------------------------------------------------------------------ the tests
def test_encoder():
    d = json.load(open(os.path.join(VEC, 'mmz1-v1.json')))
    good = True
    for name, v in d['vectors'].items():
        want = bytes.fromhex(v['sector_hex'])
        enc = encode_table([(z['name'], z['slots']) for z in v['zones']])
        good &= bytes(enc[:len(want)]) == want and generation(enc) == v['generation']
        sec = sector_of(v)
        good &= bytes(sec[:len(want)]) == want
    ok(good, 'the table encoder here equals every mmz1-v1 vector (sector bytes, generation)')
    ok(crc16(b'123456789') == d['crc_check']['crc'], 'CRC-16/XMODEM check value')


def test_no_table(exe):
    """No table, a table without a record, a stale record: every side is in ALL CHANNELS."""
    sec = encode_table([('ONE', [0, 5, 6]), ('TWO', [123])])
    for label, setup in (('no table, no record', None), ('a table, no record', 'table'),
                         ('a record for another table', 'stale'), ('a record with a bad check byte', 'badsum'),
                         ('a record of version 2', 'ver2'), ('a record for zone 25', 'z25'),
                         ('a record whose scan block differs', 'scanstale')):
        f = Flash(exe)
        f.channels(HOLES, HOLES)
        if setup:
            f.sector(sec)
        r = record(1, 2, stamp_of(sec), 7, ALL)
        if setup == 'stale':
            r = record(1, 2, stamp_of(sec) ^ 1)
        elif setup == 'badsum':
            r = r[:31] + bytes([r[31] ^ 1])
        elif setup == 'ver2':
            r = record(1, 2, stamp_of(sec), version=2)
        elif setup == 'z25':
            r = record(25, 2, stamp_of(sec))
        elif setup == 'scanstale':
            r = record(1, 2, stamp_of(sec) ^ 0x10000)
        if setup in ('stale', 'badsum', 'ver2', 'z25', 'scanstale'):
            f.w(REC, r)
        f.add('load')
        idx = []
        for side in (0, 1):
            for d in (1, -1):
                for n in SAMPLE:
                    idx.append((f.add('next %d %d %d' % (side, n, d)), n, d))
        s0, s1, g0, g1 = f.add('scan 0'), f.add('scan 1'), f.add('get 0'), f.add('get 1')
        out = f.run()
        same = all(int(parse(out[i], 'next')[0]) == chnext(HOLES, n, d) for i, n, d in idx)
        ok(same, '%s: ZONES_Next equals CHANNEL_Next, both sides, both directions' % label)
        ok(parse(out[s0], 'scan')[0] == '0' and parse(out[s1], 'scan')[0] == '0', '%s: ZONES_ScanMap says no' % label)
        g = parse(out[g0], 'get'), parse(out[g1], 'get')
        no_record = setup in (None, 'table')
        ok(g[0][0] == '0' and g[1][0] == '0', '%s: both sides in ALL CHANNELS' % label)
        if setup == 'badsum' or setup == 'ver2' or setup == 'z25':
            ok(g[0][1] == '0', '%s: get says there is no saved record (stamp 0)' % label)
        if no_record:
            ok(g[0][1] == '0', '%s: get says there is no saved record (stamp 0)' % label)


def set_zone(f, side, z, sc, sec):
    f.add('set %d %d %d %d' % (side, z, sc, stamp_of(sec)))


def test_stepping(exe):
    zones = [('ONE', [0, 5, 6, 20, 37, 123, 500, 998]), ('EMPTYISH', [1, 2, 3]), ('ALLM', list(range(COUNT))),
             ('LONE', [123]), ('ENDS', [0, 998]), ('GAPS', [4, 5, 6, 7, 8, 497, 499])]
    sec = encode_table(zones)
    for lname, live in LAYOUTS:
        f = Flash(exe)
        f.channels(live)
        f.sector(sec)
        calls = []
        for zi, (zname, slots) in enumerate(zones):
            z = zi + 1
            members = set(slots)
            for side in (0, 1):
                other = 1 - side
                set_zone(f, other, 0, NONE, sec)
                set_zone(f, side, z, NONE, sec)
                for d in (1, -1):
                    for n in SAMPLE:
                        calls.append((f.add('next %d %d %d' % (side, n, d)), live, members, z, n, d, side, zname))
                        # the next call starts again from the zone the side had: after a fall to ALL, put it back
                        if True:
                            f.add('set %d %d %d %d' % (side, z, NONE, stamp_of(sec)))
                # the other side was not touched
                calls.append((f.add('get %d' % other), None, None, 0, 0, 0, other, zname))
        out = f.run()
        bad, n_checked = [], 0
        for i, lv, members, z, n, d, side, zname in calls:
            if lv is None:
                if parse(out[i], 'get')[0] != '0':
                    bad.append(('other side moved', zname))
                continue
            want, _ = ref_next(lv, members, z, n, d)
            n_checked += 1
            if int(parse(out[i], 'next')[0]) != want:
                bad.append((zname, side, n, d, out[i], want))
        ok(not bad, 'layout %s: %d steps in 6 zones x 2 sides equal the model%s' % (lname, n_checked, (' ' + str(bad[:3])) if bad else ''))

    # the fall back to ALL CHANNELS: no live member left drops the side, and only that side
    f = Flash(exe)
    f.channels(THREE)                         # live: 0, 500, 998
    f.sector(sec)
    f.add('load')
    set_zone(f, 0, 2, NONE, sec)              # EMPTYISH: 1, 2, 3, none of them live
    set_zone(f, 1, 5, NONE, sec)              # ENDS: 0, 998
    a = f.add('next 0 0 1')
    g0 = f.add('get 0')
    b = f.add('next 1 0 1')
    g1 = f.add('get 1')
    out = f.run()
    ok(parse(out[a], 'next')[0] == '500' and parse(out[g0], 'get')[0] == '0',
       'a zone with no live member: Next answers the next channel and the side drops to ALL CHANNELS')
    ok(parse(out[b], 'next')[0] == '998' and parse(out[g1], 'get')[0] == '5', 'the other side stays in its zone')

    # a deleted last member: the zone's only channel goes, the side leaves the zone on the next step
    f = Flash(exe)
    f.channels(ALL_LIVE)
    f.sector(sec)
    f.add('load')
    set_zone(f, 0, 4, NONE, sec)              # LONE: 123
    a = f.add('next 0 5 1')
    f.w(123 * 32, b'\xff' * 32)               # CH-DEL
    b = f.add('next 0 123 1')
    g = f.add('get 0')
    out = f.run()
    ok(parse(out[a], 'next')[0] == '123', 'LONE zone: the only member is found')
    ok(parse(out[b], 'next')[0] == '124', 'LONE zone: after the delete the step moves on to the next channel')
    ok(parse(out[g], 'get')[0] == '0', 'LONE zone: with its only member deleted the side is back in ALL CHANNELS')


def expected_scan(live, scanflag, members, kind_sc, skipped, nokind):
    """The scan map of a zone. members: its slots; kind_sc: ALL, NONE or the offset; skipped: member indices (rank
    among the members in slot order) left out of a kind-1 set."""
    slots = sorted(members)
    pick = set()
    if nokind:                                           # no scan sets: SCAN ADD, else every live member
        for n in slots:
            if live[n] and scanflag[n]:
                pick.add(n)
        if not pick:
            pick = {n for n in slots if live[n]}
    else:
        for k, n in enumerate(slots):
            if live[n] and (kind_sc == ALL or k not in skipped):
                pick.add(n)
    return bytes_of_map(pick), bool(pick)


def test_scan_vectors(exe):
    for fname in ('mmzs-v1.json', 'mmzo-v1.json'):
        d = json.load(open(os.path.join(VEC, fname)))
        for name, v in d['vectors'].items():
            kinds = v['sets_kinds'] if 'sets_kinds' in v else v['kinds']
            zones = v['zones']
            sec = sector_of(v)
            enc = encode_table([(z['name'], z['slots']) for z in zones])
            tbl_ok = generation(enc) == v['generation'] and bytes(enc[:64]) == bytes(sec[:64])
            for lname, live in (('all live', ALL_LIVE), ('holes', HOLES)):
                f = Flash(exe)
                f.channels(live)
                f.sector(sec)
                f.add('load')
                want, off = [], 0
                for zi, z in enumerate(zones):
                    sc = ALL
                    if kinds[zi] == 1:
                        sc = off
                        off += len(z['slots'])
                    f.add('set 0 %d %d %d' % (zi + 1, sc, stamp_of(sec)))
                    i = f.add('scan 0')
                    members = set(z['slots'])
                    skipped = set(v['skipped'][zi] or [])
                    want.append((i, ) + expected_scan(live, None, members, sc, skipped, False))
                out = f.run()
                bad = []
                for i, m, any_ in want:
                    p = parse(out[i], 'scan')
                    if int(p[0]) != int(any_) or (any_ and bytes.fromhex(p[1]) != m):
                        bad.append(i)
                ok(tbl_ok and not bad, '%s %s, %s: the scan map of each zone equals the vector (kinds %s)' % (fname[:4], name, lname, kinds[:8]))


def test_scan_none(exe):
    zones = [('FLAGGED', [0, 1, 2, 3, 40, 41]), ('NONE', [10, 11, 12]), ('ALLM', list(range(COUNT))), ('DEAD', [3, 8])]
    sec = encode_table(zones)
    flags = [n in (1, 2, 41, 700) for n in range(COUNT)]
    for lname, live in (('all live', ALL_LIVE), ('holes', HOLES)):
        f = Flash(exe)
        f.channels(live, flags)
        f.sector(sec)
        f.add('load')
        want = []
        for zi, (zname, slots) in enumerate(zones):
            set_zone(f, 1, zi + 1, NONE, sec)
            i = f.add('scan 1')
            want.append((i, zname) + expected_scan(live, flags, set(slots), NONE, set(), True))
        out = f.run()
        bad = []
        for i, zname, m, any_ in want:
            p = parse(out[i], 'scan')
            if int(p[0]) != int(any_) or (any_ and bytes.fromhex(p[1]) != m):
                bad.append(zname)
        ok(not bad, 'no scan sets, %s: SCAN ADD members, else every live member, %s' % (lname, bad or 'as the model'))
    # a zone without a live member drops the side and leaves the map alone
    f = Flash(exe)
    f.channels(THREE, flags)
    f.sector(sec)
    f.add('load')
    set_zone(f, 0, 4, NONE, sec)              # DEAD: 3, 8
    i = f.add('scan 0')
    g = f.add('get 0')
    out = f.run()
    ok(parse(out[i], 'scan')[0] == '0' and parse(out[g], 'get')[0] == '0',
       'a zone with no live member: no map, and the side is back in ALL CHANNELS')
    # ALL CHANNELS: the map is not touched
    f = Flash(exe)
    f.channels(HOLES)
    f.add('load')
    i = f.add('scan 0')
    out = f.run()
    p = parse(out[i], 'scan')
    ok(p[0] == '0' and bytes.fromhex(p[1]) == b'\xaa' * 125, 'ALL CHANNELS: ZONES_ScanMap says no and leaves the map alone')


def test_mmzo_ignored(exe):
    """A table with a zone order: visited in slot order (this system does not read MMZO)."""
    d = json.load(open(os.path.join(VEC, 'mmzo-v1.json')))
    v = d['vectors']['mixed']
    sec = sector_of(v)
    f = Flash(exe)
    f.channels(ALL_LIVE)
    f.sector(sec)
    f.add('load')
    want = []
    for zi, z in enumerate(v['zones']):
        f.add('set 0 %d %d %d' % (zi + 1, ALL, stamp_of(sec)))
        for d_ in (1, -1):
            for n in SAMPLE:
                want.append((f.add('next 0 %d %d' % (n, d_)), set(z['slots']), zi + 1, n, d_))
                f.add('set 0 %d %d %d' % (zi + 1, ALL, stamp_of(sec)))
    out = f.run()
    bad = [w for w in want if int(parse(out[w[0]], 'next')[0]) != ref_next(ALL_LIVE, w[1], w[2], w[3], w[4])[0]]
    ok(not bad, 'mmzo mixed: Up and Down visit every zone in slot order, whatever the order block says')


def test_record(exe):
    sec = encode_table([('ONE', [0, 5, 6]), ('TWO', [5, 7, 9]), ('THREE', [123])])
    stamp = stamp_of(sec)
    # a good record: restored for the stamp it was saved with, with each side's scan value
    f = Flash(exe)
    f.channels(ALL_LIVE)
    f.sector(sec)
    f.w(REC, record(2, 3, stamp, 17, ALL))
    f.add('load')
    g0, g1 = f.add('get 0'), f.add('get 1')
    s0 = f.add('scan 0')                      # zone 2, scan value 17: no scan block, so the bits are read from FF: all set
    out = f.run()
    ok(parse(out[g0], 'get') == ['2', str(stamp)] and parse(out[g1], 'get') == ['3', str(stamp)],
       'a record with the table\'s stamp: both sides come back, get gives the saved stamp')
    p = parse(out[s0], 'scan')
    ok(p[0] == '1' and bytes.fromhex(p[1]) == bytes_of_map([5, 7, 9]), 'the restored zone scans (its scan value came back too)')
    # the table changes under a record: ALL CHANNELS until the app has looked at it
    sec2 = encode_table([('ONE', [0, 5, 6]), ('TWO', [5, 7, 10]), ('THREE', [123])])
    ok(stamp_of(sec2) != stamp, 'the second table has another stamp')
    f = Flash(exe)
    f.channels(ALL_LIVE)
    f.sector(sec2)
    f.w(REC, record(2, 3, stamp, 17, ALL))
    f.add('load')
    g0, g1 = f.add('get 0'), f.add('get 1')
    n = f.add('next 0 5 1')
    out = f.run()
    ok(parse(out[g0], 'get')[0] == '0' and parse(out[g1], 'get')[0] == '0' and parse(out[n], 'next')[0] == '6',
       'a table changed under the record: ALL CHANNELS (not the old zones)')
    ok(parse(out[g0], 'get')[1] == str(stamp), '... and get still gives the stamp on record, so the app can see it is stale')
    # set: the record, byte for byte, and nothing else in the sector
    f = Flash(exe)
    f.channels(ALL_LIVE)
    f.sector(sec)
    keep = {0xA800: bytes(range(32)), 0xA900: bytes(range(100, 132)), 0xA940: b'\x5a' * 32, 0xA000: b'\x11' * 32}
    for a, b in keep.items():
        f.w(a, b)
    f.add('load')
    a1 = f.add('set 0 2 17 %d' % stamp)
    r1 = f.add('rd 0xA920 32')
    a2 = f.add('set 1 3 %d %d' % (ALL, stamp))
    r2 = f.add('rd 0xA920 32')
    a3 = f.add('set 0 0 %d %d' % (NONE, stamp))
    r3 = f.add('rd 0xA920 32')
    st = f.add('stats')
    sec_after = f.add('rd 0xA000 4096')
    g = f.add('get 0')
    out = f.run()
    ok([parse(out[a], 'set')[0] for a in (a1, a2, a3)] == ['1', '1', '1'], 'set: saved (the first by programming, the others by erasing the sector)')
    ok(bytes.fromhex(out[r1]) == record(2, 0, stamp, 17, NONE), 'set side A: the record, byte for byte (B still ALL, scan NONE)')
    ok(bytes.fromhex(out[r2]) == record(2, 3, stamp, 17, ALL), 'set side B: the record, byte for byte')
    ok(bytes.fromhex(out[r3]) == record(0, 3, stamp, NONE, ALL), 'set side A to ALL CHANNELS: the record, byte for byte')
    after = bytes.fromhex(out[sec_after])
    ok(all(after[a - 0xA000:a - 0xA000 + 32] == b for a, b in keep.items()), 'set: the name record, the mode record and the others in the sector are kept')
    other = bytearray(after)
    other[0x920:0x940] = b'\xff' * 32
    ok(all(other[i] == 0xFF or any(0xA000 + i in range(a, a + 32) for a in keep) for i in range(4096)), 'set: nothing else in 0xA000-0xAFFF is written')
    p = parse(out[st], 'stats')
    ok(p[2] == '0' and p[3] == '0', 'set: no write outside the fence, no program that needed a 0 to 1 (%s)' % ' '.join(p))
    ok(parse(out[g], 'get')[0] == '0', 'set: the zone holds in RAM')
    # refused: side or zone out of range
    f = Flash(exe)
    f.channels(ALL_LIVE)
    f.sector(sec)
    f.add('load')
    f.add('set 0 2 %d %d' % (NONE, stamp))
    s0 = f.add('stats')
    a, b = f.add('set 2 1 %d %d' % (NONE, stamp)), f.add('set 0 25 %d %d' % (NONE, stamp))
    s1 = f.add('stats')
    g = f.add('get 0')
    r = f.add('rd 0xA920 32')
    out = f.run()
    ok(parse(out[a], 'set')[0] == '0' and parse(out[b], 'set')[0] == '0', 'set: side 2 and zone 25 are refused')
    ok(out[s0] == out[s1] and parse(out[g], 'get')[0] == '2' and bytes.fromhex(out[r]) == record(2, 0, stamp), 'set: a refused call changes nothing, in RAM or in the flash')
    # a failed save: the zone holds until power-off, then the saved one is back
    f = Flash(exe)
    f.channels(ALL_LIVE)
    f.sector(sec)
    f.add('load')
    f.add('set 0 1 %d %d' % (NONE, stamp))
    f.add('fail 1')
    bad_set = f.add('set 0 2 %d %d' % (NONE, stamp))
    g_now = f.add('get 0')
    f.add('load')
    g_back = f.add('get 0')
    out = f.run()
    ok(parse(out[bad_set], 'set')[0] == '0' and parse(out[g_now], 'get')[0] == '2' and parse(out[g_back], 'get')[0] == '1',
       'a failed save: set says false, the zone holds, and the last saved zone is back after a restart')
    # restore after set, with a scan value that reads the stream
    d = json.load(open(os.path.join(VEC, 'mmzs-v1.json')))
    v = d['vectors']['two_kind1']
    vs = sector_of(v)
    f = Flash(exe)
    f.channels(ALL_LIVE)
    f.sector(vs)
    f.add('load')
    f.add('set 0 2 0 %d' % stamp_of(vs))      # BRAVO, kind 1, offset 0
    before = f.add('scan 0')
    f.add('load')
    after_ = f.add('scan 0')
    out = f.run()
    ok(out[before] == out[after_] and parse(out[before], 'scan')[0] == '1', 'set, then a restart: the same zone and the same scan map')
    # the stamp of a scan block that differs (a bad CRC, a stale generation) is another stamp
    rj = json.load(open(os.path.join(VEC, 'mmzs-v1.json')))['rejects']
    stamps = set()
    for name in ('bad_crc', 'stale_generation', 'kind_3', 'wrong_length', 'pad_bits', 'n_mismatch'):
        s = encode_table([(z['name'], z['slots']) for z in rj[name]['zones']])
        raw = bytes.fromhex(rj[name]['stream_hex'])
        s[0x40:0x200] = raw[:448]
        s[0x380:0x400] = raw[448:576]
        stamps.add(stamp_of(s))
    ok(len(stamps) == 6 and stamp_of(vs) not in stamps, 'a scan block that differs in any way gives another stamp, so the saved zones are not applied to it')


def test_read(exe):
    sec = encode_table([('ONE', [0, 5, 6])])
    f = Flash(exe)
    f.sector(sec)
    a = f.add('zread 0 64')
    b = f.add('zread 4032 64')
    c = f.add('zread 4033 64')
    d = f.add('zread 4095 1')
    e = f.add('zread 4096 1')
    g = f.add('zread 65535 2')
    out = f.run()
    ok(parse(out[a], 'zread') == ['1', bytes(sec[:64]).hex()], 'read: the header')
    ok(parse(out[b], 'zread') == ['1', bytes(sec[4032:]).hex()], 'read: the last 64 bytes of the sector')
    ok(parse(out[c], 'zread')[0] == '0' and parse(out[e], 'zread')[0] == '0' and parse(out[g], 'zread')[0] == '0', 'read: past 4096 bytes is refused')
    ok(parse(out[d], 'zread')[0] == '1', 'read: the last byte')


def test_scan_bound(exe):
    """A scan value past the 4,432 member bits is refused by set and never read past the scan block (576 stream bytes)."""
    sec = encode_table([('ONE', [0, 5, 6]), ('TWO', [5, 7, 9])])
    stamp = stamp_of(sec)
    f = Flash(exe)
    f.channels(ALL_LIVE)
    f.sector(sec)
    f.add('load')
    bad = [f.add('set 0 2 %d %d' % (v, stamp)) for v in (4432, 4433, 60000, 0xFFFD)]
    g = f.add('get 0')
    good = f.add('set 0 2 4431 %d' % stamp)
    s_last = f.add('scan 0')
    out = f.run()
    ok(all(parse(out[i], 'set')[0] == '0' for i in bad) and parse(out[g], 'get')[0] == '0',
       'set: a scan value of 4432 or more (but not NONE or ALL) is refused and changes nothing')
    p = parse(out[s_last], 'scan')
    ok(parse(out[good], 'set')[0] == '1' and p[0] == '1' and bytes.fromhex(p[1]) == bytes_of_map([5]),
       'set: 4431 is taken, and only the member whose bit is the last of the 4,432 can be in (the others are past the block)')
    # a saved record carries any value: the reader stops at the block's end
    f = Flash(exe)
    f.channels(ALL_LIVE)
    f.sector(sec)
    f.w(REC, record(2, 2, stamp, 60000, 4431))
    f.add('load')
    a, b = f.add('scan 0'), f.add('scan 1')
    out = f.run()
    ok(parse(out[a], 'scan')[0] == '0', 'a restored scan value of 60000 reads nothing past the block: no member, ALL CHANNELS')
    p = parse(out[b], 'scan')
    ok(p[0] == '1' and bytes.fromhex(p[1]) == bytes_of_map([5]), 'a restored scan value of 4431: the last bit of the block is read, the next are not')


def test_side_channel():
    """APP_SideChannel from app.c's own text, with the side state it reads as dw_begin leaves it (app.c is the whole
    system and cannot be linked here): the active side's channel is the working copy (s_mr, s_ch), the other's is
    s_side[], and a dual watch peek (s_peek) changes only gVfo."""
    import re
    import tempfile
    src = open(os.path.join(ROOT, 'src', 'app', 'app.c')).read()
    m = re.search(r'int\s+APP_SideChannel\(uint8_t side\)[^\n]*\n\{.*?\n\}\n', src, re.S)
    ok(m is not None, 'app.c: APP_SideChannel found')
    if not m:
        return
    prog = """#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
typedef struct { bool mr; int ch; } Side_t;
static Side_t s_side[2];
static uint8_t s_active;
static bool s_peek, s_mr;
static int s_ch;
%s
int main(void)
{
	/* A: active, on channel 7 (working copy). B: channel 3. VFO mode is mr false. */
	for (int peek = 0; peek < 2; peek++)
		for (int act = 0; act < 2; act++) {
			s_active = (uint8_t)act;
			s_mr = true; s_ch = 7;
			s_side[act].mr = true; s_side[act].ch = 7;          /* side_save() before dw_begin */
			s_side[act ^ 1].mr = true; s_side[act ^ 1].ch = 3;
			s_peek = peek;
			printf("%%d %%d %%d %%d\\n", peek, act, APP_SideChannel((uint8_t)act), APP_SideChannel((uint8_t)(act ^ 1)));
			s_mr = false;                                        /* the active side in VFO mode */
			s_side[act].mr = false;
			printf("%%d %%d %%d %%d\\n", peek, act, APP_SideChannel((uint8_t)act), APP_SideChannel((uint8_t)(act ^ 1)));
		}
	return 0;
}
""" % m.group(0).replace('#if ZONES_ENABLE', '')
    with tempfile.TemporaryDirectory() as d:
        c, exe = os.path.join(d, 'side.c'), os.path.join(d, 'side' + ('.exe' if os.name == 'nt' else ''))
        open(c, 'w').write(prog)
        subprocess.run(['gcc', '-std=c11', '-Wall', '-Wextra', '-Werror', c, '-o', exe], check=True)
        out = subprocess.run([exe], capture_output=True, text=True, check=True).stdout.split('\n')[:-1]
    want = []
    for peek in (0, 1):
        for act in (0, 1):
            want.append('%d %d 7 3' % (peek, act))
            want.append('%d %d -1 3' % (peek, act))
    ok(out == want, 'APP_SideChannel: the active side is the working copy and the other side is s_side[], with and without a dual watch peek%s'
       % ('' if out == want else ' (got %s)' % out))


def main():
    exe = build()
    test_encoder()
    test_no_table(exe)
    test_stepping(exe)
    test_scan_vectors(exe)
    test_scan_none(exe)
    test_mmzo_ignored(exe)
    test_record(exe)
    test_scan_bound(exe)
    test_read(exe)
    test_side_channel()
    print('FAILED %d' % fails if fails else 'ALL OK')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
