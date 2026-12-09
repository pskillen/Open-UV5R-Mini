/* Open-UV5R-Mini: channel zones, a table in the external flash that the radio only reads. A zone is a named set of
 * memory channels; a channel can be in several.
 *
 * The layout is MM9PDY's MMZ1 version 1 (written by Codeplug Studio), so one table serves both firmwares:
 *   0xC000  header, 64 bytes: "MMZ1", version 1, zone count 0-24, flags 0, 0, u16 999 (the slot count), zeros,
 *           and at 62 a CRC-16/XMODEM over bytes 0-61, the names and the bitmaps of the zones counted
 *   0xC200  16 bytes a zone: 12 of name (printable ASCII, zero padded), u16 member count, 0, 0
 *   0xC400  128 bytes a zone: bit n & 7 of byte n >> 3 is channel n (0-based); bits from 999 on are 0
 * The scan-set and order blocks that may follow (MMZS, MMZO) are not read. */
#ifndef APP_ZONES_H
#define APP_ZONES_H

#include <stdbool.h>
#include <stdint.h>

#define ZONES_ADDR      0xC000u
#define ZONES_NAMES     (ZONES_ADDR + 0x200u)
#define ZONES_BITS      (ZONES_ADDR + 0x400u)
#define ZONES_MAX       24u
#define ZONES_NAME_LEN  12u
#define ZONES_BITS_LEN  128u

/* The number of zones, 0 if there is no table or it fails a check. Reads up to 3.5 KB: call at start-up and after
 * programming, and keep the answer. */
unsigned ZONES_Check(void);
/* The name of zone z (0-based, below ZONES_Check's answer). */
void ZONES_Name(unsigned z, char name[ZONES_NAME_LEN + 1u]);
/* Is channel n (0-based) in zone z? */
bool ZONES_Has(unsigned z, unsigned n);
/* The next / previous filled channel of zone z from n (wrapping; n may be -1 or outside the zone), or -1 if the zone
 * has none. */
int  ZONES_Next(unsigned z, int n, int dir);

#endif
