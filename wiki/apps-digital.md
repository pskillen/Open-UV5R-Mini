# Digital and text apps

Keys are on the radio: hold the flashlight key in an app and its own help page lists them. [Keys and shortcuts](keys.md) describes that page.

## APRS

Positions, stations heard and messages. While it is open, the selected side listens on the region's APRS frequency (144.390 MHz in the US, 144.800 in Europe, 145.175 in Australia), the VFO is put back when it closes, and nothing is saved meanwhile.

The list shows the stations heard, newest first: call, kind and distance when both positions are known. The line under the title says how far the receiver gets: sync words found, good frames, bad checksums. Picking a station shows its details.

Beacons are sent by hand or every 10, 20 or 30 minutes while the app is open, and timed beacons and acknowledgements wait until nobody else is on the channel. The settings hold the call sign, the SSID, the icon, latitude and longitude, the beacon time and the receive mode, kept with the radio's settings.

Messages have a sender, the text, and the last messages to us. A message to us opens by itself unless something is being typed or set, and can be answered. Numbered messages to us are acknowledged; ours carry a number, and the screen says when the other station has it. They are kept while the radio is on.

As a mode, MODULATION set to APRS makes the main screen decode APRS on its frequency in the background with the sound off. A station heard shows on the bottom line for 8 seconds with its call, distance and direction, a message to us shows the envelope and is acknowledged, and the timed beacon goes out from there too. The list and the messages are in the app when it is opened.

It needs system 1.0.18 or newer, and it is experimental: the receive side has not been tried against a real APRS station on a radio.

## MORSE

The on-radio CW keyer, receiver and tuning controls, in CW RADIO. It opens with the receiver on, PTT-A and PTT-B are the iambic paddles, and it has separate receive and transmit frequencies, answering a paddle at once. It takes a system with RF revision 2. Practice sends nothing, receive-only turns the transmitter off, and the waterfall shows the note while receiving, with tuning back in CW.

## CW BEACON

Sends a line of Morse on the selected side, once or every 1 to 30 minutes, at 5 to 30 words a minute. The text is typed on the keypad, and the sending can be stopped and started again. Leaving stops a transmission in progress first.

## TEXT

Text messages on the selected side's frequency, to and from other radios while the app is open. There are two kinds of packet: the UV-5R Mini mod by jakegarrett13-afk, up to 50 characters and answered by the other radio, and the messenger of piotr022's UV_K5_playground, 72 bytes with no answer. Each message starts with the radio's name and a colon, which can be turned off. The first message after a minute without a packet calls the other radios first, with a DTMF code that opens TEXT on them, which can be turned off too.

The list marks received messages `<`, sending or sent `>`, delivered `=` and not delivered `!`, and the bottom line counts sync words and good and bad packets. The seven newest messages are kept while the app is open. Not tried on a radio yet.

## AES TEXT

> Warning: research mode only. Do not use it without a dummy load. The radio's rules forbid encrypted traffic on the air, and the interface has not been reviewed.

Encrypted text in servers and channels, with the processor's AES hardware, laid out like Discord. A password of 8 to 16 characters is a server, and everyone who types it is in it. Each server has channels 0 to 9. The radio follows every server it joined, all on the selected side's frequency and at the same speed.

Messages are up to 64 characters plus the name, in one to five packets. Everyone who read a message answers after a random wait, when the channel is quiet. A radio can ask for the messages it missed and the others pass on what is missing. Speed, power, carrier and the radio's name are set per server. Server names and keys are kept in the external flash unencrypted, never the password; leaving a server wipes its key.

## MDC ID

Shows the MDC1200 unit number a radio sends with PTT, the numbers as the RT-880 and UV-K5 firmwares know them. Receive only, and it beeps when a number arrives.

## SUB-GHZ

Records the on and off pulses of cheap remote controls (doorbells, plug sockets, gates) and finds their code: PT2262 and EV1527, which Flipper Zero calls Princeton. It can capture for a few seconds, sweep for a remote's frequency, or step through the usual ones: 433.92, 315, 433.42, 434.42, 390 and 418 MHz. Receive only. Nothing is written to flash; the capture lives in a buffer that the cable monitor can hand to a PC as a Flipper `.sub` file with `tools/subget.py`.

While it is open the side listens in AM, so the remote's buzz can be heard. On a radio it has seen a remote and found its frequency, but the chip's signal strength follows the pulses too slowly to decode a 265 microsecond code, so decoding needs an SDR. Experimental.
