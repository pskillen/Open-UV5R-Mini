# Flash memory map

The radio has two flash memories. This page shows what is in each, for version 1.0.23 (layout 4). For 1.0.22, pick it
in the version menu at the top.

## Internal flash (AC695N, 1 MB)

The firmware runs from here. Addresses are flash addresses. The processor sees the app area at `0x01E00000` plus the
address minus `0x4000`.

The two kinds of radio differ from `0x7C000` up. The external flash is the same on both. In stock firmware, holding {{8}} at power-on shows which kind a radio is.

:::tab NRF (stock V0.27)

| Address | Size | What is there | Written by |
| --- | --- | --- | --- |
| `0x00000` to `0x03FFF` | 16 KB | The chip's start-up files | nothing of ours |
| `0x04000` to `0x09FFF` | 24 KB | **Core:** start-up, the cable update mode, the update installer | only a cable update |
| `0x0A000` to `0x55FFF` | 304 KB | **System:** the radio itself | cable update, Apps page |
| `0x56000` to `0x6CFFF` | 92 KB | **Apps** flashed with the firmware | cable update, Apps page |
| `0x5A000` to `0x5DFFF` | 16 KB | inside that: the **run slot**, a copy of the external app you opened last | opening an app |
| `0x6D000` to `0x6DFFF` | 4 KB | Update journal: how far an install has come | an update |
| `0x6E000` to `0x6EFFF` | 4 KB | Spare sector, so a power cut loses nothing | an update |
| `0x6F000` to `0x7AFFF` | 48 KB | **Big run slot**, for apps over 16 KB | opening a big app |
| `0x7B000` to `0x7BFFF` | 4 KB | The end of stock's own image | not by the firmware |
| `0x7C000` to `0x92FFF` | 92 KB | Voice prompts and tones, written at the factory (protected area) | **never** |
| `0x93000` to `0x93FFF` | 4 KB | Data of this one radio, written at the factory (protected area) | **never** |
| `0x94000` to `0xF9FFF` | 408 KB | Settings area (`VM`) | not by the firmware |
| `0xFA000` to `0xFDFFF` | 16 KB | The cable update's loader, at the end of the settings area | cable update |
| `0xFE000` to `0xFEFFF` | 4 KB | Bluetooth information (`BTIF`) | not by the firmware |
| `0xFF000` to `0xFFFFF` | 4 KB | `key_mac` | not by the firmware |

:::tab NRFB (stock V0.04 or V0.05)

| Address | Size | What is there | Written by |
| --- | --- | --- | --- |
| `0x00000` to `0x03FFF` | 16 KB | The chip's start-up files | nothing of ours |
| `0x04000` to `0x09FFF` | 24 KB | **Core:** start-up, the cable update mode, the update installer | only a cable update |
| `0x0A000` to `0x55FFF` | 304 KB | **System:** the radio itself | cable update, Apps page |
| `0x56000` to `0x6CFFF` | 92 KB | **Apps** flashed with the firmware | cable update, Apps page |
| `0x5A000` to `0x5DFFF` | 16 KB | inside that: the **run slot**, a copy of the external app you opened last | opening an app |
| `0x6D000` to `0x6DFFF` | 4 KB | Update journal: how far an install has come | an update |
| `0x6E000` to `0x6EFFF` | 4 KB | Spare sector, so a power cut loses nothing | an update |
| `0x6F000` to `0x7AFFF` | 48 KB | **Big run slot**, for apps over 16 KB | opening a big app |
| `0x7B000` to `0x7BFFF` | 4 KB | The end of stock's own image | not by the firmware |
| `0x7C000` to `0x94FFF` | 100 KB | Factory files and data of this one radio (protected area) | **never** |
| `0x95000` to `0xF8FFF` | 400 KB | Settings area (`VM`) | not by the firmware |
| `0xF9000` to `0xFCFFF` | 16 KB | The cable update's loader, at the end of the settings area | cable update |
| `0xFD000` to `0xFDFFF` | 4 KB | Outside the settings area | not by the firmware |
| `0xFE000` to `0xFEFFF` | 4 KB | Bluetooth information (`BTIF`) | not by the firmware |
| `0xFF000` to `0xFFFFF` | 4 KB | `key_mac` | not by the firmware |

:::

## External SPI NOR (GT25Q16, 2 MB)

| Address | Size | What is there | Written by |
| --- | --- | --- | --- |
| `0x000000` to `0x007FFF` | 32 KB | The 999 memory channels | the radio, CHIRP, apps |
| `0x008000` to `0x009FFF` | 8 KB | VFO and radio settings, as stock keeps them | the radio, CHIRP |
| `0x00A000` to `0x00A7FF` | 2 KB | DTMF codes | CHIRP |
| `0x00A800` to `0x00AFFF` | 2 KB | The radio's name and what apps keep there | the radio |
| `0x00B000` to `0x00EFFF` | 16 KB | Stock's, or unused | nothing of ours |
| `0x00F000` to `0x00FFFF` | 4 KB | **Calibration.** It exists nowhere else | **never** |
| `0x010000` to `0x0BFFFF` | 704 KB | Stock's fonts and data | nothing of ours |
| `0x0C0000` to `0x0C7FFF` | 32 KB | Power-on picture | the web page |
| `0x0C9000` to `0x0FFFFF` | 220 KB | **A system update waiting to be installed** | an update |
| `0x100000` to `0x1FFFFF` | 1 MB | **Your apps**, up to 64 of them, each with 256 bytes of saved data | the Apps page, apps |

The update area does not take room from your apps.

## Changes from 1.0.22

| | 1.0.22 | 1.0.23 |
| --- | --- | --- |
| System | 204 KB | 304 KB |
| Apps in the chip's flash | 100 KB | 92 KB |
| Where a system update waits | the chip's flash, shared with the big run slot | the external flash |
| Big run slot | 48 KB, in the update's area | 48 KB, of its own |
| Core | reads the update from the chip's flash | reads it from the external flash |

Because the parts moved, going from 1.0.22 to 1.0.23 needs one cable update.
