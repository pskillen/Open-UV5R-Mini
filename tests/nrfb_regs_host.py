#!/usr/bin/env python3
r"""Build and run tests/nrfb_regs_host.c twice: with the NRF variant file and with the NRFB one. It drives the real
src/driver/bk4819.c on a model of the chip's bus and checks the registers each kind of radio ends up with. Needs a
host gcc.

    python tests/nrfb_regs_host.py
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    out = os.path.join(ROOT, 'build', 'host')
    os.makedirs(out, exist_ok=True)
    src = lambda *p: os.path.join(ROOT, 'src', *p)
    rc = 0
    for kind in ('nrf', 'nrfb'):
        exe = os.path.join(out, 'nrfb_regs_host_%s%s' % (kind, '.exe' if os.name == 'nt' else ''))
        cmd = ['gcc', '-std=c11', '-O1', '-Wall', '-Wextra', '-Werror',
               '-include', os.path.join(ROOT, 'tests', 'trim_wire_gpio.h'),
               '-I', os.path.join(ROOT, 'tests', 'stubs'), '-I', os.path.join(ROOT, 'src')]
        if kind == 'nrfb':
            cmd.append('-DKIND_NRFB')
        if os.environ.get('PRINT_HASH'):
            cmd.append('-DPRINT_HASH')
        cmd += [os.path.join(ROOT, 'tests', 'nrfb_regs_host.c'), src('driver', 'bk4819.c'), src('store', 'calib.c'),
                src('variant', kind + '.c'), '-o', exe]
        subprocess.run(cmd, check=True)
        r = subprocess.run([exe], capture_output=True, text=True)
        print('%s: %s' % (kind, r.stdout.rstrip()))
        rc |= r.returncode
    return rc


if __name__ == '__main__':
    sys.exit(main())
