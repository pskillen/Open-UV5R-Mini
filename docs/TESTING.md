# Flashing a radio, and getting back

**Flashing firmware can leave a radio unusable. You do it at your own risk.** Our firmware runs on one radio (NRF, stock
V0.27 before). No build is known to be safe to flash.

What nobody has tried on a radio yet is listed in [testing.md](../testing.md).

## Before the first time

1. **Know your radio.** Hold **8** while switching on: `5RMINI NRF` (stock V0.27) or `5RMINI NRFB` (stock V0.04). Files for one
   never go on the other. NRFB has run on one radio so far ([issue 1](https://github.com/MegaTheLEGEND/Open-UV5R-Mini/issues/1): it starts, CALIB OK).
2. **Make a full backup.** The radio's calibration and its voice prompts are in no stock file; the radio has the only copy. The
   internal flash is read with the [rescue route](#the-rescue-route), the external one with [tools/jl_extflash](../tools/jl_extflash/README.md).
3. **Be ready to open the case.** The cable update mode is part of the app. If an app crashes before it gets there, only the rescue
   route is left.
4. Charge the battery. Keep the cable in and the battery on until the radio restarts.

## Ways to flash

| Way | For | How |
| --- | --- | --- |
| Web flasher | most people | <https://megathelegend.github.io/Open-UV5R-Mini/flash.html>, Chrome or Edge ([WEB-FLASHER.md](WEB-FLASHER.md)) |
| `tools/uv5r_flasher.py` | your own build, NRF only | [BUILDING.md](BUILDING.md), section 6. Has an emulated radio to practise on |
| Apps page | a radio that already runs our firmware (1.0.3 or newer) | apps and system updates over the cable or Bluetooth ([PATCH-UPDATE.md](PATCH-UPDATE.md)) |
| Rescue route | a radio that doesn't start | below |

The first two use the cable update mode: switch off, hold **PTT-A** and **=**, switch on, let go at `UPDATE...`. Stock and our
firmware enter it the same way. The radio drives the session: it reads the image at 9600 baud, stores the update loader that comes
with it, and hands over to that loader, which erases and writes `0x4000`–`0x7C000` ([UPDATE-MODE.md](UPDATE-MODE.md)).

The stock `.ufw` has no loader (its `ota.bin` is blank), so it can't be flashed as it is. The web page and `make ufw` add the one
from MM9PDY's to-stock patch. Before anything is sent, the container, the CRCs, the loader, the flash area, the stock bytes outside
the app and the update mode in the app are checked.

On a radio (one, NRF, 2026-11-22 and 2026-11-27): our firmware put on and stock put back with the cable, several times each way.
Unplug the rescue wires' ESP32 first: it loads the cable's lines.

## When something goes wrong

| What happened | What to do |
| --- | --- |
| The update stopped part-way | leave the cable in, take the battery out and put it back, switch on with **no keys** (the screen stays dark: the loader waits), flash the same file again. It goes on at 9600 |
| "Failed to open port" | another program has the cable: `radiomon.py serve`, CHIRP, a flasher |
| You want stock back | the web page's *stock* choice, **Stock** in `uv5r_flasher.py`, or Codeplug Studio's *Back to stock* |
| It starts, then crashes | hold PTT-A + `=` at power-on: the update mode comes before the rest of the firmware |
| It doesn't start, and PTT-A + `=` shows nothing | the rescue route |

### Crashes

The watchdog stays on and the main loop clears it, so a hang restarts the radio. The bottom line then says `RESTARTED`, or
`CRASH E1 01E0ABCD` (vector, address) for an exception. After two restarts in a row within 20 s of power-on the next start is a
**SAFE START**: the power-on picture, the beeps' DAC, broadcast FM in the VFO and Bluetooth don't start by themselves.

## The rescue route

The AC695N has a factory programming mode in its mask ROM that needs no app. On this radio it takes an open case: the K-plug
reaches only USB D−, and the battery's USB-C port only charges.

1. Wire the pads `G M P` (ground, D−, D+; [measured](RE-NOTES.md#measured-with-a-multimeter-v16-board-battery-out)) to a USB
   cable straight into the PC, not a hub. Leave `V` unconnected. Unplug the K1 cable.
2. An ESP32 sends the key that starts the mode: [tools/jl_usbkey](../tools/jl_usbkey/README.md).
3. Read or write the flash with kagaimiq's [jl-uboot-tool](https://github.com/kagaimiq/jl-uboot-tool), one sector at a time.
   A full backup step by step: [DUMP.md](DUMP.md).

Done on one radio (2026-11-21): a full read, a test sector written and read back, and all 256 sectors restored from a backup,
equal byte for byte. There is no chip to clip a programmer onto: the flash is inside the AC695N's package.

`make flashimg BACKUP=<your internal backup>` makes a whole-flash image of our build for this route; only the app area differs
from the backup.

## Studio against our programming mode

`node tests/studio_host.mjs [--studio PATH]` runs Codeplug Studio's own UV-5R Mini radio-io code (its stock target,
`radio-io-uv5r-mini`) against `src/app/program.c` built for the PC (`tests/studio_host.c`, with `tests/chirp_host.c`'s fake
external flash). It needs a codeplug-studio checkout with `npm ci` done (default `../codeplug-studio`, or `--studio`),
and skips with a message without one. Studio's TypeScript is bundled with its own esbuild into `build/host`; nothing in
the checkout changes. It takes about 30 s, because Studio's timers are real. It runs on Linux only (the PC build of the programming mode uses
pthreads and file descriptor 3). The 3.2 s case below is timing-based, with about 0.2 s of margin against our 3 s
session, so it can fail on a loaded machine; run it alone or through `jobq`. Checks:

- Read: the handshake with the 5RMINI model check, firmware detection says stock, Studio's image equals the flash
  (channels, DTMF and ANI, and the current slots of the settings and VFO logs).
- Write: an unchanged library erases and changes nothing; an edited and an added channel land in flash with one erase
  for the one changed sector; nothing at or past `0xB000` changes (calibration `0xF000`); a second Read returns what was
  written.
- Re-handshake timing: when a Write follows an idle Review longer than Studio's `sessionIdleMs` (1.5 s), Studio waits
  until its `sessionEndedAfterMs` after the last frame and then redoes the ident. Our session lasts 3 s. The test
  reads both values from Studio's layout and works out the time of the ident (the longer of the hold and
  `sessionEndedAfterMs`). An ident that arrives inside our session is read as the start of a picture block (`P`), gets
  no reply, and Studio gives up after its 8 s ident timeout; no flash is written, and a new connection works afterwards.
  An ident at 3 s or later finds the session over and the Write completes. With `sessionEndedAfterMs` at 3.5 s (Studio
  from PR 2083) every hold, 1.7 s to 4.0 s, completes; with 2.5 s (Studio before it) the holds of 1.7 s and 2.8 s fail
  as described and 3.2 s and 4.0 s complete. Studio's Write stepper reconnects and re-reads when its Review step lasts
  over 1.5 s (`programHoldSafeMs`), so the normal path should not land in that window; the protocol's own re-handshake
  is the backstop that does.

The zones sector `0xC000`-`0xCFFF`: `tests/studio_host.mjs` sets a zone intent on Studio's `Uv5rMiniProtocol`
(`setZoneIntent`) and uploads. Studio sends its table frames, the header at `0xC000` first. Write verify passes, a read
in the same session returns the table (blank past its end), the flash holds the encoded table after the session, a
fresh session reads it back and Studio's zone reader decodes it, a shorter table over it leaves no stale bytes, and
nothing outside `0x0000`-`0xAFFF` and `0xC000`-`0xCFFF` changes. The sector starts with a stale pattern. The same
test then reads the flash with the system's zone reader (`src/store/zones.c`, `tests/studio_zones_host.c`): the zones, names
and members are Studio's, and UP and DOWN step inside a zone. `tests/chirp_host.py` covers the sector with the same
wire protocol: a short table over stale bytes leaves the rest blank, a read before the session ends returns what was
written, a 4 KB table lands, and `W` at `0xB000`, `0xD000`, over the end of the sector, `0xEFC0` and `0xF000` is
refused with the flash unchanged. `tests/fence_host.py` checks the fence itself: the real `fenced()` from
`src/driver/extflash.c` against an independent list of the allowed ranges, including both ends of `0xC000`-`0xCFFF` and
a write that runs past `0xD000`.

Write ACK time of the first write in a new sector (computed, not a test): Studio waits 400 ms for each `W` ACK. The first `W` of a new sector flushes the
dirty one first: erase 4 KB, program 16 pages with read-back, then read the new sector, about 13.4 KB over SPI.
The emulator has no flash busy time, so this is computed. The chip's datasheet (Giantec GT25Q16A, V2.2) gives a
sector erase of 2 ms typical, 7 ms maximum, and a page program of 1 ms typical, 1.5 ms maximum: 18 ms typical and 31 ms
maximum of chip time. The bus time is 13.4 KB at an assumed under 5 us a byte on the SPI hardware (12 MHz) or
under 15 us bit-banged (estimates, not counted from the driver): about 70 ms or 200 ms. The total stays under 250 ms in the worst case, inside the 400 ms. It is not measured
on a radio, and it holds only for a chip with the datasheet's times (an older part with a 300 ms erase would not).
