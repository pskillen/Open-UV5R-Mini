#!/usr/bin/env python3
r"""Test the ZONES app (UV-5R-Mini-Apps/zones/zones.c) on the PC, against the golden vectors of the zone table
(tests/vectors/mmz1-v1.json, mmzs-v1.json, mmzo-v1.json; docs/ZONES-FORMAT.md).

The real app source runs in tests/zones_app_host.c against a fake zone feature table (the sector, the channels and
the record are given here) and a screen that keeps the text. It needs the apps checkout (UV5R_APPS or the sibling
../UV-5R-Mini-Apps) and says so instead of failing when it is not there.

  - the reader: every vector (the table, the scan block, the zone order block that the app does not read) gives the
    state, the zone count, the stamp and each zone's scan value the vectors say; every reject of the scan block gives
    "no scan sets" and a table that still loads; a table with any one rule broken (magic, version, flags, bytes 7 and
    10-61, N, the slot count, each name rule, each pad bit, the CRC) is refused, and a blank header is "no table";
  - the list: ALL CHANNELS and the zones that have a live member, with their live counts, the side's zone marked;
  - the first opening of a table: each side goes to the first zone holding its channel, once; a record for the table
    in the flash is left alone; a record held for a table that is not there is put back to ALL CHANNELS;
  - keys: UP and DOWN wrap, digits go to a zone (two digits, a lone 1 or 2 after a pause of 1.5 seconds), A/B change the side the
    list sets, EXIT changes nothing;
  - a pick: the set call (zone, scan value, stamp), the note, and where it goes (the channel to stand on, VFO mode,
    the other side, a save that failed).

    python tests/zones_app_host.py
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tests'))
import zones_host as zh  # noqa: E402  (the table encoder and the vector helpers of the system's test)

APPS = os.environ.get('UV5R_APPS') or os.path.join(os.path.dirname(ROOT), 'UV-5R-Mini-Apps')
APP = os.path.join(APPS, 'zones')
VEC = os.path.join(ROOT, 'tests', 'vectors')
NONE, ALL = 0xFFFF, 0xFFFE
T_NO, T_NONE, T_BAD, T_OK = 0, 1, 2, 3          # the app's table states
STAY, EXIT, TUNE, CHANNEL = 0, 1, 2, 3          # AppsResult_t
P_READY = 1                                     # the app's phase once the list is ready (0 while it reads the channels)

fails = 0


def ok(cond, what):
    global fails
    print('%s %s' % ('ok  ' if cond else 'FAIL', what))
    if not cond:
        fails += 1


class Session:
    """One run of the host program: a line in, the answer lines out."""

    def __init__(self, exe):
        self.p = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)

    def q(self, cmd, lines=1):
        self.p.stdin.write(cmd + '\n')
        self.p.stdin.flush()
        out = [self.p.stdout.readline().rstrip('\n') for _ in range(lines)]
        if any(l == '' or l.startswith('FAIL') for l in out):
            raise SystemExit('zones_app_host: %r -> %r' % (cmd, out))
        return out if lines > 1 else out[0]

    def close(self):
        self.p.stdin.close()
        self.p.wait(10)


def build():
    out = os.path.join(ROOT, 'build', 'host')
    os.makedirs(out, exist_ok=True)
    exe = os.path.join(out, 'zones_app_host' + ('.exe' if os.name == 'nt' else ''))
    r = subprocess.run(['gcc', '-std=c11', '-O1', '-Wall', '-Wextra', '-Werror', '-I', os.path.join(ROOT, 'src'),
                        '-I', APP, os.path.join(ROOT, 'tests', 'zones_app_host.c'), '-o', exe],
                       capture_output=True, text=True)
    if r.returncode:
        sys.stdout.write(r.stdout + r.stderr)
        raise SystemExit('FAIL: tests/zones_app_host.c builds with the app')
    return exe


def live_hex(live):
    b = bytearray(125)
    for n in range(zh.COUNT):
        if live[n]:
            b[n >> 3] |= 1 << (n & 7)
    return b.hex()


def start(exe, sec=None, live=None, channels=(-1, -1), side='A', record=None):
    s = Session(exe)
    if sec is not None:
        s.q('sector ' + bytes(sec).hex())
    s.q('live ' + live_hex(live or zh.ALL_LIVE))
    s.q('channels %d %d' % channels)
    s.q('side ' + side)
    s.q('record none' if record is None else 'record %d %d %08X' % record)
    return s


def screen(s):
    out = s.q('screen', 11)
    title, right = out[0].split(' ', 1)[1].split('|')
    rows = []
    for l in out[1:]:
        text, mark = l.split(' ', 1)[1].rsplit('|', 1) if ' ' in l else ('', '0')
        rows.append((text, int(mark)))
    return title, right, rows


def sets_of(s):
    p = s.q('sets').split()[1:]
    return [tuple(int(x, 16) if i == 3 else int(x) for i, x in enumerate(c.split(':'))) for c in p[1:]]


def opened(s):
    p = s.q('open').split()
    return int(p[1]), int(p[2]), int(p[3]), int(p[4])        # phase, state, rows, ticks


# ------------------------------------------------------------------------------------ a reference reader, from the format
def ref_scan(sec):
    """(state, n, [scan values]) the way docs/ZONES-FORMAT.md reads the table and the scan block."""
    sec = bytes(sec)
    if sec[:64] == b'\xff' * 64:
        return T_NONE, 0, [NONE] * 24
    n = sec[5]
    if (sec[:4] != b'MMZ1' or sec[4] != 1 or sec[6] or sec[7] or n > 24 or int.from_bytes(sec[8:10], 'little') != 999
            or any(sec[10:62])):
        return T_BAD, 0, [NONE] * 24
    names = [sec[0x200 + 16 * i:0x210 + 16 * i] for i in range(n)]
    maps = [sec[0x400 + 128 * i:0x480 + 128 * i] for i in range(n)]
    for r in names:
        body = r[:12].split(b'\0')[0]
        if not body or any(c < 0x20 or c > 0x7E for c in body) or any(r[len(body):12]):
            return T_BAD, 0, [NONE] * 24
    if any(m[124] & 0x80 or any(m[125:]) for m in maps):
        return T_BAD, 0, [NONE] * 24
    crc = zh.crc16(sec[:62] + b''.join(names) + b''.join(maps))
    if int.from_bytes(sec[62:64], 'little') != crc:
        return T_BAD, 0, [NONE] * 24
    state = T_OK if n else T_NO
    scans = sets_of_stream(sec, n, crc, [sum(bin(b).count('1') for b in m) for m in maps])
    return state, n, scans or [NONE] * 24


def sets_of_stream(sec, n, crc, pops):
    st = bytes(sec[0x40:0x200]) + bytes(sec[0x380:0x400])
    gen = 1 if crc == 0 else 0xFFFE if crc == 0xFFFF else crc
    if st[:4] != b'MMZS' or st[4] != 1 or st[5] != n or st[6] or st[7] or st[12] or st[13]:
        return None
    if int.from_bytes(st[8:10], 'little') != gen:
        return None
    length = int.from_bytes(st[10:12], 'little')
    if length > 554:
        return None
    kinds = [st[16 + (i >> 2)] >> 2 * (i & 3) & 3 for i in range(24)]
    if any(k > 1 for k in kinds) or any(kinds[n:]):
        return None
    bits = sum(p for k, p in zip(kinds, pops) if k == 1)
    if length != -(-bits // 8):
        return None
    data = st[22:22 + length]
    if bits & 7 and data[-1] >> (bits & 7):
        return None
    if int.from_bytes(st[14:16], 'little') != zh.crc16(st[:14] + st[16:22 + length]):
        return None
    scans, off = [], 0
    for i in range(24):
        if kinds[i]:
            scans.append(off)
            off += pops[i]
        else:
            scans.append(ALL)
    return scans


def stamp_of(sec):
    return int.from_bytes(sec[0x3E:0x40], 'little') | int.from_bytes(sec[0x4E:0x50], 'little') << 16


def read_table(exe, sec):
    s = Session(exe)
    s.q('sector ' + bytes(sec).hex())
    p = s.q('table').split()
    s.close()
    return int(p[1]), int(p[2]), int(p[3], 16), [int(x) for x in p[4:]]


# ------------------------------------------------------------------------------------ the tests
def vector_scans(v, kinds):
    out, off = [], 0
    for zi, z in enumerate(v['zones']):
        if kinds[zi] == 1:
            out.append(off)
            off += len(z['slots'])
        else:
            out.append(ALL)
    return out + [NONE] * (24 - len(out))


def test_vectors(exe):
    d = json.load(open(os.path.join(VEC, 'mmz1-v1.json')))
    for name, v in d['vectors'].items():
        sec = zh.sector_of(v)
        st, n, stamp, scans = read_table(exe, sec)
        want_state = T_OK if v['zones'] else T_NO
        ok(st == want_state and n == len(v['zones']) and stamp == stamp_of(sec) and scans == [NONE] * 24,
           'mmz1 %s: accepted (%d zones), the stamp is the two CRC fields, no scan sets' % (name, n))
    for fname in ('mmzs-v1.json', 'mmzo-v1.json'):
        d = json.load(open(os.path.join(VEC, fname)))
        for name, v in d['vectors'].items():
            sec = zh.sector_of(v)
            kinds = v['sets_kinds'] if 'sets_kinds' in v else v['kinds']
            st, n, stamp, scans = read_table(exe, sec)
            want = vector_scans(v, kinds) if v['zones'] else [NONE] * 24
            ok(st in (T_OK, T_NO) and scans[:n] == want[:n] and stamp == stamp_of(sec),
               '%s %s: scan values equal the vector (kinds %s%s)' % (fname[:4], name, kinds[:8], ', the order block not read' if 'sets_kinds' in v else ''))
        for name, r in d['rejects'].items():
            sec = bytearray(zh.encode_table([(z['name'], z['slots']) for z in r['zones']]))
            stream = bytes.fromhex(r['stream_hex'])
            sec[0x40:0x40 + min(448, len(stream))] = stream[:448]
            if len(stream) > 448:
                sec[0x380:0x380 + len(stream) - 448] = stream[448:]
            st, n, stamp, scans = read_table(exe, sec)
            ref = ref_scan(sec)
            ok(st == T_OK and scans[:n] == ref[2][:n] and (fname[:4] == 'mmzo' or scans == [NONE] * 24),
               '%s reject %s: the table still loads, no scan sets (%s)' % (fname[:4], name, r['reason'][:40]))


def test_table_rules(exe):
    base = [('HILLS', [0, 5, 6, 20]), ('REPEATERS', [37, 123]), ('ABCDEFGHIJKL', [998])]

    def fix(sec):
        """CRC recomputed over what is there, so the rule under test is the one that fails."""
        n = sec[5]
        names = b''.join(bytes(sec[0x200 + 16 * i:0x210 + 16 * i]) for i in range(n))
        maps = b''.join(bytes(sec[0x400 + 128 * i:0x480 + 128 * i]) for i in range(n))
        crc = zh.crc16(bytes(sec[:62]) + names + maps)
        sec[62:64] = crc.to_bytes(2, 'little')
        return sec

    def mut(f):
        sec = zh.encode_table(base)
        f(sec)
        return fix(sec)

    cases = [
        ('magic', lambda s: s.__setitem__(3, 0x32)),
        ('version 2', lambda s: s.__setitem__(4, 2)),
        ('flags', lambda s: s.__setitem__(6, 1)),
        ('byte 7', lambda s: s.__setitem__(7, 1)),
        ('slot count 998', lambda s: s.__setitem__(slice(8, 10), (998).to_bytes(2, 'little'))),
        ('slot count 1000', lambda s: s.__setitem__(slice(8, 10), (1000).to_bytes(2, 'little'))),
        ('header byte 10', lambda s: s.__setitem__(10, 1)),
        ('header byte 61', lambda s: s.__setitem__(61, 1)),
        ('25 zones', lambda s: s.__setitem__(5, 25)),
        ('empty name', lambda s: s.__setitem__(0x210, 0)),
        ('name with 0x7F', lambda s: s.__setitem__(0x210, 0x7F)),
        ('name with 0x1F', lambda s: s.__setitem__(0x211, 0x1F)),
        ('name with data after the 00', lambda s: s.__setitem__(0x210 + 11, 0x41)),
        ('name of 0xFF (a cut-off write)', lambda s: s.__setitem__(slice(0x210, 0x21C), b'\xff' * 12)),
        ('bitmap slot 999', lambda s: s.__setitem__(0x400 + 124, s[0x400 + 124] | 0x80)),
        ('bitmap byte 125', lambda s: s.__setitem__(0x400 + 128 + 125, 1)),
        ('bitmap byte 127', lambda s: s.__setitem__(0x400 + 256 + 127, 0x10)),
    ]
    for name, f in cases:
        sec = mut(f)
        st, _, _, _ = read_table(exe, sec)
        ok(st == T_BAD and ref_scan(sec)[0] == T_BAD, 'table with %s: refused' % name)
    sec = zh.encode_table(base)
    sec[0x3E] ^= 1
    ok(read_table(exe, sec)[0] == T_BAD, 'table with the CRC changed by one bit: refused')
    sec = zh.encode_table(base)
    sec[0x400 + 5] ^= 1                    # a member moved, CRC not recomputed
    ok(read_table(exe, sec)[0] == T_BAD, 'table with a changed member and the old CRC: refused')
    ok(read_table(exe, bytearray(b'\xff' * 4096))[0] == T_NONE, 'blank sector: no table')
    sec = bytearray(b'\xff' * 4096)
    sec[:64] = b'\xff' * 63 + b'\xfe'
    ok(read_table(exe, sec)[0] == T_BAD, 'a header that is not blank and not a table: refused')
    sec = zh.encode_table(base)
    sec[0x200 + 16 * 3:0x200 + 16 * 3 + 16] = b'\x00' * 16     # past N: not read
    ok(read_table(exe, sec)[0] == T_OK, 'bytes of a zone past N are not read')
    full = zh.encode_table([('Z%02d' % i, [i, 998 - i]) for i in range(24)])
    ok(read_table(exe, full)[:2] == (T_OK, 24), '24 zones: accepted')

    # the app against the reference reader on the vectors' good tables with one byte changed at a time
    d = json.load(open(os.path.join(VEC, 'mmzs-v1.json')))
    v = d['vectors']['two_kind1']
    sec = zh.sector_of(v)
    same = True
    for off in list(range(0x40, 0x40 + 30)) + [0x1FF, 0x380, 0x381]:
        for bit in (0, 7):
            m = bytearray(sec)
            m[off] ^= 1 << bit
            st, n, _, scans = read_table(exe, m)
            r = ref_scan(m)
            same &= (st, n, scans) == (r[0], r[1], r[2])
    ok(same, 'mmzs two_kind1 with any one bit of its head or data changed: the app and the format agree (no scan sets, or a valid block)')


def put_block(sec, n, kinds, length, gen=None, data=None):
    """Writes a scan block at 0x40 with a valid CRC: kinds are the 2-bit values of the first zones, length the data bytes
    (zeros unless data is given). The pieces past 0x1FF go to 0x380, as the format has them."""
    gen = zh.generation(sec) if gen is None else gen
    head = bytearray(22)
    head[0:4] = b'MMZS'
    head[4] = 1
    head[5] = n
    head[8:10] = gen.to_bytes(2, 'little')
    head[10:12] = length.to_bytes(2, 'little')
    for i, k in enumerate(kinds):
        head[16 + (i >> 2)] |= k << 2 * (i & 3)
    body = bytes(data) if data is not None else bytes(length)
    head[14:16] = zh.crc16(bytes(head[:14]) + bytes(head[16:22]) + body).to_bytes(2, 'little')
    st = bytes(head) + body
    sec[0x40:0x40 + min(448, len(st))] = st[:448]
    if len(st) > 448:
        sec[0x380:0x380 + min(len(st) - 448, 128)] = st[448:576]   # what does not fit is not written (a 555 byte block)
    return sec


def crc_table(crc):
    """A one-zone table whose CRC field is the given value, found by changing the name."""
    import binascii
    base = zh.encode_table([('AAAA', [1, 2, 3])])
    pre, maps = bytes(base[:62]), bytes(base[0x400:0x480])
    for a in range(0x21, 0x7F):
        for b in range(0x21, 0x7F):
            for c in range(0x21, 0x7F):
                rec = bytearray(base[0x200:0x210])
                rec[0:3] = bytes((a, b, c))
                if binascii.crc_hqx(pre + bytes(rec) + maps, 0) == crc:
                    sec = bytearray(base)
                    sec[0x200:0x210] = rec
                    sec[62:64] = crc.to_bytes(2, 'little')
                    assert zh.crc16(pre + bytes(rec) + maps) == crc
                    return sec
    raise SystemExit('no name gives the CRC %04X' % crc)


def test_scan_edges(exe):
    """The corners of the scan block rule: the longest block, a table CRC of 0 or 0xFFFF, a kind that is not 0 or 1."""
    # 5 zones of 886, 886, 886, 886 and 888 members: 4,432 bits, 554 bytes, the longest block the stream holds
    zones = [('Z%d' % i, list(range(0, c))) for i, c in enumerate((886, 886, 886, 886, 888))]
    sec = put_block(zh.encode_table(zones), 5, [1] * 5, 554)
    st, n, _, scans = read_table(exe, sec)
    ok(st == T_OK and scans[:5] == [0, 886, 1772, 2658, 3544] and ref_scan(sec)[2][:5] == scans[:5], 'a scan block of 554 bytes (the longest): accepted, %s' % scans[:5])
    # one member more: 555 bytes, which the stream cannot hold
    zones = [('Z%d' % i, list(range(0, c))) for i, c in enumerate((887, 887, 887, 887, 887))]
    sec = put_block(zh.encode_table(zones), 5, [1] * 5, 555)
    st, n, _, scans = read_table(exe, sec)
    ok(st == T_OK and scans == [NONE] * 24 and ref_scan(sec)[2] == [NONE] * 24, 'a scan block of 555 bytes: refused, the table loads')
    # the generation of a table whose CRC is 0 is 1, and of one whose CRC is 0xFFFF it is 0xFFFE
    for crc, gen in ((0, 1), (0xFFFF, 0xFFFE)):
        sec = crc_table(crc)
        ok(int.from_bytes(sec[62:64], 'little') == crc, 'a table whose CRC is %04X' % crc)
        ok(read_table(exe, sec)[0] == T_OK and read_table(exe, sec)[3] == [NONE] * 24, 'table CRC %04X, no scan block: accepted, no scan sets' % crc)
        good = put_block(bytearray(sec), 1, [1], 1)
        st, n, stamp, scans = read_table(exe, good)
        ok(st == T_OK and scans[0] == 0 and ref_scan(good)[2][0] == 0 and zh.generation(good) == gen, 'table CRC %04X: a block with generation %04X is read (scan offset 0)' % (crc, gen))
        wrong = put_block(bytearray(sec), 1, [1], 1, gen=crc)
        ok(read_table(exe, wrong)[3] == [NONE] * 24, 'table CRC %04X: a block with generation %04X is not this table\'s: no scan sets' % (crc, crc))
    # a block that is right in every way but a zone's kind is 2 or 3 (3 members: one data byte, pad bits zero)
    for k in (2, 3):
        sec = put_block(zh.encode_table([('ONE', [1, 2, 3])]), 1, [k], 1)
        st, n, _, scans = read_table(exe, sec)
        ok(st == T_OK and scans == [NONE] * 24 and ref_scan(sec)[2] == [NONE] * 24, 'a block with a zone of kind %d, otherwise valid: refused, the table loads' % k)
    sec = put_block(zh.encode_table([('ONE', [1, 2, 3])]), 1, [1], 1)
    ok(read_table(exe, sec)[3][0] == 0, 'the same block with kind 1: the scan set starts at offset 0')


def row_want(zone, name, count, star):
    if not zone:
        return ('*' if star else ' ') + ' ALL CHANNELS'
    return (('*' if star else ' ') + ' %d %s' % (zone, name)).ljust(18) + '%3d' % count


def test_list(exe):
    zones = [('HILLS', [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]), ('REPEATERS', [20, 21, 22, 23, 24, 25, 26, 27]),
             ('GHOST', [30, 31]), ('MARINE', [40, 41, 42, 43, 44])]
    sec = zh.encode_table(zones)
    live = [n < 12 or 20 <= n < 28 or 40 <= n < 45 or n == 600 for n in range(zh.COUNT)]
    s = start(exe, sec, live, channels=(3, 600), record=(1, 0, stamp_of(sec)))
    phase, state, rows, ticks = opened(s)
    ok((phase, state, rows) == (P_READY, T_OK, 4), 'a list of ALL CHANNELS and 3 zones (GHOST has no live member): %s' % ((phase, state, rows),))
    ok(1 < ticks <= 20, 'the channels are read in %d ticks, 64 slots each' % ticks)
    ok(s.q('rows') == 'rows 0:0 1:12 2:8 4:5 sel 1', 'rows 0 and zones 1, 2, 4 with 12, 8 and 5 live channels, the cursor on the side\'s zone')
    title, right, rows_ = screen(s)
    want = [row_want(0, '', 0, False), row_want(1, 'HILLS', 12, True), row_want(2, 'REPEATERS', 8, False), row_want(4, 'MARINE', 5, False)]
    ok(title == 'ZONES' and right == 'A', 'the title says ZONES and the side being set: %r %r' % (title, right))
    ok([r[0] for r in rows_[:4]] == want, 'the rows are index, name and live count, the side\'s zone starred: %s' % [r[0] for r in rows_[:4]])
    ok([r[1] for r in rows_[:4]] == [0, 1, 0, 0], 'the cursor row is the accent band')
    ok(rows_[4][0] == '' and rows_[7][0] == 'B: ALL CHANNELS', 'the other side\'s zone on row 7: %r' % rows_[7][0])
    ok(rows_[8][0].startswith('MENU USE') and rows_[9][0].startswith('A/B SIDE'), 'the keys on rows 8 and 9')
    ok(sets_of(s) == [], 'a record for this table in the flash: set is not called')
    s.close()

    # A in zone 2 and B in zone 4: the cursor starts on A's zone; the starred row is green when the cursor is elsewhere
    s = start(exe, sec, live, channels=(3, 600), record=(2, 4, stamp_of(sec)))
    opened(s)
    title, right, rows_ = screen(s)
    ok(rows_[2][1] == 1 and rows_[2][0] == row_want(2, 'REPEATERS', 8, True), 'record zone 2 for A: starred, the cursor starts on it')
    s.q('key DOWN')
    title, right, rows_ = screen(s)
    ok(rows_[2][1] == 2 and rows_[2][0].startswith('* 2') and rows_[3][1] == 1, 'the starred row without the cursor is green')
    s.q('key AB')
    title, right, rows_ = screen(s)
    ok(right == 'B' and rows_[7][0] == 'A: REPEATERS', 'A/B: the list sets side B, row 7 shows A\'s zone: %r' % rows_[7][0])
    ok(rows_[3][0].startswith('* 4 MARINE'), 'side B is in zone 4: starred')
    s.close()

    # scrolling: 24 zones of one live channel each
    z24 = [('Z%02d' % i, [i]) for i in range(24)]
    sec24 = zh.encode_table(z24)
    live24 = [n < 24 for n in range(zh.COUNT)]
    s = start(exe, sec24, live24, channels=(0, 0), record=(0, 0, stamp_of(sec24)))
    opened(s)
    for _ in range(8):
        s.q('key DOWN')
    title, right, rows_ = screen(s)
    ok(rows_[5][1] == 1 and rows_[5][0] == row_want(8, 'Z07', 1, False) and rows_[0][0] == row_want(3, 'Z02', 1, False),
       'DOWN 8 times in a list of 25: it scrolled, the cursor is on the last row: %r' % rows_[5][0])
    s.q('key 2')
    s.q('key 4')
    title, right, rows_ = screen(s)
    ok(rows_[5][1] == 1 and rows_[5][0] == row_want(24, 'Z23', 1, False), 'zone 24 at the bottom: %r' % rows_[5][0])
    s.q('key 0')
    s.q('key UP')
    ok(s.q('rows').endswith('sel 24'), 'UP from ALL CHANNELS wraps to the last row')
    s.q('key DOWN')
    ok(s.q('rows').endswith('sel 0'), 'DOWN from the last row wraps to ALL CHANNELS')
    title, right, rows_ = screen(s)
    ok(rows_[0][1] == 1 and rows_[0][0] == row_want(0, '', 0, True), 'and the list is at the top again, ALL CHANNELS starred')
    s.close()


def test_digits(exe):
    z = [('Z%02d' % i, [i]) for i in range(24)]
    sec = zh.encode_table(z)
    live = [n < 24 for n in range(zh.COUNT)]
    s = start(exe, sec, live, channels=(0, 0), record=(0, 0, stamp_of(sec)))
    opened(s)

    def sel():
        return int(s.q('rows').split()[-1])

    s.q('key 5')
    ok(sel() == 5, 'a digit 5 goes to zone 5')
    s.q('key 0')
    ok(sel() == 0, 'a lone 0 goes to ALL CHANNELS')
    s.q('key 1')
    ok(sel() == 0, 'a 1 waits for a second digit when zones 10 to 24 exist')
    title, right, rows_ = screen(s)
    ok(rows_[7][0] == 'GO TO 1_', 'the digit is shown: %r' % rows_[7][0])
    s.q('key 7')
    ok(sel() == 17, '1 then 7 goes to zone 17')
    s.q('key 2')
    s.q('key 4')
    ok(sel() == 24, '2 then 4 goes to zone 24')
    s.q('key 2')
    s.q('key 5')
    ok(sel() == 24, '2 then 5 is not a zone: the cursor stays')
    s.q('key 1')
    s.q('wait 1000')
    ok(sel() == 24, 'a 1 before the pause has not moved the cursor')
    s.q('wait 700')
    ok(sel() == 1, 'a lone 1, after the pause, is zone 1')
    s.q('key 2')
    s.q('key 0')
    ok(sel() == 20, '2 then 0 is zone 20')
    s.close()
    # no zone above 9: a 1 goes at once
    sec = zh.encode_table([('A', [0]), ('B', [1]), ('C', [2])])
    s = start(exe, sec, live, channels=(0, 0), record=(0, 0, stamp_of(sec)))
    opened(s)
    s.q('key 2')
    ok(int(s.q('rows').split()[-1]) == 2, 'with zones 1 to 3 only, a 2 goes at once')
    s.q('key 9')
    ok(int(s.q('rows').split()[-1]) == 2, 'a digit for a zone that is not there changes nothing')
    s.close()


def test_pick(exe):
    # zones: HILLS slots 0-4 (kind 1 in the scan block), REPEATERS 20-23, MARINE 40-42; channels live: all of them
    d = json.load(open(os.path.join(VEC, 'mmzs-v1.json')))
    v = d['vectors']['two_kind1']
    sec = zh.sector_of(v)
    zones = v['zones']
    live = [any(n in z['slots'] for z in zones) for n in range(zh.COUNT)]
    stamp = stamp_of(sec)
    kinds = v['kinds']
    scans = vector_scans(v, kinds)
    names = [z['name'] for z in zones]
    members = [set(z['slots']) for z in zones]
    first = [min(m) for m in members]
    # the selected side A stands on a channel outside every zone but live
    out = max(set(range(zh.COUNT)) - set().union(*members))
    live[out] = True

    def run(channels=(out, out), record=None, side='A', keys=(), live_=None):
        s = start(exe, sec, live_ or live, channels=channels, side=side,
                  record=record if record is not None else (0, 0, stamp))
        opened(s)
        for k in keys:
            s.q('key ' + k)
        return s

    # pick zone 2 (index 1, kind 1: scan offset 0), A stands on a channel outside it: the first live member
    s = run(keys=['DOWN', 'DOWN'])
    res = s.q('key MENU').split()
    ok(int(res[1]) == CHANNEL and int(res[2]) == min(members[1]), 'MENU on zone 2 (kind 1): APPS_CHANNEL on its first live member: %s' % res)
    ok(sets_of(s) == [(0, 2, scans[1], stamp, 1)], 'set(A, zone 2, scan %d, the stamp): %s' % (scans[1], sets_of(s)))
    ok(s.q('say') == 'say ZONE A: %s|1' % names[1], 'the note: %s' % s.q('say'))
    s.close()
    # zone 4 (index 3, kind 1, offset = 10): the scan value is the sum of the earlier kind 1 zones' member counts
    s = run(keys=['4'])
    res = s.q('key MENU').split()
    ok(sets_of(s) == [(0, 4, scans[3], stamp, 1)] and scans[3] == 10, 'zone 4: scan value 10, the member count of zone 2: %s' % sets_of(s))
    s.close()
    # zone 1 (kind 0): every member scans
    s = run(keys=['1'])
    s.q('key MENU')
    ok(sets_of(s) == [(0, 1, ALL, stamp, 1)], 'zone 1 (kind 0): scan value ZONE_SCAN_ALL: %s' % sets_of(s))
    s.close()
    # the current channel is a live member: stay on it
    cur = sorted(members[2])[1]
    s = run(channels=(cur, out), keys=['3'])
    res = s.q('key MENU').split()
    ok(int(res[1]) == CHANNEL and int(res[2]) == cur, 'the current channel is a member: it stays: %s' % res)
    s.close()
    # the current channel is a member but not live: the first live member
    live2 = list(live)
    live2[cur] = False
    s = run(channels=(cur, out), keys=['3'], live_=live2)
    res = s.q('key MENU').split()
    ok(int(res[2]) == min(m for m in members[2] if live2[m]), 'the current channel is a member that is empty: the first live member: %s' % res)
    s.close()
    # VFO mode: a zone puts the side on channel mode on its first live member
    s = run(channels=(-1, out), keys=['2'])
    res = s.q('key MENU').split()
    ok(int(res[1]) == CHANNEL and int(res[2]) == min(members[1]), 'VFO mode, zone 2: APPS_CHANNEL on its first member: %s' % res)
    s.close()
    # ALL CHANNELS keeps the channel; in VFO mode it leaves VFO mode alone
    s = run(channels=(out, out), record=(2, 0, stamp), keys=['0'])
    res = s.q('key MENU').split()
    ok(int(res[1]) == CHANNEL and int(res[2]) == out and sets_of(s) == [(0, 0, NONE, stamp, 1)], 'ALL CHANNELS: the channel stays, set(A, 0): %s %s' % (res, sets_of(s)))
    ok(s.q('say') == 'say ZONE A: ALL CHANNELS|1', 'the note for ALL CHANNELS: %s' % s.q('say'))
    s.close()
    s = run(channels=(-1, out), record=(2, 0, stamp), keys=['0'])
    res = s.q('key MENU').split()
    ok(int(res[1]) == EXIT, 'ALL CHANNELS in VFO mode: APPS_EXIT, VFO mode stays: %s' % res)
    s.close()
    # the other side: A/B, then MENU: that side is set, the app leaves, the selected side's channel is not moved
    s = run(keys=['AB', '3'])
    res = s.q('key MENU').split()
    ok(int(res[1]) == EXIT and sets_of(s) == [(1, 3, scans[2], stamp, 1)], 'side B set from the list while A is selected: APPS_EXIT: %s %s' % (res, sets_of(s)))
    ok(s.q('say') == 'say ZONE B: %s|1' % names[2], 'the note names side B: %s' % s.q('say'))
    s.close()
    # side B selected: it starts on B, and a pick moves B's channel
    s = run(channels=(out, out), side='B', keys=['2'])
    ok(screen(s)[1] == 'B', 'with B selected the list starts on side B')
    res = s.q('key MENU').split()
    ok(int(res[1]) == CHANNEL and int(res[2]) == min(members[1]) and sets_of(s)[0][0] == 1, 'a pick for B moves B: %s %s' % (res, sets_of(s)))
    s.close()
    # EXIT: nothing is set
    s = run(keys=['2', 'DOWN'])
    res = s.q('key EXIT').split()
    ok(int(res[1]) == EXIT and sets_of(s) == [], 'EXIT: nothing changed, no set')
    s.close()
    # the save fails: the zone holds until power-off, the note says so
    s = start(exe, sec, live, channels=(out, out), record=(0, 0, stamp))
    s.q('setfail')
    opened(s)
    s.q('key 2')
    res = s.q('key MENU').split()
    ok(s.q('say') == 'say ZONE A: NOT SAVED|2' and int(res[1]) == CHANNEL, 'a failed save: the note is a warning, the channel still moves: %s' % s.q('say'))
    s.close()
    # no scan sets: every zone has scan value NONE
    plain = zh.encode_table([(z['name'], z['slots']) for z in zones])
    s = start(exe, plain, live, channels=(out, out), record=(0, 0, stamp_of(plain)))
    opened(s)
    s.q('key 2')
    s.q('key MENU')
    ok(sets_of(s) == [(0, 2, NONE, stamp_of(plain), 1)], 'a table without scan sets: scan value ZONE_SCAN_NONE: %s' % sets_of(s))
    s.close()
    # the scan values the system accepts: every vector's zones, kind 1 or 0
    bad = []
    for fname in ('mmzs-v1.json',):
        for name, vv in json.load(open(os.path.join(VEC, fname)))['vectors'].items():
            sc = zh.sector_of(vv)
            zl = vv['zones']
            lv = [any(n in z['slots'] for z in zl) for n in range(zh.COUNT)]
            s = start(exe, sc, lv, channels=(-1, -1), record=(0, 0, stamp_of(sc)))
            opened(s)
            for zi in range(len(zl)):
                s.q('key %d' % (zi + 1) if zi < 9 else 'key 0')
                if zi < 9:
                    s.q('key MENU')
            for c in sets_of(s):
                if c[2] >= 4432 and c[2] < 0xFFFE:
                    bad.append((name, c))
            s.close()
    ok(not bad, 'every set call for every scan block vector is one the system accepts%s' % (' ' + str(bad[:2]) if bad else ''))


def test_settle(exe):
    zones = [('HILLS', [0, 1, 2, 3]), ('REPEATERS', [20, 21]), ('BOTH', [3, 20]), ('EMPTYISH', [700])]
    sec = zh.encode_table(zones)
    live = [n in (0, 1, 2, 3, 20, 21) for n in range(zh.COUNT)]
    stamp = stamp_of(sec)
    # no record: each side goes to the first zone that holds its channel
    s = start(exe, sec, live, channels=(3, 21), record=None)
    opened(s)
    ok(sets_of(s) == [(0, 1, NONE, stamp, 1), (1, 2, NONE, stamp, 1)],
       'a table with no record: A (CH 4) goes to zone 1, B (CH 22) to zone 2: %s' % sets_of(s))
    s.close()
    # a channel outside every zone, VFO mode, and a channel in a zone with no live member
    s = start(exe, sec, live, channels=(500, -1), record=None)
    opened(s)
    ok(sets_of(s) == [(0, 0, NONE, stamp, 1), (1, 0, NONE, stamp, 1)], 'a channel in no zone, and VFO mode: both go to ALL CHANNELS: %s' % sets_of(s))
    s.close()
    s = start(exe, sec, live, channels=(700, 20), record=None)
    opened(s)
    ok([c[1] for c in sets_of(s)] == [0, 2], 'a channel only in a zone with no live member (EMPTYISH): that side goes to ALL CHANNELS: %s' % sets_of(s))
    s.close()
    # an old record: another table
    s = start(exe, sec, live, channels=(0, 20), record=(2, 3, stamp ^ 0x10))
    opened(s)
    ok(len(sets_of(s)) == 2 and sets_of(s)[0][1] == 1 and sets_of(s)[1][1] == 2, 'a record for another table: both sides settle again: %s' % sets_of(s))
    s.close()
    s = start(exe, sec, live, channels=(0, 20), record=(2, 3, stamp ^ 0x10000))
    opened(s)
    ok(len(sets_of(s)) == 2, 'a record whose scan block field differs: both sides settle again')
    s.close()
    # the matching record: left alone
    s = start(exe, sec, live, channels=(0, 20), record=(3, 2, stamp))
    opened(s)
    ok(sets_of(s) == [], 'a record for this table: not touched')
    s.close()
    # a first zone that holds the channel is chosen in table order
    s = start(exe, sec, live, channels=(3, 20), record=None)
    opened(s)
    ok([c[1] for c in sets_of(s)] == [1, 2], 'CH 4 is in HILLS and BOTH: HILLS (the first); CH 21 is in REPEATERS and BOTH: REPEATERS')
    s.close()
    # no table, a record held for one: back to ALL CHANNELS with the stamp as it is on the flash
    s = start(exe, bytearray(b'\xff' * 4096), live, channels=(0, 0), record=(2, 0, 0xFFFFFFFF))
    p = opened(s)
    title, right, rows_ = screen(s)
    ok(p[0] == P_READY and p[1] == T_NONE and p[2] == 0, 'no table: nothing to list')
    ok(rows_[3][0] == 'NO ZONES' and rows_[5][0] == 'WRITE ZONES FROM' and rows_[6][0] == 'CODEPLUG STUDIO', 'NO ZONES, then WRITE ZONES FROM CODEPLUG STUDIO: %s' % [r[0] for r in rows_[3:7]])
    ok(sets_of(s) == [(0, 0, NONE, 0xFFFFFFFF, 1), (1, 0, NONE, 0xFFFFFFFF, 1)], 'a zone held for a table that is not there: both sides back to ALL CHANNELS: %s' % sets_of(s))
    ok(int(s.q('key MENU').split()[1]) == STAY and int(s.q('key UP').split()[1]) == STAY, 'MENU and UP do nothing without a table')
    ok(int(s.q('key EXIT').split()[1]) == EXIT, 'EXIT leaves')
    s.close()
    s = start(exe, bytearray(b'\xff' * 4096), live, channels=(0, 0), record=None)
    opened(s)
    ok(sets_of(s) == [], 'no table, no record: set is not called')
    s.close()
    s = start(exe, bytearray(b'\xff' * 4096), live, channels=(0, 0), record=(0, 0, 0xFFFFFFFF))
    opened(s)
    ok(sets_of(s) == [], 'no table, a record for ALL CHANNELS: set is not called')
    s.close()
    # a bad table: its own message
    bad = zh.encode_table(zones)
    bad[0x3E] ^= 1
    s = start(exe, bad, live, channels=(0, 0), record=None)
    p = opened(s)
    title, right, rows_ = screen(s)
    ok(p[1] == T_BAD and rows_[3][0] == 'ZONE TABLE IS BAD' and rows_[6][0] == 'CODEPLUG STUDIO', 'a damaged table says so: %s' % [r[0] for r in rows_[3:7]])
    s.close()
    # a table of no zones
    s = start(exe, zh.encode_table([]), live, channels=(0, 0), record=(1, 0, stamp_of(zh.encode_table([]))))
    p = opened(s)
    title, right, rows_ = screen(s)
    ok(p[1] == T_NO and rows_[3][0] == 'NO ZONES', 'a table of no zones: NO ZONES')
    ok([c[1] for c in sets_of(s)] == [0, 0], 'a table of no zones with a zone held: both sides back to ALL CHANNELS: %s' % sets_of(s))
    s.close()
    # old system, short table, no flash
    s = start(exe, sec, live)
    s.q('nofeature')
    p = opened(s)
    title, right, rows_ = screen(s)
    ok(p[0] == 9 and rows_[3][0] == 'NO ZONE SUPPORT' and rows_[5][0] == 'IN THIS SYSTEM' and sets_of(s) == [],
       'no zone feature table: NO ZONE SUPPORT, nothing called: %s' % [r[0] for r in rows_[3:7]])
    ok(int(s.q('key MENU').split()[1]) == STAY and int(s.q('key EXIT').split()[1]) == EXIT, 'MENU does nothing there, EXIT leaves')
    s.close()
    s = start(exe, sec, live)
    s.q('shortfeature')
    p = opened(s)
    ok(p[0] == 9 and sets_of(s) == [], 'a feature table without set (size too small): treated as missing')
    s.close()
    s = start(exe, sec, live)
    s.q('flash 0')
    p = opened(s)
    title, right, rows_ = screen(s)
    ok(rows_[3][0] == 'NO FLASH' and sets_of(s) == [], 'the external flash does not answer: NO FLASH')
    s.close()


def main():
    if not os.path.isfile(os.path.join(APP, 'zones.c')):
        print('skip: no ZONES app at %s (set UV5R_APPS)' % APP)
        return 0
    exe = build()
    test_vectors(exe)
    test_table_rules(exe)
    test_scan_edges(exe)
    test_list(exe)
    test_digits(exe)
    test_pick(exe)
    test_settle(exe)
    print('FAILED %d' % fails if fails else 'ALL OK')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
