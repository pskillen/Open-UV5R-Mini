#!/usr/bin/env python3
r"""Test the wiring of the crystal trim on the PC (tests/trim_wire_host.c): the real src/driver/bk4819.c on a model of
the chip's bus, and the real rx_arm of src/app/textcore.c. Needs a host gcc.

    python tests/trim_wire_host.py
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    out = os.path.join(ROOT, 'build', 'host')
    os.makedirs(out, exist_ok=True)
    exe = os.path.join(out, 'trim_wire_host' + ('.exe' if os.name == 'nt' else ''))
    src = lambda *p: os.path.join(ROOT, 'src', *p)
    subprocess.run(['gcc', '-std=c11', '-O1', '-Wall', '-Wextra', '-Werror', '-DAPP_TEXT_ENABLE=1',
                    '-include', os.path.join(ROOT, 'tests', 'trim_wire_gpio.h'),
                    '-I', os.path.join(ROOT, 'tests', 'stubs'), '-I', os.path.join(ROOT, 'src'),
                    os.path.join(ROOT, 'tests', 'trim_wire_host.c'), os.path.join(ROOT, 'tests', 'trim_wire_stubs.c'), src('driver', 'bk4819.c'), src('store', 'calib.c'), src('variant', 'nrf.c'),
                    '-o', exe], check=True)
    r = subprocess.run([exe], capture_output=True, text=True)
    print(r.stdout.rstrip())
    return r.returncode


if __name__ == '__main__':
    sys.exit(main())
