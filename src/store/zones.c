/* Open-UV5R-Mini: channel zones. See store/zones.h. */
#include "store/zones.h"
#include "store/channels.h"
#ifndef CHANNELS_HOST_TEST
#include "driver/extflash.h"
#else                                    /* tests/zones_host.py: the flash is the test's */
static void (*s_read)(uint32_t, uint8_t *, uint32_t);
void zones_host_read(void (*read)(uint32_t, uint8_t *, uint32_t)) { s_read = read; }
void EXTFLASH_Read(uint32_t addr, uint8_t *buf, uint32_t len) { s_read(addr, buf, len); }
#endif

static uint16_t crc16(uint16_t crc, const uint8_t *p, unsigned n)
{
	while (n--) {
		crc ^= (uint16_t)(*p++ << 8);
		for (int i = 0; i < 8; i++)
			crc = (crc & 0x8000u) ? (uint16_t)((crc << 1) ^ 0x1021u) : (uint16_t)(crc << 1);
	}
	return crc;
}

static bool name_good(const uint8_t *p)
{
	unsigned n = 0;

	while (n < ZONES_NAME_LEN && p[n] >= 0x20 && p[n] <= 0x7E)
		n++;
	if (!n)
		return false;
	for (unsigned i = n; i < ZONES_NAME_LEN; i++)
		if (p[i])
			return false;
	return true;
}

unsigned ZONES_Check(void)
{
	uint8_t b[64];
	uint16_t crc, want;
	unsigned count;

	EXTFLASH_Read(ZONES_ADDR, b, sizeof b);
	count = b[5];
	if (b[0] != 'M' || b[1] != 'M' || b[2] != 'Z' || b[3] != '1' || b[4] != 1 || count > ZONES_MAX || b[6]
	    || (unsigned)(b[8] | b[9] << 8) != CHANNEL_COUNT)
		return 0;
	want = (uint16_t)(b[62] | b[63] << 8);
	crc = crc16(0, b, 62);
	for (unsigned z = 0; z < count; z++) {
		EXTFLASH_Read(ZONES_NAMES + 16u * z, b, 16);
		if (!name_good(b))
			return 0;
		crc = crc16(crc, b, 16);
	}
	for (unsigned z = 0; z < count; z++)
		for (unsigned at = 0; at < ZONES_BITS_LEN; at += sizeof b) {
			EXTFLASH_Read(ZONES_BITS + ZONES_BITS_LEN * z + at, b, sizeof b);
			/* the second half ends in channel 999's bit, which there is no channel for, and 3 spare bytes */
			if (at && ((b[124 - 64] & 0x80) || b[125 - 64] || b[126 - 64] || b[127 - 64]))
				return 0;
			crc = crc16(crc, b, sizeof b);
		}
	return crc == want ? count : 0;
}

void ZONES_Name(unsigned z, char name[ZONES_NAME_LEN + 1u])
{
	EXTFLASH_Read(ZONES_NAMES + 16u * z, (uint8_t *)name, ZONES_NAME_LEN);
	name[ZONES_NAME_LEN] = 0;
}

bool ZONES_Has(unsigned z, unsigned n)
{
	uint8_t b;

	if (z >= ZONES_MAX || n >= CHANNEL_COUNT)
		return false;
	EXTFLASH_Read(ZONES_BITS + ZONES_BITS_LEN * z + (n >> 3), &b, 1);
	return (b >> (n & 7u)) & 1u;
}

int ZONES_Next(unsigned z, int n, int dir)
{
	if (n < 0 && dir < 0)
		n = 0;                           /* "before the first": down starts at the last */
	for (unsigned k = 1; k <= CHANNEL_COUNT; k++) {
		int m = (n + dir * (int)k) % (int)CHANNEL_COUNT;
		if (m < 0)
			m += (int)CHANNEL_COUNT;
		if (ZONES_Has(z, (unsigned)m) && CHANNEL_Next(m - 1, +1) == m)    /* in the zone, and filled */
			return m;
	}
	return -1;
}
