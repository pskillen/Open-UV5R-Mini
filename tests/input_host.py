#!/usr/bin/env python3
r"""Build and run tests/input_host.c (app/input.c: contacts, edges, claims), and check that app.c keeps the promises
the feature makes: the claims end with the app, a claimed PTT is not the radio's, and a claimed key is not delivered.

    python tests/input_host.py

Needs a host gcc (MSYS2 mingw64 on Windows: put C:\msys64\mingw64\bin on PATH).
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def body(text, sig):
    """The function's text, from its signature to the closing brace at the start of a line."""
    i = text.index(sig)
    j = text.index('\n}\n', i)
    return text[i:j]


def main():
    out = os.path.join(ROOT, 'build', 'host')
    os.makedirs(out, exist_ok=True)
    exe = os.path.join(out, 'input_host.exe' if os.name == 'nt' else 'input_host')
    env = dict(os.environ, TMPDIR=out, TEMP=out, TMP=out)
    r = subprocess.run(['gcc', '-std=c11', '-O1', '-Wall', '-Wextra', '-Werror',
                        '-I', os.path.join(ROOT, 'src'),
                        os.path.join(ROOT, 'tests', 'input_host.c'),
                        os.path.join(ROOT, 'src', 'app', 'input.c'), '-o', exe],
                       env=env, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout + r.stderr)
        print('FAIL: input_host.c did not build')
        return 1
    rc = subprocess.run([exe], env=env).returncode

    with open(os.path.join(ROOT, 'src', 'app', 'app.c'), encoding='utf-8') as f:
        app = f.read().replace('\r\n', '\n')

    def ok(cond, what):
        print('%s %s' % ('ok  ' if cond else 'FAIL', what))
        return 0 if cond else 1

    rc |= ok('#include "app/input.h"' in app, 'app.c: the input feature is there')
    tick = body(app, 'void APP_Tick(void)')
    sample = 'INPUT_Tick(gAppsUptimeMs, s_key_held, app_ptt, raw_ptt | s_ptt_filtered);'
    rc |= ok(sample in tick and tick.index('k = key_event();') < tick.index(sample),
             'app.c: the contacts are read every tick, after the keys, with a separate handoff level')
    at = app.rindex('static void app_open(')
    ao = app[at:app.index(chr(10) + '}' + chr(10), at)]
    rc |= ok('INPUT_Open(a);' in ao and ao.index('INPUT_Open(a);') < ao.index('a->enter();'),
             'app.c: the feature opens with the app, before its enter() can claim')
    rc |= ok('ptt_a = ptt_a && !INPUT_Taken(INPUT_BIT(INPUT_PTT_A));' in app
             and 'ptt_b = ptt_b && !INPUT_Taken(INPUT_BIT(INPUT_PTT_B));' in app,
             'app.c: a claimed PTT (or one held since the app left) does not key the radio or leave the app')
    feature_ptt = 'uint32_t app_ptt = INPUT_PttShown(raw_ptt, INPUT_PttMask(ptt_a, ptt_b), paddle, s_ptt_armed, ptt_locked);'
    rc |= ok(feature_ptt in tick and tick.index(feature_ptt) < tick.index('ptt_a = ptt_a && !INPUT_Taken'),
             'app.c: the feature sees the contact before the claim takes it out of the radio\'s own handling')
    rc |= ok('bool paddle = PTT_PADDLE;' in tick
             and '#define PTT_PADDLE INPUT_Claimed(INPUT_PTT)' in app,
             'app.c: raw paddle levels go to any app while it owns both contacts, and to no app by name')
    poll = body(app, 'void APP_ContactPoll(void)')
    rc |= ok('uint32_t shown = INPUT_PttShown(raw, s_ptt_filtered, PTT_PADDLE, s_ptt_armed, PTT_LOCKED);' in poll
             and 'INPUT_Tick(gAppsUptimeMs, s_key_held, shown, raw | s_ptt_filtered);' in poll,
             'app.c: the contacts inside a CW wait use the same startup, lock and paddle gate')
    leave = body(app, 'static void app_leave(')
    lv = body(app, 'static void app_leave(const AppDef_t *a)')
    rc |= ok('INPUT_Reset(a);' in lv and lv.index('INPUT_Reset(a);') < lv.index('if (a && s_bg != a)'),
             'app.c: an app\'s claims end when it goes, into the background too, and only its own')
    rc |= ok('INPUT_Reset(a);' in body(app, 'void APP_Evicted('),
             'app.c: and when it is evicted, with the evicted app as the owner')
    bg = body(app, 'static void bg_run(')
    rc |= ok('INPUT_Foreground(false);' in bg and bg.index('INPUT_Foreground(false);') < bg.index('s_bg_tick(run);')
             < bg.index('INPUT_Foreground(true);'),
             'app.c: a background app\'s tick has no contacts of the open app\'s')
    rc |= ok('(unsigned)KEY_BASE(k) < 32u && INPUT_Taken(INPUT_BIT((unsigned)KEY_BASE(k)))' in app
             and 'k = KEY_INVALID;' in app,
             'app.c: a claimed key is the app\'s, not one for key() or the rest of the core')

    if rc:
        print('FAIL')
    return 1 if rc else 0


if __name__ == '__main__':
    sys.exit(main())
