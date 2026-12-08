# Bluetooth apps

These live under MENU then BLUETOOTH. The menu's BLUETOOTH item, the pairing steps and CHIRP from the PC are on [Bluetooth](bluetooth.md).

Keys are on the radio: hold the flashlight key in an app and its own help page lists them. [Keys and shortcuts](keys.md) describes that page.

## BLE SCAN

Bluetooth LE devices advertising nearby, strongest first, with their name or address, the signal, and a guess at what they are. One device can be opened for its details, the list cleared, and active or passive scanning chosen. Receive only. It needs a Bluetooth backend that can scan; the open build's backend advertises and connects, so on some builds it says that scanning is not there.

## BT BEACON

The radio's own BLE beacon, one at a time, non-connectable: a name, an iBeacon with ranging for "find my device" apps, or an Eddystone URL. Phones see it in any BLE scanner, and the advertising interval can be chosen. Advertising stops when the app is left.

## BT SERIAL

A small terminal on the Bluetooth serial link (the Nordic UART service). It shows what the phone or PC sends and can send a few lines back, including `PING` and the selected side's frequency, and it puts the radio into pairing mode and shows the passkey. The link can be kept up after leaving the app, which is what the remote control needs. Remote control and app installs over Bluetooth need this one. Lines starting with `!` are the remote control's commands and are answered over the link.

## BT CHIRP

CHIRP programming over Bluetooth, the same protocol as the cable. While it is open the radio advertises under its own name.

1. Start `tools/ble_serial.py` on the PC; it offers the link as a TCP port.
2. In CHIRP, Radio, then Download or Upload, port `Custom...`, `socket://localhost:5005`, radio Baofeng UV-5R Mini.
3. Each download or upload is one session; the app stays open for the next one. After an upload the radio loads the new channels at once.
4. Pairing mode is set in the app, and leaving closes the link.

## BT INFO

What the linked Bluetooth backend can do, whether a link is up, the radio's own address if the backend knows it, and the first bytes of the firmware's Bluetooth info area, read only and raw. It refreshes every second and any key goes back.

## FIND HUB

The radio as a tracker in Google's Find Hub network: it sends the network's BLE frame with a key of yours, and Android phones that hear it report where. End to end encrypted for you, and the secret never reaches the radio.

The key is 40 hexadecimal digits, typed on the keypad and kept in the external flash, not in the settings log. It is made on a PC with the advertisement key of GoogleFindMyTools, which also registers the tracker with your Google account. The frame is sent at intervals, because with Bluetooth on the processor runs at 160 MHz and cannot rest. The BLE address stays the same on purpose, as the specification asks, so a phone that is not yours can see that a tracker travels with it. It is not a Fast Pair device, so Google's own app does not list it. Experimental, and not tried on a radio yet. The tool that makes the key has to be run again every few days for the reports to keep coming.

## BITCHAT

The [Bitchat](https://github.com/permissionlesstech/bitchat) mesh over Bluetooth, by itself: radios with the app and phones with Bitchat find each other, share a public chat, and can have private ones. The radio passes on what it hears, so two radios out of range of each other still talk through a third. Up to three links at once.

A private chat is opened from the list of who is here, and shows the fingerprints of both keys to compare with the phone. The list marks a message from ANN as `*ANN:`, one to ANN as `>ANN:`, and ends with `~` for waiting, `-` sent, `+` came, `++` read, or `!` for no answer.

Since 2.4 the app goes on after leaving: the top bar shows Bluetooth's sign, and a message wakes the screen, blinks, beeps and puts an envelope in the bar until the app is opened. An option makes leaving end it instead. It waits while another Bluetooth app is open or the FM radio plays; the remote control's link stays up beside it. SUB-GHZ, AES TEXT and updates take its RAM, so it starts again after them with its messages gone. Every start makes new keys, so others see a new person, and nothing is stored. The phone app has to be open. The public chat has been used with a phone; the private chats have not been tried with the real phone app.

The mesh protocol, as far as the app uses it, is in [BITCHAT.md](https://github.com/MegaTheLEGEND/Open-UV5R-Mini/blob/main/docs/BITCHAT.md).

## AUDIO LINK

Sends what the radio hears to your phone over the Bluetooth link, where the Remote page plays it with its Listen button. Analog sound comes from the receive-audio wire while the main screen has the squelch open; while a digital mode runs, only the decoded voice goes out. About 4.4 KB/s, phone-call quality. Leaving the app keeps the sending going. Bluetooth headphones cannot play it, because the radio only does Bluetooth LE. It needs a system with AUDIO LINK and the receive-audio wire.

## BLE SPAM

> Warning: it interferes with other people's phones. Own devices only. Flooding other people's phones is interference with a radio service and is illegal in most countries, and a phone at the other end of a street is not yours to test on.

Advertises, over and over, the frames phones react to as if a device of theirs were nearby: Apple's pairing and nearby-action pop-ups, Google's Fast Pair, Samsung's EasySetup, Microsoft's Swift Pair, and a name flood that fills a Bluetooth settings list. The payloads are the same as Flipper Zero's BLE Spam. One of the kinds can be picked at random each time.

The screen says whether the radio's controller took each frame (`ADV OK`, `ADV ?` or `ADV ERR`) and how long a new address took, because a phone ignores an address it has just seen and a new one is most of why the frame works. Stopping gives the radio's own Bluetooth link back, which the app needs to change address each time. Own devices only.
