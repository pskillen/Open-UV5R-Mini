/* Open-UV5R-Mini: the real patch copier (src/patch/patch.c) on a model of the internal flash, with the power cut at
 * every erase and program. Run by tests/patch_host.py.
 *
 *   patch_host OLD NEW PATCH OLDSUM NEWSUM STEPS CRC STRIDE SEED
 * OLD, NEW: the system area as plain bytes. A cut erase or program leaves the bytes it touched part done, at random. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "patch/patch.h"

#define FL_LEN 0x100000u
static uint8_t  flash[FL_LEN], start[FL_LEN], before[FL_LEN];
static uint8_t  scratch[PATCH_SCRATCH] __attribute__((aligned(4)));
static uint8_t  xstage[MAP_STAGE_LEN], xstart[MAP_STAGE_LEN];   /* the patch waits in the external flash */
static void    *cut[5];             /* __builtin_setjmp: mingw's longjmp unwinds and fails here */
static long     ops, cut_at;
static unsigned bad_writes;

static int rd(uint32_t a, uint8_t *b, uint32_t n)
{
	if (a + n > FL_LEN)
		return 1;
	memcpy(b, flash + a, n);
	return 0;
}

static int allowed(uint32_t a, uint32_t n)
{
	if (a >= MAP_FL(MAP_SYSTEM) && a + n <= MAP_FL(MAP_SYSTEM_END))
		return 1;
	if (a >= MAP_FL(MAP_JOURNAL) && a + n <= MAP_FL(MAP_BIG))
		return 1;
	bad_writes++;
	return 0;
}

static int er(uint32_t a)
{
	if ((a & 0xFFFu) || !allowed(a, 0x1000))
		return 1;
	if (ops++ == cut_at) {
		for (uint32_t i = 0; i < 0x1000u; i++)          /* part way: any bit may have gone up */
			flash[a + i] |= (uint8_t)rand();
		__builtin_longjmp(cut, 1);
	}
	memset(flash + a, 0xFF, 0x1000);
	return 0;
}

static int pr(uint32_t a, const uint8_t *b, uint32_t n)
{
	if ((a & 0xFFu) + n > 256u || !allowed(a, n))
		return 1;
	if (ops++ == cut_at) {
		for (uint32_t i = 0; i < n; i++)                /* part way: any of its bits may have gone down */
			flash[a + i] &= (uint8_t)(b[i] | rand());
		__builtin_longjmp(cut, 1);
	}
	for (uint32_t i = 0; i < n; i++)
		flash[a + i] &= b[i];
	return 0;
}

static void prog(uint32_t d, uint32_t of) { (void)d; (void)of; }
static int st(uint32_t o, uint8_t *b, uint32_t n)
{
	if (o + n > sizeof xstage)
		return 1;
	memcpy(b, xstage + o, n);
	return 0;
}
static const PATCH_Port PORT = { rd, er, pr, prog, st };

static void load(const char *f, uint8_t *p, uint32_t max, uint32_t *len)
{
	FILE *h = fopen(f, "rb");
	*len = h ? (uint32_t)fread(p, 1, max, h) : 0;
	if (h)
		fclose(h);
}

/* a power-on: -1 = cut */
static int boot(long at)
{
	ops = 0;
	cut_at = at;
	if (__builtin_setjmp(cut))
		return -1;
	return (int)PATCH_Boot(&PORT, SYS_KIND_NRF, scratch);
}

static int is_new(const uint8_t *want)
{
	return !memcmp(flash + MAP_FL(MAP_SYSTEM), want, MAP_SYSTEM_LEN);
}

static int outside_same(void)
{
	return !memcmp(flash, start, MAP_FL(MAP_SYSTEM)) && !memcmp(flash + MAP_FL(MAP_MODULES), start + MAP_FL(MAP_MODULES),
	       MAP_FL(MAP_JOURNAL) - MAP_FL(MAP_MODULES)) && !memcmp(flash + MAP_FL(MAP_BIG), start + MAP_FL(MAP_BIG),
	       FL_LEN - MAP_FL(MAP_BIG));
}

int main(int c, char **v)
{
	static uint8_t old[MAP_SYSTEM_LEN], want[MAP_SYSTEM_LEN];
	uint32_t n, plen;
	PatchHead_t h = { .magic = PATCH_MAGIC, .layout = MAP_LAYOUT, .kind = SYS_KIND_NRF };
	long total, stride, fails = 0, cuts = 0;

	if (c != 10)
		return 2;
	srand((unsigned)atoi(v[9]));
	for (uint32_t i = 0; i < FL_LEN; i++)
		flash[i] = (uint8_t)rand();
	load(v[1], old, sizeof old, &n);
	load(v[2], want, sizeof want, &n);
	memset(flash + MAP_FL(MAP_JOURNAL), 0xFF, MAP_SECTOR);
	load(v[3], xstage, MAP_STAGE_LEN, &plen);
	memcpy(flash + MAP_FL(MAP_SYSTEM), old, sizeof old);
	PATCH_Crypt(MAP_FL(MAP_SYSTEM), flash + MAP_FL(MAP_SYSTEM), sizeof old);
	PATCH_Crypt(MAP_FL(MAP_SYSTEM), want, sizeof want);
	h.patch_len = plen;
	h.old_sum = (uint32_t)strtoul(v[4], 0, 16);
	h.new_sum = (uint32_t)strtoul(v[5], 0, 16);
	h.steps = (uint32_t)atoi(v[6]);
	h.patch_crc = (uint32_t)strtoul(v[7], 0, 16);
	h.crc = PATCH_Crc32(0, (uint8_t *)&h, sizeof h - 4u);
	stride = atol(v[8]);

	if (boot(-1) != PATCH_NONE)                     /* an empty journal: nothing happens */
		printf("empty journal FAIL\n"), fails++;
	n = (uint32_t)PATCH_Check(&PORT, &h, scratch);
	if (n || PATCH_Sum(&PORT, scratch) != h.old_sum)
		printf("check FAIL %u\n", n), fails++;
	memcpy(flash + MAP_FL(MAP_JOURNAL), &h, sizeof h);
	(memcpy(start, flash, FL_LEN), memcpy(xstart, xstage, sizeof xstage));

	if (boot(-1) != PATCH_APPLIED || !is_new(want) || !outside_same())
		printf("plain apply FAIL\n"), fails++;
	total = ops;
	if (boot(-1) != PATCH_NONE || !is_new(want))
		printf("second start FAIL\n"), fails++;

	/* another kind of radio, another system, a broken patch, a broken header: nothing may change */
	(memcpy(flash, start, FL_LEN), memcpy(xstage, xstart, sizeof xstage));
	if (PATCH_Boot(&PORT, SYS_KIND_NRFB, scratch) != PATCH_NONE || memcmp(flash, start, FL_LEN))
		printf("other kind FAIL\n"), fails++;
	flash[MAP_FL(MAP_SYSTEM) + 1234u] ^= 1u;
	memcpy(before, flash + MAP_FL(MAP_SYSTEM), MAP_SYSTEM_LEN);
	if (boot(-1) != PATCH_DROPPED || memcmp(before, flash + MAP_FL(MAP_SYSTEM), MAP_SYSTEM_LEN) || boot(-1) != PATCH_NONE)
		printf("other system FAIL\n"), fails++;
	(memcpy(flash, start, FL_LEN), memcpy(xstage, xstart, sizeof xstage));
	xstage[plen / 2u] ^= 0x10u;
	if (boot(-1) != PATCH_DROPPED || memcmp(flash + MAP_FL(MAP_SYSTEM), start + MAP_FL(MAP_SYSTEM), MAP_SYSTEM_LEN))
		printf("broken patch FAIL\n"), fails++;
	(memcpy(flash, start, FL_LEN), memcpy(xstage, xstart, sizeof xstage));
	flash[MAP_FL(MAP_JOURNAL) + 20u] ^= 1u;
	if (boot(-1) != PATCH_NONE)
		printf("broken header FAIL\n"), fails++;

	/* damaged streams with a good CRC must be refused, not crash or write */
	for (int i = 0; i < 300; i++) {
		PatchHead_t g = h;
		(memcpy(flash, start, FL_LEN), memcpy(xstage, xstart, sizeof xstage));
		for (int k = 0; k <= rand() % 4; k++)
			xstage[(uint32_t)rand() % plen] ^= (uint8_t)(1u << rand() % 8);
		g.patch_crc = PATCH_Crc32(0, xstage, plen);
		g.crc = PATCH_Crc32(0, (uint8_t *)&g, sizeof g - 4u);
		memcpy(flash + MAP_FL(MAP_JOURNAL), &g, sizeof g);
		n = (uint32_t)boot(-1);
		if (n != PATCH_DROPPED && !(n == PATCH_APPLIED && is_new(want))) {
			printf("damaged stream %d FAIL %u\n", i, n);
			fails++;
		}
	}

	/* the power cut at each write, then again at a random one, then left alone */
	for (long at = 0; at < total; at += stride) {
		int r;
		(memcpy(flash, start, FL_LEN), memcpy(xstage, xstart, sizeof xstage));
		r = boot(at);
		if (r != -1) {
			printf("cut %ld: not cut? %d\n", at, r);
			fails++;
			continue;
		}
		cuts++;
		for (int more = rand() % 3; more > 0; more--) {
			long a2 = rand() % (total + 1);
			r = boot(a2);
			cuts += r == -1;
			if (r == PATCH_BROKEN)
				break;
		}
		r = boot(-1);
		if ((r != PATCH_APPLIED && r != PATCH_NONE) || !is_new(want) || !outside_same()) {
			printf("cut %ld FAIL: result %d, new %d, outside %d\n", at, r, is_new(want), outside_same());
			if (++fails > 20)
				break;
		}
	}
	if (bad_writes)
		printf("%u writes outside the allowed areas\n", bad_writes), fails++;
	printf("%ld writes in a whole patch, %ld power cuts: %s\n", total, cuts, fails ? "FAIL" : "ok");
	return fails != 0;
}
