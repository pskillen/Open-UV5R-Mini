/* txtvec: known TEXT packets from the firmware's own encoder (src/radio/txt.c, txtaes.c), for tests/txtdecode_host.py.
 * Reuses the FIPS-197 AES of tests/txt_host.c (its main renamed). Built and run by tests/txtdecode_host.py.
 *
 *   txtvec keystream                                   the 32 LFSR bytes (TXT_Scramble of zeros)
 *   txtvec 5rm FROM ID PART TOTAL TEXT                 a 5RM part (TOTAL 1..2)
 *   txtvec 5rm-reply FROM ID TO RE                     a 5RM reply (parts 0)
 *   txtvec aes PHRASE ROOM NONCE10 FROM ID PART TOTAL RELAY TEXT      an AES part, NONCE10 = 5 bytes in hex
 *   txtvec aes-reply PHRASE ROOM NONCE10 FROM ID TO RE NAME
 *   txtvec aes-sync PHRASE ROOM NONCE10 FROM ID PAIRS_HEX            up to 14 bytes: (from, id) pairs
 * Numbers are decimal or 0x hex. ROUNDS is TXA_ROUNDS (20000) unless env TXVEC_ROUNDS is set.
 * Output: "air <hex>" (the 32 bytes as TXT_Seal leaves them, the FIFO order) and "plain <hex>" (after TXT_Scramble). */
#define main txt_host_main
#include "txt_host.c"
#undef main
#include <stdlib.h>

static unsigned num(const char *s) { return (unsigned)strtoul(s, 0, 0); }

static void out(const uint8_t *p)
{
	uint8_t q[TXT_LEN];

	printf("air   ");
	for (unsigned i = 0; i < TXT_LEN; i++) printf("%02x", p[i]);
	memcpy(q, p, TXT_LEN);
	TXT_Scramble(q);
	printf("\nplain ");
	for (unsigned i = 0; i < TXT_LEN; i++) printf("%02x", q[i]);
	printf("\n");
}

static void keys(const char *phrase, unsigned room, TxaKeys_t *k)
{
	uint8_t h[16];
	const char *r = getenv("TXVEC_ROUNDS");

	TXA_Master(aes, phrase, r ? (uint32_t)strtoul(r, 0, 0) : TXA_ROUNDS, h);
	TXA_Room(aes, h, (uint8_t)room, k);
	printf("enc   ");
	for (int i = 0; i < 16; i++) printf("%02x", k->enc[i]);
	printf("\nmac   ");
	for (int i = 0; i < 16; i++) printf("%02x", k->mac[i]);
	printf("\n");
}

int main(int argc, char **argv)
{
	uint8_t p[TXT_LEN], nonce[5];
	TxtPkt_t k;
	TxaKeys_t a;

	sbox();
	memset(&k, 0, sizeof k);
	memset(p, 0, sizeof p);
	if (argc >= 2 && !strcmp(argv[1], "keystream")) {
		TXT_Scramble(p);
		for (unsigned i = 0; i < TXT_LEN; i++) printf("%02x%s", p[i], i + 1 < TXT_LEN ? " " : "\n");
		return 0;
	}
	if (argc == 7 && !strcmp(argv[1], "5rm")) {
		k.from = (uint8_t)num(argv[2]); k.id = (uint8_t)num(argv[3]); k.part = (uint8_t)num(argv[4]); k.total = (uint8_t)num(argv[5]);
		strncpy(k.text, argv[6], TXT_CHARS);
		TXT_Seal(&k, p);
		out(p);
		return 0;
	}
	if (argc == 6 && !strcmp(argv[1], "5rm-reply")) {
		k.from = (uint8_t)num(argv[2]); k.id = (uint8_t)num(argv[3]); k.to = (uint8_t)num(argv[4]); k.re = (uint8_t)num(argv[5]);
		TXT_Seal(&k, p);
		out(p);
		return 0;
	}
	if (argc >= 5 && !strncmp(argv[1], "aes", 3)) {
		keys(argv[2], num(argv[3]), &a);
		hex(argv[4], nonce);
		if (!strcmp(argv[1], "aes") && argc == 11) {
			k.from = (uint8_t)num(argv[5]); k.id = (uint8_t)num(argv[6]); k.part = (uint8_t)num(argv[7]);
			k.total = (uint8_t)num(argv[8]); k.relay = num(argv[9]) != 0;
			strncpy(k.text, argv[10], TXA_CHARS);
		} else if (!strcmp(argv[1], "aes-reply") && argc == 10) {
			k.from = (uint8_t)num(argv[5]); k.id = (uint8_t)num(argv[6]); k.to = (uint8_t)num(argv[7]); k.re = (uint8_t)num(argv[8]);
			k.kind = TXK_REPLY;
			strncpy(k.text, argv[9], TXA_BODY);   /* the answering radio's name, as aestext.c reply() */
		} else if (!strcmp(argv[1], "aes-sync") && argc == 8) {
			k.from = (uint8_t)num(argv[5]); k.id = (uint8_t)num(argv[6]); k.kind = TXK_SYNC;
			hex(argv[7], (uint8_t *)k.text);
		} else {
			fprintf(stderr, "bad arguments\n");
			return 2;
		}
		TXA_Seal(aes, &a, nonce, &k, p);
		out(p);
		return 0;
	}
	fprintf(stderr, "usage: see the header of txtvec.c\n");
	return 2;
}
