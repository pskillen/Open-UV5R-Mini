/* Open-UV5R-Mini: which kind of UV-5R Mini an image is for (AGENTS.md rule 4: never cross them).
 *
 * All the code is the same and compiled once. Each kind is one small file of values, and the linker puts exactly one
 * of them in an image (Makefile):
 *   src/variant/nrf.c    NRF  (stock V0.27): `make`, the only kind tried on a radio
 *   src/variant/nrfb.c   NRFB (stock V0.04): `make nrfb`, `make ufw-nrfb`
 *
 * The board is the same (docs/RE-NOTES.md, "NRF (V0.27) and NRFB (V0.04)"); calibration, channels and settings sit
 * at the same external-flash addresses (Codeplug Studio traced them on V0.04). What differs:
 *   - the internal flash's VM area (JieLi SDK state; the update loader is parked at its top, update/update.h);
 *   - BK4819 REG_37 (the TX/RX switch and init): all three stock writes;
 *   - the BK4819 init: the registers V0.04's stock init writes and V0.27's does not, and the values it writes
 *     differently (`gVariantInitExtra`, `gVariantRf`);
 *   - the mic sensitivity calibration byte (external 0xF210): 5 bits on V0.27, 6 on V0.04. */
#ifndef VARIANT_H
#define VARIANT_H

#include <stdint.h>

typedef struct {
	const char *target;     /* shown in MENU -> ABOUT */
	uint32_t    vm_addr;    /* internal flash: the VM area (the app-area directory of the stock file) */
	uint32_t    vm_end;
	uint16_t    reg37;      /* BK4819 REG_37 */
	uint8_t     mic_mask;   /* of the calibration byte at external flash 0xF210 */
} Variant_t;

extern const Variant_t gVariant;
extern const uint32_t  gVariantKind;     /* SYS_KIND_* (module/map.h), also in the system header: the core compares them */

/* BK4819 init writes only this kind's stock firmware has (see driver/bk4819.c): NRF has none. Not in Variant_t on
 * purpose: the core links this file too and its bytes are fixed (tools/devtool.py pins the core's md5). */
extern const uint16_t (*const gVariantInitExtra)[2];
extern const uint8_t  gVariantInitExtraN;

/* BK4819 values that are one constant a kind (driver/bk4819.c, radio/radio.c). Not in Variant_t, for the same reason.
 * NRF has V0.27's, NRFB stock V0.04's (docs/RE-NOTES.md, "NRFB radios set up as stock"). */
typedef struct {
	uint16_t reg40;     /* REG_40's low 12 bits at init (the top 4 stay as the chip has them: bit 12 is TX deviation) */
	uint16_t agc13;     /* REG_13 at init, and what AM FIX puts back on leaving */
} VariantRf_t;

extern const VariantRf_t gVariantRf;

/* The per-radio filter sets of NRFB (stock V0.04 at power-on): called once after the calibration is read, with the
 * four calibration bytes 0xF21B-0xF21E, it writes REG_54, 55, 75, 44, 45 and 74 through `write`. NRF has none. A
 * function, not data: the registers a byte selects are not one value. */
typedef void (*VariantWrite_t)(uint8_t reg, uint16_t value);
void VARIANT_Filters(VariantWrite_t write, const uint8_t sel[4]);

/* Read by tools/uv5r_flasher.py before it sends an image (roadmap 1.9): this app has our update mode, and these are
 * the only flash windows its code can erase or program. Must match WRITABLE in driver/flash.c (the core's):
 * the app slot above the core, and the last 16 KB of this kind's VM area (tests/flasher_guard.py). */
extern const char UPDATE_Marker[];

#endif
