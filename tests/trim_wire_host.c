/* The wiring of the crystal trim (0xF216), on the PC: the real src/driver/bk4819.c drives a model of the BK4819's
 * serial bus, and the real rx_arm of src/app/textcore.c runs against it. tests/radio_host.c stubs both, so it checks
 * CALIB_TrimFreq only.
 *   - BK4819_SetFrequency writes the trimmed frequency to REG_38 / REG_39;
 *   - rx_arm compares the registers with the trimmed frequency and retunes (REG_30 off and on) only when they differ. */
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include "driver/bk4819.h"
#include "radio/radio.h"
#include "store/calib.h"
#include "board.h"
#include "app/textcore.c"   /* rx_arm is static */

static int fails;
#define CHECK(c, ...) do { if (!(c)) { printf("FAIL: " __VA_ARGS__); printf("\n"); fails++; } } while (0)

/* ---- the chip: registers behind the bit-banged bus of bk4819.c (16-bit words, MSB first, SCN low = selected) */
static bool pin[256];
static uint16_t regs[128];
static unsigned writes_30, last_30[8];
static int edges, rd_bit;
static uint8_t cmd;
static uint16_t shift;
static bool sdata_in;

static void clock_rise(void)
{
	if (pin[PIN_BK4819_SCN])
		return;
	edges++;
	if (edges <= 8) {
		cmd = (uint8_t)(cmd << 1 | pin[PIN_BK4819_SDATA]);
	} else if (cmd & 0x80u) {
		if (edges == 9) rd_bit = 15;
		sdata_in = (regs[cmd & 0x7Fu] >> rd_bit) & 1u;
		rd_bit--;
	} else {
		shift = (uint16_t)(shift << 1 | pin[PIN_BK4819_SDATA]);
	}
}

static void pin_set(uint8_t p, bool v)
{
	bool was = pin[p];

	pin[p] = v;
	if (p == PIN_BK4819_SCN && v && !was) {
		if (edges == 24 && !(cmd & 0x80u)) {
			regs[cmd & 0x7Fu] = shift;
			if ((cmd & 0x7Fu) == 0x30u && writes_30 < 8) last_30[writes_30++] = shift;
		}
		edges = 0;
	}
	if (p == PIN_BK4819_SCN && !v && was) { edges = 0; shift = 0; cmd = 0; }
	if (p == PIN_BK4819_SCK && v && !was) clock_rise();
}

void GPIO_SetBit(uint8_t p)             { pin_set(p, true); }
void GPIO_ClearBit(uint8_t p)           { pin_set(p, false); }
void GPIO_Write(uint8_t p, bool on)     { pin_set(p, on); }
bool GPIO_CheckBit(uint8_t p)           { return p == PIN_BK4819_SDATA ? sdata_in : pin[p]; }
void GPIO_SetInput(uint8_t p)           { (void)p; }
void GPIO_SetOutput(uint8_t p)          { (void)p; }
void GPIO_SetPullUp(uint8_t p, bool on) { (void)p; (void)on; }
void GPIO_ConfigOutput(uint8_t p, bool v) { (void)p; (void)v; }
void GPIO_ConfigInput(uint8_t p, bool v) { (void)p; (void)v; }
void SYSTEM_DelayUs(uint32_t us)        { (void)us; }

static uint32_t tuned(void) { return (uint32_t)regs[BK4819_REG_39] << 16 | regs[BK4819_REG_38]; }

static void calib(uint8_t i, bool present)
{
	uint8_t t[CALIB_LEN];

	memset(t, 0, sizeof t);
	t[0] = present ? 0x00 : 0xFF;
	t[0x216] = i;
	CALIB_Set(t);
}

int main(void)
{
	static TextCore_t t;
	static const TcProto_t proto = { "T", &TC_MODEM_5RM, 0, false, 0, 0 };

	/* BK4819_SetFrequency: the real driver, the trimmed value on the bus */
	calib(9, true);
	BK4819_SetFrequency(14500000u);
	CHECK(tuned() == 14500007u, "145 MHz, F216 9: REG_38/39 = %u", tuned());
	BK4819_SetFrequency(43500000u);
	CHECK(tuned() == 43500021u, "435 MHz, F216 9: REG_38/39 = %u", tuned());
	calib(7, true);
	BK4819_SetFrequency(43500000u);
	CHECK(tuned() == 43499979u, "435 MHz, F216 7: REG_38/39 = %u", tuned());
	calib(16, true);       /* above 1,073 MHz f * 40 does not fit in 32 bits: 1.3 GHz is FREQ_MAX */
	BK4819_SetFrequency(130000000u);
	CHECK(tuned() == 130000520u, "1300 MHz, F216 16: REG_38/39 = %u", tuned());
	calib(8, true);
	BK4819_SetFrequency(14500000u);
	CHECK(tuned() == 14500000u, "F216 8: unchanged, got %u", tuned());
	calib(9, false);
	BK4819_SetFrequency(14500000u);
	CHECK(tuned() == 14500000u, "not calibrated: unchanged, got %u", tuned());

	/* rx_arm: the registers hold what SetFrequency wrote; arming on the same frequency does not retune */
	calib(9, true);
	t.proto = &proto;
	gVfo.freq = 14500000u;
	BK4819_SetFrequency(gVfo.freq);
	writes_30 = 0;
	rx_arm(&t);
	CHECK(writes_30 == 0, "rx_arm retuned a receiver already on the trimmed frequency (%u REG_30 writes)", writes_30);
	CHECK(tuned() == 14500007u, "rx_arm moved the trimmed frequency: %u", tuned());
	/* a different frequency: written trimmed, receiver restarted */
	gVfo.freq = 43500000u;
	rx_arm(&t);
	CHECK(tuned() == 43500021u, "rx_arm wrote %u, wanted 43500021", tuned());
	CHECK(writes_30 == 2 && last_30[0] == 0x0000 && last_30[1] == 0xBFF1, "rx_arm restart: %u REG_30 writes", writes_30);
	/* with the offset (Hz): 10 Hz units added before the trim */
	t.offset = -500;
	writes_30 = 0;
	rx_arm(&t);
	CHECK(tuned() == 43499971u, "rx_arm with -500 Hz wrote %u, wanted 43499971", tuned());
	CHECK(writes_30 == 2, "rx_arm with a new offset: %u REG_30 writes", writes_30);

	if (!fails) printf("trim_wire_host: all passed\n");
	return fails != 0;
}
