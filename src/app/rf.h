/* Open-UV5R-Mini: guarded RF, the real-time session, the receive overlay and the sidetone for an APP_RF app.
 *
 * This is the app-facing half of phase 4: a table behind SYS_Feature(SYS_FEATURE_RF, RF_FEATURE_REV). It never hands
 * out a BK4819 register, a pin or a timing constant: every entry goes through the core's one owner (this file) and the
 * radio's own checks (RADIO_TxRefusalAt, RADIO_StartTx/EndTx).
 *
 * What ships refused, on purpose:
 *  - any power but 0 (the channel's), 1 (low) or 2 (high), any mode but 0 ("as the radio is") or 1 (CW), any max_ms of 0
 *    or over APPTX_CEILING_MS, and any receive-overlay mode above USB/700 Hz;
 *  - an app that did not declare APP_RF in its image (MODULES_RfAllowed, the one predicate every grant consults);
 *  - a band the radio refuses at that frequency, a core that has the radio (programming, an update, the picture), a
 *    second app while one holds it, a keyed radio, and an app that holds PC6, the wire or the fast clock.
 * The session keeps the 2 ms loop and defers display/BT/serial by the requested 20/10/5 ms; those are not measured.
 * Every refusal sets why(); nothing is clamped.
 *
 * Ownership is singular: RF_Open/RF_Reset belong to the open app (leave, eviction, the power switch, a call, the sleep);
 * RF_LinkTaken is called where the link is taken (app.c's monitor branch and PROGRAM's own start, beside IO_LinkTaken).
 * Release, refusal, a timeout and an error all call RADIO_EndTx and put the app's frequency back, so the radio ends in
 * receive. RF_Tick enforces the app's own deadline and also ends a transmission when the core takes the radio.
 *
 * The session state lives in .ram2 (like s_rest_mark): the image has no free bss. */
#ifndef APP_RF_H
#define APP_RF_H

#include <stdbool.h>
#include <stdint.h>

#define RF_POWER_CALIBRATED 0u        /* the channel's power setting */
#define RF_POWER_LOW        1u        /* the radio's two calibrated levels, whatever the channel says; revision 3. */
#define RF_POWER_HIGH       2u        /* The band's rules for the level are checked as for PTT. Others: refused. */
#define RF_MODE_AS_IS       0u        /* the radio's current demodulation */
#define RF_MODE_CW          1u        /* a CW carrier (radio.h RADIO_CwPrepare/RADIO_CwKeyTx): the PA gated, the bias
                                       * ramped, receive back after each mark. Revision 2 of the table; the channel's
                                       * power, and the radio's own band and calibration checks (no AM/USB refusal: a
                                       * carrier has no demodulation). The app asks for the receive overlay itself. */
#define RF_OVERLAY_OFF      0u
#define RF_OVERLAY_USB      1u        /* USB, 700 Hz beat, squelch open; gVfo unchanged */

enum { RF_SERVICE_DISPLAY = 0, RF_SERVICE_BT = 1, RF_SERVICE_SERIAL = 2 };   /* requested 20/10/5 ms */

typedef struct {
	uint16_t size;
	uint16_t rev;                     /* RF_FEATURE_REV */
	uint8_t  (*request)(uint32_t freq, uint8_t power, uint8_t mode, uint16_t max_ms);  /* 0: refused, see why() */
	bool     (*prepare)(uint8_t h);   /* PA off, tuned to the request's frequency, ready to key */
	bool     (*key)(uint8_t h, bool on);
	void     (*release)(uint8_t h);
	bool     (*session)(bool on);     /* true: the core keeps the 2 ms loop and defers slow work */
	bool     (*overlay)(uint8_t mode);/* 0: off; 1: USB/700 Hz receive overlay */
	bool     (*sidetone)(uint16_t hz, uint16_t ms);
	void     (*cancel)(void);         /* the sidetone off now, no residue */
	const char *(*why)(void);         /* the last reason: "OK" after success, else the refusal */
} RfFeature_t;
/* Revision 2 adds RF_MODE_CW (a value of the request's mode, not a member): an app that needs CW asks for revision 2
 * and a system that answers 1 refuses the mode, as a system that has no CW to offer. */
/* Revision 3 adds RF_POWER_LOW and RF_POWER_HIGH, values of the request's power. */
#define RF_FEATURE_REV 3u

void RF_Init(void);                  /* once at start-up: .ram2 is not cleared */
void RF_Open(const void *owner);
void RF_Reset(const void *owner);
void RF_Foreground(bool fg);
void RF_LinkTaken(void);
void RF_Tick(void);                   /* every app tick: the deadline, and the core taking the radio */

uint8_t RF_Request(uint32_t freq, uint8_t power, uint8_t mode, uint16_t max_ms);
bool RF_Prepare(uint8_t h);
bool RF_Key(uint8_t h, bool on);   /* RF_MODE_CW: a mark; off ramps down and returns to receive (prepare again) */
void RF_Release(uint8_t h);
bool RF_Session(bool on);
bool RF_SessionActive(void);
bool RF_ServiceDue(uint8_t service);
bool RF_Overlay(uint8_t mode);
bool RF_Sidetone(uint16_t hz, uint16_t ms);
void RF_Cancel(void);
const char *RF_Why(void);

#endif
