#!/usr/bin/env python3
r"""Build and run tests/fence_host.c: the real src/driver/extflash.c with its pins stubbed, its fence checked against
an oracle for every start address and several lengths, and the named edges of the zones sector 0xC000-0xCFFF. Then the
mutation: a header with the zones window's high bound at 0xD001 must make the test fail.

    python tests/fence_host.py

Needs a host gcc.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'build', 'host')


def build(exe, include_first=None):
    cmd = ['gcc', '-std=gnu11', '-O1', '-Wall', '-Wextra', '-Werror', '-DSETTINGS_ENABLE_SAVE=1']
    if include_first:
        cmd += ['-I', include_first]
    cmd += ['-I', os.path.join(ROOT, 'src'), '-I', os.path.join(ROOT, 'src', 'driver'),
            os.path.join(ROOT, 'tests', 'fence_host.c'), '-o', exe]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        print(r.stdout + r.stderr)
    return r.returncode == 0


def main():
    os.makedirs(OUT, exist_ok=True)
    rc = 0
    exe = os.path.join(OUT, 'fence_host')
    if not build(exe):
        print('FAIL tests/fence_host.c builds')
        return 1
    r = subprocess.run([exe], capture_output=True, text=True)
    print(r.stdout, end='')
    if r.returncode:
        rc = 1

    # mutant: the high bound of the zones window one byte too high; the tests must see it
    mdir = os.path.join(OUT, 'fence_mutant')
    os.makedirs(os.path.join(mdir, 'driver'), exist_ok=True)
    with open(os.path.join(ROOT, 'src', 'driver', 'extflash.h'), encoding='utf-8') as f:
        h = f.read()
    mut = h.replace('#define EXTFLASH_ZONES_HI 0xD000u', '#define EXTFLASH_ZONES_HI 0xD001u')
    if mut == h:
        print('FAIL mutation: the zones bound is not where the test looks for it')
        return 1
    with open(os.path.join(mdir, 'driver', 'extflash.h'), 'w', encoding='utf-8') as f:
        f.write(mut)
    mexe = os.path.join(OUT, 'fence_mutant_host')
    if not build(mexe, mdir):
        print('FAIL the mutant builds')
        return 1
    r = subprocess.run([mexe], capture_output=True, text=True)
    caught = r.returncode != 0
    print('%s mutation: zones high bound 0xD001 makes the test fail (%d FAIL lines)' %
          ('ok  ' if caught else 'FAIL', r.stdout.count('FAIL')))
    if not caught:
        rc = 1
    return rc


if __name__ == '__main__':
    sys.exit(main())
