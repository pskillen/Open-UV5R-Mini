/* PC test of the phase-4 RF cleanup (tests/rf_cleanup_host.py builds it with app/rf.c, app/input.c, app/apptx.c and
 * app/tot.c).
 *
 * app.c's app_leave/APP_Evicted reset INPUT, SERIAL and IO and then RF; here the INPUT and RF ends are called in that
 * order. Each case starts a keyed RF session and a claimed PTT, then takes the app away one way:
 *  - EXIT, eviction, the power switch;
 *  - the app's ceiling (APPTX_Tick, as app.c calls it) and the real TOT code (TOT_AppTick driven to 15 s; it calls
 *    TOT_Tick and TOT_Response);
 *  - low battery (the core's refusal check ends it on the next tick);
 *  - an app that stopped using the session and never unkeyed while the core still ran: RF_Tick ends it at its own
 *    deadline and puts the frequency back (a tick that never returns needs the watchdog, DECISIONS 3);
 *  - overlay off leaves the user's monitor alone.
 * Every case must leave the radio receiving, the PA off, the app's frequency back and the claim released.
 */
#include <stdio.h>
#include <string.h>
#include "app/apps.h"
#include "app/apptx.h"
#include "app/input.h"
#include "app/rf.h"
#include "app/tot.h"
#include "radio/radio.h"
#include "ui/theme.h"

static int fails;
static RadioState_t state;
static int pa_bias = -1;
static int applies;
static int monitor;
static int overlay_on, overlay_off;
static int beeps, beep_hz, beep_ms;
static uint32_t now;
static uint32_t s_clock = 1000u;
static uint32_t tot_tx_ms;
static uint8_t tot_left_s;
Vfo_t gVfo;
uint32_t gAppsUptimeMs;
static bool allowed, blocked;
static const int app;

void RADIO_EndTx(void) { state = RADIO_RX; pa_bias = 0; }
void BK4819_SetPa(uint8_t bias, uint8_t gain) { (void)gain; pa_bias = bias; }
bool RADIO_StartTx(void) { state = RADIO_TX; pa_bias = 9; return true; }
RadioState_t RADIO_State(void) { return state; }
bool RADIO_Parked(void) { return false; }
bool RADIO_Probing(void) { return false; }
void RADIO_Apply(void) { applies++; }
void RADIO_Monitor(bool on) { if (!on) monitor++; }
void RADIO_Overlay(bool on) { if (on) overlay_on++; else overlay_off++; }
void RADIO_Beep(uint16_t hz, uint16_t ms) { beep_hz = hz; beep_ms = ms; beeps++; }
void IO_LedTx(bool on) { (void)on; }
void RADIO_BeepCancel(void) { }
const char *RADIO_TxRefusalAt(uint32_t f) { return f == 999u ? "NO TX PATH" : 0; }
/* CW is a mode of the same table: these are asked only when the test requests RF_MODE_CW, and must never be reached by
 * a voice request (the checks in tests/rf_host.c cover them in full). */
const char *RADIO_CwTxRefusalAt(uint32_t f) { (void)f; return "NO CW: CALIB FF"; }
bool RADIO_CwPrepare(void) { return false; }
bool RADIO_CwKeyTx(bool on) { (void)on; return false; }
bool RADIO_CwActive(void) { return false; }
bool RADIO_CwCheckPll(void) { return true; }
bool RADIO_CwPllFault(void) { return false; }
bool PROGRAM_Busy(void) { return false; }
bool UPD_Busy(void) { return false; }
bool REMSET_Busy(void) { return false; }
bool IO_Conflicting(void) { return false; }
bool MODULES_RfAllowed(const void *p) { return allowed && p == &app; }
AppTxRefusal_t APP_TxRefusal(void) { return blocked ? APP_TX_BATTERY : APP_TX_OK; }

static void ok(bool c, const char *what)
{
	printf("%s %s\n", c ? "ok  " : "FAIL", what);
	if (!c)
		fails++;
}

static void reset(void)
{
	state = RADIO_RX;
	pa_bias = -1;
	if (gAppsUptimeMs > s_clock)
		s_clock = gAppsUptimeMs;
	s_clock += 100u;
	now = s_clock;
	gAppsUptimeMs = s_clock;
	gVfo.freq = 43350000u;
	gVfo.tx_freq = 14400000u;
	allowed = true;
	blocked = false;
	beeps = 0;
	beep_hz = beep_ms = 0;
	tot_tx_ms = 0;
	tot_left_s = 0;
}

static void open_app(bool claim, bool ptt_down)
{
	INPUT_Open(&app);
	if (claim)
		ok(INPUT_Claim(INPUT_PTT), "claim PTT");
	if (ptt_down)
		INPUT_Tick(now, KEY_INVALID, INPUT_BIT(INPUT_PTT_A), INPUT_BIT(INPUT_PTT_A));
}

static void begin(bool claim, bool ptt_down)
{
	uint8_t h;

	reset();
	open_app(claim, ptt_down);
	RF_Open(&app);
	h = RF_Request(14500000u, 0, 0, 5000u);
	ok(h && RF_Prepare(h) && RF_Key(h, true) && state == RADIO_TX && pa_bias == 9, "a keyed RF session");
}

static void gone(void)
{
	INPUT_Reset(&app);
	RF_Reset(&app);
}

static void finished(const char *what, bool claim)
{
	ok(state == RADIO_RX && pa_bias == 0 && gVfo.freq == 43350000u && gVfo.tx_freq == 14400000u,
	   what);
	ok(applies > 1, "the close went through RADIO_Apply too");
	ok(!claim || !INPUT_Taken(INPUT_PTT), "the PTT claim is released");
}

int main(void)
{
	char cleared[16] = "stale";
	ok(!TOT_RefusalText(cleared, (uint8_t)sizeof cleared) && cleared[0] == 0,
	   "the app reader clears the bottom line when there is no refusal");

	begin(true, false);
	gone();
	finished("EXIT/leave: receive, PA off, both VFO fields back", true);

	begin(true, false);
	gone();
	finished("eviction: receive, PA off, both VFO fields back", true);

	begin(true, false);
	gone();
	finished("power-off: receive, PA off, both VFO fields back", true);

	begin(true, false);
	APPTX_Tick(APPTX_CEILING_MS, true, 0);   /* the core's ceiling, as app.c calls it */
	RF_Tick();
	gone();
	finished("ceiling: receive, PA off, both VFO fields back", true);

	begin(true, false);
	TOT_Tick(&tot_tx_ms, &tot_left_s, true, 1, 10);   /* leave some time, then receive must clear it */
	TOT_Tick(&tot_tx_ms, &tot_left_s, false, 1, 10);
	for (int i = 0; i < 500; i++)
		TOT_Tick(&tot_tx_ms, &tot_left_s, true, 1, 10);
	ok(tot_left_s == 10 && state == RADIO_TX, "the last-10-second countdown starts at 10 s");
	bool early = false;
	for (int i = 0; i < 999; i++)             /* 15 s at 10 ms: stock TOT setting 1 */
		if (TOT_Tick(&tot_tx_ms, &tot_left_s, true, 1, 10)) { early = true; break; }
	ok(!early && state == RADIO_TX, "a receive gap resets TOT, so the full 15 s remains");
	ok(TOT_AppTick(&tot_tx_ms, &tot_left_s, true, 1, 10), "the real app TOT path returns the timeout");
	ok(gTotTx.tot_hit && state == RADIO_RX, "the real app TOT path ends the transmission at its limit");
	char shown[16] = "";
	char published[22] = "";
	uint16_t published_color = 0;
	ok(gTotTx.tx_refused && TOT_RefusalText(shown, (uint8_t)sizeof shown),
	   "the app's refusal read honours gTotTx.tx_refused");
	ok(APP_TxRefused() && strcmp(APP_TxRefused(), "TX TIME OUT") == 0,
	   "the exported APP_TxRefused returns the production TOT reason");
	ok(gTotTx.tot_hit && gTotTx.tx_refused && gTotTx.tx_why && TOT_Refusal()
	   && strcmp(gTotTx.tx_why, "TX TIME OUT") == 0
	   && strcmp(TOT_Refusal(), "TX TIME OUT") == 0 && beeps == 1
	   && beep_hz == 400 && beep_ms == 300,
	   "TOT response sets the timeout state, publishes TX TIME OUT and beeps 400/300");
	ok(TOT_RefusalText(shown, (uint8_t)sizeof shown) && strcmp(shown, "TX TIME OUT") == 0,
	   "the app's bottom-line reader renders TX TIME OUT");
	ok(TOT_BottomLine(published, (uint8_t)sizeof published, &published_color)
	   && strcmp(published, "TX TIME OUT") == 0 && published_color == COLOR_TX,
	   "the app's bottom-line publication reaches the screen fields with TX TIME OUT and COLOR_TX");
	ok(state == RADIO_RX && pa_bias == 0 && gVfo.freq == 43350000u && gVfo.tx_freq == 14400000u
	   && !INPUT_Taken(INPUT_PTT),
	   "TOT response closes the RF session, PA off and claim released, before app leave");
	uint8_t h2 = RF_Request(14600000u, 0, 0, 5000u);
	ok(h2 && RF_Prepare(h2), "the app can request RF again after TOT without reopening");
	gone();
	finished("TOT: receive, PA off, both VFO fields back", true);

	begin(true, true);              /* PTT is held from the start, through the timeout */
	bool held_hit = false;
	for (int i = 0; i < 1500; i++)
		if (TOT_AppTick(&tot_tx_ms, &tot_left_s, true, 1, 10)) { held_hit = true; break; }
	ok(held_hit && state == RADIO_RX, "TOT times out while PTT is held");
	ok(!INPUT_Taken(INPUT_PTT),
	   "TOT releases a held PTT claim immediately; s_mute starts only when the app leaves");
	ok(INPUT_Claim(INPUT_PTT), "the held PTT's claim bit is free after TOT, not merely masked");
	INPUT_Release(INPUT_PTT);
	gone();                         /* the app leaves while the PTT is still down */
	ok(INPUT_Taken(INPUT_PTT), "a PTT still held at app leave is muted until it is let go");
	INPUT_Tick(now + 10u, KEY_INVALID, 0, 0);
	ok(!INPUT_Taken(INPUT_PTT), "letting go clears the post-leave mute");
	finished("TOT with PTT held: claim released, leave mutes until let go", true);

	begin(true, false);
	blocked = true;                 /* low battery while keyed */
	RF_Tick();
	gone();
	finished("low battery: receive, PA off, both VFO fields back", true);

	begin(true, false);
	gAppsUptimeMs += 5000u;         /* the app stopped using the session and never unkeyed */
	RF_Tick();                      /* the core's tick, not the app's: the session's own deadline */
	gone();
	finished("an app that stopped using the session: receive, PA off, both VFO fields back", true);

	begin(true, true);              /* PTT held through the leave: muted until let go */
	gone();
	ok(INPUT_Taken(INPUT_PTT), "a PTT held through the leave is not the radio's yet");
	INPUT_Tick(now + 10u, KEY_INVALID, 0, 0);
	ok(!INPUT_Taken(INPUT_PTT), "let go since: the radio has it again");

	reset();
	RF_Open(&app);
	ok(RF_Overlay(0), "overlay off");
	ok(pa_bias == -1 && monitor == 0, "overlay off touches neither the PA nor the monitor");
	ok(RF_Overlay(1) && overlay_on == 1, "overlay on: USB/700 Hz");
	RF_Reset(&app);
	ok(overlay_off == 1, "app reset closes the overlay");

	printf(fails ? "FAIL: %d\n" : "all ok\n", fails);
	return fails != 0;
}
