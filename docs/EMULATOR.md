# Emulator

`emu/` runs an AC695N app on the PC: our own image for tests, and the stock app for tracing what it does to the hardware. It needs a
[pi32v2-isa](https://github.com/jvitkauskas/pi32v2-isa) checkout, whose simulator (MIT-0, models fitted to real hardware) is used as
a library.

Don't confuse it with the emulated radio in `tools/uv5r_flasher.py`, which knows the update protocol and the flash but has no CPU.

| Script | What it does |
| --- | --- |
| `emu/boot_chain.py` | our image: core, patch, system, main loop, with keys, Bluetooth stand-ins, internal and external flash. `--patch`, `--held`, `--ext FILE`. The `tests/*_emu.mjs` tests use it. The `FSK hex [bad]` input line puts a packet at the BK4819's modem: it begins once the app has the modem listening, then a 16-bit word comes every `16 / baud` (baud from `REG_72`) into a receive FIFO of 8 words (the chip's real depth is not confirmed; `EMU_FIFO_WORDS` changes it). A word that finds the FIFO full is lost, the chip's CRC fails, and an empty FIFO reads 0. `RX 1` is a strong signal, `RX 0` none: a packet under `RX 1` shows an app that reads only while the squelch is shut |
| `emu/bt_ours.py` | our Bluetooth start (`--adv --serial`): must reach step 6. There is no radio, so no packets |
| `emu/uv5r_emu.py` | the stock app (or `--app FILE`) from its entry. Prints registers touched, flash pages read, and the LCD to `build/emu-screen.png` |
| `emu/ui_sim.py` | our image with its screen and keypad in a browser (below) |
| `emu/fastcore.py` | the faster core: about 2 million instructions/s. `EMU_CHECK=1` compares each with the model |
| the others | run one routine and record what it writes: FM, clocks, pins, the loader store |

```powershell
python emu/boot_chain.py --isa ../pi32v2-isa --ticks 30
python emu/uv5r_emu.py --isa ../pi32v2-isa --steps 8000000 --watch 1E1D00-1E1D20
```

The whole set of emulator tests takes many minutes: run the slow ones once, side by side.

## Limits

- No BK4819 that receives, no Bluetooth radio, no FM signal.
- No real time: a busy-wait is skipped or counted, so speed and timing prove nothing about a radio.
- The instruction cache is modelled only where it matters: code written to the flash stays stale until `FLASH_DropCache`.
- The stock app boots part way (about 8 million instructions, into its display set-up). Its RTOS is replaced by stand-ins that don't
  switch tasks, so it never shows a screen. That is enough to trace single routines, which is what it is for.

## The screen and keys in a browser

`emu/ui_sim.py` runs `boot_chain.py --serve --lcd` on `build/fw` and serves a page on 127.0.0.1:8765 with the 128x128 screen,
the 20 keys, PTT-A and PTT-B, a switch for a received signal, a line for any serve command (`BATT 540`, `DTMF 123`, bytes for
the cable) and what the radio prints. The computer's keyboard works too: digits, `*`, `#`, the arrows, Enter (MENU), Escape
(EXIT), A, V, L, `=`, and the space bar held for PTT-A.

    python emu/ui_sim.py --isa ../pi32v2-isa --tools <pi32v2-llvm>/bin [--speed 1] [--port 8765] [--calib]

`--lcd` draws the display instead of skipping it, and the serve line `LCD` prints the emulated milliseconds and the screen.
The page holds the emulated clock to the wall clock (`--speed 0`: as fast as it goes). A key is a short press. `--tools`
defaults to `PI32V2_TOOLS`.

## Runtime tests and pin events

`tests/lights_emu.mjs` runs a throw-away LIGHTS app and FKEY through `boot_chain.py --serve --pins`. `--pins` reports
each change of the lamp (PB6), backlight (PB7) and green LED (PB9) as `#pb`, and the P33 red LED (PR0) as `#pr`; the
test reads those events, so it checks the driver writes, not a host table. The display functions are stubbed for speed
except `ST7735S_SetBacklight`: the backlight is a pin, and stubbing it would hide the core's own backlight writes.

    node tests/lights_emu.mjs

It covers the app's flashlight, backlight and both LEDs, FKEY's held LEDs, teardown after EXIT and after the core's
own 5 s backlight timer, and the next key lighting the backlight through the core again.

## How it is built

| Memory | What |
| --- | --- |
| RAM at 0 (256 KB), also at `0x800000` | |
| `0x01E00000` | the flash through the cache: the app area, decrypted, `app.bin` at +0x100 |
| `0x1E0000`–`0x1FFFFF`, `0x100000`–`0x10FFFF` | peripheral registers: read back what was written, unless modelled |
| `0x02000000` | an alias of RAM 0, where stock copies 53 KB of its code at start-up. Not a ROM |
| ROM at `0x110000` | not available: the few routines used are Python stand-ins |

### Stock routines in RAM, and ROM

| Address | Name | How it was identified |
| --- | --- | --- |
| `0x021127A4`–`0x021127F0` | `memcpy`, `memset`, `strcmp`, `strlen`, … (ROM) | JieLi's SDK, `maskrom_stubs.ld`, at ROM base + its address |
| `0x02000058` / `0x020000A0` | `p33_rx(addr)` / `p33_tx(addr, val)` | LCD D/C on PR1 is set this way |
| `0x02000156` / `0x0200084A` | `p33_or` / `p33_and` | `p33_or(0x80, 0x40)` is the watchdog clear |
| `0x020012BE` / `0x020012DA` | `irq_save` / `irq_restore` | round every shared-state update |
| `0x02002824`, `0x0200288E`, `0x020027D6` | semaphore create, post, pend | used on the same objects |
| `0x020028F0` | task queue pend | result compared with 21 in a loop |
| `0x020020BE` | `os_time_dly(ticks)` | small constants in polling loops |
| `0x02002B0E`, `0x02002DB8` | task create, scheduler start | task table at `0x01E64260` |

### Peripherals modelled

| Block | Address | Model |
| --- | --- | --- |
| Timers | `0x1E0400` + 0x10·n | mode, pending bits |
| Hardware lock | `0x101044` | each write of `0xE7` flips bit 0 |
| GPIO | PA `0x1E5000`, PB `0x1E5040`, PC `0x1E5080`, PD `0x1E50C0` | PA3 and PB5 pick the SPI device; keys |
| SPI1 | `0x1E1D00` | byte and DMA transfers |
| ST7735S LCD | SPI1, CS PB5, D/C PR1 | picture to PNG |
| External flash | SPI1, CS PA3 | ID, read, erase, program |
| Internal flash | SPI0 | ID, read, erase, program (`boot_chain.py`) |
