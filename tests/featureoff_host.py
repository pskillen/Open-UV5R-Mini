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
    exe = os.path.join(out, 'featureoff_host.exe')
    env = dict(os.environ, TMPDIR=out, TEMP=out, TMP=out)
    r = subprocess.run(['gcc', '-std=c11', '-O1', '-Wall', '-Wextra', '-Werror',
                        '-Isrc', '-DINPUT_ENABLE=0',
                        os.path.join(ROOT, 'src', 'module', 'feature.c'),
                        os.path.join(ROOT, 'src', 'app', 'serial.c'),
                        os.path.join(ROOT, 'tests', 'featureoff_host.c'),
                        '-o', exe], cwd=ROOT, env=env, capture_output=True, text=True)
    if r.returncode:
        print(r.stderr)
        return 1
    return subprocess.run([exe]).returncode


if __name__ == '__main__':
    sys.exit(main())
