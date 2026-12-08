/* Open-UV5R-Mini: the core (docs/PATCH-UPDATE.md): what runs first at power-on, linked on its own and never patched.
 *
 *   1. PTT-A + '=' held: the cable update mode (update/), which takes whole images. It is here and nowhere else, so no
 *      patch can take it away.
 *   2. A system patch waiting in the journal: copied in (patch/patch.c), taken up again after a power cut. Nothing is
 *      written unless the flash and the memory window show the same at the core (PATCH_MapWrong).
 *   3. The system, if its header is good and it is this kind of radio's; otherwise the update mode.
 *
 * Nothing here may depend on the system or on a feature switch: the core of every build is the same, unless one of
 * its own files changes. */
#include "core/core.h"
#include <stdbool.h>
#include "app/scratch.h"
#include "board.h"
#include "driver/extflash.h"
#include "driver/flash.h"
#include "driver/keyboard.h"
#include "driver/spi1.h"
#include "driver/st7735s.h"
#include "driver/system.h"
#include "module/map.h"
#include "patch/patch.h"
#include "ui/helper.h"
#include "update/update.h"
#include "variant.h"

static bool s_lcd;

static void lcd_on(void)
{
	if (s_lcd)
		return;
	s_lcd = true;
	ST7735S_Init();
	ST7735S_FillRect(0, 0, 128, 128, 0x0000);
	ST7735S_SetBacklight(true);
}

static int fl_read(uint32_t a, uint8_t *b, uint32_t n) { return FLASH_Read(a, b, n) != FLASH_OK; }

/* The copier's whole reach: the system, the modules, the journal, the spare sector and the big slot. Never the core. */
static int fl_ours(uint32_t a, uint32_t n)
{
	return a >= MAP_FL(MAP_SYSTEM) && a < MAP_FL(MAP_END) && n <= MAP_FL(MAP_END) - a;
}

static int fl_erase(uint32_t a)
{
	SYSTEM_WatchdogClear();
	return !fl_ours(a, MAP_SECTOR) || FLASH_Erase4K(a) != FLASH_OK;
}

static int fl_program(uint32_t a, const uint8_t *b, uint32_t n)
{
	return !fl_ours(a, n) || FLASH_Program(a, b, n) != FLASH_OK;
}

/* the external flash, read only */
static int fl_stage(uint32_t off, uint8_t *b, uint32_t n)
{
	if (off > MAP_STAGE_LEN || n > MAP_STAGE_LEN - off)
		return 1;
	EXTFLASH_Read(MAP_XSTAGE + off, b, n);
	return 0;
}

static void progress(uint32_t done, uint32_t of)
{
	char b[8];

	SYSTEM_WatchdogClear();
	if (!of)
		return;
	lcd_on();
	UI_PrintString("INSTALLING UPDATE", 13, 40, 0xFFFF, 0x0000, 1);
	UI_PrintString("DO NOT SWITCH OFF", 13, 84, 0xFFE0, 0x0000, 1);
	ST7735S_FillRect(14, 58, 100, 8, 0x2104);
	if (done)
		ST7735S_FillRect(14, 58, (uint8_t)(done * 100u / of), 8, 0x07E0);
	UI_PrintString(UI_FormatDec(b, done * 100u / of, 3), 49, 70, 0xFFFF, 0x0000, 1);
	UI_PrintString("%", 67, 70, 0xFFFF, 0x0000, 1);
}

static void installer(const char *why)
{
	lcd_on();
	if (why) {
		ST7735S_FillRect(0, 0, 128, 128, 0x0000);
		UI_PrintString(why, 4, 30, 0xF800, 0x0000, 1);
		UI_PrintString("FLASH THE FIRMWARE", 4, 44, 0xFFFF, 0x0000, 1);
		UI_PrintString("OVER THE CABLE", 4, 54, 0xFFFF, 0x0000, 1);
		SYSTEM_DelayMs(4000);
	}
	UPDATE_Mode();                           /* does not return */
}

void CORE_Main(void *boot)
{
	static const PATCH_Port port = { fl_read, fl_erase, fl_program, progress, fl_stage };
	const SysHead_t *sys = (const SysHead_t *)(uintptr_t)MAP_SYSTEM;

	BOARD_Init();
	ST7735S_SetBacklight(false);             /* the panel shows white until it is set up */
	KEYBOARD_Init();
	SYSTEM_DelayUs(300);
	if (UPDATE_Requested()) {                /* both lines low: for sure when still so after the pull-ups had their time */
		SYSTEM_DelayMs(100);
		if (UPDATE_Requested())
			installer(0);
	}
	/* The clock and data lines to the external flash are the LCD's, and the LCD is not set up yet: SPI1_Init sets up all
	 * of them, as it does for the system. Without it the core read nothing and dropped the waiting patch (2026-12-08). */
	SPI1_Init();
	EXTFLASH_Init();
	if (!PATCH_MapWrong(&port) && PATCH_Boot(&port, gVariantKind, gScratch) == PATCH_BROKEN)
		installer("UPDATE FAILED");
	/* read through the cache only now, after the last write */
	if (sys->magic != SYS_MAGIC || sys->layout != MAP_LAYOUT || sys->kind != gVariantKind || sys->entry < MAP_SYSTEM
	    || sys->entry >= MAP_SYSTEM_END || sys->end > MAP_SYSTEM_END)
		installer("NO SYSTEM");
	((void (*)(void *))(uintptr_t)sys->entry)(boot);
	for (;;)
		;
}
