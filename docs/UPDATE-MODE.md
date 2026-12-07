# Update mode in C

The cable update mode (PTT-A + `=` at power-on, `UPDATE...`) is the first stock feature ported to C, because a
radio running an app without it can never be flashed again.

| File | What |
| --- | --- |
| `src/update/update.c`, `src/update/update.h` | The update stage, hardware-independent: frames, rate exchange, container parsing, loader fetch and CRC checks, hand-over record |
| `src/update/update_radio.c` | On the radio: entry check, `UPDATE...` screen, the `UPDATE_Port` (UART, loader store, hand-over) |
| `src/driver/uart.c` | The cable UART at 0x1E2100, polled with DMA receive |
| `tests/update_host.py` | Runs `src/update/update.c` on the PC against the real flasher host |

It is in the **core** ([PATCH-UPDATE](PATCH-UPDATE.md)), linked apart from the rest and out of reach of
patches.

## Status

**Works on one radio at 9600 baud** (NRF, 2026-11-22 and later): stock put on from ours and ours from stock, several times each way, with
`tools/uv5r_flasher.py` and the web flasher. On NRFB it has only been tested on the PC. `python tests/update_host.py` runs `update.c` against
`flash_radio()` from `tools/uv5r_flasher.py`, the code that flashes real radios: the ping, rate, header, records and loader, the hand-over record
(byte for byte stock's), the finished update, a file without a loader refused (0x83), and an image for another stock base refused (0x83, see "The file checks" below). `python tests/uart_host.py` checks the receive path.

Still open:

1. **Slow at 9600, and the loader's faster rates.** 19200 worked each time with the rescue wires' ESP32 unplugged; 115200 once reached 99 %. A resumed update
   goes on at 9600 by itself. The loader sends each read request twice and takes the next answer without checking its address, so the flasher
   answers only the newest request; that fix is not tried on a radio at the higher rates.
2. **Retries.** The time-out flag collects about a third of the replies, a 1 s backstop the rest.
3. **A loader that resets mid-update**: stock's app resumes it at power-on (the record at `0xFDF00`), ours doesn't; update mode again recovers it.
4. **The official Baofeng updater** against our update mode: not tried.

## The file checks

`download()` in `src/update/update.c` checks the file in this order and answers `0x83` at the first one that fails. Nothing is written
before the last one passes.

| Step | Check |
| --- | --- |
| 1 | The container header: CRC and the chip name `AC695N` |
| 2 | The records: `ota.bin` and `flash.bin` are there, and `flash.bin` reaches the app directory block |
| 2 | **The base check**: the image's `app.bin` directory entry (flash.bin `+0x3020`, key `0xB50F ^ 8`) must verify (CRC and name), and its length must equal the installed one, read from flash at `MAP_FLASH + 0x20` |
| 3 | `ota.bin`'s entry is `uart_user.bin`, with a CRC and a length that fit |
| 4, 5 | The loader is read and its CRC checked |
| 6 | The loader is stored and the hand-over record written |

Why the base check. Every image made for one stock base (Open's, MM9PDY's, the to-stock files) keeps that base's `app.bin` length: NRF V0.27
`0x77AC8`, NRFB V0.04 `0x77D1C`, NRFB V0.05 `0x77D4C`. The loader that comes with an image for the other NRFB base takes the file and erases the
app before it notices that the packing does not match (F324). So a V0.04 image on a V0.05 radio, or the reverse, is refused here, before the
loader is read. NRF and NRFB images are refused the same way, before the loader's own refusal (`0x8F`).

- There is no table of lengths: the rule is "the same as installed", so a new base needs no core change. An image that changes `app.bin`'s length on
  purpose is refused until a core that knows is installed.
- When the installed entry does not verify, or the read fails, the check is skipped and the update goes on as in 1.0.22. A radio that runs
  this code has a valid directory, and refusing would leave it with no cable route.
- It reads two 32-byte blocks and keeps no static RAM (about 190 bytes of core flash).
- Tested on the PC only (`tests/update_host.py`, all three radios). A crossed file has not been tried on a radio and must not be.

## The loader store in stock

The store runs inside the closed library, at 0x01E691BE–0x01E693D8:

1. **Choose an address**: `sub_01E42AF2(…)` returns the destination in an out-parameter. It is **not a fixed
   address**. It reads two flash queries through `sub_01E42264` (ioctl 0x40045602, and 103, likely the flash
   size). It also reads the settings-store (VM) bank state at 0x198C0 + 4·{1523, 1526, 1677} and the bank
   selector at 0x198C0 + 6713. Areas are aligned to 128 KB (`& 0xFFFE0000`), and sizes are rounded to the
   flash's erase unit (`sub_01E42970`). When there isn't room, it **moves settings data in 512-byte chunks**
   (`sub_01E425EC` read, `sub_01E425DE` write) to make space. Result codes: 0xFE / 0xFF for no room
   (reported as 0x81 / 0x82).
2. **Erase and write**: `sub_01E429AE(addr, len)` erases (4 KB sectors, or 256-byte pages for short tails, via
   `sub_01E423A2(3, addr)`). The loader then goes in 512-byte chunks through `sub_01E425DE(addr, buf, len)`.
3. **Verify**: it reads everything back (`sub_01E425EC`) through the hardware CRC unit at 0x1E3500 and compares
   with the entry's data CRC. A mismatch gives result 0x83.
4. **Report**: the state callback runs with status 2 and `{loader_saddr = address − 32, priv, write_hdl =
   0x01E696C4}`. So `ota_addr` points at the 32-byte entry header, with the loader right after it. The app keeps
   these at 0x198C0 + 572 (`sub_01E43692`) and puts `ota_addr` in the record at +72.

Flash driver functions used: read `sub_01E421F6(buf, addr, len)`, write `sub_01E4256C`, erase command
`sub_01E423A2(cmd, addr)`, ioctl `sub_01E42264(cmd, arg)`.

So the address depends on the radio's current settings layout, in the VM area (0x94000–0xFE000 on NRF). `UPDATE_StoreLoader` writes the same
bytes at the same addresses: the rule was learnt by running `sub_01E42AF2` in the emulator (`emu/loader_store.py`).

## Our flash driver and hand-over

`src/driver/flash.c` reads, erases (4 KB), programs and reads back with code in RAM, and refuses what is outside its windows. The internal flash is a Puya
P25Q80 (ID `856014`, 1 MB) on SPI0, chip select **PA13**. What stock's RAM code does (flash `0x01E6AAAC`, run at `0x02000000`), for reference:

| Step | Stock | What it does |
| --- | --- | --- |
| Lock | `0x020001A0` / `0x02000474` | interrupts off, then calls `0x021127D4` / `0x021127D8` with 1 (a real ROM above the RAM alias; probably pauses and resumes the flash controller's own use of the bus). To work out |
| Leave continuous read | `0x020004C8` | if the SFC (`0x1F0200`, bits 8–11) is in mode 6 or 7, send `FF FF` with CS low |
| CS | `0x020001CA` | GPIO: PD3 (`0x1E50C0` bit 3) or PA13 (`0x1E5000` bit 13), chosen by a flag at `0x198C0 + 1401` |
| Byte out | `0x02000226` | SPI0 `0x1E1C00`: CON \|= 0x8, CON &= ~0x1000, BUF (+8) = byte, wait CON bit 15, CON \|= 0x4000, CON &= ~0x8 |
| Byte in | `0x020002BE` | CON \|= 0x8 \| 0x1000, BUF = 0xFF, wait, read BUF |
| Write enable | `0x020005BE` | CS, `06`, CS off |
| Erase | `0x020006BC(cmd, addr)` | cmd 200 = 4 KB (`0x20`), 201 = 64 KB (`0xD8`), 204 = page (`0x81`); WREN, cmd + 24-bit address |
| Program | `0x02000772(buf, addr, len, dma)` | WREN, `0x02` + address + bytes |
| Cache | `0x020005D2` | drops the instruction-cache lines for the range (tags at `0xFC000`, 128 sets of 4) |
| Wait | `0x0200068E` | `05` until bit 0 clears |
| Back to continuous read | `0x02000512` | when it was left above |
| Hand-over | `0x020011E6` | stacks at `0x10C20`, three clean-up calls, all registers 0, `rti` to `0x110000` (the boot ROM) |

The boot ROM's lock and unlock (about 10 KB at `0x110000`, jump table at `0x1127C0`) switch the pins between the flash controller and SPI0:

| Entry | Goes to | Does |
| --- | --- | --- |
| `0x1127D4` lock(1) | `0x112250` | wait `0x101000` bit 5 set, wait SFC CON bit 31 clear, SFC CON &= ~1, **SPI0 CON \|= 1** |
| `0x1127D8` unlock(1) | `0x11227C` | SPI0 CON &= ~1, SFC CON \|= 1 |

One-line reads need SPI0 CON bit 3 set. The hand-over is ours too, with the watchdog off first (else the chip resets back into the app):

| Step | Ours | Stock it follows |
| --- | --- | --- |
| Interrupts off, `0x10F1A8` = 6 | `port_handover` | `0x020012BE` |
| Record to `0x2FF88`, RAM protection opened | `port_handover` | as before |
| P33 register `0x32` = 8 if `0x1E511C` bit 5, else 4 | `port_handover` | `0x0200083A` |
| Stacks `0x10C20`/`0x11020`; `0x100300` bit 0 off; `0x1E0008` bits 8–10 = 3; flash controller off; `0x1E000C` \|= 3, wait, &= ~0x1C0; `0x1E0040` bit 0 off; `0x1E0008` = 0; registers 0; `rti` to `0x110000` | `src/update/handover.S` (RAM) | `0x020011E6` with `0x02000F18`, `0x02000F00`, `0x02000AF0` and the boot ROM's lock(0) |

### The cable UART

- The receive count `HRXCNT` is valid only after CON0 bit 7 (`RDC`) is written: write bit 7, then bit 10, then read it. OTCNT is reloaded at every re-arm.
- A burst ends on the time-out flag (bit 11) or a full buffer (bit 14). The backstop waits for a quiet line: re-arming in the middle of a burst lost bytes.
- Our own echo and leading `FF` noise are dropped, nothing else: the host answers at once.
- After a bad CRC the parser moves on one byte, so a false `AA 55` can't swallow a real frame.
- The UART's clock is 48 MHz without any clock set-up of ours. `python tools/uart_ping.py --port COM4` pings and writes nothing.
- With the K1 cable in, the ROM rescue mode doesn't start (the plug's sleeve sits on D− through about 100 Ω): unplug it.

## How the stock app does it (v0.27)

**Entry** (`sub_01E492C0`): if PC2 (the `=` column) and PA4 (PTT-A) both read low at power-on:
1. draw `UPDATE...` (`sub_01E4917A`);
2. set up the UART at 9600 baud with DMA receive;
3. start the `uart_update` task (0x01E435DC).

**UART at 0x1E2100**:

| Offset | Register |
| --- | --- |
| +0 | CON0 (bit 15 TX done, 14 RX full, 11 time-out; write 13/12/10 to clear) |
| +4 | CON1 |
| +8 | BAUD = 48 MHz / baud / 4 − 1 |
| +16 | RX time-out |
| +20 / +24 | TX DMA address / count |
| +28 / +32 / +36 | RX DMA start / end / length (0x220) |
| +40 | bytes received |

The pins come from the table at 0x01E65538: `{0x3E, 0x3D, …}`.

**Protocol**: as JieLi's SDK `uart_update.c`, with the frames Codeplug Studio documents.
- Ping: host sends cmd 6; the app answers with an empty cmd 1.
- Rate: host sends cmd 1 {baud}. A different rate is set and echoed. The current rate starts the loader download.
- Reads: the app sends cmd 2 {offset, length}; the host answers with cmd 2 {offset, length, bytes}.

**Loader download** (closed library): reads the `.ufw` header and records, then `ota.bin`, then the
`uart_user.bin` entry:

| Offset | Field |
| --- | --- |
| +0 | entry CRC (bytes 2..31) |
| +2 | data CRC |
| +4 | offset |
| +8 | length |
| +12 | attribute 0x41 |
| +16 | name |

The loader is packed. Its own header gives an unpacked size of 18,112 and 0x9000, likely a load address.

**Hand-over** (`sub_01E42EE4`, `update_mode_api_v2`): build a 112-byte `UPDATA_PARM`:

| Offset | Field |
| --- | --- |
| +0 | CRC16 of bytes 2..79 |
| +2 | type 0x5A04 (UART) |
| +4 | result 0x5A01 (ready) |
| +6 | magic 0x5441 |
| +40 | pin 61 (USB D+, the UART's RX) |
| +44 | pin 62 (USB D−, the UART's TX) |
| +48 | baud |
| +52 | time-out 0 |
| +72 | `ota_addr` |

Copy it to RAM **0x2FF88**, close the interrupts and reset (`sub_01E435BA`, ending in ROM 0x020011E6). The
bootloader finds the record and starts the loader, which says hello at 9600 and takes over ([TESTING.md](TESTING.md)).
