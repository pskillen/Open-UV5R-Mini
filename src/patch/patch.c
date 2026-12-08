/* Open-UV5R-Mini: system patches. See patch/patch.h. */
#include "patch/patch.h"

/* ------------------------------------------------------------------ checksums and the flash cipher */
uint32_t PATCH_Crc32(uint32_t crc, const uint8_t *p, uint32_t n)
{
	static const uint32_t T[16] = {
		0x00000000u, 0x1DB71064u, 0x3B6E20C8u, 0x26D930ACu, 0x76DC4190u, 0x6B6B51F4u, 0x4DB26158u, 0x5005713Cu,
		0xEDB88320u, 0xF00F9344u, 0xD6D6A3E8u, 0xCB61B38Cu, 0x9B64C2B0u, 0x86D3D2D4u, 0xA00AE278u, 0xBDBDF21Cu };

	crc = ~crc;
	while (n--) {
		crc ^= *p++;
		crc = crc >> 4 ^ T[crc & 15u];
		crc = crc >> 4 ^ T[crc & 15u];
	}
	return ~crc;
}

void PATCH_Crypt(uint32_t flash_addr, uint8_t *p, uint32_t n)
{
	for (uint32_t i = 0; i < n; i += 32u) {
		uint16_t key = (uint16_t)(0xB50Fu ^ ((flash_addr + i - MAP_FLASH) >> 2));
		for (uint32_t k = 0; k < 32u; k++) {
			p[i + k] ^= (uint8_t)key;
			key = (key & 0x8000u) ? (uint16_t)(key << 1 ^ 0x1021u) : (uint16_t)(key << 1);
		}
	}
}

/* ------------------------------------------------------------------ working RAM */
#define INBUF 256u
#define HL    288u
#define HD    32u
typedef struct { uint16_t count[16], sym[HL]; } Huff_t;
typedef struct { uint16_t count[16], sym[HD]; } HuffD_t;

typedef struct {
	/* the inflater */
	uint8_t  win[PATCH_WINDOW];
	uint32_t wpos;                          /* bytes given out */
	uint32_t in_at, in_end, in_have, in_n;  /* stage offsets; the input buffer */
	uint8_t  in[INBUF];
	uint32_t bits, nbits;
	uint32_t run, dist;                     /* a copy under way */
	uint32_t raw;                           /* bytes left of a stored block */
	uint8_t  block, last;                   /* block: 0 between blocks, 1 stored, 2 coded */
	uint8_t  err;
	uint8_t  lens[HL + HD];
	uint16_t offs[16];
	Huff_t   lit;
	HuffD_t  dst;
	/* the patch */
	const PATCH_Port *port;
	uint8_t  written[(PATCH_SECTORS + 7u) / 8u];
	uint8_t  out[MAP_SECTOR] __attribute__((aligned(4)));
	uint8_t  tmp[256] __attribute__((aligned(4)));
} Work_t;

typedef char work_fits[sizeof(Work_t) <= PATCH_SCRATCH ? 1 : -1] __attribute__((unused));

/* ------------------------------------------------------------------ inflate (RFC 1951), one byte at a time */
static uint32_t in_byte(Work_t *w)
{
	if (w->in_n >= w->in_have) {
		uint32_t n = w->in_end - w->in_at;
		if (n > INBUF)
			n = INBUF;
		if (!n || w->port->stage(w->in_at, w->in, n)) {
			w->err = 1;
			return 0;
		}
		w->in_at += n;
		w->in_have = n;
		w->in_n = 0;
	}
	return w->in[w->in_n++];
}

static uint32_t bits(Work_t *w, uint32_t n)
{
	uint32_t v;

	while (w->nbits < n) {
		w->bits |= in_byte(w) << w->nbits;
		w->nbits += 8u;
	}
	v = w->bits & ((1u << n) - 1u);
	w->bits >>= n;
	w->nbits -= n;
	return v;
}

/* a table from code lengths; false: lengths that make no code */
static int build(Work_t *w, uint16_t *count, uint16_t *sym, const uint8_t *len, uint32_t n)
{
	int left = 1;

	for (uint32_t i = 0; i < 16u; i++)
		count[i] = 0;
	for (uint32_t i = 0; i < n; i++)
		count[len[i]]++;
	for (uint32_t i = 1; i < 16u; i++) {
		left = left * 2 - (int)count[i];
		if (left < 0)
			return 0;
	}
	w->offs[1] = 0;
	for (uint32_t i = 1; i < 15u; i++)
		w->offs[i + 1u] = (uint16_t)(w->offs[i] + count[i]);
	for (uint32_t i = 0; i < n; i++)
		if (len[i])
			sym[w->offs[len[i]]++] = (uint16_t)i;
	return 1;
}

static uint32_t decode(Work_t *w, const uint16_t *count, const uint16_t *sym)
{
	int code = 0, first = 0, index = 0;

	for (uint32_t l = 1; l < 16u && !w->err; l++) {
		int c = count[l];
		code |= (int)bits(w, 1);
		if (code - c < first)
			return sym[index + (code - first)];
		index += c;
		first = (first + c) << 1;
		code <<= 1;
	}
	w->err = 1;
	return 0;
}

static void block_start(Work_t *w)
{
	static const uint8_t ORDER[19] = { 16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15 };
	uint32_t type;

	w->last = (uint8_t)bits(w, 1);
	type = bits(w, 2);
	if (type == 0u) {
		uint32_t n, c;
		w->bits = w->nbits = 0;             /* at most 7 bits are ever left over here */
		n = in_byte(w);
		n |= in_byte(w) << 8;
		c = in_byte(w);
		c |= in_byte(w) << 8;
		if ((n ^ c) != 0xFFFFu)
			w->err = 1;
		w->raw = n;
		w->block = 1;
	} else if (type == 1u) {
		for (uint32_t i = 0; i < HL; i++)
			w->lens[i] = (uint8_t)(i < 144u ? 8 : i < 256u ? 9 : i < 280u ? 7 : 8);
		build(w, w->lit.count, w->lit.sym, w->lens, HL);
		for (uint32_t i = 0; i < 30u; i++)
			w->lens[i] = 5;
		build(w, w->dst.count, w->dst.sym, w->lens, 30);
		w->block = 2;
	} else if (type == 2u) {
		uint32_t nl = bits(w, 5) + 257u, nd = bits(w, 5) + 1u, nc = bits(w, 4) + 4u, i;
		if (nl > 286u || nd > 30u) {
			w->err = 1;
			return;
		}
		for (i = 0; i < 19u; i++)
			w->lens[ORDER[i]] = i < nc ? (uint8_t)bits(w, 3) : 0;
		if (!build(w, w->lit.count, w->lit.sym, w->lens, 19))
			w->err = 1;
		for (i = 0; i < nl + nd && !w->err; ) {
			uint32_t s = decode(w, w->lit.count, w->lit.sym), rep, v = 0;
			if (s < 16u) {
				w->lens[i++] = (uint8_t)s;
				continue;
			}
			if (s == 16u) {
				if (!i) {
					w->err = 1;
					return;
				}
				v = w->lens[i - 1u];
				rep = 3u + bits(w, 2);
			} else
				rep = s == 17u ? 3u + bits(w, 3) : 11u + bits(w, 7);
			if (i + rep > nl + nd) {
				w->err = 1;
				return;
			}
			while (rep--)
				w->lens[i++] = (uint8_t)v;
		}
		if (w->err || !w->lens[256] || !build(w, w->lit.count, w->lit.sym, w->lens, nl)
		    || !build(w, w->dst.count, w->dst.sym, w->lens + nl, nd))
			w->err = 1;
		w->block = 2;
	} else
		w->err = 1;
}

static uint8_t give(Work_t *w, uint32_t b)
{
	w->win[w->wpos++ & (PATCH_WINDOW - 1u)] = (uint8_t)b;
	return (uint8_t)b;
}

/* the next byte of the patch; at an error or the end: 0 with err set */
static uint8_t next(Work_t *w)
{
	static const uint16_t LB[29] = { 3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99,
	                                 115, 131, 163, 195, 227, 258 };
	static const uint8_t  LX[29] = { 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0 };
	static const uint16_t DB[30] = { 1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025,
	                                 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577 };
	static const uint8_t  DX[30] = { 0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12,
	                                 12, 13, 13 };
	uint32_t s;

	while (!w->err) {
		if (w->run) {
			w->run--;
			return give(w, w->win[(w->wpos - w->dist) & (PATCH_WINDOW - 1u)]);
		}
		if (w->block == 1u) {
			if (w->raw) {
				w->raw--;
				return give(w, in_byte(w));
			}
			w->block = 0;
		}
		if (w->block == 0u) {
			if (w->last) {
				w->err = 1;                 /* past the end */
				break;
			}
			block_start(w);
			continue;
		}
		s = decode(w, w->lit.count, w->lit.sym);
		if (w->err)
			break;
		if (s < 256u)
			return give(w, s);
		if (s == 256u) {
			w->block = 0;
			continue;
		}
		s -= 257u;
		if (s >= 29u) {
			w->err = 1;
			break;
		}
		w->run = LB[s] + bits(w, LX[s]);
		s = decode(w, w->dst.count, w->dst.sym);
		if (w->err || s >= 30u) {
			w->err = 1;
			break;
		}
		w->dist = DB[s] + bits(w, DX[s]);
		if (w->dist > w->wpos || w->dist > PATCH_WINDOW)
			w->err = 1;
	}
	w->run = 0;
	return 0;
}

/* ------------------------------------------------------------------ steps */
static void work_start(Work_t *w, const PATCH_Port *port, uint32_t len)
{
	uint8_t *p = (uint8_t *)w;

	for (uint32_t i = 0; i < sizeof *w; i++)
		p[i] = 0;
	w->port = port;
	w->in_end = len;
}

static uint32_t varint(Work_t *w)
{
	uint32_t v = 0;

	for (uint32_t s = 0; s < 32u && !w->err; s += 7u) {
		uint32_t b = next(w);
		v |= (b & 0x7Fu) << s;
		if (!(b & 0x80u))
			return v;
	}
	w->err = 1;
	return 0;
}

/* n plain bytes of the system at offset off (n up to 224) */
static int old_read(Work_t *w, uint32_t off, uint8_t *to, uint32_t n)
{
	uint32_t a = MAP_FL(MAP_SYSTEM) + off, lo = a & ~31u, len = ((a + n + 31u) & ~31u) - lo;

	if (w->port->read(lo, w->tmp, len))
		return -1;
	PATCH_Crypt(lo, w->tmp, len);
	for (uint32_t i = 0; i < n; i++)
		to[i] = w->tmp[a - lo + i];
	return 0;
}

#define WRITTEN(w, s) ((w)->written[(s) >> 3] >> ((s) & 7u) & 1u)

/* one step into w->out. make: copies are read and checked; otherwise only the stream is followed. Returns the sector,
 * or -1 */
static int step(Work_t *w, int make)
{
	uint32_t sec = next(w), at = 0;
	int32_t delta = 0;

	sec |= (uint32_t)next(w) << 8;
	if (w->err || sec >= PATCH_SECTORS || WRITTEN(w, sec))
		return -1;
	while (at < MAP_SECTOR) {
		uint32_t v = varint(w), kind = v & 3u, n = (v >> 2) + 1u;
		if (w->err || kind == 3u || n > MAP_SECTOR - at)
			return -1;
		if (kind == 0u) {
			while (n--)
				w->out[at++] = next(w);
			if (w->err)
				return -1;
			continue;
		}
		v = varint(w);
		delta += (int32_t)(v >> 1) ^ -(int32_t)(v & 1u);
		if (make) {
			int32_t src = (int32_t)(sec * MAP_SECTOR + at) + delta;
			if (src < 0 || (uint32_t)src + n > MAP_SYSTEM_LEN)
				return -1;
			for (uint32_t s = (uint32_t)src / MAP_SECTOR; s <= ((uint32_t)src + n - 1u) / MAP_SECTOR; s++)
				if (WRITTEN(w, s))
					return -1;
			for (uint32_t i = 0; i < n; ) {
				uint32_t m = n - i < 192u ? n - i : 192u;
				if (old_read(w, (uint32_t)src + i, w->out + at + i, m))
					return -1;
				i += m;
			}
		}
		if (kind == 2u)
			for (uint32_t i = 0; i < n; i++) {
				uint8_t b = next(w);
				w->out[at + i] = (uint8_t)(w->out[at + i] + b);
			}
		at += n;
		if (w->err)
			return -1;
	}
	return (int)sec;
}

static void mark(Work_t *w, uint32_t sec)
{
	w->written[sec >> 3] |= (uint8_t)(1u << (sec & 7u));
}

static uint32_t sum_of(const PATCH_Port *port, uint8_t *tmp, uint32_t sec)
{
	uint32_t a = MAP_FL(MAP_SYSTEM) + sec * MAP_SECTOR, crc = 0;

	for (uint32_t o = 0; o < MAP_SECTOR; o += 256u) {
		if (port->read(a + o, tmp, 256u))
			return 0;
		PATCH_Crypt(a + o, tmp, 256u);
		crc = PATCH_Crc32(crc, tmp, 256u);
	}
	return crc;
}

static uint32_t sum_add(uint32_t sum, uint32_t c)
{
	uint8_t b[4] = { (uint8_t)c, (uint8_t)(c >> 8), (uint8_t)(c >> 16), (uint8_t)(c >> 24) };

	return PATCH_Crc32(sum, b, 4);
}

uint32_t PATCH_Sum(const PATCH_Port *port, uint8_t *scratch)
{
	uint32_t sum = 0;

	for (uint32_t s = 0; s < PATCH_SECTORS; s++) {
		sum = sum_add(sum, sum_of(port, scratch, s));
		if (!(s & 7u))
			port->progress(0, 0);
	}
	return sum;
}

static uint32_t stage_crc(Work_t *w, uint32_t len)
{
	uint32_t crc = 0;

	for (uint32_t o = 0; o < len; o += 256u) {
		uint32_t n = len - o < 256u ? len - o : 256u;
		if (w->port->stage(o, w->tmp, n))
			return ~0u;
		crc = PATCH_Crc32(crc, w->tmp, n);
	}
	return crc;
}

static int head_ok(const PatchHead_t *h)
{
	return h->magic == PATCH_MAGIC && h->layout == MAP_LAYOUT && h->steps && h->steps <= PATCH_SECTORS && h->patch_len
	       && h->patch_len <= MAP_STAGE_LEN && PATCH_Crc32(0, (const uint8_t *)h, sizeof *h - 4u) == h->crc;
}

int PATCH_MapWrong(const PATCH_Port *port)
{
	uint8_t b[32] __attribute__((aligned(4)));
	const uint8_t *seen = (const uint8_t *)(uintptr_t)MAP_CORE;

	if (port->read(MAP_FL(MAP_CORE), b, sizeof b))
		return 1;
	PATCH_Crypt(MAP_FL(MAP_CORE), b, sizeof b);
	for (unsigned i = 0; i < sizeof b; i++)
		if (b[i] != seen[i])
			return 1;
	return 0;
}

int PATCH_Check(const PATCH_Port *port, const PatchHead_t *h, uint8_t *scratch)
{
	Work_t *w = (Work_t *)(void *)scratch;
	uint32_t crcs[PATCH_SECTORS], sum = 0;

	work_start(w, port, h->patch_len);
	if (!head_ok(h))
		return 1;
	if (stage_crc(w, h->patch_len) != h->patch_crc)
		return 2;
	for (uint32_t s = 0; s < PATCH_SECTORS; s++) {
		crcs[s] = sum_of(port, w->tmp, s);
		sum = sum_add(sum, crcs[s]);
		if (!(s & 7u))
			port->progress(0, 0);
	}
	if (sum != h->old_sum)
		return 3;                           /* made for another system */
	for (uint32_t k = 0; k < h->steps; k++) {
		int s = step(w, 1);
		if (s < 0)
			return 4;
		crcs[s] = PATCH_Crc32(0, w->out, MAP_SECTOR);
		mark(w, (uint32_t)s);
		port->progress(k + 1u, h->steps);
	}
	sum = 0;
	for (uint32_t s = 0; s < PATCH_SECTORS; s++)
		sum = sum_add(sum, crcs[s]);
	return sum == h->new_sum ? 0 : 5;
}

/* ------------------------------------------------------------------ the copier (core) */
static int j_byte(Work_t *w, uint32_t off, uint8_t *v)
{
	return w->port->read(MAP_FL(MAP_JOURNAL) + off, v, 1);
}

static int j_mark(Work_t *w, uint32_t off)
{
	uint8_t z = 0;

	return w->port->program(MAP_FL(MAP_JOURNAL) + off, &z, 1);
}

static int same(Work_t *w, uint32_t a, const uint8_t *p)
{
	for (uint32_t o = 0; o < MAP_SECTOR; o += 256u) {
		if (w->port->read(a + o, w->tmp, 256u))
			return 0;
		for (uint32_t i = 0; i < 256u; i++)
			if (w->tmp[i] != p[o + i])
				return 0;
	}
	return 1;
}

/* p (as stored) into the sector at a, checked, a few tries */
static int sector_write(Work_t *w, uint32_t a, const uint8_t *p)
{
	for (int t = 0; t < 4; t++) {
		int bad = w->port->erase(a);
		for (uint32_t o = 0; o < MAP_SECTOR && !bad; o += 256u)
			bad = w->port->program(a + o, p + o, 256u);
		if (!bad && same(w, a, p))
			return 0;
	}
	return -1;
}

PatchResult_t PATCH_Boot(const PATCH_Port *port, uint32_t kind, uint8_t *scratch)
{
	Work_t *w = (Work_t *)(void *)scratch;
	PatchHead_t h;
	uint8_t v, begun, tries;

	if (port->read(MAP_FL(MAP_JOURNAL), (uint8_t *)&h, sizeof h) || !head_ok(&h) || h.kind != kind)
		return PATCH_NONE;
	work_start(w, port, h.patch_len);
	if (j_byte(w, PATCH_J_DONE, &v) || v != 0xFFu || j_byte(w, PATCH_J_GIVEUP, &v) || v != 0xFFu)
		return PATCH_NONE;
	if (j_byte(w, PATCH_J_STEP, &begun))
		return PATCH_NONE;
	begun = begun != 0xFFu;                 /* the first step is in the spare sector, so the system may be changed */
	for (tries = 0; tries < PATCH_J_NTRIES; tries++) {
		if (j_byte(w, PATCH_J_TRIES + tries, &v))
			return begun ? PATCH_BROKEN : PATCH_NONE;
		if (v == 0xFFu)
			break;
	}
	if (!begun) {                           /* nothing touched yet: only start what is sure to fit */
		if (tries >= PATCH_J_NTRIES || PATCH_Check(port, &h, scratch)) {
			j_mark(w, PATCH_J_GIVEUP);
			return PATCH_DROPPED;
		}
		work_start(w, port, h.patch_len);
	} else if (stage_crc(w, h.patch_len) != h.patch_crc)
		return PATCH_BROKEN;
	if (tries < PATCH_J_NTRIES)
		j_mark(w, PATCH_J_TRIES + tries);

	for (uint32_t k = 0; k < h.steps; k++) {
		uint8_t in_spare, in_place;
		uint32_t a;
		int s;

		if (j_byte(w, PATCH_J_STEP + 2u * k, &in_spare) || j_byte(w, PATCH_J_STEP + 2u * k + 1u, &in_place))
			return PATCH_BROKEN;
		port->progress(k, h.steps);
		if (in_place == 0u || in_spare != 0xFFu) {
			s = step(w, 0);
			if (s < 0)
				return PATCH_BROKEN;
			mark(w, (uint32_t)s);
			a = MAP_FL(MAP_SYSTEM) + (uint32_t)s * MAP_SECTOR;
			if (in_place == 0u)
				continue;
			if (in_spare && j_mark(w, PATCH_J_STEP + 2u * k))   /* cut while being marked: for sure now */
				return PATCH_BROKEN;
			for (uint32_t o = 0; o < MAP_SECTOR; o += 256u)   /* made, not (surely) in place: from the spare sector */
				if (port->read(MAP_FL(MAP_SPARE) + o, w->out + o, 256u))
					return PATCH_BROKEN;
		} else {
			s = step(w, 1);
			if (s < 0)
				return PATCH_BROKEN;
			mark(w, (uint32_t)s);
			a = MAP_FL(MAP_SYSTEM) + (uint32_t)s * MAP_SECTOR;
			PATCH_Crypt(a, w->out, MAP_SECTOR);     /* as it is stored */
			if (sector_write(w, MAP_FL(MAP_SPARE), w->out) || j_mark(w, PATCH_J_STEP + 2u * k))
				return PATCH_BROKEN;
		}
		if (!same(w, a, w->out) && sector_write(w, a, w->out))
			return PATCH_BROKEN;
		if (j_mark(w, PATCH_J_STEP + 2u * k + 1u))
			return PATCH_BROKEN;
	}
	if (PATCH_Sum(port, w->tmp) != h.new_sum)
		return PATCH_BROKEN;
	j_mark(w, PATCH_J_DONE);
	return PATCH_APPLIED;
}
