# Keys and shortcuts

Every key was checked on a radio when the firmware started, with KEY TEST then each key pressed. The
codes are in `src/driver/keyboard.h` and the actions in `src/app/keys.h`.

## The keypad

| Key | Pressed | Held (about half a second) |
| --- | --- | --- |
| `MENU` | open the menu; in the menu, edit and confirm; in frequency entry, accept | the action set in BUTTON MAP |
| `UP` and `DOWN` | step up and down; move in the menu | the action set in BUTTON MAP |
| `EXIT` | cancel an entry; leave the menu | |
| `*` | wide and narrow | scan |
| `#` | the F key: a tap turns it on and off | key lock |
| `A/B` | side A or B | the action set in BUTTON MAP |
| `V/M` | VFO or channel mode | the action set in BUTTON MAP |
| Flashlight | lamp off, on, strobe | the key help page for where you are |
| `0` to `9` | frequency entry, or letters in a text field | the shortcuts below, or a character |
| PTT-A and PTT-B | transmit on A and on B | |

## Frequency entry

Type six digits, MHz then kHz. `145520` is 145.520 MHz. `*` works as the point after one to four digits
of MHz, so `1296*5` and `MENU` is 1296.500 MHz. `UP` and `DOWN` step by the step size, and MENU accepts.

The receiver tunes 18 to 660 MHz and 840 to 1300 MHz, which is what the radio chip covers. UP and DOWN
step over the gap. Above 660 MHz the 400 to 520 MHz front end is all there is, so only strong signals are
heard, and the radio never transmits there. Frequencies from 1000 MHz cannot be saved: the channel and
VFO records hold eight digits.

## The F key

`#` is the function key, as on the UV-K5's open firmware. A tap turns it on, shown as a yellow `F` at
the left of the top bar, and the next key does its second job. F goes off after that key on every screen.
In an app, F then `UP` or `DOWN` stands for the app's `#` and `*`.

## Held keys

These work on the main screen. A key with a held job acts when it is let go.

| Hold | What happens |
| --- | --- |
| `1` | next step size |
| `2` | switch side A and B |
| `3` | VFO and channel mode |
| `4` | signal meter |
| `5` | spectrum |
| `6` | transmit power |
| `7` | VOX on and off (F then `7` only) |
| `8` | dual watch |
| `9` | monitor |
| `0` | FM radio |
| `*` | scan |
| `#` | key lock |

F then `UP` or `DOWN` changes the squelch of the selected side. F then `A/B` swaps the receive and
transmit frequencies and tones, and again puts them back. F then `V/M` puts the channel into the VFO to
tune it. F then `4` opens FREQ COPY when that app is installed. F then `*` starts the tone scan.

## What the keys do while scanning

Scanning stops on a signal. `0` skips that channel or frequency until the radio is switched off, and `1`
takes all the skips back. `EXIT` stops the scan and goes back where it started. Any other key stops it
on what it found. `UP` and `DOWN` turn the scan round.

## The key help page

Hold the flashlight key for about half a second and the screen shows `KEYS` with what the keys do where
you are. `EXIT` goes back and other keys do nothing there. It works on the main screen, in the menu and
ABOUT, in any app, and while the keys are locked.

| Where you were | What the page lists |
| --- | --- |
| Main screen | the shortcuts: the held digits, `F` and a key, `*` and `#`, and the scan keys |
| Menu and ABOUT | `UP` and `DOWN`, item numbers, `MENU`, `EXIT`, `EXIT` held, `#` and the flashlight key itself |
| An app | the app's own lines, up to 21 characters a line, then `# TAP F ON/OFF` and `LAMP LIGHT` |

The app's lines come with the app, so the ones built into the radio and the ones installed from the Apps
page each say what their keys are ([Apps](apps.md) repeats them for reading away from the radio). An app
that supplies no lines shows only its name. A press of the flashlight key still works as the light.

## Monitor and the 1750 Hz tone

`=` is the side key. Its press, double press and hold actions are set in MENU then SYSTEM then BUTTON
MAP. The hold action is MONITOR by default: the squelch stays open while `=` is held, and on a key with
MONITOR set to a press it stays open until pressed again. While transmitting, `=` held sends the 1750 Hz
tone burst.

## Key lock

Hold `#` for a second. MENU then SYSTEM then LOCK PTT makes the lock hold PTT as well. AUTO LOCK does
it by itself after a while.

## Typing text

Every text field types the same way, as on an old phone: a channel name, the radio's name, an APRS call
sign, a Bluetooth serial line. The typing service is `src/ui/textentry.c`.

| Key | In a text field |
| --- | --- |
| `2` to `9` | letters, as on a phone: `2` is A B C 2, `7` is P Q R S 7. Press again within a second for the next one |
| `0` | space, then 0 |
| `1` | marks: `. - / , ? ! ' + # * ( )` |
| `#` | letters and numbers switch. A field starts in letters (`ABC` shows) |
| `*` | delete the last character |
| `UP` and `DOWN` | change the last character through what the field allows |
| `MENU` | done: save or send |
| `EXIT` | cancel |

A field offers only what it can hold. A call sign takes capitals, digits and `-`; a channel name also
takes a space and `. / + # * ( )`. While typing, `#` is the field's own F key, not the radio's.

![Typing a channel name on the keypad](img/menu_name.png)

## At power-on

| Keys held | What happens |
| --- | --- |
| `=` | the menu opens at the hidden items: REGION, TX LOCK and PC INSTALL ([The hidden menu](hidden.md)) |
| PTT-A + `=` | the cable update mode, for flashing |
| `A/B`, `V/M` or the flashlight key | KEY TEST, in builds with `ENABLE_KEYTEST=1` |

## The button map

MENU then SYSTEM then BUTTON MAP sets what six key gestures do on the main screen: `=` pressed, `=`
pressed twice, `=` held, the flashlight key pressed, and `A/B`, `V/M` and `MENU` held. The choices are
the actions (MONITOR, SCAN, A/B, VFO/MR, W/N, POWER, LAMP, DUAL WATCH, KEY LOCK, SQUELCH +, SQUELCH -,
REVERSE, CH TO VFO) and every app in the radio. A key held with nothing set works as a press. An app that
was deleted shows as NO SUCH APP.
