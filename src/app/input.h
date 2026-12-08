/* Open-UV5R-Mini: the radio's contacts as levels and edges, to the app that is open (app/input.c).
 *
 * An app used to see the keypad only as key() calls, and PTT never: PTT closed the app. This is the input feature
 * behind SYS_Feature(SYS_FEATURE_INPUT, INPUT_FEATURE_REV). An app that claims a contact has it: the core does not act
 * on it (a claimed PTT does not key the radio, a claimed key is not delivered to key()), and no other app can claim it
 * while it does.
 *
 * The feature belongs to the app that is open. app.c calls INPUT_Open with that app when one opens: claims from
 * before end there, and an app reads only the edges since it opened, so the key that opened it is not one of its own.
 * When the app goes (leave, EXIT, eviction, the power switch, an empty battery) or into the background, its claims end
 * (INPUT_Reset, with the app it is for: another app's eviction or leave is not its own), and a PTT still held then is
 * the radio's again only after it has been let go, so a contact held through EXIT does not become voice PTT on the
 * next tick. A background app's tick sees nothing to claim or release or read (INPUT_Foreground): the contacts are the
 * open app's.
 *
 * Contacts: the keypad's codes are their own bit (KEY_1 is bit 9, and so on), and PTT-A and PTT-B are above them. The
 * power switch is not a contact: INPUT_POWER's bit is refused, and is never in INPUT_ALL or in what down() returns.
 * Neither is EXIT: an app always has a way out, whatever it claims. */
#ifndef APP_INPUT_H
#define APP_INPUT_H

#include <stdbool.h>
#include <stdint.h>
#include "driver/keyboard.h"
#include "module/feature.h"

#define INPUT_PTT_A 24u
#define INPUT_PTT_B 25u
#define INPUT_POWER 26u               /* refused: the power switch stays the core's */
#define INPUT_BIT(c) (1ul << (c))
#define INPUT_PTT   (INPUT_BIT(INPUT_PTT_A) | INPUT_BIT(INPUT_PTT_B))
static inline uint32_t INPUT_PttMask(bool a, bool b)
{
	return (a ? INPUT_BIT(INPUT_PTT_A) : 0u) | (b ? INPUT_BIT(INPUT_PTT_B) : 0u);
}
/* Every contact there is: the keypad's own codes (KEY_EQUALS to KEY_HASH, 0 to 20) and the two PTTs. The power switch
 * and the codes above the keypad (21 to 23) are not contacts. */
#define INPUT_KEYS  (INPUT_BIT(KEY_EQUALS) | INPUT_BIT(KEY_VM) | INPUT_BIT(KEY_AB) | INPUT_BIT(KEY_LAMP) | \
                     INPUT_BIT(KEY_MENU) | INPUT_BIT(KEY_UP) | INPUT_BIT(KEY_DOWN) | INPUT_BIT(KEY_EXIT) | \
                     INPUT_BIT(KEY_1) | INPUT_BIT(KEY_2) | INPUT_BIT(KEY_3) | INPUT_BIT(KEY_STAR) | \
                     INPUT_BIT(KEY_4) | INPUT_BIT(KEY_5) | INPUT_BIT(KEY_6) | INPUT_BIT(KEY_0) | \
                     INPUT_BIT(KEY_7) | INPUT_BIT(KEY_8) | INPUT_BIT(KEY_9) | INPUT_BIT(KEY_HASH))
#define INPUT_ALL   (INPUT_KEYS | INPUT_PTT)

#define INPUT_FEATURE_REV 1u
#define INPUT_FEATURE_MEMBERS 4u      /* down, edges, claim, release: a member added at the end raises the revision */
#define INPUT_FEATURE_MEMBERS_FIRST 4u /* what the first revision has: a member added raises the count and the revision */
#define INPUT_EDGE_MAX 16u            /* the ring of changes: a reader slower than this loses the oldest, not the newest */

/* One contact changing. ms is the system's millisecond count when it happened: a later edge has a larger number. */
typedef struct {
	uint8_t  contact;             /* KEY_1, or INPUT_PTT_A */
	bool     down;                /* true: pressed; false: let go */
	uint32_t ms;
} InputEdge_t;

/* SYS_Feature(SYS_FEATURE_INPUT, INPUT_FEATURE_REV). Size first, then the revision; members are only added at the end. */
typedef struct {
	uint16_t size;
	uint16_t rev;
	uint32_t (*down)(void);                        /* every contact down now, one bit each */
	uint8_t  (*edges)(InputEdge_t *out, uint8_t max);   /* the changes since the last call, oldest first; up to max */
	bool     (*claim)(uint32_t mask);               /* false: one of them is claimed already, or no app is open */
	void     (*release)(uint32_t mask);
} InputFeature_t;

/* An app reads these, so their layout is fixed: on a radio (4-byte pointers) the table is 20 bytes and an edge is 8.
 * Adding a member at the end raises the member count and the revision together; anything else stops the build here. */
#ifdef __cplusplus
static_assert(INPUT_FEATURE_REV != 1u || INPUT_FEATURE_MEMBERS == INPUT_FEATURE_MEMBERS_FIRST,
              "a member added at the end: raise INPUT_FEATURE_REV, and record what the new one has");
static_assert(sizeof(void *) != 4 || sizeof(InputFeature_t) == 4 + 4 * INPUT_FEATURE_MEMBERS,
              "InputFeature_t: the table's size and its member count do not agree");
static_assert(sizeof(void *) != 4 || sizeof(InputEdge_t) == 8, "InputEdge_t: an edge's layout changed");
#else
_Static_assert(INPUT_FEATURE_REV != 1u || INPUT_FEATURE_MEMBERS == INPUT_FEATURE_MEMBERS_FIRST,
               "a member added at the end: raise INPUT_FEATURE_REV, and record what the new one has");
_Static_assert(sizeof(void *) != 4 || sizeof(InputFeature_t) == 4 + 4 * INPUT_FEATURE_MEMBERS,
               "InputFeature_t: the table's size and its member count do not agree");
_Static_assert(sizeof(void *) != 4 || sizeof(InputEdge_t) == 8, "InputEdge_t: an edge's layout changed");
#endif

/* The core's side: app.c opens and closes the feature with the app (the owner is the app, so only its own leaving
 * ends its claims), reads the contacts every tick, and says when a background app is running (it sees nothing it could
 * claim, release or read). */
void     INPUT_Open(const void *owner);
void     INPUT_Reset(const void *owner);
void     INPUT_Foreground(bool fg);
/* PTT levels shown to the app, and contacts still held physically or by the voice filter. */
void     INPUT_Tick(uint32_t now_ms, KEY_Code_t held, uint32_t ptt, uint32_t ptt_held);
/* The PTT levels an app sees: the raw contacts while an app that claims both PTTs has them, PTT is armed and LOCK PTT
 * is off; otherwise the voice-debounced levels, and none while unarmed or locked. */
static inline uint32_t INPUT_PttShown(uint32_t raw, uint32_t plain, bool paddle, bool armed, bool locked)
{
	if (paddle && armed && !locked)
		return raw & INPUT_PTT;
	if (!armed || locked)
		return 0u;
	return plain & INPUT_PTT;
}
uint32_t INPUT_Down(void);
uint8_t  INPUT_Edges(InputEdge_t *out, uint8_t max);
bool     INPUT_Claim(uint32_t mask);
void     INPUT_Release(uint32_t mask);
bool     INPUT_Claimed(uint32_t mask);
bool     INPUT_Taken(uint32_t mask);               /* claimed, or held since an app left: not the radio's */

#endif
