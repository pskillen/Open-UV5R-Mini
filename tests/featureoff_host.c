/* PC test of a system built without the input feature (tests/featureoff_host.py: module/feature.c with INPUT_ENABLE=0).
 *
 * What it asserts: SYS_Feature is still in such a system, and answers NULL for the input feature at every revision, so
 * an app that asks for it gets nothing and falls back to key() — the plan's phase 2 exit (section 14). */
#include <stdio.h>
#include "module/feature.h"
#include "app/appdata.h"
#include "app/input.h"
#include "app/io.h"
#include "app/launch.h"
#include "app/light.h"
#include "app/memory.h"
#include "app/rf.h"
#include "app/serial.h"
#include "app/zones.h"

static int fails;

/* the firmware's: app/updater.c and app/program.c, and the cable (app/serial.c is linked in here too) */
bool UPD_Busy(void) { return false; }
bool PROGRAM_Busy(void) { return false; }
bool PROGRAM_Ready(void) { return true; }
bool REMSET_Busy(void) { return false; }
void UART_Send(const uint8_t *data, uint32_t len) { (void)data; (void)len; }

/* app/io.c's: this test asks what SYS_Feature hands out, not what the pins do (tests/io_host.py tests the broker) */
/* app/appdata.c's: the storage feature is not this test's subject (tests/appdata_host.py tests it) */
uint32_t APP_Load(uint32_t key, void *buf, uint32_t len) { (void)key; (void)buf; (void)len; return 0; }
uint32_t APP_Save(uint32_t key, const void *buf, uint32_t len) { (void)key; (void)buf; (void)len; return 0; }

bool IO_Claim(uint8_t pin, uint8_t mode) { (void)pin; (void)mode; return false; }
bool IO_Read(uint8_t pin) { (void)pin; return false; }
bool IO_Write(uint8_t pin, bool high) { (void)pin; (void)high; return false; }
void IO_Release(uint8_t pin) { (void)pin; }
bool IO_AnalogStream(uint8_t pin, uint16_t rate, int16_t *ring, uint32_t n)
{ (void)pin; (void)rate; (void)ring; (void)n; return false; }
int16_t IO_AnalogRead(uint8_t pin) { (void)pin; return 0; }
void IO_AnalogStop(void) { }
bool PERF_Set(uint8_t level) { (void)level; return false; }
uint8_t PERF_Level(void) { return 0; }

/* app/rf.c's: this test asks what SYS_Feature hands out, not what the radio does (tests/rf_host.py tests RF) */
uint8_t RF_Request(uint32_t f, uint8_t p, uint8_t m, uint16_t t) { (void)f; (void)p; (void)m; (void)t; return 0; }
bool RF_Prepare(uint8_t h) { (void)h; return false; }
bool RF_Key(uint8_t h, bool on) { (void)h; (void)on; return false; }
void RF_Release(uint8_t h) { (void)h; }
bool RF_Session(bool on) { (void)on; return false; }
bool RF_Overlay(uint8_t m) { (void)m; return false; }
bool RF_Sidetone(uint16_t hz, uint16_t ms) { (void)hz; (void)ms; return false; }
void RF_Cancel(void) { }
const char *RF_Why(void) { return 0; }

/* app/launch.c's: tests/launch_host.py tests it */
bool LAUNCH_To(const char *n, const void *m, uint8_t l) { (void)n; (void)m; (void)l; return false; }
int LAUNCH_Read(void *b, uint8_t m, char *f) { (void)b; (void)m; (void)f; return -1; }

/* app/app.c's: the memory channels */
bool APP_MemorySave(uint16_t n, const Channel_t *c) { (void)n; (void)c; return false; }
bool APP_MemoryRemove(uint16_t n) { (void)n; return false; }

/* app/zones.c's and app/app.c's: tests/zones_host.py tests zones.c; here only what SYS_Feature hands out */
bool ZONES_Read(uint16_t o, void *b, uint16_t l) { (void)o; (void)b; (void)l; return false; }
uint8_t ZONES_Get(uint8_t s, uint32_t *st) { (void)s; *st = 0; return 0; }
bool ZONES_Set(uint8_t s, uint8_t z, uint16_t sc, uint32_t st) { (void)s; (void)z; (void)sc; (void)st; return false; }
int APP_SideChannel(uint8_t s) { (void)s; return -1; }
char APP_Side(void) { return 'A'; }
bool CHANNEL_Load(uint16_t n, Channel_t *c) { (void)n; (void)c; return false; }

/* app/light.c's: the lights are in every build (the core resets them); this test only asks that the table is there */
void LIGHT_Flashlight(bool on) { (void)on; }
void LIGHT_Backlight(bool on) { (void)on; }
void LIGHT_Led(bool red, bool green) { (void)red; (void)green; }




static void ok(bool cond, const char *what)
{
	printf("%s %s\n", cond ? "ok  " : "FAIL", what);
	if (!cond)
		fails++;
}

int main(void)
{
#if !ZONES_ENABLE
	/* built with ENABLE_ZONES=0: the zones table is gone, the others stay (tests/featureoff_host.py builds this twice) */
	ok(SYS_Feature(SYS_FEATURE_ZONE, 0) == 0, "zones switched out: the zones table is NULL at any revision");
	ok(SYS_Feature(SYS_FEATURE_ZONE, ZONE_FEATURE_REV) == 0, "and at its own revision");
	ok(SYS_Feature(SYS_FEATURE_MEMORY, MEMORY_FEATURE_REV) != 0 && SYS_Feature(SYS_FEATURE_LAUNCH, LAUNCH_FEATURE_REV) != 0,
	   "launch and memory, the ids before it, are still handed out");
	ok(SYS_Feature(SYS_FEATURE_SERIAL, SERIAL_FEATURE_REV) != 0, "and so is the cable's session");
	printf(fails ? "FAIL: %d\n" : "all ok\n", fails);
	return fails ? 1 : 0;
#endif
	ok(INPUT_ENABLE == 0, "built with the input feature switched out");
	ok(SYS_Feature(SYS_FEATURE_INPUT, 0) == 0, "the input feature: NULL, at any revision");
	ok(SYS_Feature(SYS_FEATURE_INPUT, INPUT_FEATURE_REV) == 0, "and at its own revision: NULL");
	ok(SYS_Feature(SYS_FEATURE_INPUT, INPUT_FEATURE_REV + 1) == 0, "a newer revision: NULL");
	ok(SYS_Feature(0, 0) == 0 && SYS_Feature(99, 0) == 0, "no other id resolves either");
	ok(SYS_Feature(SYS_FEATURE_SERIAL, SERIAL_FEATURE_REV) != 0, "the cable's session is in every build (it is not the input feature)");
	ok(SYS_Feature(SYS_FEATURE_LIGHT, LIGHT_FEATURE_REV) != 0, "so are the lights, so the core can always clear them");

	printf(fails ? "FAIL: %d\n" : "all ok\n", fails);
	return fails ? 1 : 0;
}
