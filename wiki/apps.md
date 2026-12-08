# Apps

An app is a small program that takes over the screen. Four apps are built into the radio and the rest come from [UV-5R-Mini-Apps](https://github.com/MegaTheLEGEND/UV-5R-Mini-Apps), installed from [the Apps page](../remote.html#apps) over the cable or Bluetooth, without flashing again.

Every app has a page here:

| Page | What is on it |
| --- | --- |
| [Listening](apps-listen.md) | FM radio, weather, marine, P25, NXDN, DMR, pager, MPT 1327, GLASS, satellites |
| [Tools](apps-tools.md) | Spectrum and waterfall, signal meter, channels, frequency list, antenna, timer, ham reference, frequency copy, calc, metronome, level, tonecall, heard, system info, task manager |
| [Digital and text](apps-digital.md) | APRS, Morse, CW beacon, text, AES text, MDC ID, sub-GHz |
| [Games](apps-games.md) | Snake, breakout, dodge, reflex, mines |
| [Bluetooth](apps-bluetooth.md) | Scan, beacon, serial, CHIRP, info, find hub, Bitchat, audio link, BLE spam |

## How apps behave

- **One at a time, plus the background.** Most apps take the screen. Bitchat keeps running behind another app and puts an envelope in the top bar when a message comes in.
- **A call comes first.** With receive priority on, a call on the VFO plays while an app is open, the app's top bar turns green with the side and what was heard, and the app carries on afterwards. PTT answers there.
- **Games leave the receiver alone.** Snake, breakout, dodge and reflex keep a call coming through underneath.
- **An app can offer a mode.** An installed app can add itself to MODULATION, and the main screen then runs that mode without the app open: APRS, P25, NXDN48, NXDN96, DMR, POCSAG, FLEX.
- **Some need the receive-audio wire.** P25, NXDN, DMR, pager and the DMR and NXDN modes read the receiver's audio from a wire inside the radio; without it they say so.
- **Some transmit.** APRS, text, Bitchat, MDC and tonecall go through the normal transmit checks, so the band lock still decides.
- **Apps are modules.** Each app sits in the external flash and runs from a slot of the main flash, so one can be added, updated or deleted on its own. The task manager lists what is installed. An app can be up to 48 KB.
- **Keys are on the radio.** The pages here say what an app does; the app's own help page lists its keys. Hold the flashlight key with the app open and `KEYS` and the app's name appear, with the lines the app supplies (up to 21 characters a line). The same hold in the menu or on the main screen shows that screen's keys. [Keys and shortcuts](keys.md) describes it.

## Built in

| App | What it does |
| --- | --- |
| FM RADIO | Broadcast radio from 64 to 108 MHz, with RDS, seek and presets |
| WEATHER | The NOAA and Canadian weather channels; finds the strongest when it opens |
| HEARD | What you received last: where, for how long and how long ago. Pick one to go there |
| SYSTEM INFO | Battery, calibration, flash, channels, TX lock, uptime and build. Opens from ABOUT |
| TASK MANAGER | Four pages on memory, storage, what is running and the apps. In the SYSTEM menu |

![The channel book](img/app_channels.png)

The radio's own screens from before apps moved out of the build, such as CHANNELS and SPECTRUM, are now installed from the Apps page like the rest. [Listening](apps-listen.md) and [Tools](apps-tools.md) have their keys.

## Every app

| App | What it does | Page |
| --- | --- | --- |
| AES TEXT | Encrypted text in servers and channels, research only | [Digital](apps-digital.md) |
| ANTENNA | How long an antenna for a frequency is | [Tools](apps-tools.md) |
| APRS | Positions, stations heard, messages, and a receive mode | [Digital](apps-digital.md) |
| AUDIO LINK | Sends what the radio hears to your phone | [Bluetooth](apps-bluetooth.md) |
| BITCHAT | The Bitchat mesh over Bluetooth, public and private chats | [Bluetooth](apps-bluetooth.md) |
| BLE SCAN | Bluetooth LE devices around you | [Bluetooth](apps-bluetooth.md) |
| BLE SPAM | Pairing pop-ups on phones nearby, own devices only | [Bluetooth](apps-bluetooth.md) |
| BREAKOUT | Break the bricks with a ball and a paddle | [Games](apps-games.md) |
| BT BEACON | The radio as a beacon: its name, an iBeacon or a URL | [Bluetooth](apps-bluetooth.md) |
| BT CHIRP | CHIRP over Bluetooth, no cable | [Bluetooth](apps-bluetooth.md) |
| BT INFO | The radio's Bluetooth address and what the chip can do | [Bluetooth](apps-bluetooth.md) |
| BT SERIAL | A terminal on the Bluetooth serial link | [Bluetooth](apps-bluetooth.md) |
| CALC | A calculator with eight digits | [Tools](apps-tools.md) |
| CHANNELS | Your channel list with names | [Tools](apps-tools.md) |
| CW BEACON | A line of Morse, once or every few minutes | [Digital](apps-digital.md) |
| DMR | DMR voice, calls and text from the receive-audio wire | [Listening](apps-listen.md) |
| DODGE | Things fall; stay out of their way | [Games](apps-games.md) |
| FIND HUB | A tracker signal that Android phones report | [Bluetooth](apps-bluetooth.md) |
| FREQ COPY | Finds a nearby radio's frequency and tone | [Tools](apps-tools.md) |
| FREQ LIST | Calling frequencies, marine, air and more | [Tools](apps-tools.md) |
| GLASS | Hundreds of MHz on one screen | [Listening](apps-listen.md) |
| HAM REF | Phonetic alphabet, Q codes, RST and Morse | [Tools](apps-tools.md) |
| HEARD | The last receptions | [Tools](apps-tools.md) |
| LEVEL | Lowest, average and highest level, four kept readings | [Tools](apps-tools.md) |
| MARINE | The marine channels, ship and coast side | [Listening](apps-listen.md) |
| MDC ID | Shows the MDC1200 number a radio sends | [Digital](apps-digital.md) |
| METRONOME | 30 to 240 beats a minute | [Tools](apps-tools.md) |
| MINES | Find the ten mines in a field | [Games](apps-games.md) |
| MORSE | Read Morse, send it, practice it, with CW paddles | [Digital](apps-digital.md) |
| MPT 1327 | An MPT 1327 control channel through the chip's modem | [Listening](apps-listen.md) |
| NXDN | NXDN48 and NXDN96 voice and calls | [Listening](apps-listen.md) |
| P25 | P25 Phase 1 voice, calls and control channels | [Listening](apps-listen.md) |
| PAGER | POCSAG and FLEX pages | [Listening](apps-listen.md) |
| REFLEX | How fast are you | [Games](apps-games.md) |
| SAT | FM satellites with the Doppler shift followed | [Listening](apps-listen.md) |
| SIGNAL METER | Level, S-units, peak and history | [Tools](apps-tools.md) |
| SNAKE | Eat, grow, don't bite yourself | [Games](apps-games.md) |
| SPECTRUM | The band around your frequency as bars | [Tools](apps-tools.md) |
| SPECTRUM2 | The UV-K5 spectrum, with its own keys | [Tools](apps-tools.md) |
| SUB-GHZ | Reads 315 and 433 MHz remote codes | [Digital](apps-digital.md) |
| SYSTEM INFO | Battery, calibration, flash and build | [Tools](apps-tools.md) |
| TASK MANAGER | Memory, storage, what is running | [Tools](apps-tools.md) |
| TEXT | Text messages to other radios | [Digital](apps-digital.md) |
| TIMER | Stopwatch and countdown | [Tools](apps-tools.md) |
| TONECALL | Tone bursts for repeaters | [Tools](apps-tools.md) |
| WATERFALL | The band over time as colours | [Tools](apps-tools.md) |

## Built-in apps in detail

These come with the radio. Their keys are on their help pages, as for any app.

### FM RADIO

Broadcast radio from 64 to 108 MHz, on the processor's own FM receiver, with RDS: the station name shows once it is heard. It has to be started by hand, and the screen first shows how far the last start got. Two separate start checks run the receiver and the sound path, one with a 1 kHz tone, which is what to use when there is no sound. Stations are found by seek or tuned by frequency, the volume is set in the app, and a typed frequency can be taken before the start finishes.

A build with FM transmit (`ENABLE_APP_FMTX`, off by default) can also send a carrier, a tone or a Morse ID for up to 15 minutes, a few metres from a pin with no antenna. Unlicensed low power only.

### WEATHER

The seven weather channels of the US and Canada: 162.550, 162.400, 162.475, 162.425, 162.450, 162.500 and 162.525 MHz. It opens on the strongest one and can find it again after tuning around. The audio stays on, as the stations send all the time. Receive only.

### HEARD

The last receptions, newest first: side, channel or frequency, how long it lasted and how long ago. Picking one tunes the radio there, and the list can be cleared. It is kept until the radio is switched off, because the radio has no clock.

### SYSTEM INFO

Battery voltage and percent, the calibration, the external flash, the channels in use, the transmit lock, uptime, version and build, and whether this run began after a restart. It refreshes every second, and any key closes it. It also opens from MENU, ABOUT.

### TASK MANAGER

Four pages:

| Page | What it shows |
| --- | --- |
| MEMORY | the system's variables, the buffers, the apps' RAM, the stack's high-water mark and Bluetooth's RAM |
| STORAGE | the parts of the app slot in flash: core, system, apps, and the external flash |
| RUNNING | CPU load and what is going on |
| APPS | the app modules and their sizes, and one can be opened from there |
