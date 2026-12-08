# Bluetooth

The radio's processor is a Bluetooth chip. Our firmware uses its own controller library for Bluetooth
LE, run from the main loop, so Bluetooth costs power only while an app uses it.

![The Bluetooth section of the menu](img/menu.png)

## The BLUETOOTH section

| Item | What it does |
| --- | --- |
| BLUETOOTH | ON keeps a link for paired phones and PCs, and brings it up at every start |
| BLE SCAN | Devices around you, strongest first. `MENU` shows details, `1` switches active and passive, `0` clears |
| BT BEACON | Makes the radio a beacon: its name, an iBeacon or a web address. `MENU` turns it on and off, `UP` and `DOWN` set the interval |
| BT SERIAL | A terminal on the Bluetooth serial link. `MENU` types a line |
| BT CHIRP | CHIRP over Bluetooth, through `tools/ble_serial.py` on the PC |
| BT INFO | The radio's Bluetooth address and what the chip can do |
| FIND HUB | A tracker signal Android phones nearby report. Off by default and experimental |

Each of these apps, with its keys, is on [Bluetooth apps](apps-bluetooth.md).

## Pairing

`5` in BT SERIAL or BT CHIRP puts the radio in pairing mode for 60 seconds. On the phone or PC, pick the
radio from the list and type the six digits the radio shows. Once a phone or PC has paired, the
BLUETOOTH setting keeps the link, and an unpaired device is refused.

The radio has a name of its own, set in MENU then SYSTEM then RADIO NAME, and each radio has its own
Bluetooth address.

## What Bluetooth is for

| Use | What you need |
| --- | --- |
| Programming with CHIRP, without the cable | BT CHIRP on the radio and `tools/ble_serial.py` on the PC |
| The remote control and screen mirror | BT SERIAL, then the web page's Remote tab |
| Installing and updating apps | BT SERIAL, then the Apps page |
| BITCHAT | The app, and Bluetooth on |

CHIRP over Bluetooth has been tested on a PC and in the emulator. The remote control, app installs and
reconnecting have been used on a radio with a PC; a phone has not been tried.

> Note: Bluetooth is off in the radio's menu until you turn it on, and an app that uses it turns it on
> while it runs. Paired-only is the default, so a new phone or PC has to pair in BT SERIAL or BT CHIRP
> first.
