# Listening apps

These receive and decode, except where a paragraph says otherwise. FM RADIO and WEATHER are built in and described on [Apps](apps.md).

Keys are on the radio, not here. Hold the flashlight key while an app is open and its own help page lists what its keys do. [Keys and shortcuts](keys.md) has the details of that page.

## MARINE

The VHF marine channels of the ITU Radio Regulations, appendix 18, with the channel number and the frequency on screen. Channel *n* is 156.050 MHz plus 50 kHz a channel from 1 to 28, or 156.025 MHz plus 50 kHz from 60 to 88, which is the ship's side; on the duplex channels the coast station is 4.6 MHz higher. Both sides can be chosen. The audio stays on, as the channels are busy with traffic. Receive only; PTT leaves the app and transmits as usual.

## GLASS

Hundreds of MHz on one screen, after Looking Glass on the PortaPack. Each of the 64 to 128 columns keeps the strongest signal seen in its part of the band, so a short transmission stays visible. The seven bands are 18 to 660 MHz, 108 to 174, the 2 m band, 1.25 m, 400 to 470, 70 cm and 840 to 1300 MHz. Picking a column tunes the VFO there. Receive only.

## SAT

FM satellites with the Doppler shift followed through the pass, after the Doppler firmware for the UV-K5. It steps the receive frequency as the pass goes on, so the signal stays tuned, and the highest angle of the pass tells it how fast to move. The satellite and the pass time are set each time it is opened; nothing is saved. Receive only.

## P25

P25 Phase 1 from the receive-audio wire, with the decoded voice on the speaker and the talkgroup and who talks on the screen. Encrypted calls are marked and stay silent. It can listen where it is tuned, scan the sites' control channels, sweep up from the current frequency, or follow the calls on the strongest control channel it found. Needs the wire from the receiver's audio output to the processor. MODULATION can be P25, and the main screen then plays P25 voice on its frequency. Whether the voice has been heard on a radio is in [testing.md](https://github.com/MegaTheLEGEND/Open-UV5R-Mini/blob/main/testing.md).

## NXDN

NXDN48 and NXDN96 from the receive-audio wire, with the voice on the speaker. It finds control channels, shows the site and its calls, and follows each call to its traffic channel, or scans the memory channels or the 450 to 470 MHz band. The two rates are chosen with MODULATION or in the app, and the levels can be turned upside down for a signal that decodes nothing. Needs the wire. The old NXDN48 app has to be deleted before this one is installed, as it is the same app under a new name.

## DMR

DMR from the receive-audio wire: both time slots, the colour code, who talks to which talkgroup and the name they send, with the voice on the speaker. It reads text messages and follows the calls of Tier III, Capacity Plus and Connect Plus trunked systems; encrypted calls and data are marked and stay unread. Either slot can be heard alone. Following a trunked system needs the site's frequencies in the memory channels, because the app finds a channel number's frequency by listening for the call. It was tried on a radio against a real DMR signal at 464.7625 MHz; following a trunked system was tried on a PC only. A weak signal can leave voice frames undecoded.

## PAGER

POCSAG at 512, 1200 and 2400 bits a second and FLEX at 1600, 3200 and 6400, receive only. Pages are listed as they arrive, with the capcode and the message, and the list can be cleared. Either protocol can be listened for alone. POCSAG can use the radio chip's own FSK modem, so it needs no wire; FLEX and the 2 and 4 level rates need the wire. MODULATION can be POCSAG or FLEX. Experimental: the chip path has been tried on a radio, but no real page has been heard through it yet.

## MPT 1327

A first look at MPT 1327, a trunked system, through the radio chip's own modem, so no wire is needed. Tune the main screen to the system's control channel, open the app and start it: it shows whether codewords come through, the system's number and the last messages. Receive only, and a test app at version 0.1.
