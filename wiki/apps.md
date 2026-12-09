# Apps

An app is a small program that takes over the screen. Four apps are built into the radio and the rest come from [UV-5R-Mini-Apps](https://github.com/MegaTheLEGEND/UV-5R-Mini-Apps), installed from [the Apps page](../remote.html#apps) over the cable or Bluetooth, without flashing again.

Descriptions are on [Receiver apps](apps-listen.md), [Utility apps](apps-tools.md), [Digital mode apps](apps-digital.md), [Games](apps-games.md) and [Bluetooth apps](apps-bluetooth.md). The index at the end of this page lists each app's version and the minimum firmware it needs.

## How apps behave

- **One at a time, plus the background.** Most apps take the screen. Bitchat keeps running behind another app and puts an envelope in the top bar when a message comes in.
- **A call comes first.** With receive priority on, a call on the VFO plays while an app is open, the app's top bar turns green with the side and what was heard, and the app carries on afterwards. PTT answers there.
- **Games leave the receiver alone.** Snake, breakout, dodge and reflex keep a call coming through underneath.
- **An app can offer a mode.** An installed app can add itself to MODULATION, and the main screen then runs that mode without the app open: APRS, P25, NXDN48, NXDN96, DMR, POCSAG, FLEX.
- **Some need the receive-audio wire.** P25, NXDN, DMR, pager and the DMR and NXDN modes read the receiver's audio from a wire inside the radio; without it they say so.
- **Some transmit.** APRS, text, Bitchat, MDC and tonecall go through the normal transmit checks, so the band lock still decides.
- **Apps are modules.** Each app sits in the external flash and runs from a slot of the main flash, so one can be added, updated or deleted on its own. The task manager lists what is installed. An app can be up to 48 KB.
- **Keys are on the radio.** The pages here say what an app does; the app's own help page lists its keys. Hold the flashlight key with the app open and `KEYS` and the app's name appear, with the lines the app supplies (up to 21 characters a line). The same hold in the menu or on the main screen shows that screen's keys. [Key bindings](keys.md) describes it.

## Built in

| App | What it does |
| --- | --- |
| FM RADIO | Broadcast radio from 64 to 108 MHz, with RDS, seek and presets |
| WEATHER | The NOAA and Canadian weather channels; finds the strongest when it opens |
| HEARD | What you received last: where, for how long and how long ago. Pick one to go there |
| SYSTEM INFO | Battery, calibration, flash, channels, TX lock, uptime and build. Opens from ABOUT |
| TASK MANAGER | Four pages on memory, storage, what is running and the apps. In the SYSTEM menu |

![The channel book](img/app_channels.png)

The radio's own screens from before apps moved out of the build, such as CHANNELS and SPECTRUM, are now installed from the Apps page like the rest.

## Every app

Made from the apps repository when the site is built.
