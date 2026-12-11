/* The ZONES app's table reader on the PC. The real zones/zones.c is included, so the check is the one the
 * radio runs. A 4 KB sector stands in for external 0xC000. One command a line, one answer a line:
 *
 *   sector HEX     bytes from external 0xC000 (shorter: the rest stays FF; up to 8 KB, so a 25th bitmap fits)
 *   check          check_table(): check STATE COUNT
 *                  then, when STATE is T_OK, one line a zone: zone NAMEHEX BITHEX
 *                  NAMEHEX is the name, BITHEX is the 125 member bytes (slots 0-999).
 *                  STATE is T_NO, T_NONE, T_BAD or T_OK. COUNT is the zones it would list.
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "app/userapp.h"

uint32_t gAppsUptimeMs;
bool gAppsFlashOk = true;
int gAppsChannel = -1;

static uint8_t g_flash[0x10000];

void EXTFLASH_Read(uint32_t addr, uint8_t *buf, uint32_t len)
{
	if (addr >= sizeof g_flash || len > sizeof g_flash - addr) {
		printf("FAIL: read %u+%u\n", addr, len);
		exit(2);
	}
	memcpy(buf, g_flash + addr, len);
}

bool CHANNEL_Load(uint16_t n, Channel_t *ch)
{
	(void)n;
	memset(ch, 0, sizeof *ch);
	return false;
}

const void *SYS_Feature(uint16_t id, uint16_t min_rev)
{
	(void)id;
	(void)min_rev;
	return 0;
}

char APP_Side(void) { return 'A'; }
bool APP_ChannelMode(void) { return true; }
int APP_Channel(void) { return -1; }

void ST7735S_FillRect(uint8_t x, uint8_t y, uint8_t w, uint8_t h, uint16_t color)
{
	(void)x; (void)y; (void)w; (void)h; (void)color;
}

void UI_TitleBar(const char *title, const char *right) { (void)title; (void)right; }

uint8_t UI_PrintPadded(const char *str, uint8_t x, uint8_t y, uint16_t fg, uint16_t bg, uint8_t width)
{
	(void)str; (void)x; (void)y; (void)fg; (void)bg; (void)width;
	return 0;
}

char *APPS_FormatMhz(char *b, uint32_t f)
{
	(void)f;
	*b = 0;
	return b;
}

char *APPS_PutInt(char *b, int v)
{
	return b + sprintf(b, "%d", v);
}

#include "zones.c"

static void hex_in(uint8_t *to, unsigned max, const char *h)
{
	for (unsigned i = 0; i < max && h[2 * i] && h[2 * i + 1]; i++) {
		char b[3] = { h[2 * i], h[2 * i + 1], 0 };
		to[i] = (uint8_t)strtoul(b, 0, 16);
	}
}

int main(void)
{
	char line[16384];

	memset(g_flash, 0xFF, sizeof g_flash);
	while (fgets(line, sizeof line, stdin)) {
		char cmd[32] = "", a[16000] = "";

		line[strcspn(line, "\r\n")] = 0;
		sscanf(line, "%31s %15999s", cmd, a);
		if (!strcmp(cmd, "sector")) {
			memset(g_flash + 0xC000, 0xFF, 0x2000);
			hex_in(g_flash + 0xC000, 0x2000, a);
			puts("ok");
		} else if (!strcmp(cmd, "check")) {
			unsigned st = check_table();
			unsigned n = st == T_OK ? s_n : 0u;

			printf("check %u %u\n", st, n);
			for (unsigned z = 0; z < n; z++) {
				char name[16];
				uint8_t m[125];

				name_of(z + 1u, name);
				members(z, m);
				fputs("zone ", stdout);
				for (unsigned i = 0; name[i]; i++)
					printf("%02X", (unsigned char)name[i]);
				fputc(' ', stdout);
				for (unsigned i = 0; i < sizeof m; i++)
					printf("%02X", m[i]);
				fputc('\n', stdout);
			}
		} else if (cmd[0]) {
			printf("FAIL: command %s\n", cmd);
			return 2;
		}
		fflush(stdout);
	}
	return 0;
}
