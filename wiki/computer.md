# The web page and the cable

Most things that do not fit on a 128 by 128 screen happen in a browser. The page at
[the project site](../index.html) is the same source as the radio, built to run in the browser.

| Tab | What it is for |
| --- | --- |
| Build and flash | Pick the version, the apps and the features, build the firmware, and flash it over the K1 cable |
| Apps | See what the radio has, install, update and delete apps, with or without a radio connected |
| Make | Write an app in C, build it in the browser, put it in the radio |
| Tools | The radio's settings and its power-on picture, by cable or Bluetooth |
| Remote | The radio's screen on the computer, and its keys |

## Flashing

[Installing the firmware](install.md) has the steps. The page keeps the rules of the Python tools: the
stock file must be the kind of the radio you picked, the app must carry a working cable update mode, and
nothing outside the app area and the loader slot may be written.

## The Apps page

Connect the radio over the cable, or over Bluetooth with BT SERIAL, and the page says which apps the
radio has and which of them have a newer version. Apps install without flashing: see
[Updates](updates.md).

## The CPS: channels and zones

The Tools tab has a codeplug programmer for channels, zones, settings, DTMF and the VFOs. Read takes them
from the radio, by cable or Bluetooth. Write sends back only what differs, shows it first and reads it
back. The radio's calibration is never written. It reads and writes CHIRP's CSV and a backup file of its
own.

## CHIRP

CHIRP's own UV-5R Mini driver works against our firmware, over the cable at 115200 baud from any screen,
or over Bluetooth with BT CPS. Channels, names and tones are the stock layout, so a codeplug made for
the stock firmware works.

## Remote control

The Remote tab shows the radio's screen and presses its keys from a computer or a phone, over the cable
or Bluetooth. From a program, the radio answers text commands on the cable while it runs:

```text
python tools/radiomon.py serve --port COM7
python tools/radiomon.py send "state"
python tools/radiomon.py send "screen"
python tools/radiomon.py send "key MENU"
```

`tools/radio_mcp.py` offers the same as MCP tools, for an AI agent. The monitor owns the serial port, so
stop it before CHIRP or the flasher uses that port.

Two more tools help when the radio is somewhere else:

| Tool | What it does |
| --- | --- |
| `tools/ble_serial.py` | The Bluetooth serial link as a TCP port, for CHIRP and for the page |
| `tools/cable_bridge.py` | The cable on another computer, over the network |

## Settings from the page

The Tools tab changes the menu settings and the power-on picture without touching the keypad. It writes
the same bytes the radio's own menu writes, so a setting changed there shows up in the menu at once.

## Debug builds

Builds with `ENABLE_DEBUGGING=1` add memory and register writes to the monitor, the FM radio's trace
lines, and the crash readout on the cable. Normal builds keep the remote control to reads, key presses,
settings and the picture.
