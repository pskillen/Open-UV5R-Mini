# Working on the firmware and this wiki

Everything is in one repository:
[github.com/MegaTheLEGEND/Open-UV5R-Mini](https://github.com/MegaTheLEGEND/Open-UV5R-Mini). Read
[AGENTS.md](https://github.com/MegaTheLEGEND/Open-UV5R-Mini/blob/main/AGENTS.md) before changing
anything: it has the rules, the addresses and the checks each kind of change needs.

## Building it

You need Python 3.10 or newer, git, MSYS2 `make` and a host `gcc` for the tests, and for target builds
the [pi32v2-llvm](https://github.com/jvitkauskas/pi32v2-llvm) toolchain plus
[pi32v2-isa](https://github.com/jvitkauskas/pi32v2-isa) cloned next to the repository.

```text
make check                     # host tests
make TOOLCHAIN=<path>/pi32v2-llvm/bin
make ufw TOOLCHAIN=...         # a .ufw, with your own stock file
```

The stock file is not in the repository and is never committed: it is Baofeng's code.
`python tools/setup.py` checks and unpacks your own copy. Features are switched in `features.mk`.
[BUILDING.md](https://github.com/MegaTheLEGEND/Open-UV5R-Mini/blob/main/docs/BUILDING.md) has every step.

## Writing an app

Apps are C files with a small interface; the loader finds them, the menu lists them, and the page can
build and install one without a toolchain on your machine. Start with
[MAKE-APPS.md](https://github.com/MegaTheLEGEND/Open-UV5R-Mini/blob/main/docs/MAKE-APPS.md), then read an
app of [UV-5R-Mini-Apps](https://github.com/MegaTheLEGEND/UV-5R-Mini-Apps).

An app that uses a system function for the first time adds it to the end of its list in
`src/module/modules.def`, and `python tools/mkapi.py` regenerates the interface. Its version goes up in
the same file, and the new version says what changed on the Apps page.

## The documentation

| Document | What it answers |
| --- | --- |
| [ROADMAP](https://github.com/MegaTheLEGEND/Open-UV5R-Mini/blob/main/docs/ROADMAP.md) | What works, what was tried on a radio, what is next |
| [RADIO](https://github.com/MegaTheLEGEND/Open-UV5R-Mini/blob/main/docs/RADIO.md) | The firmware's behaviour, part by part |
| [RE-NOTES](https://github.com/MegaTheLEGEND/Open-UV5R-Mini/blob/main/docs/RE-NOTES.md) | Pins, chips and what the hardware needs |
| [TESTING](https://github.com/MegaTheLEGEND/Open-UV5R-Mini/blob/main/docs/TESTING.md) | Flashing safely, crashes, recovery |
| [BUILDING](https://github.com/MegaTheLEGEND/Open-UV5R-Mini/blob/main/docs/BUILDING.md) | The toolchain to a file on the radio |
| [K5-FEATURES](https://github.com/MegaTheLEGEND/Open-UV5R-Mini/blob/main/docs/K5-FEATURES.md) | The UV-K5 firmwares' features and ours |

## This wiki

The wiki is plain Markdown in `wiki/`, one file per page, built into the site by `web/tools/mkwiki.py`.
It is not the repository's built-in wiki: the pages live in the repository and are published with the
rest of the site.

To add a page:

1. Write `wiki/<name>.md`, starting with a `# Title` line.
2. Add `<name>` to the right group in `wiki/nav.json`.
3. Put pictures in `wiki/img/`. An image line on its own becomes a figure, with its alt text as the caption.
4. Build it and look: `python web/tools/mkwiki.py -o build/wiki`, then open
   `build/wiki/index.html`.

`wiki/README.md` has the Markdown the builder understands: headings, lists, tables, code, links,
`{{KEY}}` for a key cap, and the status badges.

## Sending a change

Small commits, one subject each, on a branch, with a pull request. The message looks like
`area: what changed`. Say what was tested and how: on the PC, in the emulator, or on a radio. Never say a
build works on a radio unless a person tried it on one.
