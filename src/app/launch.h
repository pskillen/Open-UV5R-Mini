/* Open-UV5R-Mini: one app opens another and hands it a short message (app/launch.c). An app gets it with
 * SYS_Feature(SYS_FEATURE_LAUNCH, LAUNCH_FEATURE_REV).
 *
 *   open() names the app that comes next. Nothing happens yet: return APPS_EXIT and the system opens it.
 *   read() in the other app's enter() gives the message and who sent it. It is there once. An app opened from the menu
 *   or a key has none.
 *
 * The name is the one in the menu ("MORSE"). One message waits at a time, and the last open() counts. */
#ifndef APP_LAUNCH_H
#define APP_LAUNCH_H

#include <stdbool.h>
#include <stdint.h>
#include "app/apps.h"

#define LAUNCH_MSG_MAX 24u             /* bytes of a message */
#define LAUNCH_NAME_LEN 17u            /* the room read() needs for the sender's name */
#define LAUNCH_FEATURE_REV 1u

typedef struct {
	uint16_t size, rev;
	/* false: no app of that name, or len is over LAUNCH_MSG_MAX. msg may be 0 when len is 0. */
	bool (*open)(const char *name, const void *msg, uint8_t len);
	/* -1: nothing was handed to this app. Else the message's length, of which up to max bytes are in buf; from (0, or
	 * LAUNCH_NAME_LEN bytes) gets the sender's name. */
	int  (*read)(void *buf, uint8_t max, char *from);
} LaunchFeature_t;

bool LAUNCH_To(const char *name, const void *msg, uint8_t len);
int  LAUNCH_Read(void *buf, uint8_t max, char *from);
/* BUTTON MAP's shortcut n (from 1) of the app of that id, which the core opens next: read() gives it the one byte n,
 * from "". */
void LAUNCH_Shortcut(uint8_t id, uint8_t n);
/* The core's side (app.c): an app is opening; and after one has closed, the app to open next, 0 for none. */
void LAUNCH_Opening(const AppDef_t *a);
const AppDef_t *LAUNCH_Next(void);

#endif
