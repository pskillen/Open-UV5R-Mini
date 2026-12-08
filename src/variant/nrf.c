/* Open-UV5R-Mini: the values of NRF radios (stock V0.27; src/variant.h). Linked into NRF images only. */
#include "variant.h"
#include "module/map.h"

const uint32_t gVariantKind __attribute__((section(".syshead.kind"), used)) = SYS_KIND_NRF;

const Variant_t gVariant = {
	.target   = "NRF V0.27 HW V1.7",
	.vm_addr  = 0x94000u,   /* + 0x6A000 */
	.vm_end   = 0xFE000u,
	.reg37    = 0x1D0Fu,
	.mic_mask = 0x1Fu,
};

const VariantRf_t gVariantRf = {
	.reg40 = 0x04D2u,
	.agc13 = 0x03BEu,
};

void VARIANT_Filters(VariantWrite_t write, const uint8_t sel[4]) { (void)write; (void)sel; }

const uint16_t (*const gVariantInitExtra)[2] = 0;
const uint8_t gVariantInitExtraN = 0;

const char UPDATE_Marker[] = "OPENUV5R-UPDATE-MODE/1 writes=A000-7B000,FA000-FE000;";
