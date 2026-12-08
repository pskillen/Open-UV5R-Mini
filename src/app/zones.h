/* Open-UV5R-Mini: zones, the system's part (app/zones.c). docs/ZONES-FORMAT.md is the table's format.
 *
 * The zone table (MMZ1, at 0xC000 in the external flash, written by Codeplug Studio) says which channels belong to each
 * of up to 24 zones. The ZONES app checks the whole table and says which side is in which zone; the system only reads
 * the member bitmaps, to step and scan inside a side's zone on the main screen, and keeps each side's zone over
 * power-off in one 32-byte record at 0xA920.
 *
 * A zone number is 0 for ALL CHANNELS (no zone) and 1-24 for the table's zone 0-23 (as the MM9PDY firmware has it).
 * Without a table, or with one the app has not accepted, every side is in ALL CHANNELS and nothing here changes what
 * the main screen does.
 *
 * Switched in features.mk (ENABLE_ZONES). Off: no zones.c, ZONES_Next is CHANNEL_Next and SYS_Feature answers NULL for
 * SYS_FEATURE_ZONE. */
#ifndef APP_ZONES_H
#define APP_ZONES_H

#include <stdbool.h>
#include <stdint.h>
#include "store/channels.h"

#ifndef ZONES_ENABLE
#define ZONES_ENABLE 1
#endif

#define ZONE_FEATURE_REV 1u
#define ZONE_FEATURE_MEMBERS 6u        /* read, load, side, channel, get, set: a member added at the end raises the revision */

/* The stamp: the table's CRC field (0xC03E, u16 LE) in the low half and the scan block's CRC field (0xC04E, u16 LE) in
 * the high half, as read. The scan value of a side: 0xFFFF no scan sets (SCAN ADD decides), 0xFFFE every member scans,
 * else the bit offset of the zone's first bit in the scan block's data. */
#define ZONE_SCAN_NONE 0xFFFFu
#define ZONE_SCAN_ALL 0xFFFEu

/* SYS_Feature(SYS_FEATURE_ZONE, ZONE_FEATURE_REV). Size first, then the revision; members are only added at the end. */
typedef struct {
	uint16_t size;
	uint16_t rev;
	/* Bytes of the zones sector, SPI 0xC000-0xCFFF: off + len <= 4096, else false and nothing read. */
	bool    (*read)(uint16_t off, void *buf, uint16_t len);
	/* Slot n (0-based) as the main screen has it; false when it is empty (CHANNEL_Load). */
	bool    (*load)(uint16_t n, Channel_t *ch);
	/* The selected side, 'A' or 'B' (APP_Side). */
	char    (*side)(void);
	/* The channel side (0 A, 1 B) is on, 0-based; -1 in VFO mode. */
	int     (*channel)(uint8_t side);
	/* The side's zone now (0 ALL CHANNELS, 1-24). *stamp is the stamp of the saved record, 0 when there is none. */
	uint8_t (*get)(uint8_t side, uint32_t *stamp);
	/* Puts side into zone (0 ALL, 1-24) with its scan value, for the table the caller checked (stamp), and saves
	 * both sides in the record. False: side, zone or scan value out of range (nothing changes), or the save failed
	 * (the zone holds until power-off). The channel is not moved: the app returns APPS_CHANNEL for that. */
	bool    (*set)(uint8_t side, uint8_t zone, uint16_t scan, uint32_t stamp);
} ZoneFeature_t;
#ifdef __cplusplus
static_assert(sizeof(void *) != 4 || sizeof(ZoneFeature_t) == 4 + 4 * ZONE_FEATURE_MEMBERS, "ZoneFeature_t: apps read what size covers");
#else
_Static_assert(sizeof(void *) != 4 || sizeof(ZoneFeature_t) == 4 + 4 * ZONE_FEATURE_MEMBERS, "ZoneFeature_t: apps read what size covers");
#endif

/* The system's side. */
#if ZONES_ENABLE
void ZONES_Load(void);                                  /* power-on, and after programming: both sides from the record */
int  ZONES_Next(uint8_t side, int n, int dir);          /* CHANNEL_Next inside the side's zone */
bool ZONES_ScanMap(uint8_t side, uint8_t map[125]);     /* the scan set's bitmap; false in ALL CHANNELS */
bool ZONES_Read(uint16_t off, void *buf, uint16_t len);
uint8_t ZONES_Get(uint8_t side, uint32_t *stamp);
bool ZONES_Set(uint8_t side, uint8_t zone, uint16_t scan, uint32_t stamp);
int  APP_SideChannel(uint8_t side);                     /* app.c: the channel a side is on, -1 in VFO mode */
#else
#define ZONES_Load() ((void)0)
#define ZONES_Next(side, n, dir) CHANNEL_Next(n, dir)
#define ZONES_ScanMap(side, map) false
#endif

#endif
