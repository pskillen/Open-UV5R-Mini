# Features to port from the UV-K5 / UV-K1 custom firmware

Every feature of F4HWN's **Fusion** firmware for the UV-K1 and UV-K5 V3
([armel/uv-k1-k5v3-firmware-custom](https://github.com/armel/uv-k1-k5v3-firmware-custom), read 2026-11-24; built on
egzumer's, OneOfEleven's, fagci's and DualTachyon's work), and where this project stands on each.

**Why it ports well:** those radios use the same RF chip, the BK4819. Most radio features are BK4819 register work,
which carries over. What doesn't carry over directly:

| Them | Us | What it means for a port |
| --- | --- | --- |
| PY32F071 (ARM) | AC695N (pi32v2) | rewrite the MCU parts; the C logic ports |
| 128×64 mono LCD | 128×128 colour ST7735S | screens are redrawn, not copied |
| 2 MB external flash | 2 MB external flash (GT25Q16A) | same room; layouts differ |
| USB-C serial | cable UART on the USB pins | UV Studio links need our own protocol |
| no Bluetooth, no FM chip | built-in Bluetooth and FM receiver | ours can do more here |

**Licence:** Apache-2.0, like the code we already learn from. Code copied in keeps its headers and NOTICE and gets
a row in [THIRD-PARTY.md](THIRD-PARTY.md); code rewritten from reading it needs none.

**Status:** **have** = in our firmware; **partial** = some of it; **todo** = not started; **n/a** = not for
this radio (reason given). ROADMAP rows in brackets.

## Radio and signal handling

| # | Feature | Status | Notes |
| --- | --- | --- | --- |
| 1.1 | Output power levels: Low 1-5 (20 mW to 1 W), Mid, High, User (`SetPwr`) | partial | Low and High from the radio's calibration [3.2]; more levels need the PA bias table extended |
| 1.2 | S-meter calibrated to IARU Region 1 (S0 to S9+), Classic and Tiny styles | partial | we draw an RSSI bar [3.4]; calibration to S-units todo |
| 1.3 | Narrow FM bandwidth: 12.5 or 6.25 kHz (`SetNFM`) | partial | wide and narrow (12.5) only |
| 1.4 | Per-channel TX lock | partial | we have RX ONLY channels; a per-channel lock flag todo |
| 1.5 | RX audio volume in software (`SetVol`) | have | VOLUME menu item (BK4819 AF gain) |
| 1.6 | RX audio profiles for FM and AM (`SetRxA`), noise gate (`SetRxG`) | todo | BK4819 AF filter and compander registers |
| 1.7 | Regional frequency lock: amateur, PMR446, FRS, GMRS, MURS | partial | TX LOCK has HAM, GMRS, PMR446, UHF CB by region [3.7]; FRS and MURS todo |
| 1.8 | Battery profiles 1600 / 2200 / 3500 mAh, voltage calibration from the menu | partial | battery bars from the stock calibration; profiles and percentage todo |
| 1.9 | SSB demodulation (USB/LSB) | partial | MODULATION → USB, receive only, as egzumer's: the chip has no sideband filter, so it is both sidebands, and LSB stations are heard with it too; PC-tested only |
| 1.10 | AM fix (gain control for AM) | have | MENU → SYSTEM → AM FIX, on by default, after OneOfEleven's; PC-tested only |
| 1.11 | More squelch sensitivity, better squelch and S-meter behaviour | partial | the stock thresholds today [3.4] |
| 1.12 | More frequency steps | partial | 2.5 to 100 kHz, and in USB a 25th of that (0.1 to 4 kHz); 8.33 kHz airband todo |
| 1.13 | Monitor (squelch open while held) | have | `=` held by default (MENU → SYSTEM → BUTTON MAP → = HOLD); on a press it stays open until pressed again; PC-tested only |
| 1.14 | 1750 Hz tone burst | have | `=` held while transmitting; PC-tested only |
| 1.15 | DTMF calling, scrambler | partial | DTMF send and decode, PTT-ID have; scrambler todo (Fusion turns both off) |

## Watching and scanning

| # | Feature | Status | Notes |
| --- | --- | --- | --- |
| 2.1 | Full Watch: VFO A, VFO B and two priority channels (`RxMode`) | partial | dual watch A/B, works on a radio [3.8]; priority channels todo |
| 2.2 | Respond on the channel that opened, or always TX on the main VFO | todo | |
| 2.3 | 24 named scan lists + ALL + MIX, chosen while scanning (`00`-`25`) | partial | one scan flag per channel (stock); lists need room in our channel bytes. Zones (ROADMAP 5.6) are the other route: each of up to 24 zones has its own scan set in the table Codeplug Studio writes, and the channel scan follows the side's zone (`src/app/zones.c`; the ZONES app in UV-5R-Mini-Apps picks a zone; PC- and emulator-checked only) |
| 2.4 | Long-press MENU while scanning excludes the channel; up to 64 frequency exclusions | have | scan stopped on a signal: `0` skips it (any channel, 16 frequencies), `1` takes all back; until power-off. PC-checked only |
| 2.5 | Fast scan, about 150 frequencies per second | have | `ENABLE_FAST_SCAN`: about 4 ms a step until a level is heard; PC-checked only |
| 2.6 | Scan display: progress, RSSI, CTCSS/DCS heard | partial | SCAN icon and frequency; the rest todo |
| 2.7 | Scan resume modes (`SetScn`, `ScnRev`) | have | TIME, CARRIER, SEARCH (stock setting) |
| 2.8 | Scan state restored at start-up | todo | |
| 2.9 | EXIT stops a scan and goes back to where it started; MENU keeps the last find | have | any key but EXIT and UP/DOWN keeps the find; PC-tested only |
| 2.10 | CTCSS/DCS scan from the tone menu item | have | MENU → TONE SCAN |
| 2.11 | Scan-list toggle and assign shortcuts (long `*`, long `5`) | todo | |

## Spectrum analyser (fagci)

| # | Feature | Status | Notes |
| --- | --- | --- | --- |
| 3.1 | Spectrum view (F+5) with channel names, freeze, persistent settings | partial | MENU → APPS → SPECTRUM: 64 steps round the VFO, listens, tunes to the peak, PTT transmits on its centre; on a radio. Channel names and saved settings todo |
| 3.2 | Restore the spectrum at start-up | todo | |

## Screen and controls

| # | Feature | Status | Notes |
| --- | --- | --- | --- |
| 4.1 | Display modes: MAIN ONLY, DUAL, FULL, CROSS | partial | we always show both sides |
| 4.2 | RX activity on the active VFO, last-RX indication, RX and TX timers (`SetTmr`) | partial | RX/TX icons, "TX 0:42" / "RX 0:05" on the bottom line, how long ago each side was last heard |
| 4.3 | RX LED blink option | todo | |
| 4.4 | Squelch, step, CTCSS/DCS shown on the VFO screen | have | squelch on the status bar, tones as tags |
| 4.5 | Channel name + frequency display | have | name large, number and frequency small (2026-11-24) |
| 4.6 | Channel name editing in the menu | have | MENU → CHANNEL → CH NAME, typed with keypad letters (F numbers; one typing service for every text field, docs/RADIO.md "Typing text"); PC-tested only |
| 4.7 | Better frequency and channel entry | partial | 6 digits, 3-digit channel |
| 4.8 | Battery percentage or voltage on the status bar | have | MENU → BATTERY: ICON, PERCENT, VOLTS; percent from the radio's calibrated battery thresholds, so it agrees with the bars (a two-cell pack: 6.1 V empty, 8.0 V full) |
| 4.9 | Mic level bar while transmitting; audio level display | todo | the mic ADC is read for VOX already |
| 4.10 | Backlight: longer times, dimming, smooth fade, quick min/max (F+8, F+9) | partial | stock 5-20 s or always; dimming needs a PWM pin, unknown |
| 4.11 | Contrast and inverted display (`SetCtr`, `SetInv`) | n/a / todo | contrast is for mono LCDs; inverted colours could be a theme |
| 4.12 | Power-on message and start-up logo (`PonMsg`) | have | the picture in the external flash, changed from the web page [4.8] |
| 4.13 | System info pages: version, battery, flash and RAM use, QR codes | have | ABOUT, SYSTEM INFO, TASK MANAGER (memory, flash, what runs) |
| 4.14 | Menu index shown while editing | have | NN/MM in the corner |
| 4.15 | Reordered, renamed menu entries | have | sections CHANNEL, SCAN, TRANSMIT, APPS, BLUETOOTH, SYSTEM, numbered on across them; a typed number jumps to its item |
| 4.16 | Navigation layout per radio model (`SetNav`) | n/a | one keypad here |
| 4.17 | Key lock: keys only, or keys and PTT (`SetLck`) | have | # held locks keys; MENU → SYSTEM → LOCK PTT makes the lock hold PTT too; PC-checked only |
| 4.18 | F-key layer and long-press actions, assignable short/long actions per key | have | `#` is F (tap), held 1 s locks; digits and `*` held, or F then the key; BUTTON MAP sets `=` pressed, pressed twice and held, the flashlight key, A/B, V/M and MENU held: any action or app [4.3] |
| 4.19 | F+UP / F+DOWN squelch, saved; F+F1 / F+F2 step | partial | F then UP/DOWN: squelch; also SQUELCH + and SQUELCH - as `=` key actions; F then 1 (or 1 held): next step; PC-checked only |
| 4.20 | Quick actions: RX mode, main VFO only, wide/narrow, 1750, mute, audio profile, max power, offset removal | partial | `*` toggles wide/narrow; F A/B reverse, F V/M channel to VFO; the rest todo |
| 4.21 | Long-press EXIT restores the full VFO state | todo | |
| 4.22 | PTT modes: Classic or OnePush (`SetPTT`) | todo | |
| 4.23 | Time-out and end-of-transmission alerts: sound, visual, both (`SetTOT`, `SetEOT`) | partial | the last 10 s before the TX time-out: "TX ENDS IN 9S" and the red LED blinking (no beep: it would go on the air); EOT alert todo; PC-checked only |
| 4.24 | Auto deep-sleep after a time (`SetOff`) | have | MENU → SYSTEM → SLEEP, as F4HWN's: screen off, BK4819 asleep 3 s / listening 200 ms, wakes on a signal, key or PTT; PC-checked only (ROADMAP 4.9) |
| 4.25 | Audio scope during RX and TX | todo | |
| 4.26 | Clock on the screen | todo | ours, not Fusion's: ROADMAP 4.7 |

## Memory, configuration and firmware

| # | Feature | Status | Notes |
| --- | --- | --- | --- |
| 5.1 | Multiconfig: banks of channels and settings, switched with `SetCfg` | todo | external flash has room; must not break stock's layout [5.1, 5.2] |
| 5.2 | Multiboot: firmware slots in external flash, restored at power-on | n/a | updates go into the running radio instead ([PATCH-UPDATE](PATCH-UPDATE.md)) |
| 5.3 | Overlay apps run from external flash in a RAM overlay | have | apps in the external flash, copied into a slot of the main flash and run from there ([PATCH-UPDATE](PATCH-UPDATE.md)) |
| 5.4 | RF Log: RX/TX history (frequency, channel, length, S-meter, battery) in external flash | partial | MENU → APPS → HEARD: the last receptions, how long and how long ago, in RAM |
| 5.5 | Persisted VFO state and squelch | have | saved at once [5.1] |

## Connectivity

| # | Feature | Status | Notes |
| --- | --- | --- | --- |
| 6.1 | CHIRP | have | stock-compatible protocol, CHIRP's UV-5R Mini driver [5.3] |
| 6.2 | Live screen mirror, screenshots and remote keys over the cable (K5Viewer / UV Studio) | have | the web page shows the radio's picture and presses its keys, over the cable or Bluetooth [6.9] |
| 6.3 | Calibration dump and restore over the cable | todo | we can read it; writing it back needs care (rule 6) |
| 6.4 | Firmware flashing from a browser | have | [WEB-FLASHER](WEB-FLASHER.md) |
| 6.5 | AirCopy: radio-to-radio over the air, and cable copy | todo | BK4819 FSK; both radios run ours |
| 6.6 | BEAM: send a channel to another radio | todo | as AirCopy |
| 6.7 | KISS TNC over the cable (APRSdroid) | todo | needs the AFSK modem (7.x) |
| 6.8 | Bluetooth | n/a for them | ours has it ([BLUETOOTH.md](BLUETOOTH.md)) |

## Apps (overlay apps in Fusion)

Each needs a demodulator or a game loop; most are a few kilobytes of logic plus a screen. Grouped by what they need.

| # | App | Status | Needs |
| --- | --- | --- | --- |
| 7.1 | Broadcast FM | have | the AC695N's own FM receiver, with RDS, on a radio [3.9, 3.10] |
| 7.2 | Fox Hunt (S-meter, history graph, attenuation, Geiger audio) | partial | MENU → APPS → SIGNAL METER, on a radio: dBm, S-units, peak, history, tick sound; attenuation todo |
| 7.3 | Beacon (Morse ID, timed TX, safe READY screen) | have | CW BEACON ([UV-5R-Mini-Apps](https://github.com/MegaTheLEGEND/UV-5R-Mini-Apps)); not on a radio |
| 7.4 | Signal Finder, Spectrum3D | partial | GLASS (UV-5R-Mini-Apps); not on a radio |
| 7.5 | ToneCall | have | TONECALL (UV-5R-Mini-Apps); not on a radio |
| 7.6 | APRS RX, TX, Edit, DIGI (Bell 202 AFSK 1200, AX.25) | partial | MENU → APPS → APRS: position beacon (AFSK from the BK4819's tone generator), receive through its FSK modem, heard list, settings with the call sign typed (ROADMAP 3.14); no digipeating; PC-tested only |
| 7.7 | POCSAG RX | todo | FSK demodulation |
| 7.8 | ACARS RX (2400 bit/s AM-MSK) | todo | AM audio sampled fast enough |
| 7.9 | AIS RX (discriminator at 38.4 kHz) | todo | raw discriminator samples from the BK4819 |
| 7.10 | ATIS, ATIS DSC RX | todo | FSK / DSC decoding |
| 7.11 | Radiosonde RX: RS41, M10, M20; GeoNav (bearing to a sonde) | todo | 4800 baud GFSK, 400-406 MHz |
| 7.12 | EPIRB 406, Scan 406 | todo | 406 MHz, 400 bit/s BPSK; may be beyond the receiver |
| 7.13 | CW Decode, CW Keyer, CW Mem, CW Mem Edit, CW Trainer, CW USB | partial | MORSE: read, send, practice; Morse read live on the main screen [3.18]; keyer todo |
| 7.14 | SSTV | todo | audio sampling; the colour screen suits it |
| 7.15 | AF Scope and AF Spectro (oscilloscope, tuner, spectrum, sonogram) | todo | audio samples through the MCU's ADC |
| 7.16 | ChannelBook (browse channels by list, letter, number range) | partial | MENU → APPS → CHANNELS, on a radio; by letter todo |
| 7.17 | QR Map, Resistor, System Info, Flash Map | partial | SYSTEM INFO done (battery, calibration, flash, channels, TX lock, uptime, build); the others todo |
| 7.18 | Games and demos: Breakout, Cube3D, Hell Maze, Minesweeper, Plasma, Rapid Roll, Snake, Sokoban, Space Impact, Tetris | partial | SNAKE, and BREAKOUT, DODGE, REFLEX, MINES in UV-5R-Mini-Apps (all our own); the rest todo |

## From other firmwares

| Source | Mod | Status |
| --- | --- | --- |
| Baofeng UV-5R | frequency copy | have: FREQ COPY [3.16] |
| PortaPack Mayhem and others | waterfall, level, looking glass | have: WATERFALL; LEVEL and GLASS in UV-5R-Mini-Apps |
| [kamilsss655's UV-K5 firmware](https://github.com/kamilsss655/uv-k5-firmware-custom) | text messages | have: TEXT ([TEXT.md](TEXT.md)); not on a radio |
| the same | receive offset for upconverters | todo: added to the receive frequency, never to transmit |
| the same | VOX delay | have, the stock setting |
| RT-880, UV-K5 | MDC1200 numbers | have: MDC ID in UV-5R-Mini-Apps; not on a radio |
| losehu's UV-K5 firmware | satellites with Doppler | have: SAT in UV-5R-Mini-Apps; not on a radio |

POCSAG, SSTV and everything else that needs received audio in the processor waits: on this board it doesn't reach the MCU (RE-NOTES). What
works has to use the BK4819's own modem or its levels.

## Next

1. Signal: S-meter in S-units (1.2), more power levels (1.1), 6.25 kHz narrow (1.3), priority watch (2.1).
2. Scanning: scan lists (2.3).
3. RX audio profiles (1.6).
4. Cable features: calibration backup (6.3).
