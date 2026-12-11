/* Open-UV5R-Mini: an app reads which zone each side is in, and sets the selected side's (SYS_FEATURE_ZONE),
 * as MENU, SCAN, ZONE does. The zone list itself the app reads from the flash. Implemented in app/app.c, which
 * holds each side's zone. */
#ifndef APP_ZONE_H
#define APP_ZONE_H

#include <stdbool.h>
#include <stdint.h>

#define ZONE_FEATURE_REV 1u

typedef struct {
	uint16_t size, rev;
	/* Side 0 is A and 1 is B: 0 all channels, 1 to the table's count. 0 for a side that is neither. */
	unsigned (*get)(unsigned side);
	/* The selected side into this zone, with MENU, SCAN, ZONE's checks. false, and nothing changed, when the
	 * radio has no zones, the selected side shows a VFO, zone is past the count, or the zone has no filled
	 * channel. */
	bool     (*set)(unsigned zone);
} ZoneFeature_t;

unsigned APP_Zone(unsigned side);
bool     APP_ZoneSet(unsigned zone);

#endif
