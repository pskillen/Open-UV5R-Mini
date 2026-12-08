#!/usr/bin/env python3
r"""A system built without the input feature (ENABLE_INPUT=0): SYS_Feature is still there and answers NULL.

    python tests/featureoff_host.py

Level A: no pi32v2 toolchain. module/feature.c is the real one, compiled with the switch off; the app side of it
(web/examples/keys.c) already falls back when SYS_Feature answers nothing, and featureoff_emu.mjs shows that on an image.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    out = os.path.join(ROOT, 'build', 'host')
    os.makedirs(out, exist_ok=True)
    env = dict(os.environ, TMPDIR=out, TEMP=out, TMP=out)
    for exe_name, flags in (('featureoff_host.exe', ['-DINPUT_ENABLE=0']), ('featureoff_zones_host.exe', ['-DINPUT_ENABLE=0', '-DZONES_ENABLE=0'])):
        exe = os.path.join(out, exe_name)
        r = subprocess.run(['gcc', '-std=c11', '-O1', '-Wall', '-Wextra', '-Werror', '-Isrc'] + flags + [
                           os.path.join(ROOT, 'src', 'module', 'feature.c'),
                           os.path.join(ROOT, 'src', 'app', 'serial.c'),
                           os.path.join(ROOT, 'tests', 'featureoff_host.c'),
                           '-o', exe], cwd=ROOT, env=env, capture_output=True, text=True)
        if r.returncode:
            print(r.stderr)
            return 1
        if subprocess.run([exe]).returncode:
            return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
