/* Open-UV5R-Mini: the key help (the flashlight key held) as a table, the same for the radio's screens and every app.
 *
 * The text is lines split by '\n'. A line that starts with key names is a row of the table: the keys in the left
 * column, what they do in the right one. "MENU  SEND / STOP", "UP/DN TEMPO", "4 6   TRANSPOSE", "HOLD #  KEY LOCK".
 * Key names: 0-9 and ranges (1-8), * # = F A/B V/M MENU EXIT UP DN DOWN UP/DN UP/DOWN LAMP PTT, with HOLD, TAP or X2 (pressed twice).
 * Any other line is a note across both columns. A line that starts with a space continues the one before it. */
#ifndef UI_SCREEN_HELP_H
#define UI_SCREEN_HELP_H

#include <stdint.h>

#define UI_HELP_ROWS 9              /* table rows on the screen at once */

/* The screen, from row `top` of the table: Begin, then Add each text in turn (0: nothing; one line or many), then
 * End, which draws the scroll bar and returns how many rows there are in all. */
void     UI_HelpBegin(const char *title, unsigned top);
void     UI_HelpAdd(const char *text);
unsigned UI_HelpEnd(void);

#endif
