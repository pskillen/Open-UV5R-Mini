/* Open-UV5R-Mini: the values of NRFB radios (stock V0.04 and V0.05; src/variant.h). Linked into NRFB images only. The
 * stock V0.04 allocator, run in the emulator, puts the loader header at 0xF91BC (for its 15,648-byte loader) and the
 * record at 0xFCF00; V0.05's puts it at 0xF90F4 for its 15,848-byte loader, by the same rule (RE-NOTES). Both stock
 * bases have these values: ABOUT says which one a radio is on (VERSION_Radio, app/version.c); .target is V0.04's text. */
#include "variant.h"
#include "module/map.h"

const uint32_t gVariantKind __attribute__((section(".syshead.kind"), used)) = SYS_KIND_NRFB;

/* BK4819 registers the V0.04 stock init writes and our V0.27-derived init does not (stock sub_01E4701C,
 * 0x01E4713A-0x01E47242). Values as stock writes them at power-on. 0x4D/0x4E are overwritten later by the
 * squelch set-up, 0x73 and 0x7E are read-modify-written by the AM/USB path; the rest are only set here. */
static const uint16_t NRFB_INIT_EXTRA[][2] = {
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

const uint16_t (*const gVariantInitExtra)[2] = NRFB_INIT_EXTRA;
const uint8_t gVariantInitExtraN = (uint8_t)(sizeof NRFB_INIT_EXTRA / sizeof NRFB_INIT_EXTRA[0]);

const char UPDATE_Marker[] = "OPENUV5R-UPDATE-MODE/1 writes=A000-7B000,F9000-FD000;";
