/* PC reader for tests/studio_host.mjs: src/store/zones.c and store/channels.c on the external flash a Studio write left.
 *
 *   argv = --flash FILE      the 2 MB external flash
 *   stdin: one command a line, one line answered each
 *     check            ZONES_Check()                        -> check N
 *     name Z           ZONES_Name(Z)                        -> name TEXT
 *     members Z        every slot n with ZONES_Has(Z, n)    -> members N N N ...
 *     next Z N DIR     ZONES_Next(Z, N, DIR)                -> next RESULT
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "store/channels.h"
#include "store/zones.h"

#define FLASH 0x200000u
static uint8_t s_f[FLASH];

void zones_host_read(void (*read)(uint32_t, uint8_t *, uint32_t));
int EXTFLASH_Erase4K(uint32_t addr) { (void)addr; return -1; }
int EXTFLASH_Program(uint32_t addr, const uint8_t *buf, uint32_t len) { (void)addr; (void)buf; (void)len; return -1; }

static void rd(uint32_t addr, uint8_t *buf, uint32_t len)
{
	if ((uint64_t)addr + len <= FLASH)
		memcpy(buf, s_f + addr, len);
	else
		memset(buf, 0xFF, len);
}

int main(int argc, char **argv)
{
	char line[256];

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
	zones_host_read(rd);
	while (fgets(line, sizeof line, stdin)) {
		char *cmd = strtok(line, " \r\n");
		char *a[3] = { 0 };

		if (!cmd)
			continue;
		for (int i = 0; i < 3; i++)
			a[i] = strtok(0, " \r\n");
		if (!strcmp(cmd, "check")) {
			printf("check %u\n", ZONES_Check());
		} else if (!strcmp(cmd, "name") && a[0]) {
			char n[ZONES_NAME_LEN + 1u];

			ZONES_Name((unsigned)atoi(a[0]), n);
			printf("name %s\n", n);
		} else if (!strcmp(cmd, "members") && a[0]) {
			printf("members");
			for (unsigned n = 0; n < CHANNEL_COUNT; n++)
				if (ZONES_Has((unsigned)atoi(a[0]), n))
					printf(" %u", n);
			printf("\n");
		} else if (!strcmp(cmd, "next") && a[0] && a[1] && a[2]) {
			printf("next %d\n", ZONES_Next((unsigned)atoi(a[0]), atoi(a[1]), atoi(a[2])));
		} else {
			printf("?\n");
		}
		fflush(stdout);
	}
	return 0;
}
