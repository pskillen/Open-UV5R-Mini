/* PC test of app/zones.c, the system's part of zones: it runs the real zones.c and store/channels.c on a fake 2 MB
 * external flash and is driven by tests/zones_host.py, and by tests/studio_host.mjs on the flash a Studio write left.
 *
 *   zones_host [--flash FILE]     commands on stdin, one per line, the answers on stdout
 *
 *   w ADDR HEX      put bytes into the flash as they are (the test's own set-up, not a program)
 *   rd ADDR LEN     the bytes, in hex
 *   load            ZONES_Load()
 *   next S N DIR    ZONES_Next(S, N, DIR)                       -> next RESULT
 *   scan S          ZONES_ScanMap(S, map), the map first 0xAA   -> scan 0|1 HEX (125 bytes)
 *   get S           ZONES_Get(S, &stamp)                        -> get ZONE STAMP
 *   set S Z SCAN ST ZONES_Set(S, Z, SCAN, ST)                   -> set 0|1
 *   zread OFF LEN   ZONES_Read(OFF, ...)                        -> zread 0|1 HEX
 *   stamp           the table's stamp as the app would take it  -> stamp VALUE (CRC fields at 0xC03E and 0xC04E)
 *   fail N          the Nth next erase or program from now fails (0: none)
 *   dump FILE       the whole flash to FILE
 *   stats           -> stats ERASES PROGRAMS REFUSED BAD (REFUSED: outside the fence; BAD: a program that needed a 0 to 1)
 *
 * Nothing here is Baofeng's code. */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "app/zones.h"
#include "driver/extflash.h"

#define FLASH 0x200000u
static uint8_t s_f[FLASH];
static unsigned s_erases, s_programs, s_refused, s_bad;
static int s_fail;

void EXTFLASH_Read(uint32_t addr, uint8_t *buf, uint32_t len)
{
	if ((uint64_t)addr + len <= FLASH)
		memcpy(buf, s_f + addr, len);
	else
		memset(buf, 0xFF, len);
}

/* The same fence as driver/extflash.c for what this test can reach: 0x0000-0xAFFF and the zones sector. */
static bool fenced(uint32_t a, uint32_t len)
{
	return a + len <= EXTFLASH_WRITE_HI || (a >= EXTFLASH_ZONES_LO && a + len <= EXTFLASH_ZONES_HI);
}

static bool failing(void)
{
	return s_fail && --s_fail == 0;
}

int EXTFLASH_Erase4K(uint32_t addr)
{
	if (!fenced(addr & ~0xFFFu, 0x1000u)) {
		s_refused++;
		return -1;
	}
	if (failing())
		return -1;
	s_erases++;
	memset(s_f + (addr & ~0xFFFu), 0xFF, 0x1000u);
	return 0;
}

int EXTFLASH_Program(uint32_t addr, const uint8_t *buf, uint32_t len)
{
	if (!fenced(addr, len)) {
		s_refused++;
		return -1;
	}
	if (failing())
		return -1;
	s_programs++;
	for (uint32_t i = 0; i < len; i++) {
		if ((s_f[addr + i] & buf[i]) != buf[i])
			s_bad++;
		s_f[addr + i] &= buf[i];
	}
	return 0;
}

static void hex_out(const uint8_t *p, unsigned n)
{
	for (unsigned i = 0; i < n; i++)
		printf("%02x", p[i]);
}

int main(int argc, char **argv)
{
	char line[16384];

	memset(s_f, 0xFF, sizeof s_f);
	for (int i = 1; i + 1 < argc; i++)
		if (!strcmp(argv[i], "--flash")) {
			FILE *f = fopen(argv[i + 1], "rb");
			if (!f || fread(s_f, 1, FLASH, f) == 0) {
				fprintf(stderr, "cannot read %s\n", argv[i + 1]);
				return 2;
			}
			fclose(f);
		}
	while (fgets(line, sizeof line, stdin)) {
		char *cmd = strtok(line, " \r\n");
		char *a[4] = { 0 };

		if (!cmd)
			continue;
		for (int i = 0; i < 4; i++)
			a[i] = strtok(0, " \r\n");
		if (!strcmp(cmd, "w") && a[0] && a[1]) {
			uint32_t at = (uint32_t)strtoul(a[0], 0, 0);
			for (unsigned i = 0; a[1][2 * i] && a[1][2 * i + 1]; i++) {
				char b[3] = { a[1][2 * i], a[1][2 * i + 1], 0 };
				s_f[at + i] = (uint8_t)strtoul(b, 0, 16);
			}
			printf("w\n");
		} else if (!strcmp(cmd, "rd") && a[1]) {
			hex_out(s_f + strtoul(a[0], 0, 0), (unsigned)strtoul(a[1], 0, 0));
			printf("\n");
		} else if (!strcmp(cmd, "load")) {
			ZONES_Load();
			printf("load\n");
		} else if (!strcmp(cmd, "next") && a[2]) {
			printf("next %d\n", ZONES_Next((uint8_t)strtoul(a[0], 0, 0), atoi(a[1]), atoi(a[2])));
		} else if (!strcmp(cmd, "scan") && a[0]) {
			uint8_t map[125];
			bool r;

			memset(map, 0xAA, sizeof map);
			r = ZONES_ScanMap((uint8_t)strtoul(a[0], 0, 0), map);
			printf("scan %d ", r);
			hex_out(map, sizeof map);
			printf("\n");
		} else if (!strcmp(cmd, "get") && a[0]) {
			uint32_t st = 0xDEADBEEFu;
			unsigned z = ZONES_Get((uint8_t)strtoul(a[0], 0, 0), &st);

			printf("get %u %u\n", z, (unsigned)st);
		} else if (!strcmp(cmd, "set") && a[3]) {
			printf("set %d\n", ZONES_Set((uint8_t)strtoul(a[0], 0, 0), (uint8_t)strtoul(a[1], 0, 0),
			                             (uint16_t)strtoul(a[2], 0, 0), (uint32_t)strtoul(a[3], 0, 0)));
		} else if (!strcmp(cmd, "zread") && a[1]) {
			uint8_t buf[4096] = { 0 };
			unsigned len = (unsigned)strtoul(a[1], 0, 0);
			bool r = len <= sizeof buf && ZONES_Read((uint16_t)strtoul(a[0], 0, 0), buf, (uint16_t)len);

			printf("zread %d ", r);
			if (r)
				hex_out(buf, len);
			printf("\n");
		} else if (!strcmp(cmd, "stamp")) {
			printf("stamp %u\n", (unsigned)(s_f[0xC03E] | s_f[0xC03F] << 8 | s_f[0xC04E] << 16 | (uint32_t)s_f[0xC04F] << 24));
		} else if (!strcmp(cmd, "fail") && a[0]) {
			s_fail = atoi(a[0]);
			printf("fail\n");
		} else if (!strcmp(cmd, "dump") && a[0]) {
			FILE *f = fopen(a[0], "wb");
			if (f) {
				fwrite(s_f, 1, FLASH, f);
				fclose(f);
			}
			printf("dump\n");
		} else if (!strcmp(cmd, "stats")) {
			printf("stats %u %u %u %u\n", s_erases, s_programs, s_refused, s_bad);
		} else {
			printf("? %s\n", cmd);
		}
		fflush(stdout);
	}
	return 0;
}
