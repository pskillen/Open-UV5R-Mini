#!/usr/bin/env python3
"""tools/api.baseline (tools/mkapi.py --check): what the last release promised the apps does not move.

    python tests/api_baseline_host.py

Every case runs the tool on a temporary copy of src/module/modules.def against the real baseline, which is never
written here (that is the release step, `python tools/mkapi.py --release`).
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEF = os.path.join(ROOT, 'src', 'module', 'modules.def')
TOOL = os.path.join(ROOT, 'tools', 'mkapi.py')
BASE = os.path.join(ROOT, 'tools', 'api.baseline')
OUT = os.path.join(ROOT, 'build', 'api_baseline')

fails = 0


def ok(cond, what):
    global fails
    print('%s %s' % ('ok  ' if cond else 'FAIL', what))
    if not cond:
        fails += 1


def check(text, name):
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, name)
    with open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    r = subprocess.run([sys.executable, TOOL, '--api-baseline-check', '--def', p, '--baseline', BASE],
                       capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def lines(text):
    return text.splitlines(True)


def main():
    src = open(DEF, encoding='utf-8').read().replace('\r\n', '\n')
    ln = lines(src)

    def at(prefix, n=0):
        """the index of the n-th line that starts with prefix"""
        i = -1
        for _ in range(n + 1):
            i = next(k for k in range(i + 1, len(ln)) if ln[k].startswith(prefix))
        return i

    rc, out = check(src, 'same.def')
    ok(rc == 0 and 'FAIL' not in out, 'the tree as it is passes')

    # two fn lines swapped
    swapped = list(ln)
    a, b = at('fn memcpy'), at('fn memset')
    swapped[a], swapped[b] = swapped[b], swapped[a]
    rc, out = check(''.join(swapped), 'swap.def')
    ok(rc != 0 and 'fn 0' in out and 'fn 1' in out, 'a swap of two fn lines fails and names both')

    # a fn renamed (the modules' name, no =)
    renamed = list(ln)
    renamed[at('fn RADIO_StepAt')] = 'fn RADIO_StepAtX\n'
    rc, out = check(''.join(renamed), 'rename.def')
    ok(rc != 0 and 'RADIO_StepAtX' in out, 'a renamed fn fails')

    # a fn removed
    removed = list(ln)
    del removed[at('fn memset')]
    rc, out = check(''.join(removed), 'remove.def')
    ok(rc != 0 and 'removed' in out, 'a removed fn fails')

    # a var resized
    resized = list(ln)
    resized[at('var gVfo')] = 'var gVfo 60\n'
    rc, out = check(''.join(resized), 'resize.def')
    ok(rc != 0 and '60' in out, 'a var resized fails')

    # the major
    major = list(ln)
    major[at('major ')] = 'major 2\n'
    rc, out = check(''.join(major), 'major.def')
    ok(rc != 0 and 'major' in out, 'a new major fails')

    # a fn added at the end: passes, and the tool asks for the release step
    added = list(ln)
    added.insert(at('var gAppTickMs'), 'fn ZZZ_NEW_ONE\n')
    rc, out = check(''.join(added), 'append.def')
    ok(rc == 0 and 'release step' in out, 'a fn appended at the end passes, and says a release step is due')

    # a module removed, its line a gap: passes
    gone = list(ln)
    gone[at('module sysinfo')] = 'gap 1 0    # was SYSINFO: an app of the apps repo now\n'
    rc, out = check(''.join(gone), 'gap.def')
    ok(rc == 0, 'a module line replaced by a gap passes')

    # a gap given an app again: fails
    back = list(ln)
    back[at('gap 0 192')] = 'module testnew 3 1 0 TEST radio 1.0 -\n'
    rc, out = check(''.join(back), 'reuse.def')
    ok(rc != 0 and 'does not come back' in out, 'an app put where a gap was fails: the id does not come back')

    # the release step: a new variable needs a new function in the same release (the loader only counts functions)
    base2 = os.path.join(OUT, 'base_rel.txt')

    def release(def_text, name):
        p = os.path.join(OUT, name)
        with open(p, 'w', encoding='utf-8', newline='\n') as f:
            f.write(def_text)
        with open(BASE, encoding='utf-8') as f:
            was = f.read()
        with open(base2, 'w', encoding='utf-8', newline='\n') as f:
            f.write(was)
        r = subprocess.run([sys.executable, TOOL, '--release', '--def', p, '--baseline', base2],
                           capture_output=True, text=True)
        with open(base2, encoding='utf-8') as f:
            return r.returncode, r.stdout + r.stderr, f.read()

    v = list(ln)
    v.insert(at('var gSystemIdle') + 1, 'var gNewThing 4\n')
    rc, out, _ = release(''.join(v), 'var_only.def')
    ok(rc != 0 and 'adds no function' in out, 'a new variable with no new function is refused at the release step')

    v = list(ln)
    v.insert(at('var gSystemIdle') + 1, 'var gNewThing 4\n')
    v.insert(at('var gAppTickMs'), 'fn ZZZ_NEW_ONE\n')
    rc, out, new = release(''.join(v), 'var_and_fn.def')
    fns = sum(1 for ln in v if ln.startswith('fn '))
    ok(rc == 0 and 'var gNewThing 4 %d' % fns in new,
       'a new variable with a new function: the baseline says when it appeared (%d functions)' % fns)

    # feature tables (plan section 5, phase 2): a member or a byte can be added, never taken away
    def base_check(base_text, name, extra=()):
        os.makedirs(OUT, exist_ok=True)
        p = os.path.join(OUT, name)
        with open(p, 'w', encoding='utf-8', newline='\n') as f:
            f.write(base_text)
        r = subprocess.run([sys.executable, TOOL, '--api-baseline-check', '--def', DEF, '--baseline', p] + list(extra),
                           capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr

    with open(BASE, encoding='utf-8') as f:
        base = f.read()
    row = 'table SYS_FEATURE_INPUT 1 1 4 20 size rev down edges claim release'
    ok(row in base, 'api.baseline records the input feature table')
    rc, out = base_check(base, 'table_ok.baseline')
    ok(rc == 0, 'the table as recorded: passes')
    rc, out = base_check(base, 'table_removed.baseline', ('--tables', ''))
    ok(rc != 0 and 'was removed' in out, 'a build without a table the baseline has fails (the app reads it no more)')
    rc, out = base_check(base.replace(row, 'table SYS_FEATURE_INPUT 1 1 3 19 size rev down edges claim'),
                         'table_grew.baseline')
    ok(rc == 0 and 'new at the end' in out and 'table SYS_FEATURE_INPUT' in out,
       'a table that grew since the baseline passes, and needs a release step')
    rc, out = base_check(base.replace(row, row.replace('down edges', 'edges down')), 'table_order.baseline')
    ok(rc != 0 and 'moved, was renamed' in out, 'a table whose fields changed place fails')
    rc, out = base_check(base.replace(row, 'table SYS_FEATURE_INPUT 1 1 5 20'), 'table_more.baseline')
    ok(rc != 0 and 'can only grow' in out, 'a baseline that promises a member the code has not got fails')
    rc, out = base_check(base.replace(row, 'table SYS_FEATURE_INPUT 1 2 4 20'), 'table_rev.baseline')
    ok(rc != 0 and 'can only grow' in out, 'a revision that went back fails')

    print('FAIL: %d' % fails if fails else 'all ok')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
