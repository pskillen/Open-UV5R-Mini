# Open UV-5R Mini wiki

This is the handbook for our own firmware on the Baofeng UV-5R Mini: how to put it on the radio, how to
use the screen and the keys, what every menu item does, and which features and apps there are. The
firmware is written in C, built with open tools, and the source is on
[GitHub](https://github.com/MegaTheLEGEND/Open-UV5R-Mini).

![The main screen with channel names on both sides](img/main_names.png)

The radio is a small handheld with a JieLi AC695N processor, Bluetooth, and the Beken BK4819 radio chip
that the Quansheng UV-K5 also uses. That shared chip is why much of what the open UV-K5 firmwares do
carries over to this radio.

## The short version

1. Find out which of the two kinds of radio you have: hold `8` while switching it on. The screen shows
   `5RMINI NRF` or `5RMINI NRFB`.
2. Back up the radio's flash before anything else. It holds your calibration.
3. Open [the build and flash page](../flash.html) in Chrome or Edge on a computer, pick the kind, pick
   the apps and features, and flash over the K1 cable.
4. After that, apps are installed and updated from [the Apps page](../remote.html#apps), over the cable
   or Bluetooth, without flashing again.

## Where to go next

| Page | What it covers |
| --- | --- |
| [Installing the firmware](install.md) | The two kinds of radio, the backup, the web flasher, the first start |
| [The main screen](screen.md) | Every part of the display and what it means |
| [Keys and shortcuts](keys.md) | Every key, the F key, held keys, typing text |
| [The menu](menu.md) | All sections and all items, with their values |
| [The hidden menu](hidden.md) | REGION, TX LOCK and PC INSTALL, the three items behind a power-on key |
| [Features](features.md) | What the firmware can do, and what has been tried on a radio |
| [Apps](apps.md) | The built-in apps, how apps behave, and an index of every one |
| [Listening](apps-listen.md), [Tools](apps-tools.md), [Digital](apps-digital.md), [Games](apps-games.md), [Bluetooth](apps-bluetooth.md) | Every app and what it does; its keys are on the radio's own help page |
| [Bluetooth](bluetooth.md) | Scanning, beacons, the serial link, pairing, CHIRP without a cable |
| [Computer and cable](computer.md) | The web page, CHIRP, and controlling the radio from a PC |
| [Updates](updates.md) | Apps and system updates into a running radio |
| [If something goes wrong](help.md) | Crashes, a radio that will not start, recovery |
| [Working on the firmware](contribute.md) | Building it, writing an app, adding a wiki page |

## What it is not yet

The project is young. Release 1.0.22 runs on one radio every day: receive, transmit, the menu, the
channels, dual watch, the apps, FM broadcast and the Bluetooth scanner were each checked on it. Other
parts are tested on a PC or in the emulator only, and the [features](features.md) page says which. The
[roadmap](https://github.com/MegaTheLEGEND/Open-UV5R-Mini/blob/main/docs/ROADMAP.md) has the detail and
the dates.

> Warning: no build is known to be safe to flash. The cable update mode is part of the app itself, so a
> build that crashes early can lock you out of the cable, and getting back means opening the case. Make a
> full flash backup first and know the rescue route before you flash anything. [If something goes
> wrong](help.md) has the short version.

## Where the firmware comes from

Our own C, plus third-party code whose licence allows it: JieLi's Apache-2.0 libraries for the FM
receiver, audio and Bluetooth. Baofeng's stock firmware is used only as a reference for how the
hardware works. None of it is in the repository or in a build. The rules for contributors are in
[AGENTS.md](https://github.com/MegaTheLEGEND/Open-UV5R-Mini/blob/main/AGENTS.md), and the third-party
code is listed in
[THIRD-PARTY.md](https://github.com/MegaTheLEGEND/Open-UV5R-Mini/blob/main/docs/THIRD-PARTY.md).
