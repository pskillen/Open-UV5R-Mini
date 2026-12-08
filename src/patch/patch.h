/* Open-UV5R-Mini: system patches (docs/PATCH-UPDATE.md). The same code checks a patch in the running system and copies
 * it in from the core at power-on; hardware-independent (PATCH_Port), tested with power cuts by tests/patch_host.py.
 *
 * A patch is a raw deflate stream (window 8 KB) of steps, one 4 KB system sector each, in the order they are written:
 *   u16 sector (0 = MAP_SYSTEM), then pieces until 4096 bytes: varint (n - 1) * 4 + kind, n bytes of output:
 *     kind 0  n new bytes follow
 *     kind 1  copy n bytes of the old system; a zigzag varint follows: the change of (source - destination), 0 at the
 *             start of a step
 *     kind 2  as 1, then n bytes to add to the copied ones
 *   A copy may only read sectors not yet replaced (the sector being made is still the old one).
 *
 * Power can go at any moment: each new sector is first put in the spare sector and marked in the journal, then copied
 * into place and marked again. The step under way is done again from the spare sector, the others are left alone. */
#ifndef PATCH_PATCH_H
#define PATCH_PATCH_H

#include <stdint.h>
#include "module/map.h"

#define PATCH_WINDOW   8192u
#define PATCH_SECTORS  (MAP_SYSTEM_LEN / MAP_SECTOR)
#define PATCH_MAGIC    0x314A554Fu          /* "OUJ1" */

/* the journal sector: this header, then single bytes programmed to 0 */
typedef struct {
	uint32_t magic, layout, kind, steps;
	uint32_t patch_len, patch_crc;          /* CRC32 of the stage's bytes */
	uint32_t old_sum, new_sum;              /* PATCH_Sum over the whole system area, before and after */
	uint32_t reserved[7];
	uint32_t crc;                           /* CRC32 of the bytes above */
} PatchHead_t;                              /* 64 bytes */
#define PATCH_J_TRIES  0x80u                /* one byte per power-on that tried */
#define PATCH_J_NTRIES 16u
#define PATCH_J_DONE   0x90u
#define PATCH_J_GIVEUP 0x91u
#define PATCH_J_STEP   0x100u               /* two bytes a step: in the spare sector; in place */

typedef struct {
	/* raw flash, flash addresses; 0 = done. program: within one 256-byte page */
	int  (*read)(uint32_t addr, uint8_t *buf, uint32_t len);
	int  (*erase)(uint32_t addr);
	int  (*program)(uint32_t addr, const uint8_t *buf, uint32_t len);
	void (*progress)(uint32_t done, uint32_t of);   /* also keeps the watchdog quiet */
	int  (*stage)(uint32_t off, uint8_t *buf, uint32_t len);   /* the patch as received, from its start */
} PATCH_Port;

#define PATCH_SCRATCH 16384u                /* bytes of working RAM (4-byte aligned) */

typedef enum {
	PATCH_NONE = 0,                         /* nothing waiting */
	PATCH_APPLIED,                          /* copied in now */
	PATCH_DROPPED,                          /* not applied: the system is as it was */
	PATCH_BROKEN,                           /* the system is part old, part new and can't be finished */
} PatchResult_t;

uint32_t PATCH_Crc32(uint32_t crc, const uint8_t *p, uint32_t n);   /* start with 0 */
/* the app area's stored bytes: XOR with JieLi's cipher; addr and n multiples of 32 */
void     PATCH_Crypt(uint32_t flash_addr, uint8_t *p, uint32_t n);
/* the CRC32 of the CRC32s of the system's sectors (each as plain bytes) */
uint32_t PATCH_Sum(const PATCH_Port *port, uint8_t *scratch);
/* unpack the staged patch without writing: 0 when it fits the system and gives h->new_sum, else a reason */
/* 0: the flash address of MAP_CORE holds what the memory window shows there. Asked before anything is written: with a
 * wrong MAP_FLASH every write would land somewhere else. */
int      PATCH_MapWrong(const PATCH_Port *port);
int      PATCH_Check(const PATCH_Port *port, const PatchHead_t *h, uint8_t *scratch);
/* core: finish or start the patch in the journal, if there is one */
PatchResult_t PATCH_Boot(const PATCH_Port *port, uint32_t kind, uint8_t *scratch);

#endif
