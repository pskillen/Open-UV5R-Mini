#!/usr/bin/env python3
"""What tools/radio_update.py sends (docs/PATCH-UPDATE.md): its real command line against a mock radio, no hardware.

    python tests/radio_update_host.py

The radio runs the old system and the old FM RADIO. The new image has a new system and FM RADIO 2.1, whose screens the
old system had built in. `system` must send the changed built-in apps with the system, as `all` does, and nothing else:
a new system over FM RADIO 2.0 draws no FM screen. mkpatch's image readers are replaced by a table, so no image is built.
"""
import contextlib
import io
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import mkpatch as P  # noqa: E402
import radio_update as U  # noqa: E402

FM = 0x1E50000
SNAKE = 0x1E52000


def mod(at, mid, name, crc, ver):
    return {'at': at, 'id': mid, 'size': 4084, 'crc': crc, 'name': name, 'ver': ver, 'api': 0x100D0, 'room': 8192,
            'data': b'\0' * 16}


# an "image" here is (system sum, modules); the radio runs OLD, the file given is NEW
OLD = (0x1111, [mod(FM, 1, 'FM RADIO', 0xAAAA, 0x200), mod(SNAKE, 2, 'SNAKE', 0xBBBB, 0x100)])
NEW = (0x2222, [mod(FM, 1, 'FM RADIO', 0xCCCC, 0x201), mod(SNAKE, 2, 'SNAKE', 0xBBBB, 0x100)])
FILES = {}

P.system_of = lambda image: image[0]
P.head_of = lambda system: {'kind': 1, 'layout': 4, 'api': 0x100D0, 'build': 'test'}
P.sector_sum = lambda system: system
P.modules_of = lambda image: image[1]
P.make = lambda old, new, full=False: (b'\0' * 16, {'len': 16, 'crc': 0, 'old': old, 'new': new, 'steps': 1,
                                                    'kind': 1, 'layout': 4})
P_open = open


def open_image(path, mode='r', *a, **k):
    if path in FILES:
        class F(io.BytesIO):
            def read(self, *x):
                return FILES[path]
        return F()
    return P_open(path, mode, *a, **k)


class Mock:
    def __init__(self, port):
        self.sent = []
        self.buf = []
        self.lines = ['@sys build=test sum=%X api=100D0 kind=1 layout=4 batt=80' % OLD[0]]
        for m in OLD[1]:
            self.lines.append('@mod %X %X %X %X %s' % (m['at'], m['id'], m['size'], m['crc'], m['name']))
            self.lines.append('@ver %X %X' % (m['id'], m['ver']))
        LINKS.append(self)

    def send(self, line):
        self.sent.append(line)
        c = line[4:].split()
        self.buf = self.lines + ['@ok'] if c[0] == 'info' else ['@up go', '@ok'] if c[0] == 'state' else ['@ok']

    def recv(self, timeout):
        return self.buf.pop(0) if self.buf else None


LINKS = []


def run(what):
    """The commands of the update that `radio_update.py <what> --image NEW --from OLD` sends."""
    del LINKS[:]
    FILES['new.bin'] = NEW
    FILES['old.bin'] = OLD
    sys.argv = ['radio_update.py', what, '--port', 'mock', '--image', 'new.bin', '--from', 'old.bin']
    with contextlib.redirect_stdout(io.StringIO()):
        rc = U.main()
    cmds = [l[4:].split() for l in LINKS[0].sent]
    return rc, [c[0] + (' %s' % c[1] if c[0] == 'mod' else '') for c in cmds if c[0] in ('sys', 'mod', 'rm')]


def main():
    U.Link = Mock
    U.open = open_image
    U.time.sleep = lambda s: None
    bad = 0
    for what, want in (('system', ['sys', 'mod %X' % FM]), ('all', ['sys', 'mod %X' % FM]), ('apps', ['mod %X' % FM])):
        rc, got = run(what)
        ok = rc == 0 and got == want
        print('%-6s sends %-22s %s' % (what, ', '.join(got) or 'nothing', 'ok' if ok else 'FAIL, wanted ' + ', '.join(want)))
        bad += not ok
    print('ALL OK' if not bad else 'FAILED')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
