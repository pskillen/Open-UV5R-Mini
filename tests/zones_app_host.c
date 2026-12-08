/* The ZONES app (UV-5R-Mini-Apps/zones/zones.c) on the PC: the real app source, included here, against a fake zone
 * feature table that reads a 4 KB sector given on stdin, a fake channel list and a fake record, and a screen that keeps
 * the text. Nothing is connected to a radio. tests/zones_app_host.py drives it: one command a line, one answer a line.
 *
 *   sector HEX             the zones sector from 0xC000 (shorter: the rest is FF)
 *   live HEX               which channel slots are filled (125 bytes, bit n of byte n/8)
 *   channels A B           the channel each side is on (-1: VFO mode)
 *   side A|B               the selected side
 *   record ZA ZB STAMP     the record the system holds (get answers it); "record none" for no record
 *   flash 0|1, nofeature, shortfeature, setfail
 *   table                  read_table() alone: table STATE N STAMP then the 24 scan values
 *   open                   enter, then ticks until the list is ready: open PHASE STATE ROWS and the set calls
 *   key NAME               a key: key RESULT CHANNEL
 *   wait MS                the clock forward and a tick
 *   screen                 the title, its right text and the ten rows
 *   say                    the note the app left with APP_ModeSay
 *   sets                   how many times set was called, then each call */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "app/userapp.h"

uint32_t gAppsUptimeMs;
bool gAppsFlashOk = true;
int gAppsChannel = -1;

static uint8_t g_sector[4096];
static uint8_t g_live[125];
static int g_chan[2] = { -1, -1 };
static char g_side = 'A';
static bool g_have_record;
static uint8_t g_zone[2];
static uint32_t g_stamp;
static bool g_nofeature, g_short, g_setfail;
static unsigned g_reads;
typedef struct { uint8_t side, zone; uint16_t scan; uint32_t stamp; bool ok; } SetCall_t;
static SetCall_t g_set[64];
static unsigned g_sets;
static char g_say[40];
static uint16_t g_say_color;

/* the screen */
static char g_title[24], g_right[24], g_row[10][24];
static uint16_t g_fg[10], g_bg[10];

void ST7735S_FillRect(uint8_t x, uint8_t y, uint8_t w, uint8_t h, uint16_t color)
{
	(void)x; (void)y; (void)w; (void)h; (void)color;
	memset(g_row, 0, sizeof g_row);
	memset(g_fg, 0, sizeof g_fg);
	memset(g_bg, 0, sizeof g_bg);
}
void UI_TitleBar(const char *title, const char *right)
{
	snprintf(g_title, sizeof g_title, "%s", title);
	snprintf(g_right, sizeof g_right, "%s", right);
}
void UI_TitleRight(const char *right, uint16_t color) { (void)color; snprintf(g_right, sizeof g_right, "%s", right); }
uint8_t UI_PrintPadded(const char *str, uint8_t x, uint8_t y, uint16_t fg, uint16_t bg, uint8_t width)
{
	int r = (y - 16) / 11;
	size_t n = strlen(str);

	(void)x;
	if (r < 0 || r > 9)
		abort();
	if (n > width) {
		printf("FAIL: a line of %zu characters over %u wide: %s\n", n, width, str);
		exit(2);
	}
	memcpy(g_row[r], str, n);
	g_row[r][n] = 0;
	g_fg[r] = fg;
	g_bg[r] = bg;
	return 0;
}
char *APPS_PutInt(char *b, int v)
{
	return b + sprintf(b, "%d", v);
}
void APP_ModeSay(const char *text, uint16_t color)
{
	snprintf(g_say, sizeof g_say, "%s", text);
	g_say_color = color;
}

/* the fake zone feature table */
static bool f_read(uint16_t off, void *buf, uint16_t len)
{
	if ((uint32_t)off + len > 4096u)
		return false;
	memcpy(buf, g_sector + off, len);
	g_reads++;
	return true;
}
static bool f_load(uint16_t n, Channel_t *ch)
{
	if (n >= 999 || !(g_live[n >> 3] >> (n & 7) & 1))
		return false;
	memset(ch, 0, sizeof *ch);
	ch->rx = 14600000u + n;
	return true;
}
static char f_side(void) { return g_side; }
static int f_channel(uint8_t side) { return side < 2 ? g_chan[side] : -1; }
static uint8_t f_get(uint8_t side, uint32_t *stamp)
{
	*stamp = g_have_record ? g_stamp : 0;
	return side < 2 && g_have_record ? g_zone[side] : 0;
}
static bool f_set(uint8_t side, uint8_t zone, uint16_t scan, uint32_t stamp)
{
	bool ok = !(side > 1 || zone > 24 || (scan >= 4432u && scan < ZONE_SCAN_ALL));

	if (g_sets < 64)
		g_set[g_sets++] = (SetCall_t){ side, zone, scan, stamp, ok && !g_setfail };
	if (!ok)
		return false;
	g_zone[side] = zone;
	g_stamp = stamp;
	g_have_record = true;
	return !g_setfail;
}
static ZoneFeature_t g_feature = { sizeof(ZoneFeature_t), ZONE_FEATURE_REV, f_read, f_load, f_side, f_channel, f_get, f_set };

const void *SYS_Feature(uint16_t id, uint16_t min_rev)
{
	static ZoneFeature_t shorter;

	if (id != SYS_FEATURE_ZONE || min_rev > ZONE_FEATURE_REV || g_nofeature)
		return 0;
	if (g_short) {
		shorter = g_feature;
		shorter.size = offsetof(ZoneFeature_t, set);
		return &shorter;
	}
	return &g_feature;
}

#include "zones.c"

static KEY_Code_t key_of(const char *n)
{
	static const struct { const char *n; KEY_Code_t k; } T[] = {
		{ "UP", KEY_UP }, { "DOWN", KEY_DOWN }, { "MENU", KEY_MENU }, { "EXIT", KEY_EXIT }, { "AB", KEY_AB },
		{ "0", KEY_0 }, { "1", KEY_1 }, { "2", KEY_2 }, { "3", KEY_3 }, { "4", KEY_4 }, { "5", KEY_5 },
		{ "6", KEY_6 }, { "7", KEY_7 }, { "8", KEY_8 }, { "9", KEY_9 }, { "STAR", KEY_STAR },
	};

	for (unsigned i = 0; i < sizeof T / sizeof T[0]; i++)
		if (!strcmp(T[i].n, n))
			return T[i].k;
	printf("FAIL: key %s\n", n);
	exit(2);
}

static void hex_in(uint8_t *to, unsigned max, const char *h)
{
	for (unsigned i = 0; i < max && h[2 * i] && h[2 * i + 1]; i++) {
		char b[3] = { h[2 * i], h[2 * i + 1], 0 };
		to[i] = (uint8_t)strtoul(b, 0, 16);
	}
}

static void sets_out(void)
{
	printf("sets %u", g_sets);
	for (unsigned i = 0; i < g_sets; i++)
		printf(" %u:%u:%u:%08X:%u", g_set[i].side, g_set[i].zone, g_set[i].scan, (unsigned)g_set[i].stamp, g_set[i].ok);
	putchar('\n');
}

int main(void)
{
	char line[16384];

	memset(g_sector, 0xFF, sizeof g_sector);
	while (fgets(line, sizeof line, stdin)) {
		char cmd[32] = "", a[16000] = "", b[64] = "", c[64] = "";

		line[strcspn(line, "\r\n")] = 0;
		sscanf(line, "%31s %15999s %63s %63s", cmd, a, b, c);
		if (!strcmp(cmd, "sector")) {
			memset(g_sector, 0xFF, sizeof g_sector);
			hex_in(g_sector, sizeof g_sector, a);
			puts("ok");
		} else if (!strcmp(cmd, "live")) {
			memset(g_live, 0, sizeof g_live);
			hex_in(g_live, sizeof g_live, a);
			puts("ok");
		} else if (!strcmp(cmd, "channels")) {
			g_chan[0] = atoi(a);
			g_chan[1] = atoi(b);
			puts("ok");
		} else if (!strcmp(cmd, "side")) {
			g_side = a[0];
			puts("ok");
		} else if (!strcmp(cmd, "record")) {
			g_have_record = strcmp(a, "none") != 0;
			if (g_have_record) {
				g_zone[0] = (uint8_t)atoi(a);
				g_zone[1] = (uint8_t)atoi(b);
				g_stamp = (uint32_t)strtoul(c, 0, 16);
			}
			puts("ok");
		} else if (!strcmp(cmd, "flash")) {
			gAppsFlashOk = atoi(a) != 0;
			puts("ok");
		} else if (!strcmp(cmd, "nofeature")) {
			g_nofeature = true;
			puts("ok");
		} else if (!strcmp(cmd, "shortfeature")) {
			g_short = true;
			puts("ok");
		} else if (!strcmp(cmd, "setfail")) {
			g_setfail = true;
			puts("ok");
		} else if (!strcmp(cmd, "table")) {
			s_z = &g_feature;
			read_table();
			printf("table %u %u %08X", s_state, s_n, (unsigned)s_stamp);
			for (unsigned i = 0; i < MAXZ; i++)
				printf(" %u", s_scan[i]);
			putchar('\n');
		} else if (!strcmp(cmd, "open")) {
			unsigned guard = 0;

			g_sets = 0;
			g_say[0] = 0;
			enter();
			do {
				gAppsUptimeMs += 10;
				tick(guard == 0);
			} while (s_z && gAppsFlashOk && s_phase != P_READY && ++guard < 100);
			gAppsUptimeMs += 10;
			tick(false);                    /* the first tick after the list is ready draws it */
			printf("open %u %u %u %u\n", s_z ? s_phase : 9, s_state, s_rows, guard);
		} else if (!strcmp(cmd, "key")) {
			gAppsChannel = -1;
			AppsResult_t r = key(key_of(a));

			gAppsUptimeMs += 10;
			if (r == APPS_STAY)
				tick(false);
			printf("key %d %d\n", (int)r, gAppsChannel);
		} else if (!strcmp(cmd, "wait")) {
			gAppsUptimeMs += (uint32_t)atoi(a);
			tick(false);
			puts("ok");
		} else if (!strcmp(cmd, "screen")) {
			printf("title %s|%s\n", g_title, g_right);
			for (int r = 0; r < 10; r++)
				printf("row%d %s|%u\n", r, g_row[r], g_bg[r] == COLOR_ACCENT ? 1u : g_fg[r] == COLOR_RX ? 2u : 0u);
		} else if (!strcmp(cmd, "say")) {
			printf("say %s|%u\n", g_say, g_say_color == COLOR_INFO ? 1u : g_say_color == COLOR_WARN ? 2u : 0u);
		} else if (!strcmp(cmd, "sets")) {
			sets_out();
		} else if (!strcmp(cmd, "rows")) {
			printf("rows");
			for (unsigned i = 0; i < s_rows; i++)
				printf(" %u:%u", s_row[i], i ? s_live[s_row[i] - 1] : 0);
			printf(" sel %u\n", s_sel);
		} else {
			printf("FAIL: command %s\n", cmd);
			return 2;
		}
		fflush(stdout);
	}
	return 0;
}
