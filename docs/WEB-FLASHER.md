# Web builder and flasher

A web page that builds the firmware in your browser with the `features.mk` switches you pick, puts it into your own
stock file, checks it, and flashes it over the K1 cable with Web Serial. Nothing is uploaded: the compiler runs in
the page. **No build is known to be safe to flash** (read [TESTING.md](TESTING.md) first).

## Use it

1. Open the page (`flash.html` on the site; the front page, `index.html`, is the about page) in **Chrome or Edge** on a desktop computer (other browsers can build but not flash).
2. **Your radio**: hold `8` while switching on. Pick the kind it shows, `5RMINI NRF` (stock V0.27) or
   `5RMINI NRFB` (stock V0.04). NRFB has run on one radio so far and asks for one more tick. Picking the other kind
   throws away the files, the build and the ticks; a file of one kind is refused for the other (stock file, patch,
   loader, settings address and the update mode's marker are each checked: `KINDS` in `web/lib/ufw.js`).
3. The page downloads the two outside files into your browser by itself: that kind's stock file from its MEGA link
   (decrypted in the page with the link's key) and MM9PDY's to-stock patch (it adds the update loader the stock
   file lacks) from the site's own unmodified copy, else from his GitHub repo at a pinned commit. Each must match its pinned SHA-256. If a download
   fails, load your own copies (see [BUILDING.md](BUILDING.md) section 2).
4. **Version, apps and features**: pick a release, a branch's newest commit or a recent commit, or type any commit hash,
   branch or tag. The feature list is that version's own `features.mk` (a switch you set keeps its setting in
   every version that has it). The page shows the same `git checkout` and `make` commands for a PC build.
   The apps (`ENABLE_APP_*`) are cards to pick from; picking a Bluetooth app switches Bluetooth on. A version
   without app modules (before 2026-11-28, so release 1.0.1 too) can't change its apps after flashing, and one from
   before `make nrfb` is not offered for NRFB (the page then goes to the newest commit).
   SUB-GHZ and APRS start **off** on the page and are marked experimental, whatever `features.mk` says
   (`EXPERIMENTAL` in `web/app.js`); tick them to build them in. Bluetooth follows `features.mk`: `ENABLE_BT_LE` and
   `ENABLE_BT_PAIRED_ONLY` are on.
5. **Build**. The first time it downloads the compiler (about 21 MB, kept by the browser); a build takes a few
   seconds. Then the page combines it with your files and shows every check (the same as
   `tools/ufwcheck.py` and `tools/uv5r_flasher.py`). You can download `firmware.bin` or the `.ufw`.
6. **Flash**: tick that you've read the risks, and that you can open
   the case and recover the radio with the ROM rescue mode; press Flash, pick the cable's port, then switch the radio on with **PTT-A** + `=` held. If an update
   stops part-way: switch the radio off and on with no keys and press Flash again; the loader carries on.

## What the site holds, and what it doesn't

| On the site | Licence |
| --- | --- |
| The page (`web/`), and the firmware sources (Makefile, `*.mk`, `src/`) of every tag, every branch's newest commit and the 40 newest commits that changed the build (`versions/`) | ours |
| `llvm.wasm.gz`: pi32v2-llvm's clang, ld.lld and llvm-objcopy as one WebAssembly program, the compiler's C headers and compiler-rt's builtins. Older compilers kept for rebuilding old radios sit in `toolchain/<id>/` (the same files; `--toolchain-keep`) | Apache-2.0 with LLVM Exceptions |
| The apps of the newest commit and of each release that has app modules, built from those sources (`market/`) | ours |
| MM9PDY's to-stock patches (NRF 1.1.0, NRFB 1.0.0), unmodified, with his `LICENSE.md` (`web/vendor/mm9pdy/`) | his release-patch terms: redistribute unmodified with the notice |
| JieLi's `cpu.a`, `media.a`, `btctrler.a` with their `LICENSE` | Apache-2.0 ([THIRD-PARTY.md](THIRD-PARTY.md)) |

Never on the site: the stock `.ufw` or anything made from it. Each visitor's browser fetches
those from the links the README already gives (`web/lib/fetchstock.js`) and builds the flashable `.ufw` itself, the
way `make ufw` does.

The page keeps the rules of the Python tools: the stock file must be exactly the picked kind's; the app must carry
an update mode (the `mkufw.py` guard); before flashing, the container, CRCs, pinned loader, flash area, stock bytes
outside the app window and the update mode are checked (`check_image`), and the radio is only sent bytes of that
image that it asked for. Transmit is limited by the firmware itself (TX LOCK = HAM by default).

## How it works

| Part | File |
| --- | --- |
| Versions: the site's list, or any other commit fetched from GitHub (API for the file list, raw.githubusercontent.com for the files) | `web/lib/versions.js` |
| `features.mk` → the switches and their help | `web/lib/features.js` (as `parse_features` in `mksite.py`) |
| The version's own Makefile → the commands `make -n` would print; the page runs the clang, ld.lld and llvm-objcopy ones | `web/lib/make.js` (a GNU make reader: variables, conditionals, includes, pattern rules, functions), `web/lib/plan.js` |
| WASI runtime with an in-memory file system | `web/lib/wasi.js` |
| One compile or the link; a pool of Web Workers | `web/lib/buildcore.js`, `build-worker.js`, `build.js` |
| Fetching the stock file (MEGA's API, AES-CTR with the link's key) and the patch (raw.githubusercontent.com), both SHA-256 pinned | `web/lib/fetchstock.js` |
| `.ufw` tools: patch, mkufw with its guard, ufwcheck, image checks | `web/lib/ufw.js` (port of `tools/ufwpatch.py`, `mkufw.py`, `ufwcheck.py`, `uv5r_flasher.py`) |
| The cable update session over Web Serial | `web/lib/flasher.js` (port of `flash_radio` in `tools/uv5r_flasher.py`) |
| The toolchain as WebAssembly | `web/toolchain/build-wasm.sh`: pi32v2-llvm cross-built with wasi-sdk, with YoWASP's WASI patch and our small fix-ups (`*-fixups.pl`); about an hour on 24 cores |
| The Apps page: every app, with or without a radio | `web/apps.js`, `lib/appinfo.js` (names, pictures, texts), `lib/market.js` |
| The ready-built apps | `web/tools/mkmarket.mjs` (Node, the same toolchain: `nodebuild.mjs`) → `market/index.json`, `market/<sha>/<id>.bin` |
| The site | `python web/tools/mksite.py` → `build/site/` (needs node for the apps; `--no-market` without) |
| Publishing | `.github/workflows/pages.yml`: on every push to `main`, every tag, or by hand; needs Settings → Pages → Source = GitHub Actions once. The first run builds `llvm.wasm` (about two hours), later runs take it from the cache |
| Releases | `.github/workflows/release.yml`: push a tag `v*`; makes a draft release with `firmware.bin` for four switch sets and SHA-256 sums (no `.ufw`); what is new comes from `.github/release-notes/<tag>.md` |

## Make and check it on the PC

```sh
sh web/toolchain/build-wasm.sh ~/wasm                      # WSL or Linux, once per LLVM version
python web/tools/mksite.py --toolchain-wasm <~/wasm/out> --llvm-release <unpacked pi32v2-llvm linux release>
python -m http.server 8770 -d build/site                   # then open http://127.0.0.1:8770
```

| Test | Checks |
| --- | --- |
| `python tests/web_make_host.py` | at every commit that changed the Makefile or `features.mk`: make.js's commands equal `make -n -B`'s for 4 switch sets, and features.js reads `features.mk` as `mksite.py` does |
| `python tests/web_build_host.py --toolchain build/llvm-release/bin --wsl [--commit SHA ...]` | `firmware.bin` built with `llvm.wasm` (in Node) is byte for byte the native build of that commit (a `git archive`), 3 switch sets, and NRFB |
| `python tests/web_ufw_host.py` | the JS `.ufw` equals `tools/mkufw.py`'s byte for byte, passes `tools/ufwcheck.py`, for both kinds; the other kind's stock file, patch, app and whole `.ufw`, and an app without update mode, are refused (`make` and `make nrfb` first) |
| `python tests/web_flasher_host.py` | the JS flasher against the emulated radio of `tools/uv5r_flasher.py`: a whole update, and a power cut at 50 % then resumed |

**On a radio (Sean, 2026-11-27):** the page flashed one NRF radio from stock to our firmware over the K1
cable (Chrome, Web Serial). One radio, one update: that says the page's update session works, not that any build
is safe. "Failed to open port" means another program has the cable's COM port open (`tools/radiomon.py serve`,
CHIRP, `uv5r_flasher.py`): close it first.

## Limits

- NRFB: builds and passes the checks on the PC; flashed from this page onto one radio by a user, which starts with its calibration OK ([issue 1](https://github.com/MegaTheLEGEND/Open-UV5R-Mini/issues/1), 2026-12-03). The emulated radio of `web_flasher_host.py` is NRF.
- The toolchain version is the one `llvm.wasm` was built from (`LLVM_TAG` in `build-wasm.sh`, now
  pi32v2-23.1.6-2); the native release you build with may differ.
- Every build name carries the compiler's id and the settings it was built with: `v1.0.21-web-4f2a9c1d-c5a01` (the
  first 8 hex of `llvm.wasm`'s SHA-256, in `versions/index.json` as `toolchain`; then one bit per switch in
  `features.mk` order and two for `REGION`, the value the build was given or its default, as hex, `web/lib/cfg.js`). The same compiler and switches always make the
  same bytes from the same sources, so the page can rebuild the image a radio runs and patch it, in any browser.
  Another compiler changes the name, and the checksum with it: a radio built by one the site no longer publishes
  cannot be rebuilt, and the page says which id it is missing instead of building the wrong thing.
  `mksite.py --toolchain-keep <dir>` publishes an older one (`toolchain/<id>/`), so radios it built stay patchable.
- Every version is built with the site's toolchain and JieLi libraries, not the ones that commit was made with.
- The page reads the Makefile itself and runs no shell: `$(shell ...)` is empty (FW_BUILD is set on the command
  line), and recipes other than clang, ld.lld and llvm-objcopy are skipped. A Makefile that needs more (a generator
  step, say) makes `tests/web_make_host.py` fail.
- A commit fetched from GitHub uses two API requests; GitHub allows 60 an hour for each visitor without a login.

## More than a build (2026-11-28)

- **What to flash** (step 4): the page's build, **your own file** (a `.ufw`, or a `firmware.bin` that the page puts
  into your stock file), or **stock** V0.27 (your stock file with the update loader added, to go back to Baofeng's).
  Each gets the same checks against your stock file, so a file of the other kind or a changed stock area is refused.
- **Power-on picture** (step 5): any picture, cropped to 128 × 128, sent over the cable to a radio running our firmware
  (normal mode, 115200, the programming link: our own `P`/`Q` commands next to CHIRP's). Read it back first to keep
  a copy; "No picture" removes it.
- **Phones** (under 44rem wide): the page links are a bar at the bottom, the feature list starts folded, the remote's
  screen and keys fit one view. Flashing needs a computer; Apps and Remote work over Bluetooth in Chrome on Android.
- **As an app on a phone** (`app.webmanifest`, `sw.js`, `lib/pwa.js`): the page offers to install itself (Android's own question; on
  iPhones a line about Add to Home Screen). Installed it opens on the remote control, without the page's header. `sw.js` takes pages from the network
  first and keeps the last ones for when there is none; what builds firmware is never kept. Limits: no Web Bluetooth in Safari, so
  an iPhone can't reach the radio; a reload needs one tap on Connect where the browser forgets its devices (Chrome's default); Android may
  stop an app that has been in the background for long, and it connects again when it is opened.
- **Remote control** (`remote.html#remote`): the radio's screen and its keys, over the cable (Web Serial) or Bluetooth (Web Bluetooth, BLUETOOTH on in the
  radio's menu). A link that drops is looked for until it is back. The radio sends what changed on its screen by itself (`!pic s`,
  `src/app/monitor.c` `MON_Pump`), a bit each tick without waiting for the link, so it keeps working at full speed; an
  older build is asked the whole time instead (`!pic`).
- **Make an app** (`remote.html#make`, `make.js`, `lib/userapp.js`): an editor, the compiler, and the app put into the connected
  radio ([MAKE-APPS.md](MAKE-APPS.md)). Kept in the browser (`localStorage`); nothing is uploaded.
- **Our apps that aren't in a build** (`lib/ours.js`): from [UV-5R-Mini-Apps](https://github.com/MegaTheLEGEND/UV-5R-Mini-Apps), in the same list as the others. The site has a copy
  (`apps/`, made by `mksite.py --apps`; the Pages run is repeated daily) and each one built (`market/<sha>/x-*.bin`, `mkmarket.mjs`); what the
  repository has newer is read from GitHub at most once in ten minutes and built on the page. They go into the external flash.
- **Apps from other people** (on the Apps page, `sources.js`, `lib/repos.js`, `lib/ownbuild.js`): apps in a GitHub repository whose link
  was pasted, built on the page like one's own. The browser asks GitHub for the list and the files, nothing else goes there.
- **The CPS, in Tools** (`remote.html#tools`, `cps.js`, `lib/cps.js`): channels, zones, the setting bytes, DTMF and ANI,
  the VFOs and files. It uses the page's one connection at the top: for a read or a write it borrows the cable's raw bytes
  (115200, the protocol of `src/app/program.c`) and gives them back after, and until then nothing else sends: the
  remote's polling, the settings rows, the keys, the apps' buttons and Listen are held off. Bluetooth cannot carry the
  protocol yet, so the page says to use the cable; files and editing work without a connection. The channel table shows
  only the rows in view and scrolls in its own box, with the editor beside it on a wide screen and over the page on a
  phone. It writes
  only the five areas that hold them (channels `0x0000`-`0x7CFF`, VFO `0x8000`, settings `0x9000`, DTMF
  `0xA000`-`0xA1BF`, zones `0xC000`-`0xCFFF`), only 64-byte blocks that differ from a read taken just before, after
  showing what will change and asking, and it reads each written block back. The zone table goes as a whole and last,
  because a write at its first block empties the sector (`src/app/program.c`); a radio with older firmware refuses it and
  the page says to update the system. Nothing else above `0xA1BF`: calibration is at `0xF000`. CHIRP's generic CSV and
  the page's own backup file (the areas, base64) go both ways. `tests/cps_host.mjs` (in `make check`) runs the data and
  the protocol against a fake cable. Not tried on a radio yet.
- **Tools** (`remote.html#tools`, `tools.js`, `lib/settings.js`): the radio's settings and its power-on picture, by cable or
  Bluetooth. The radio lists its own settings (`!set`, `src/app/remset.h`): the page is built from that list, so it has
  what the build and the installed apps have, and a new menu row shows up with no change here. The texts under the
  names are in `tools.js` (`HELP`); a row without one just shows its name.
- **Apps** (`remote.html#apps`, `apps.js`, `lib/updater.js`, `lib/patch.js`): all apps, also without a radio; with one,
  which are installed, which have an update, and how much room is left. Installs, updates and deletes are collected
  and sent together: one MENU press on the radio, one restart ([PATCH-UPDATE](PATCH-UPDATE.md)). Apps come ready-built
  from the site; an app counts as "update" when its CRC differs. The system is built in the browser, with the switches of the radio's own system if this browser built that one
  (`lib/buildcache.js`). On connecting to an older build it makes the radio show UPDATE AVAILABLE. By cable the page
  reconnects after the restart. Tested on the PC:
  `tests/updater_host.py` (with node), and in Edge's engine against a made-up radio.

Used on Sean's radio: the Apps page and the remote control over the cable, the page's updater over Bluetooth from a PC. Not yet: stock or your own file,
the power-on picture, Tools, Make an app, and anything from a phone.
