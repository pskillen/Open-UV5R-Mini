/* Host test of the real fence in src/driver/extflash.c (fenced(): what EXTFLASH_Erase4K and EXTFLASH_Program admit).
 * The driver is compiled in whole, with the pins and SPI stubbed. The oracle below is written out here, apart from
 * the header's constants: 0x0000-0xAFFF, the zones sector 0xC000-0xCFFF, the picture 0x0C0000-0x0C7FFF, the layout 4
 * system patch stage 0x0C9000-0x0FFFFF and the apps
 * 0x100000-0x1FFFFF. Run through tests/fence_host.py, which also builds a mutant of the header. */
#include <stdio.h>
#include <stdint.h>
#include <stdbool.h>
#define DRIVER_GPIO_H                  /* keep the real headers out: the pins are stubbed below */
#define DRIVER_SPI1_H
void GPIO_ConfigOutput(uint8_t p, bool v);
void GPIO_ConfigInput(uint8_t p, bool v);
void GPIO_Write(uint8_t p, bool v);
void GPIO_SetBit(uint8_t p);
void GPIO_ClearBit(uint8_t p);
bool GPIO_CheckBit(uint8_t p);
bool SPI1_Ok(void);
void SPI1_Put(uint8_t b);
uint8_t SPI1_Get(void);
void SPI1_Wait(void);
#include "extflash.c"

void GPIO_ConfigOutput(uint8_t p, bool v) { (void)p; (void)v; }
void GPIO_ConfigInput(uint8_t p, bool v) { (void)p; (void)v; }
void GPIO_Write(uint8_t p, bool v) { (void)p; (void)v; }
void GPIO_SetBit(uint8_t p) { (void)p; }
void GPIO_ClearBit(uint8_t p) { (void)p; }
bool GPIO_CheckBit(uint8_t p) { (void)p; return false; }
bool SPI1_Ok(void) { return false; }
void SPI1_Put(uint8_t b) { (void)b; }
uint8_t SPI1_Get(void) { return 0; }
void SPI1_Wait(void) { }

static int oracle(uint32_t a, uint32_t n)
{
	if (!n)
		return 0;
	return (a < 0xB000u && n <= 0xB000u - a) || (a >= 0xC000u && a < 0xD000u && n <= 0xD000u - a) ||
	       (a >= 0xC0000u && a < 0xC8000u && n <= 0xC8000u - a) || (a >= 0xC9000u && a < 0x100000u && n <= 0x100000u - a) ||
	       (a >= 0x100000u && a < 0x200000u && n <= 0x200000u - a);
}

/* Erase4K goes through fenced() first; the chip is not there, so the answer is the error: FENCE or not. */
static int erase_admitted(uint32_t a)
{
	EXTFLASH_Erase4K(a);
	return EXTFLASH_LastError() != EXTFLASH_ERR_FENCE;
}

static int program_admitted(uint32_t a, uint32_t n)
{
	static const uint8_t one = 0;
	EXTFLASH_Program(a, &one, n);           /* refused before it reads the buffer; past the fence it stops at the ID check */
	return EXTFLASH_LastError() != EXTFLASH_ERR_FENCE;
}

int main(void)
{
	int fails = 0;
	long bad = 0, total = 0;
	static const uint32_t lens[] = { 1, 2, 0x40, 0x80, 0x100, 0x1000, 0x1001 };

	for (uint32_t a = 0; a < 0x210000u; a++)
		for (unsigned i = 0; i < sizeof lens / sizeof *lens; i++) {
			total++;
			if (fenced(a, lens[i]) != oracle(a, lens[i])) {
				if (bad++ < 10)
					printf("MISMATCH a=0x%X n=0x%X\n", a, lens[i]);
			}
		}
	printf("%s sweep of fenced(): %ld cases, %ld differ from the oracle\n", bad ? "FAIL" : "ok  ", total, bad);
	if (bad)
		fails++;

	static const struct { uint32_t a, n; int want; const char *nm; } c[] = {
		{ 0xAFFF, 1, 1, "0xAFFF 1" }, { 0xAFFF, 2, 0, "0xAFFF 2" }, { 0xB000, 1, 0, "0xB000" }, { 0xBFFF, 1, 0, "0xBFFF" },
		{ 0xBFC0, 0x80, 0, "0xBFC0 +0x80, from below into 0xC000" },
		{ 0xC000, 1, 1, "0xC000 1" }, { 0xC000, 0x1000, 1, "0xC000 +0x1000" }, { 0xC000, 0x1001, 0, "0xC000 +0x1001" },
		{ 0xCFC0, 0x40, 1, "0xCFC0 +0x40, to 0xD000" }, { 0xCFC0, 0x80, 0, "0xCFC0 +0x80, past 0xD000" },
		{ 0xCFFF, 1, 1, "0xCFFF 1" }, { 0xCFFF, 2, 0, "0xCFFF 2" },
		{ 0xD000, 1, 0, "0xD000" }, { 0xEFC0, 0x40, 0, "0xEFC0 (key area)" }, { 0xF000, 0x40, 0, "0xF000 (calibration)" },
		{ 0xFFFFFFFFu, 2, 0, "wrapping" }, { 0xC000, 0, 0, "length 0" },
	};
	for (unsigned i = 0; i < sizeof c / sizeof *c; i++) {
		int g = fenced(c[i].a, c[i].n), p = c[i].n ? program_admitted(c[i].a, c[i].n) : 0;
		int okc = g == c[i].want && p == c[i].want;
		printf("%s %-40s fenced %d, Program %d, want %d\n", okc ? "ok  " : "FAIL", c[i].nm, g, p, c[i].want);
		fails += !okc;
	}

	static const struct { uint32_t a; int want; } e[] = {
		{ 0x0, 1 }, { 0xA000, 1 }, { 0xB000, 0 }, { 0xC000, 1 }, { 0xC800, 0 }, { 0xD000, 0 }, { 0xE000, 0 }, { 0xF000, 0 },
		{ 0xC0000, 1 }, { 0xC7000, 1 }, { 0xC8000, 0 }, { 0x100000, 1 }, { 0x1FF000, 1 }, { 0x200000, 0 },
	};
	for (unsigned i = 0; i < sizeof e / sizeof *e; i++) {
		int g = erase_admitted(e[i].a);
		printf("%s Erase4K 0x%06X admitted %d, want %d\n", g == e[i].want ? "ok  " : "FAIL", e[i].a, g, e[i].want);
		fails += g != e[i].want;
	}
	printf(fails ? "FAILED\n" : "ALL OK\n");
	return fails != 0;
}
