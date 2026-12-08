/* Open-UV5R-Mini: the values of NRFB radios (stock V0.04; src/variant.h). Linked into NRFB images only. The stock
 * V0.04 allocator, run in the emulator, puts the loader header at 0xF91BC and the record at 0xFCF00 (RE-NOTES). */
#include "variant.h"
#include "module/map.h"

const uint32_t gVariantKind __attribute__((section(".syshead.kind"), used)) = SYS_KIND_NRFB;

/* The BK4819 init of the V0.04 stock app (sub_01E4701C), as writes after our V0.27-derived list in BK4819_Init (a later
 * write wins), so that the registers end at stock's values: the 13 that list sets differently, then the 16 it has no
 * value for. REG_40 (a read-modify-write) is gVariantRf.reg40; REG_47 and REG_48 are rewritten by BK4819_SetAF and
 * BK4819_SetVolume; REG_21, 26, 36, 5C, 5D and 72 are ours only (stock's init leaves them). Nothing later rewrites
 * 0x4D or 0x4E (BK4819_SetupSquelch has no caller); 0x4F is rewritten by band at every receive set-up (VARIANT_RxBand);
 * 0x73 and 0x7E are read-modify-written by the AM/USB path. */
static const uint16_t NRFB_INIT_EXTRA[][2] = {
	{ 0x10, 0x0318 }, { 0x11, 0x033A }, { 0x12, 0x03DB }, { 0x13, 0x03DE }, { 0x14, 0x0210 }, { 0x1F, 0x1657 },
	{ 0x28, 0x0B40 }, { 0x2A, 0x6600 }, { 0x3E, 0x94C6 }, { 0x49, 0x2A32 }, { 0x4F, 0x2A28 }, { 0x7B, 0x73DC },
	{ 0x7D, 0xE912 },
	{ 0x17, 0x7829 }, { 0x1C, 0x0422 }, { 0x1D, 0x2AAB }, { 0x1E, 0x4C58 },
	{ 0x25, 0x6DBA }, { 0x29, 0xAA00 }, { 0x2C, 0x0022 }, { 0x2F, 0x9890 },
	{ 0x3A, 0x9A7C }, { 0x46, 0x6050 }, { 0x4C, 0xE520 }, { 0x4D, 0xA015 },
	{ 0x4E, 0x5C10 }, { 0x53, 0x2028 }, { 0x73, 0x6681 }, { 0x7E, 0x303E },
};

const Variant_t gVariant = {
	.target   = "NRFB V0.04 HW V1.7",
	.vm_addr  = 0x95000u,   /* + 0x68000 */
	.vm_end   = 0xFD000u,
	.reg37    = 0x9D1Fu,
	.mic_mask = 0x3Fu,
};

const VariantRf_t gVariantRf = {
	.reg40 = 0x050Au,
	.agc13 = 0x03DEu,
	.af = 0x6042u,
	.narrow = 0x4008u,
	.dcs_n = 0xA000u,       /* V0.04's listing (0x01E4DB00-0x01E4DB0C) has the two the other way round from V0.27's */
	.dcs_i = 0x8000u,
	.dtmf_rx = 0x87FFu,
	.dtmf_tx = 0x87DFu,
};

/* The eight filter sets of the V0.04 stock app (the routine at 0x01E46AEE, values read out of it for each selector).
 * A is for REG_54/55 (receive) and REG_44/45, B for REG_75 and REG_74. A byte selects its set with its low 3 bits. */
static const uint16_t FILTER_A[8][2] = {
	{ 0x9009, 0x31A9 }, { 0x8F90, 0x31F3 }, { 0x8F46, 0x31E7 }, { 0x8ED8, 0x3232 },
	{ 0x8D8F, 0x3359 }, { 0x91C1, 0x3040 }, { 0x920B, 0x3010 }, { 0x935A, 0x2EFF },
};
static const uint16_t FILTER_B[8] = { 0xF50B, 0xE61C, 0xDF22, 0xD42D, 0xCC35, 0xFA02, 0xFCFA, 0xFEF0 };

/* Stock's order: the byte at 0xF21B for 54 and 55, 0xF21C for 75, 0xF21D for 44 and 45, 0xF21E for 74. */
void VARIANT_Filters(VariantWrite_t write, const uint8_t sel[4])
{
	write(0x54, FILTER_A[sel[0] & 7][0]);
	write(0x55, FILTER_A[sel[0] & 7][1]);
	write(0x75, FILTER_B[sel[1] & 7]);
	write(0x44, FILTER_A[sel[2] & 7][0]);
	write(0x45, FILTER_A[sel[2] & 7][1]);
	write(0x74, FILTER_B[sel[3] & 7]);
}

const uint16_t (*const gVariantInitExtra)[2] = NRFB_INIT_EXTRA;
const uint8_t gVariantInitExtraN = (uint8_t)(sizeof NRFB_INIT_EXTRA / sizeof NRFB_INIT_EXTRA[0]);

const char UPDATE_Marker[] = "OPENUV5R-UPDATE-MODE/1 writes=A000-7B000,F9000-FD000;";

/* REG_4F at every receive set-up of the V0.04 stock app (the squelch routine at 0x01E50C4E, which also writes REG_78),
 * by the frequency band: 130-179.99 MHz and 200-299.99 MHz 0x2827, 400 MHz and up 0x2928, the rest (under 130,
 * 180-199.99 and 300-399.99 MHz) 0x2F2E. Emulated at 120, 150, 178, 185, 195 and 435 MHz; the 300-399 MHz value is
 * from the listing. The 130 and 180 MHz edges are inferred: the emulation brackets them and the listing has no
 * immediate for them. */
void VARIANT_RxBand(VariantWrite_t write, uint32_t freq_10hz)
{
	write(0x4F, freq_10hz >= 40000000u ? 0x2928 :
	            freq_10hz >= 30000000u ? 0x2F2E :
	            freq_10hz >= 20000000u ? 0x2827 :
	            freq_10hz >= 18000000u ? 0x2F2E :
	            freq_10hz >= 13000000u ? 0x2827 : 0x2F2E);
}

/* Sub-audio set-up (V0.04 listing 0x01E4DC46-0x01E4DC66, and the emulated set-ups): REG_52 from the CTCSS tone, 0x0049
 * up to 70.0 Hz or with none, 0x014A to 100.0 Hz, 0x01CC under 200.0 Hz, 0x028F above; a DCS code leaves it at
 * receive. Then REG_25 0xE1BA with a tone, 0xADA0 without. */
/* What the last sub-audio set-up was: a transmit start writes REG_52 = 0 after a DCS code. */
static uint8_t s_css_kind;

void VARIANT_Css(VariantWrite_t write, unsigned kind, uint16_t tenths)
{
	s_css_kind = (uint8_t)kind;
	if (kind != VARIANT_CSS_DCS) {
		if (kind == VARIANT_CSS_NONE)
			tenths = 0;
		write(0x52, tenths > 1999 ? 0x028F : tenths > 1000 ? 0x01CC : tenths > 700 ? 0x014A : 0x0049);
	}
	write(0x25, kind == VARIANT_CSS_NONE ? 0xADA0 : 0xE1BA);
}

/* Transmit start (V0.04 and V0.27 stock): REG_52 = 0 for a DCS code, and for a CTCSS tone or none the value the
 * sub-audio set-up wrote stays (report 01, css-04-r1.log: CTCSS 88.5 Hz ends transmit with 0x014A). */
void VARIANT_TxStart(VariantWrite_t write)
{
	if (s_css_kind == VARIANT_CSS_DCS)
		write(0x52, 0);
}
