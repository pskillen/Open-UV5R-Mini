# Updating apps and the firmware

A flashed radio does not have to be flashed again to change an app. Single apps, and the system itself,
go into a running radio over the cable at 115200 or over Bluetooth, without the power-on update mode.
The full cable update stays for the first install, for repair, and for going back to stock.

## Install, update and delete apps

1. Connect the radio over the cable, or over Bluetooth with BT SERIAL, and open
   [the Apps page](../remote.html#apps).
2. The page shows the apps the radio has, the ones it can take, and the ones with a newer version.
3. Pick what you want and press Apply. The radio installs each one as it arrives and restarts if a
   system update came with it.

An app can also be deleted on the radio: hold `EXIT` on it in the APPS or BLUETOOTH menu until
`DELETE?` shows, then press `MENU`. A deleted built-in app comes back with a full cable update, or with
Install on the Apps page when that version carries it as an app.

## Where apps live

Apps flashed with the firmware sit in the main flash. Apps installed later go into the external flash,
which holds up to 64 of them in about a megabyte, so the main flash keeps its room for the system. The
processor cannot run code from the external flash: opening an app copies it into a slot and runs it
from there, in well under a second. The same app again costs nothing.

An app can be up to 48 KB. Big ones use a larger slot. All apps share the same RAM, so they run one at a
time, and an app that runs in the background is ended when another one needs the slot.

## What an update cannot break

- The old copy of an app goes only after the new one is whole, so a power cut at any step leaves one of
  them working.
- The image is checked before it is copied, and again as the processor sees it.
- The core, which holds the cable update mode, is never written by an update. Only the full cable update
  writes it, and `tests/flasher_guard.py` holds that rule.

## The system as a patch

The system is separate from the core and from the apps. An update can replace it while the radio runs,
and the next start uses the new one. If the patch is bad, the core starts the update mode instead, which
is where a cable flash can put things right.

## Without the menu

Switch the radio on with `=` held and pick PC INSTALL at the end of SYSTEM ([The hidden menu](hidden.md)).
The radio waits for an app or a system update over the cable, so nothing has to be pressed on the keypad.

Over the cable alone, `tools/radio_update.py` sends apps or the system from a built image:

```text
python tools/radio_update.py apps --port COM5 --image build/fw/firmware.bin --only "FM RADIO"
```

The radio asks before it takes it: `MENU` agrees, and it restarts.

## Versions

MENU then ABOUT shows the release or the commit the radio was built from. An app's version is on the
Apps page next to the app, and the page says what a new version brought. The radio also shows a short
note when a new app version has something worth knowing.
