/* Open-UV5R-Mini: an app writes the memory channels (SYS_FEATURE_MEMORY). Reading them is CHANNEL_Load and
 * CHANNEL_Next (store/channels.h). Implemented in app/app.c, which knows what is on the screen. */
#ifndef APP_MEMORY_H
#define APP_MEMORY_H

#include "store/channels.h"

#define MEMORY_FEATURE_REV 1u

typedef struct {
	uint16_t size, rev;
	/* Writes channel n (0 to CHANNEL_COUNT - 1) and reads it back. ch->scan is its place in the channel scan. false:
	 * a frequency that cannot be saved, a system built without saving, the radio transmitting or being programmed, or
	 * the flash failed. Each call erases a flash sector: save when the user asks, not in a loop. */
	bool (*save)(uint16_t n, const Channel_t *ch);
	bool (*remove)(uint16_t n);      /* the slot empty; the same refusals */
} MemoryFeature_t;

bool APP_MemorySave(uint16_t n, const Channel_t *ch);
bool APP_MemoryRemove(uint16_t n);

#endif
