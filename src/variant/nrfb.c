/* Open-UV5R-Mini: the values of NRFB radios (stock V0.04; src/variant.h). Linked into NRFB images only. The stock
 * V0.04 allocator, run in the emulator, puts the loader header at 0xF91BC and the record at 0xFCF00 (RE-NOTES). */
#include "variant.h"
#include "module/map.h"

const uint32_t gVariantKind __attribute__((section(".syshead.kind"), used)) = SYS_KIND_NRFB;

/* The BK4819 init of the V0.04 stock app (sub_01E4701C), as writes after our V0.27-derived list in BK4819_Init (a later
 * write wins), so that the registers end at stock's values: the 13 that list sets differently, then the 16 it has no
 * value for. REG_40 (a read-modify-write) is gVariantRf.reg40; REG_47 and REG_48 are rewritten by BK4819_SetAF and
 * BK4819_SetVolume; REG_21, 26, 36, 5C, 5D and 72 are ours only (stock's init leaves them). Nothing later rewrites
 * 0x4D, 0x4E or 0x4F (BK4819_SetupSquelch has no caller); 0x73 and 0x7E are read-modify-written by the AM/USB path. */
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
};

const uint16_t (*const gVariantInitExtra)[2] = NRFB_INIT_EXTRA;
const uint8_t gVariantInitExtraN = (uint8_t)(sizeof NRFB_INIT_EXTRA / sizeof NRFB_INIT_EXTRA[0]);

const char UPDATE_Marker[] = "OPENUV5R-UPDATE-MODE/1 writes=A000-7B000,F9000-FD000;";
