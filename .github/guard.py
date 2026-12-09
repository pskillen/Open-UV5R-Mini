#!/usr/bin/env python3
"""Reads changed file names, one a line, and lists those in .github/protected-paths.txt. Exit 1 if there are any.
The Guard workflow runs the copy on the base branch, so a pull request cannot change what it is judged by."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def paths():
    with open(os.path.join(HERE, 'protected-paths.txt'), encoding='utf-8') as f:
        return [ln.strip() for ln in f if ln.strip() and not ln.startswith('#')]


def protected(name, listed):
    return any(name == p or (p[-1] in './' or p == 'src/variant') and name.startswith(p) for p in listed)


if __name__ == '__main__':
    listed = paths()
    hits = sorted({n.strip() for n in sys.stdin if protected(n.strip(), listed)})
    for n in hits:
        print('- ' + n)
    sys.exit(1 if hits else 0)
