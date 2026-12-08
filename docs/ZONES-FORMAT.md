# MM9PDY zone table format (`MMZ1` v1, scan sets `MMZS` v1, zone order `MMZO` v1)

This page is the format document of the MM9PDY firmware, shared with Open-UV5R-Mini (the document and the golden
vectors are shared, the code is not). The vectors are in `tests/vectors/` (`mmz1-v1.json`, `mmzs-v1.json`,
`mmzo-v1.json`) and `tests/zones_host.py` runs the system's code against them. Where the text below says "the firmware",
read the MM9PDY firmware, `tools/mmz1.py` and `tools/test_mmz1.py` belong to that project, and `spi-nor-map` is its
flash map. What Open-UV5R-Mini does differently is the next section.

## What Open-UV5R-Mini does with it

| | |
|---|---|
| Who reads the table | The system (`src/app/zones.c`) reads only the member bitmaps at `0xC400` and the scan bits of the `MMZS` block. The ZONES app checks everything else (magic, version, flags, names, pad bits, both CRCs, the `MMZS` rules) and tells the system which zone each side is in. Without the app having looked at a table, both sides stay in ALL CHANNELS. |
| Zone number | 0 is ALL CHANNELS, 1-24 are the table's zones 0-23. |
| Each side's zone | Kept in a 32-byte record at `0xA920` (`STORE_LO + 9 * 32`), written only by the feature table's `set`: `'Z'`, `1`, the zone of A and B, the **stamp**, the scan value of A and B (u16 LE), 0 to byte 30, byte 31 = `0x5A` + the sum of bytes 0-30. The stamp is the table's CRC field (`0xC03E`, u16 LE) in the low half and the scan block's CRC field (`0xC04E`, u16 LE) in the high half, as read. The record is applied at power-on and after programming only when its stamp is the table's now, so a table Studio rewrote differently is not covered by the old record. The `0xB000` log of the MM9PDY firmware ("The radio's own state", below) is not used. |
| Scan value of a side | `0xFFFF`: no scan sets (a member with SCAN ADD scans; with none, every live member). `0xFFFE`: every member scans (kind 0). Else the bit offset of the zone's first bit in the `MMZS` data (kind 1). |
| Order | `MMZO` is not read. Up, Down and the scan visit a zone's live members in slot order. |
| Writes | The system never writes `0xC000-0xCFFF`. Programming mode (Studio) does. |

The system reads the stream's byte at `o = 22 + ((offset + k) >> 3)`: `0xC040 + o` for `o < 448`, else `0xC380 + o - 448`,
for the member of rank *k* (members as written, live or not).

Zones on the UV-5R Mini live in a 4 KiB table in the external SPI NOR at `0xC000–0xCFFF` (assigned to MM9PDY data,
DEC11; see its `spi-nor-map` document). Codeplug Studio writes it over the clone protocol; the patched firmware only
reads it. This page is the contract between them. **A change is a new version, never an edit of v1.** Each zone's
scan set lives in a separate `MMZS` block in the same sector ([Scan sets](#scan-sets-mmzs-v1)), and each zone's own
channel order in an `MMZO` block after it ([Zone order](#zone-order-mmzo-v1)); `MMZ1` v1 readers never read either.

The reference codec is `tools/mmz1.py`, the golden vectors `tools/vectors/mmz1-v1.json` (the table) and
`tools/vectors/mmzs-v1.json` (the scan sets; written by `tools/mmzs_vectors.py`), `tools/vectors/mmzo-v1.json` (the
zone order; written by `tools/mmzo_vectors.py`), synthetic data only, the tests
`tools/test_mmz1.py`. Firmware tests and Studio's tests use the same vectors.

Clone protocol facts the format rests on: `W` frames are 64 B; **a `W` whose address has its low 12 bits zero erases
the 4 KiB sector first**, any other `W` only programs. After a session that wrote anything the radio resets (read from
code, not yet seen on a radio), so the firmware reloads the table at the next boot. Factory reset erases only
`0x0000–0x7FFF`, so the table survives it.

## Map

| Range | Size | Content | Written by |
|---|---|---|---|
| `0xC000–0xC03F` | 64 | Header (one frame) | Studio, **first** (its `W` erases the sector) |
| `0xC040–0xC1FF` | 448 | Scan-set stream, part 1 ([Scan sets](#scan-sets-mmzs-v1), then [Zone order](#zone-order-mmzo-v1)) | Studio, after the table; `FF` when it writes no scan sets |
| `0xC200–0xC37F` | 384 | 24 name records × 16 B; zone *i* at `0xC200 + 16i` | Studio |
| `0xC380–0xC3FF` | 128 | Scan-set stream, part 2 | Studio, after the table |
| `0xC400–0xCFFF` | 3,072 | 24 member bitmaps × 128 B; zone *i* at `0xC400 + 128i` | Studio |

## Header

At `0xC000`, 64 B.

| Bytes | Content |
|---|---|
| 0–3 | magic `MMZ1` (`4D 4D 5A 31`) |
| 4 | version `1` |
| 5 | zone count *N*, 0–24 |
| 6 | flags, `0` (a reader rejects any set bit) |
| 7 | `0` |
| 8–9 | slot count `999`, u16 LE (any other value is rejected) |
| 10–61 | `00` |
| 62–63 | table CRC, u16 LE |

The table CRC is CRC-16/XMODEM (poly `0x1021`, init `0`, no reflection, no final XOR; check value `0x31C3` over
`"123456789"`) over header bytes 0–61, then name records 0..*N*−1 (16 B each), then bitmaps 0..*N*−1 (128 B each).

The **generation** is the CRC with `0x0000` mapped to `0x0001` and `0xFFFF` to `0xFFFE`, so an identical rewrite keeps
the radio's saved zones. *N* = 0 is a valid "no zones" table (how Studio retires an old one).

## Name record

At `0xC200 + 16i`, for *i* < *N*.

| Bytes | Content |
|---|---|
| 0–11 | name: ASCII `0x20–0x7E`, `00`-padded, 1–12 characters, nothing but `00` after the first `00` |
| 12–13 | member count, u16 LE, 1–999 (informational; the reader does not trust it) |
| 14 | flags, `0` |
| 15 | `0` |

## Member bitmap

At `0xC400 + 128i`. Slot *n* (CH-001 = 0) is bit `n & 7` of byte `n >> 3`, LSB first (the convention of the stock live
and SCAN ADD bitmaps). Bytes 0–124 carry slots 0–999; bit 7 of byte 124 (slot 999 does not exist) and bytes 125–127 are
`00`. A zone is a set; members are visited in slot order.

## Reader rules (firmware)

- An all-`FF` header means no table.
- Otherwise check magic, version 1, flags 0, *N* ≤ 24, slot count 999, every name valid, every bitmap's pad bits zero,
  and the CRC. **Any failure means no table** (the radio is stock).
- The radio never writes `0xC000–0xCFFF`.
- A zone with no live member is not offered (a runtime rule, not the codec's).

## Writer rules (Studio)

- Build everything from the project, never from a radio read.
- In one session, after the stock regions: the header frame first, then the name frames (⌈*N*/4⌉, from `0xC200`), then
  each zone's two bitmap frames, lower first. Frames for *i* ≥ *N* are not written; the scan-set stream is written
  only as its own rules below say.
- An interrupted write leaves the old table (cut before `0xC000`), an erased sector, or a header whose CRC fails over
  part-written data: never wrong zones.
- Write cost is 1 + ⌈*N*/4⌉ + 2*N* frames (55 at 24 zones).
- **Allowed addresses**, MM9PDY target: the stock set (64-B frames in `0x0000–0x803F`, `0x9000–0x903F`,
  `0xA000–0xA1BF`) plus 64-B frames at 64-aligned `0xC000–0xCFC0`. Refused: anything in `0xB000–0xBFFF` and
  `0xD000–0xFFFF`, an unaligned address, a length other than 64. The stock target never touches `0xC000–0xCFFF`.

## Scan sets (`MMZS` v1)

Each zone's **scan set** (what Scan visits in that zone, "Scan in this zone" in Studio) lives in a block that `MMZ1` v1
readers never read. The `MMZ1` v1 table above is unchanged; a radio without scan-set support, or a sector without the
block, scans zones as the 1.0.0 release did. MM9PDY builds from 1.1.0 read the block.

**Why this is still v1** (D145). Every byte the `MMZ1` v1 table defines, and every v1 reader rule, is unchanged. v1
reserved this space for per-zone options, and its readers (the 1.0.0 firmware on both code bases, Studio, `mmz1.py`)
never read it, so a 1.0.0 radio given scan sets keeps its zones. The block carries its own magic and version: a change
to it is `MMZS` v2.

### The stream

The 576 bytes `0xC040–0xC1FF` (448) then `0xC380–0xC3FF` (128) form one byte sequence. Stream offset *o* is at
`0xC040 + o` for *o* < 448, else at `0xC380 + (o − 448)`.

### Block

At stream offset 0.

| Offset | Content |
|---|---|
| 0–3 | magic `MMZS` (`4D 4D 5A 53`) |
| 4 | version `1` |
| 5 | zone count *N*, equal to the table's |
| 6 | flags, `0` |
| 7 | `0` |
| 8–9 | the table's generation, u16 LE |
| 10–11 | data length *L* in bytes, u16 LE, 0–554 |
| 12–13 | `0` |
| 14–15 | block CRC, u16 LE: CRC-16/XMODEM (as the table's) over stream bytes 0–13, then 16 to 22 + *L* − 1 |
| 16–21 | zone kinds, 2 bits per zone: zone *i* at bits `2(i & 3)` of byte `16 + (i >> 2)`. **0** every member is in the set; **1** the set is in the member bits; 2 and 3 reserved. Zones *i* ≥ *N* are 0 |
| 22 to 22 + *L* − 1 | member bits |

**Member bits.** For each zone of kind 1, in zone order, *M*ᵢ bits, where *M*ᵢ is the number of set bits in zone *i*'s
member bitmap (its members as written, live or not). Bit *k* of zone *i* is the zone's *k*-th member in slot order:
1 = in the scan set, 0 = skipped. Bits are packed continuously from the first data byte, LSB first (bit *b* of the
data is bit `b & 7` of byte `b >> 3`), zone after zone with no alignment. *L* = ⌈Σ *M*ᵢ / 8⌉ exactly; the unused high
bits of the last byte are 0. Because the bits follow the bitmap as written, deleting or re-creating a channel on the
radio never shifts a set.

**Capacity.** 554 data bytes, **4,432 member bits** across the zones of kind 1. A zone of kind 0 costs nothing, so
the limit is only reached by zones that skip something.

**Generation.** Bytes 8–9 bind the block to one table: a write that changes any name or membership changes the table
CRC and so its generation, and a block left from an earlier write no longer matches.

### Reader rules (firmware)

- The block is read only after the table passed every v1 check.
- An all-`FF` stream (no magic) means **no scan sets**: the table scans as the 1.0.0 release did.
- Otherwise check magic, version 1, *N* equal to the table's, flags 0, bytes 7, 12 and 13 zero, generation equal to
  the table's, *L* ≤ 554, no kind 2 or 3, kind 0 for zones ≥ *N*, *L* = ⌈Σ *M*ᵢ / 8⌉ over the kind-1 zones, the last
  byte's pad bits 0, and the CRC. **Any failure means no scan sets** (the zones still load).
- With a valid block every zone has a set: kind 0 every member, kind 1 its bits. The radio never writes the stream.

### Writer rules (Studio)

- Write a block **whenever the table is written**, in the same session, **after** the table's frames (header, names,
  bitmaps), never on its own: the 64 B frames covering stream bytes 0 to 22 + *L* − 1, in address order (`0xC040`, …
  `0xC1C0`, then `0xC380`, `0xC3C0`). Bytes past the block in its last frame are `FF` (or the order block's, when
  one follows: [Zone order](#zone-order-mmzo-v1)).
- **Fill rule.** A zone with every member included is kind 0. Otherwise, in zone order, a zone is kind 1 when its
  *M*ᵢ bits fit in what is left of the 4,432; a zone that doesn't fit is **kind 0 and scans every member** (D146), and
  Studio's "room exceeded" warning names it. Later zones are still tried.
- Cost: ⌈(22 + *L*)/64⌉ frames when 22 + *L* ≤ 448, else 7 + ⌈(22 + *L* − 448)/64⌉; 1 to 9.
- An interrupted write leaves the old table and block, an erased sector, a table whose CRC fails, or a valid table
  whose block fails its checks (it scans as the 1.0.0 release did until the next write): never wrong sets.
- Allowed addresses are unchanged (64 B frames at 64-aligned `0xC000–0xCFC0`). No stream frame is at a 4 KiB boundary,
  so none erases.

In the codec, `encode(zones, sets)` takes one entry per zone, `None` (every member) or one boolean per member in slot
order; `sets=None` writes the table alone, byte for byte as before. `fill` returns the kinds and the zones that fell
back, `decode_sets` the kinds and each zone's include list, or the reason there are no scan sets.

## Zone order (`MMZO` v1)

Each zone's **order** (the order Up, Down and Scan visit its channels in) lives in a block after the `MMZS` block in
the same stream. Without it a zone is visited in slot order, as `MMZ1` v1 says. `MMZ1` v1 and `MMZS` v1 are
unchanged, and their readers never read this block (D155): a radio without zone-order support keeps its zones and
scan sets and shows each zone in slot order. The block carries its own magic and version: a change to it is `MMZO` v2.

### Where

At stream offset **16 × ⌈(22 + *L*ₛ)/16⌉**, where *L*ₛ is the `MMZS` block's data length (bytes 10–11): the first
multiple of 16 at or past the end of the `MMZS` block, which always starts at offset 0 and is 22 + *L*ₛ bytes. Stream
bytes between the two blocks are `FF`. Because `MMZS` must be valid for the order to be read, the offset is always
defined; a writer that writes the order always writes `MMZS` too (D145).

The block's 22 head bytes must fit the stream: offset + 22 ≤ 576, so **the block exists only when *L*ₛ ≤ 522**
(offset ≤ 544). A larger `MMZS` block leaves no room, no order block is written, and every zone is visited in slot
order.

### Block

| Offset in the block | Content |
|---|---|
| 0–3 | magic `MMZO` (`4D 4D 5A 4F`) |
| 4 | version `1` |
| 5 | zone count *N*, equal to the table's |
| 6 | flags, `0` |
| 7 | `0` |
| 8–9 | the table's generation, u16 LE |
| 10–11 | data length *L* in bytes, u16 LE, at most 576 − offset − 22 (522 when *L*ₛ ≤ 10) |
| 12–13 | `0` |
| 14–15 | block CRC, u16 LE: CRC-16/XMODEM (as the table's) over block bytes 0–13, then 16 to 22 + *L* − 1 |
| 16–21 | zone kinds, 2 bits per zone: zone *i* at bits `2(i & 3)` of byte `16 + (i >> 2)`. **0** slot order; **1** the order is in the entries; 2 and 3 reserved. Zones *i* ≥ *N* are 0 |
| 22 to 22 + *L* − 1 | entries |

**Entries.** For each zone of kind 1, in zone order, *M*ᵢ entries of *w*ᵢ = ⌈log₂ *M*ᵢ⌉ bits, where *M*ᵢ is the number
of set bits in zone *i*'s member bitmap (its members as written, live or not, as in `MMZS`). Entry *j* is the
slot-order index (0 to *M*ᵢ − 1) of the zone's *j*-th member in zone order: a zone written as CH-008, CH-001, CH-003
has members 0, 2, 7 in slot order and entries 2, 0, 1. The entries of a zone must be a permutation of 0..*M*ᵢ − 1.
Each entry is packed bit 0 first, continuously from the first data byte, LSB first (bit *b* of the data is bit `b & 7`
of byte `b >> 3`), entry after entry and zone after zone with no alignment. *L* = ⌈Σ *M*ᵢ *w*ᵢ / 8⌉ exactly; the
unused high bits of the last byte are 0. A zone of one member has no order to keep: kind 1 needs *M*ᵢ ≥ 2.

Because entries index the zone's members in slot order, the `MMZS` bits keep their meaning (bit *k* is still the
*k*-th member in slot order), and deleting or re-creating a channel on the radio shifts neither block.

**Capacity.** What `MMZS` leaves: 576 − 16 × ⌈(22 + *L*ₛ)/16⌉ − 22 data bytes, **522 bytes (4,176 entry bits)** when
`MMZS` holds at most 10 bytes, none when it holds more than 522. A zone of kind 0 costs nothing. A zone of *M* members
needs *M* ⌈log₂ *M*⌉ bits: about 80 B for 17 zones of about 10 members (4 bits each); the largest zone that can keep
its order is 464 members (9 bits each, 4,176 bits), so a zone of 465 or more members is always visited in slot order.

**Generation.** As in `MMZS`: bytes 8–9 bind the block to one table, so a block left from an earlier write no longer
matches.

### Reader rules (firmware)

- The block is read only after the table passed every v1 check **and the `MMZS` block passed every check**. An
  invalid or absent `MMZS` block means no scan sets and **no order**.
- When `MMZS`'s *L*ₛ is over 522 there is no block.
- An `FF` block head (22 bytes) means no order: every zone in slot order.
- Otherwise check magic, version 1, *N* equal to the table's, flags 0, bytes 7, 12 and 13 zero, generation equal to
  the table's, *L* ≤ 576 − offset − 22, no kind 2 or 3, kind 0 for zones ≥ *N*, no kind 1 for a zone of one member,
  *L* = ⌈Σ *M*ᵢ *w*ᵢ / 8⌉ over the kind-1 zones, the last byte's pad bits 0, the CRC, and that every kind-1 zone's
  entries are a permutation. **Any failure means every zone in slot order**, never part of the block: the zones and
  scan sets still load.
- A kind-1 zone whose entries are 0, 1, 2, … (its order equals slot order) is valid: read it like any other kind-1
  zone. Writers write such a zone as kind 0 instead, but a reader must not reject it.
- With a valid block a kind-0 zone is visited in slot order, a kind-1 zone in its entries' order, skipping members
  that are not live (and, in a scan, not in the scan set). The radio never writes the stream.
- Stepping from a channel that is not in the zone (direct entry, or a scan started outside it) moves to the nearest
  member in slot order in the step's direction, then follows the zone's order from there (D156; firmware behaviour,
  not the codec's).

### Writer rules (Studio)

- Write the block **whenever the table is written**, after `MMZS`, in the same session, never on its own, even when
  every zone is in slot order (*L* = 0). The stream frames then cover bytes 0 to offset + 22 + *L* − 1 (both blocks
  and the `FF` bytes between them) in address order; bytes past the block in its last frame are `FF`.
- **Fill rule: scan sets first** (D155). Fill `MMZS` by its own rule; the order block gets what is left. A zone whose
  order equals slot order (every zone of one member included) is kind 0. Otherwise, in zone order, a zone is kind 1
  when its *M*ᵢ *w*ᵢ bits fit in what is left; a zone that doesn't fit is **kind 0 and visited in slot order**, and
  Studio's warning names it (D146's pattern). Later zones are still tried. When `MMZS` leaves no room for the block,
  every zone with an order of its own falls back and no block is written.
- Cost: the stream's frames, 1 to 9 in all; ⌈(offset + 22 + *L*)/64⌉ when that end is ≤ 448, else 7 + ⌈(offset + 22 +
  *L* − 448)/64⌉.
- An interrupted write leaves the old table and blocks, an erased sector, a table whose CRC fails, or a valid table
  whose blocks fail their checks (slot order, and no scan sets if `MMZS` fails too, until the next write): never a
  wrong order.
- Allowed addresses are unchanged. No stream frame erases.

In the codec, `encode(zones, sets, ordered=True)` writes both blocks and takes each zone's slot list as given as its
order (`sets=None` then means every member scans); without `ordered` the output is byte for byte as before.
`fill_order` returns the kinds and the zones that fell back, `decode_order` the kinds and each zone's slots in visiting
order, or the reason every zone is in slot order.

## The radio's own state

Not written by Studio; recorded here for the codec. The stock current-channel log at `0xB000`
(`spi-nor-map`, wear-levelled logs) has 16-B slots
`{u16 channel A, u16 channel B, u16 (RAM 0x19928), 8 × 00, u16 CRC}`, the CRC being CRC-16/XMODEM over bytes 0–13;
stock reads only bytes 0–5. Zones use bytes 6–13:

| Byte | Content |
|---|---|
| 6 | marker `0x5A` (stock writes `00`) |
| 7 | zone side A (`0` = All, 1–*N* = index + 1) |
| 8 | zone side B |
| 9 | `0` |
| 10–11 | table generation, u16 LE |
| 12–13 | `0` |

`state_bytes` and `parse_state` in the codec build and read these eight bytes.
