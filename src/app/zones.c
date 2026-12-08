/* Open-UV5R-Mini: zones, the system's part. See app/zones.h and docs/ZONES-FORMAT.md.
 *
 * Reads two things from the external flash and never writes the table: the member bitmaps at 0xC400 (24 of 128 bytes,
 * slot n is bit n & 7 of byte n >> 3) and the scan bits in the MMZS block at 0xC040. It trusts a table only when the
 * saved record's stamp is the table's CRC fields now: the ZONES app checks the table, then saves the stamp.
 *
 * The record, 32 bytes at 0xA920 (STORE_Put keeps the rest of the 0xA000 sector):
 *   0 'Z'   1 version 1   2-3 zone of side A, B (0-24)   4-7 stamp, u32 LE   8-11 scan value of A, B, u16 LE
 *   12-30 0   31 0x5A + the sum of bytes 0-30 */
#include "app/zones.h"
#if ZONES_ENABLE
#include "driver/extflash.h"
#include "store/settings.h"

#define TABLE 0xC000u
#define REC (STORE_LO + 9u * 32u)      /* after the name (0xA800) and the mode record (0xA900) */

static uint8_t  s_zone[2];             /* each side's zone: 0 ALL CHANNELS, 1-24 */
static uint16_t s_zscan[2];            /* each side's scan value */

static uint8_t rd1(uint32_t a)
{
	uint8_t b;

	EXTFLASH_Read(a, &b, 1);
	return b;
}

static bool zone_has(uint8_t z, unsigned n)
{
	return rd1(TABLE + 0x400u + 128u * (z - 1u) + (n >> 3)) >> (n & 7) & 1u;
}

/* The record, and whether it holds: the stamp it was saved with is in r[4..7]. */
static bool rec_get(uint8_t r[32])
{
	uint8_t s = 0x5A;

	EXTFLASH_Read(REC, r, 32);
	for (unsigned i = 0; i < 31; i++)
		s = (uint8_t)(s + r[i]);
	return r[0] == 'Z' && r[1] == 1 && r[2] <= 24 && r[3] <= 24 && r[31] == s;
}

void ZONES_Load(void)
{
	uint8_t r[32], b[18];
	bool ok = rec_get(r);

	EXTFLASH_Read(TABLE + 0x3E, b, sizeof b);
	ok = ok && r[4] == b[0] && r[5] == b[1] && r[6] == b[16] && r[7] == b[17];
	for (unsigned i = 0; i < 2; i++) {
		s_zone[i] = ok ? r[2 + i] : 0;
		s_zscan[i] = ok ? (uint16_t)(r[8 + 2 * i] | r[9 + 2 * i] << 8) : ZONE_SCAN_NONE;
	}
}

int ZONES_Next(uint8_t side, int n, int dir)
{
	uint8_t z = s_zone[side];
	int first = CHANNEL_Next(n, dir), m = first;

	if (!z)
		return first;                  /* ALL CHANNELS: today's call */
	while (m >= 0) {
		if (zone_has(z, (unsigned)m))
			return m;
		if ((m = CHANNEL_Next(m, dir)) == first)
			break;
	}
	s_zone[side] = 0;                  /* no live member left: ALL CHANNELS until the next restore or pick */
	return first;
}

bool ZONES_ScanMap(uint8_t side, uint8_t map[125])
{
	uint8_t z = s_zone[side];
	uint16_t sc = s_zscan[side];
	bool any = false;

	if (!z)
		return false;
	for (uint8_t pass = 0; pass < 2 && !any; pass++) {
		unsigned k = 0;                /* rank among the members as written, live or not */
		for (unsigned n = 0; n < CHANNEL_COUNT; n++) {
			Channel_t ch;
			bool in = false;

			if (!(n & 7))
				map[n >> 3] = 0;
			if (zone_has(z, n)) {
				if (CHANNEL_Load((uint16_t)n, &ch)) {
					unsigned b = sc + k, o = 22u + (b >> 3);
					in = sc == ZONE_SCAN_NONE ? (ch.scan || pass)
					   : (sc == ZONE_SCAN_ALL || (o < 576u && (rd1(o < 448u ? TABLE + 0x40u + o : TABLE + 0x380u + o - 448u) >> (b & 7) & 1u)));
				}
				k++;
			}
			if (in) {
				map[n >> 3] |= (uint8_t)(1u << (n & 7));
				any = true;
			}
		}
		if (sc != ZONE_SCAN_NONE)
			break;                     /* the second pass is the 1.0.0 rule: no member has SCAN ADD, all scan */
	}
	if (!any)
		s_zone[side] = 0;              /* no live member: ALL CHANNELS, as ZONES_Next has it */
	return any;
}

bool ZONES_Read(uint16_t off, void *buf, uint16_t len)
{
	if ((uint32_t)off + len > 4096u)
		return false;
	EXTFLASH_Read(TABLE + off, buf, len);
	return true;
}

uint8_t ZONES_Get(uint8_t side, uint32_t *stamp)
{
	uint8_t r[32];

	*stamp = rec_get(r) ? (uint32_t)(r[4] | r[5] << 8 | r[6] << 16 | (uint32_t)r[7] << 24) : 0;
	return side < 2 ? s_zone[side] : 0;
}

bool ZONES_Set(uint8_t side, uint8_t zone, uint16_t scan, uint32_t stamp)
{
	uint8_t r[32] = { 'Z', 1 }, s = 0x5A;

	if (side > 1 || zone > 24 || (scan >= 4432u && scan < ZONE_SCAN_ALL))
		return false;                  /* a scan value is a bit offset in the 4,432 member bits, or NONE, or ALL */
	s_zone[side] = zone;
	s_zscan[side] = scan;
	r[2] = s_zone[0];
	r[3] = s_zone[1];
	for (unsigned i = 0; i < 4; i++)
		r[4 + i] = (uint8_t)(stamp >> 8 * i);
	for (unsigned i = 0; i < 4; i++)
		r[8 + i] = (uint8_t)(s_zscan[i >> 1] >> 8 * (i & 1));
	for (unsigned i = 0; i < 31; i++)
		s = (uint8_t)(s + r[i]);
	r[31] = s;
#if SETTINGS_ENABLE_SAVE
	return STORE_Put(REC, r) == 0;
#else
	return false;
#endif
}
#endif
