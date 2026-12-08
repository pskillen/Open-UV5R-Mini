/* Open-UV5R-Mini: programming over the cable in normal mode, as CHIRP's UV-5R Mini driver expects. See program.c. */
#ifndef APP_PROGRAM_H
#define APP_PROGRAM_H

#include <stdbool.h>
#include <stdint.h>

#define PROGRAM_BAUD 115200u

/* First radio try (2026-11-22): the screen went white with CHIRP on. Cause: UART1's own fixed pins (0x1E5124 bit 7)
 * were left on, so the UART also drove PB0/PB1; UART_FixedPinsOff clears it (docs/RE-NOTES.md). Confirmed on a radio
 * (Sean, 2026-11-22: the screen works with CHIRP on). */
/* Switched in features.mk (ENABLE_CHIRP, ENABLE_SCREEN_TEST); these defaults are for builds without it. */
#ifndef PROGRAM_ENABLE
#define PROGRAM_ENABLE 1
#endif
#ifndef PROGRAM_SCREEN_TEST
#define PROGRAM_SCREEN_TEST 0
#endif

/* The same programming over Bluetooth SPP ("Wireless Cps"): only in the Bluetooth edition, whose SDK build sets it
 * (docs/BLUETOOTH.md). The open build has no Bluetooth, so 0. */
#ifndef PROGRAM_BT
#define PROGRAM_BT 0
#endif

enum { PROGRAM_IDLE, PROGRAM_DONE_READ, PROGRAM_DONE_WRITTEN };

#if PROGRAM_BT
/* Bytes received over Bluetooth SPP. Give this to BT_Init; it only queues them (any task), PROGRAM_Poll reads them. */
void PROGRAM_BtReceive(const uint8_t *data, uint16_t len);
#endif

#if PROGRAM_BT
/* The BLE edition's BT CHIRP app calls this every tick while it is open: a session when CHIRP says hello over
 * Bluetooth (blocking, as PROGRAM_Poll), else PROGRAM_IDLE. */
int PROGRAM_PollBt(void);
#endif

/* Set up the cable UART at 115200 (call once at start-up). */
void PROGRAM_Init(void);

/* Call every main-loop tick. When the programming software says hello (on the cable, or with PROGRAM_BT over
 * Bluetooth), this runs the whole session on that link (blocking, with the PROGRAM screen) and returns how it ended:
 * PROGRAM_DONE_WRITTEN means the channels or settings changed and the app must reload them. */
int  PROGRAM_Poll(void);
/* True while a session runs (the blocking CHIRP session a hello starts): the app's serial session is refused then. */
bool PROGRAM_Busy(void);
/* The cable's path is there: this build has the programming path and the flash check has not switched it off. The
 * app's serial session is refused when it is not (app/serial.c). */
bool PROGRAM_Ready(void);
/* Suspend wired input during paddle use and restore it with a clean receive buffer. */
void PROGRAM_PauseCable(bool pause);
/* the same with bytes already read from the cable (the debug monitor reads them first, app/monitor.h) */
/* The power-on picture a piece at a time, for the remote link (app/remset.c). Writes gather in the sector buffer until
 * another sector is touched or PictureEnd. */
void PROGRAM_PictureRead(uint32_t off, uint8_t *d, uint32_t n);
bool PROGRAM_PictureWrite(uint32_t off, const uint8_t *d, uint32_t n);
bool PROGRAM_PictureEnd(void);
int  PROGRAM_PollBytes(const uint8_t *b, int got);

#endif
