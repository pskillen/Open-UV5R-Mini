# Where things are stored

The radio has two flash memories. This page shows what is in each, for version 1.0.22 (layout 3).

## The chip's own flash (1 MB)

The firmware runs from here. Addresses are flash addresses. The processor sees the app area at `0x01E00000` plus the
address minus `0x4000`.

| Address | Size | What is there | Written by |
| --- | --- | --- | --- |
| `0x00000` to `0x03FFF` | 16 KB | The chip's start-up files | nothing of ours |
| `0x04000` to `0x09FFF` | 24 KB | **Core:** start-up, the cable update mode, the update installer | only a cable update |
| `0x0A000` to `0x3CFFF` | 204 KB | **System:** the radio itself | cable update, Apps page |
| `0x3D000` to `0x55FFF` | 100 KB | **Apps** flashed with the firmware | cable update, Apps page |
| `0x46000` to `0x49FFF` | 16 KB | inside that: the **run slot**, a copy of the external app you opened last | opening an app |
| `0x56000` to `0x56FFF` | 4 KB | Update journal: how far an install has come | an update |
| `0x57000` to `0x57FFF` | 4 KB | Spare sector, so a power cut loses nothing | an update |
| `0x58000` to `0x7AFFF` | 140 KB | **A system update waiting to be installed.** Otherwise its first 48 KB are the big run slot, for apps over 16 KB | an update, opening a big app |
| `0x7B000` and up | | Stock's own files, protected area with calibration data, settings area | not by the firmware, apart from the row below |
| `0xFA000` to `0xFDFFF` (NRF), `0xF9000` to `0xFCFFF` (NRFB) | 16 KB | The cable update's loader | cable update |

## The external flash (2 MB)

| Address | Size | What is there | Written by |
| --- | --- | --- | --- |
| `0x000000` to `0x007FFF` | 32 KB | The 999 memory channels | the radio, CHIRP |
| `0x008000` to `0x009FFF` | 8 KB | VFO and radio settings, as stock keeps them | the radio, CHIRP |
| `0x00A000` to `0x00A7FF` | 2 KB | DTMF codes | CHIRP |
| `0x00A800` to `0x00AFFF` | 2 KB | The radio's name and what apps keep there | the radio |
| `0x00B000` to `0x00EFFF` | 16 KB | Stock's, or unused | nothing of ours |
| `0x00F000` to `0x00FFFF` | 4 KB | **Calibration.** It exists nowhere else | **never** |
| `0x010000` to `0x0BFFFF` | 704 KB | Stock's fonts and data | nothing of ours |
| `0x0C0000` to `0x0C7FFF` | 32 KB | Power-on picture | the web page |
| `0x0C8000` to `0x0FFFFF` | 224 KB | Unused | nothing |
| `0x100000` to `0x1FFFFF` | 1 MB | **Your apps**, up to 64 of them, each with 256 bytes of saved data | the Apps page, apps |
