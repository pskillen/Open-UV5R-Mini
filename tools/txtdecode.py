#!/usr/bin/env python3
r"""Decode Open UV5R Mini TEXT packets on the PC (receive only; it never touches a radio).

Stage 1: the `bytes` command turns the bytes of one packet into fields and names every check that fails.
Only the standard library is needed. Formats (docs/TEXT.md, "Decoding on the PC"):

    5rm     32 bytes: whitened, magic 0xB5, checksum at byte 29, trailer 55 55
    aes     32 bytes: whitened, magic 0xC5, AES-128 CTR, 6-byte AES-CMAC tag (needs the passphrase to check)
    k5      72 bytes: the K5 FIFO payload, text then 0, then zeros
    k5-air  74 to 80 bytes as they come off the air: the chip's scrambler and CRC are not known, so nothing is checked

    python tools/txtdecode.py bytes 10459a40ca5c7e28878d070e1c3870e0dda753a651a259b279f2f9efc3517e03
    python tools/txtdecode.py bytes --file packets.txt --json
    python tools/txtdecode.py bytes HEX --passphrase-file phrase.txt

Exit status: 0 every check that could run passed; 1 a check failed; 2 usage; 3 nothing could be checked (K5 on-air bytes).

Bytes are taken as FIFO order, the order TXT_Seal leaves them (p[0] p[1] ...). When the bytes as given fail the whitening
check, the decoder tries pairs swapped, bits reversed, both, all bits inverted, and the other LFSR starts, and reports the
first that gives a valid packet as a finding. It never applies one silently: the result stays FAIL.

The passphrase never goes on the command line: --ask-passphrase (hidden prompt) or --passphrase-file (first line).

--json shape (stable; stages 2 and 3 reuse it). Stage 2 and 3 may add keys, never rename or remove one:

    {"tool": "txtdecode", "version": VERSION, "schema": 1,
     "results": [RESULT, ...]}

    RESULT = {
      "index": 0,                          position among the inputs
      "label": null,                       free text a caller may set (stage 2: the packet's place in the key-up)
      "input": {"hex": "...", "length": 32},
      "format": "5rm" | "aes" | "k5" | "k5-air" | "unknown",
      "status": "ok" | "fail" | "unchecked",   unchecked: no check could run
      "checks": [{"name": "checksum", "where": "byte 29", "byte": [29, 29] | null,
                  "status": "ok" | "fail" | "skipped" | "info", "detail": "..."}],
      "fields": {...},                     per format, empty when the format is unknown
      "finding": null | {"transform": "pairs swapped", "pairs_swapped": false, "bits_reversed": false,
                         "inverted": false, "lfsr_start": 165, "text": "valid after: ..."},
      "transformed": null | RESULT,        the decode of the bytes after the finding's transform
      "notes": ["..."]
    }

    Types: sender, number, answers_sender, answers_number, room, length, parts and each of pairs' two numbers are integers
    (not hex strings); part is an integer, 0-based here (the text output shows it 1-based); parts is the count (0 for a
    reply or sync); text, text_radio, name and the *_hex keys are strings; reply, relay are booleans.

    fields, 5rm:    sender, number, part, parts, reply (bool), text, text_radio; for a reply answers_sender, answers_number
    fields, aes:    sender, number, part, parts, relay, nonce_hex, ciphertext_hex, tag_hex; with a passphrase also
                    room, kind ("message" | "reply" | "sync" | "unknown", unknown: a kind byte that is neither 0 nor 1,
                    with a note), text / text_radio, or for a reply answers_sender, answers_number, name,
                    or pairs [[sender, number], ...]
                    (for a sync request, the messages the asker already holds; the others are wanted; none means
                    "send me everything")
    fields, k5:     text, text_radio, length
    fields, k5-air: raw_hex, length

Later stages add `audio`, `run` and `synth` commands and `analyse(keyup, ctx)` below the marked line, and call decode_packet().
"""
import argparse
import getpass
import json
import sys

VERSION = "1"
SCHEMA = 1
TOOL = "txtdecode"

# ---------------------------------------------------------------------------------------------------------------------
# AES-128 and AES-CMAC, standard library only (FIPS-197, RFC 4493)
# ---------------------------------------------------------------------------------------------------------------------


def _tables():
    sbox = [0] * 256
    p = q = 1
    while True:
        p = (p ^ ((p << 1) & 0xFF) ^ (0x1B if p & 0x80 else 0)) & 0xFF       # p * 3
        q ^= (q << 1) & 0xFF                                                  # q / 3
        q ^= (q << 2) & 0xFF
        q ^= (q << 4) & 0xFF
        if q & 0x80:
            q ^= 0x09
        x = q
        for k in range(1, 5):
            x ^= ((q << k) | (q >> (8 - k))) & 0xFF
        sbox[p] = (x ^ 0x63) & 0xFF
        if p == 1:
            break
    sbox[0] = 0x63
    te0, te1, te2, te3 = [], [], [], []
    for s in sbox:
        s2 = ((s << 1) ^ (0x1B if s & 0x80 else 0)) & 0xFF
        s3 = s2 ^ s
        te0.append(s2 << 24 | s << 16 | s << 8 | s3)
        te1.append(s3 << 24 | s2 << 16 | s << 8 | s)
        te2.append(s << 24 | s3 << 16 | s2 << 8 | s)
        te3.append(s << 24 | s << 16 | s3 << 8 | s2)
    return sbox, te0, te1, te2, te3


_SBOX, _TE0, _TE1, _TE2, _TE3 = _tables()


class AES128:
    """Encrypts blocks under one key. The key schedule is done once, so 20000 blocks under one key are quick."""

    def __init__(self, key):
        if len(key) != 16:
            raise ValueError("AES-128 key must be 16 bytes")
        w = [int.from_bytes(key[i:i + 4], "big") for i in range(0, 16, 4)]
        rcon = 1
        for i in range(4, 44):
            t = w[i - 1]
            if i % 4 == 0:
                t = ((t << 8) | (t >> 24)) & 0xFFFFFFFF
                t = (_SBOX[t >> 24] << 24 | _SBOX[(t >> 16) & 255] << 16 | _SBOX[(t >> 8) & 255] << 8 | _SBOX[t & 255])
                t ^= rcon << 24
                rcon = ((rcon << 1) ^ (0x1B if rcon & 0x80 else 0)) & 0xFF
            w.append(w[i - 4] ^ t)
        self.rk = w

    def encrypt_words(self, s0, s1, s2, s3):
        rk, e0, e1, e2, e3 = self.rk, _TE0, _TE1, _TE2, _TE3
        s0 ^= rk[0]
        s1 ^= rk[1]
        s2 ^= rk[2]
        s3 ^= rk[3]
        for r in range(4, 40, 4):
            t0 = e0[s0 >> 24] ^ e1[(s1 >> 16) & 255] ^ e2[(s2 >> 8) & 255] ^ e3[s3 & 255] ^ rk[r]
            t1 = e0[s1 >> 24] ^ e1[(s2 >> 16) & 255] ^ e2[(s3 >> 8) & 255] ^ e3[s0 & 255] ^ rk[r + 1]
            t2 = e0[s2 >> 24] ^ e1[(s3 >> 16) & 255] ^ e2[(s0 >> 8) & 255] ^ e3[s1 & 255] ^ rk[r + 2]
            s3 = e0[s3 >> 24] ^ e1[(s0 >> 16) & 255] ^ e2[(s1 >> 8) & 255] ^ e3[s2 & 255] ^ rk[r + 3]
            s0, s1, s2 = t0, t1, t2
        sb = _SBOX
        return (((sb[s0 >> 24] << 24 | sb[(s1 >> 16) & 255] << 16 | sb[(s2 >> 8) & 255] << 8 | sb[s3 & 255]) ^ rk[40]),
                ((sb[s1 >> 24] << 24 | sb[(s2 >> 16) & 255] << 16 | sb[(s3 >> 8) & 255] << 8 | sb[s0 & 255]) ^ rk[41]),
                ((sb[s2 >> 24] << 24 | sb[(s3 >> 16) & 255] << 16 | sb[(s0 >> 8) & 255] << 8 | sb[s1 & 255]) ^ rk[42]),
                ((sb[s3 >> 24] << 24 | sb[(s0 >> 16) & 255] << 16 | sb[(s1 >> 8) & 255] << 8 | sb[s2 & 255]) ^ rk[43]))

    def encrypt(self, block):
        if len(block) != 16:
            raise ValueError("AES block must be 16 bytes")
        w = [int.from_bytes(block[i:i + 4], "big") for i in range(0, 16, 4)]
        return b"".join(x.to_bytes(4, "big") for x in self.encrypt_words(*w))


def _xor(a, b):
    return bytes(x ^ y for x, y in zip(a, b))


def _twice(a):
    v = int.from_bytes(a, "big") << 1
    if v >> 128:
        v = (v & ((1 << 128) - 1)) ^ 0x87
    return v.to_bytes(16, "big")


def aes_cmac(aes, msg):
    """AES-CMAC (RFC 4493) of msg under the AES128 object `aes`: 16 bytes."""
    k1 = _twice(aes.encrypt(bytes(16)))
    k2 = _twice(k1)
    n = max(1, (len(msg) + 15) // 16)
    complete = len(msg) > 0 and len(msg) % 16 == 0
    last = msg[16 * (n - 1):]
    last = _xor(last, k1) if complete else _xor(last + b"\x80" + bytes(15 - len(last)), k2)
    x = bytes(16)
    for i in range(n - 1):
        x = aes.encrypt(_xor(x, msg[16 * i:16 * i + 16]))
    return aes.encrypt(_xor(x, last))


# ---------------------------------------------------------------------------------------------------------------------
# TEXT AES key derivation and packet helpers (src/radio/txtaes.c)
# ---------------------------------------------------------------------------------------------------------------------

TXA_ROUNDS = 20000
TXA_ROOMS = 10
TXA_PHRASE = 16


class Secret:
    """A passphrase and its derived keys, derived once. `rounds` is 20000 unless a test vector was made with fewer."""

    def __init__(self, phrase, rounds=TXA_ROUNDS):
        self.phrase = bytes(phrase)[:TXA_PHRASE]
        self.truncated = len(phrase) > TXA_PHRASE
        self.rounds = rounds
        self._h = None
        self._rooms = {}

    def master(self):
        if self._h is None:
            aes = AES128(self.phrase.ljust(16, b"\0"))
            h = [int.from_bytes(b"OPEN-UV5R TEXT 1"[i:i + 4], "big") for i in range(0, 16, 4)]
            for _ in range(self.rounds):
                t = aes.encrypt_words(*h)
                h = [h[0] ^ t[0], h[1] ^ t[1], h[2] ^ t[2], h[3] ^ t[3]]
            self._h = b"".join(x.to_bytes(4, "big") for x in h)
        return self._h

    def room(self, room):
        """(enc AES128, mac AES128) for room 0..9."""
        if room not in self._rooms:
            aes = AES128(self.master())
            t = bytearray(16)
            t[14] = room
            t[15] = 1
            enc = aes.encrypt(bytes(t))
            t[15] = 2
            mac = aes.encrypt(bytes(t))
            self._rooms[room] = (AES128(enc), AES128(mac))
        return self._rooms[room]


def aes_ctr(enc, packet):
    """The 17 plaintext bytes of an AES packet's bytes 9-25 (counter block: nonce, bytes 1-3, zeros, block number)."""
    c = bytearray(16)
    c[0:5] = packet[4:9]
    c[5:8] = packet[1:4]
    out = bytearray()
    stream = b""
    for i in range(17):
        if i % 16 == 0:
            c[15] = 1 + i // 16
            stream = enc.encrypt(bytes(c))
        out.append(packet[9 + i] ^ stream[i % 16])
    return bytes(out)


# ---------------------------------------------------------------------------------------------------------------------
# Whitening and transforms (src/radio/txt.c)
# ---------------------------------------------------------------------------------------------------------------------

LFSR_START = 0xA5
MAGIC_5RM = 0xB5
MAGIC_AES = 0xC5
TXT_LEN = 32
TXT_MAX = 50
K5_LEN = 72
K5_AIR_MIN = 74
K5_AIR_MAX = 80


def whiten(data, start=LFSR_START):
    """XOR with TXT_Scramble's keystream (it undoes itself). Start 0 gives the data back unchanged."""
    state = start
    out = bytearray()
    for b in data:
        out.append(b ^ state)
        state = ((state << 1) ^ (0x1D if state & 0x80 else 0)) & 0xFF
    return bytes(out)


def _bitrev(b):
    return int("{:08b}".format(b)[::-1], 2)


_REV = bytes(_bitrev(i) for i in range(256))


def swap_pairs(data):
    out = bytearray(data)
    for i in range(0, len(out) - 1, 2):
        out[i], out[i + 1] = out[i + 1], out[i]
    return bytes(out)


def reverse_bits(data):
    return bytes(_REV[b] for b in data)


def invert(data):
    return bytes(b ^ 0xFF for b in data)


def _transforms():
    """In the order they are tried: pairs swapped, bits reversed, both, then each of those four and the plain bytes inverted."""
    out = []
    for inv in (False, True):
        for swap, rev in ((False, False), (True, False), (False, True), (True, True)):
            if not (swap or rev or inv):
                continue
            out.append((swap, rev, inv))
    return out


def _transform_name(swap, rev, inv):
    parts = []
    if swap:
        parts.append("pairs swapped")
    if rev:
        parts.append("bits reversed")
    if inv:
        parts.append("all bits inverted")
    return " and ".join(parts) if parts else "as given"


def _undo(data, swap, rev, inv):
    if inv:
        data = invert(data)
    if rev:
        data = reverse_bits(data)
    if swap:
        data = swap_pairs(data)
    return data


def printable(b):
    return 0x20 <= b <= 0x7E


def show_text(raw):
    """Characters as they are; anything else as \\xNN."""
    return "".join(chr(b) if printable(b) and b != 0x5C else ("\\\\" if b == 0x5C else "\\x%02x" % b) for b in raw)


def radio_text(raw):
    """As the radio shows it: anything outside 0x20..0x7E is a '?'."""
    return "".join(chr(b) if printable(b) else "?" for b in raw)


def _until_zero(raw):
    i = raw.find(b"\0")
    return raw if i < 0 else raw[:i]


# ---------------------------------------------------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------------------------------------------------


def _check(name, status, detail="", byte=None):
    where = None
    if byte is not None:
        lo, hi = byte
        where = ("byte %d" % lo) if lo == hi else ("bytes %d-%d" % (lo, hi))
    return {"name": name, "where": where, "byte": list(byte) if byte else None, "status": status, "detail": detail}


def _result(raw, fmt="unknown"):
    return {"index": 0, "label": None, "input": {"hex": raw.hex(), "length": len(raw)}, "format": fmt, "status": "ok",
            "checks": [], "fields": {}, "finding": None, "transformed": None, "notes": []}


def _finish(res):
    st = [c["status"] for c in res["checks"]]
    if "fail" in st:
        res["status"] = "fail"
    elif "ok" in st:
        res["status"] = "ok"
    else:
        res["status"] = "unchecked"
    return res


def _hexb(b):
    return "0x%02x" % b


# ---------------------------------------------------------------------------------------------------------------------
# 5RM and AES packets (32 bytes)
# ---------------------------------------------------------------------------------------------------------------------


def _sum(plain):
    return (0x5A + sum(plain[:29])) & 0xFF


def _length_check(res, n):
    if n == TXT_LEN:
        res["checks"].append(_check("length", "ok", "32 bytes"))
    elif n == TXT_LEN + 1:
        res["checks"].append(_check("length", "info", "33 bytes: byte 32 is beyond the packet and is not checked", (32, 32)))
    elif n < TXT_LEN:
        res["checks"].append(_check("length", "fail", "%d bytes, %d short; byte%s %s missing%s" % (
            n, TXT_LEN - n, "s" if TXT_LEN - n > 1 else "", ("%d" % n) if TXT_LEN - n == 1 else "%d-31" % n,
            ", trailer not checked" if n < 32 else ""), (n, 31)))
    else:
        res["checks"].append(_check("length", "fail", "%d bytes, %d more than 32; only the first 32 are decoded" % (n, n - TXT_LEN),
                                    (32, n - 1)))


def _magic_hint(b):
    """Name a byte 0 that is one bit from a magic."""
    for magic, name in ((MAGIC_5RM, "5RM"), (MAGIC_AES, "AES")):
        d = b ^ magic
        if d and d & (d - 1) == 0:
            return "; it is one bit from 0x%02x (%s)" % (magic, name)
    return ""


def _decode_family(raw, fmt, secret, search):
    """Decode the 32-byte family (5RM, AES) from the bytes as given. fmt: "auto", "5rm" or "aes"."""
    res = _result(raw)
    n = len(raw)
    _length_check(res, n)
    body = raw[:TXT_LEN]
    if body == b"\x55" * TXT_LEN:
        res["checks"].append(_check("not whitened", "fail", "32 x 0x55: the AES TEXT self-check failure frame (aestext.c:657-658), "
                                    "sent when the radio's AES block gave a wrong answer", (0, 31)))
        res["format"] = fmt if fmt in ("5rm", "aes") else "aes"
        return _finish(res)
    plain = whiten(body)
    magic = plain[0] if plain else None
    if fmt == "auto":
        if magic == MAGIC_5RM:
            fmt = "5rm"
        elif magic == MAGIC_AES:
            fmt = "aes"
    want = MAGIC_5RM if fmt == "5rm" else MAGIC_AES if fmt == "aes" else None
    if n == 0:
        res["checks"].append(_check("whitening", "skipped", "no bytes"))
        return _finish(res)
    if want is None or magic != want:
        what = {"5rm": "0xb5 (5RM)", "aes": "0xc5 (AES)"}.get(fmt, "0xb5 (5RM) or 0xc5 (AES)")
        res["checks"].append(_check("whitening", "fail", "with start 0xa5 byte 0 is %s, want %s%s" % (
            _hexb(magic), what, _magic_hint(magic)), (0, 0)))
        if search and n >= TXT_LEN:
            res["finding"], res["transformed"] = _search(body, fmt, secret)
        return _finish(res)
    res["format"] = fmt
    res["checks"].append(_check("whitening", "ok", "byte 0 is %s with start 0xa5" % _hexb(magic), (0, 0)))
    if fmt == "5rm":
        _fields_5rm(res, plain)
    else:
        _fields_aes(res, plain, secret)
    return _finish(res)


def _fields_5rm(res, plain):
    n = len(plain)
    if n >= 30:
        want = _sum(plain)
        got = plain[29]
        if got == want:
            res["checks"].append(_check("checksum", "ok", "0x%02x" % got, (29, 29)))
        else:
            d = (got - want) & 0xFF
            hint = ""
            for dd in (d, (-d) & 0xFF):
                if dd and dd & (dd - 1) == 0:
                    hint = "; the difference is a single bit, so probably one wrong bit in bytes 0-28"
                    break
            res["checks"].append(_check("checksum", "fail", "got %s, bytes 0-28 give %s%s" % (_hexb(got), _hexb(want), hint), (29, 29)))
    else:
        res["checks"].append(_check("checksum", "skipped", "byte 29 missing", (29, 29)))
    for i in (30, 31):
        if n > i:
            if plain[i] == 0x55:
                res["checks"].append(_check("trailer", "ok", "0x55", (i, i)))
            else:
                res["checks"].append(_check("trailer", "fail", "got %s, want 0x55 (the pair reads %s)" % (
                    _hexb(plain[i]), " ".join("%02x" % b for b in plain[30:32])), (i, i)))
        else:
            res["checks"].append(_check("trailer", "skipped", "byte %d missing" % i, (i, i)))
    if n < 4:
        res["checks"].append(_check("header", "skipped", "byte 3 missing", (3, 3)))
        return
    part, parts = plain[3] >> 4, plain[3] & 15
    f = res["fields"]
    f.update({"sender": plain[1], "number": plain[2], "part": part, "parts": parts, "reply": parts == 0})
    if parts > 2:
        res["checks"].append(_check("header", "fail", "parts %d, want 0 (reply), 1 or 2" % parts, (3, 3)))
    elif parts and part >= parts:
        res["checks"].append(_check("header", "fail", "part %d of %d: the number sent (%d, counted from 0) must be below the total" % (part + 1, parts, part), (3, 3)))
    else:
        res["checks"].append(_check("header", "ok", "reply" if parts == 0 else "part %d of %d" % (part + 1, parts), (3, 3)))
    if parts == 0:
        if n >= 6:
            f["answers_sender"], f["answers_number"] = plain[4], plain[5]
    else:
        text = _until_zero(plain[4:29])
        f["text"], f["text_radio"] = show_text(text), radio_text(text)
        if any(plain[4 + len(text):29]):
            res["notes"].append("non-zero bytes after the end of the text (bytes %d-28); the radio ignores them" % (4 + len(text)))


def _fields_aes(res, plain, secret):
    n = len(plain)
    f = res["fields"]
    if n >= 4:
        part, parts, relay = plain[3] >> 4, plain[3] & 7, bool(plain[3] & 8)
        f.update({"sender": plain[1], "number": plain[2], "part": part, "parts": parts, "relay": relay})
        if parts > 5:
            res["checks"].append(_check("header", "fail", "parts %d, want 0 (reply or sync) to 5" % parts, (3, 3)))
        elif parts and part >= parts:
            res["checks"].append(_check("header", "fail", "part %d of %d: the number sent (%d, counted from 0) must be below the total" % (part + 1, parts, part), (3, 3)))
        else:
            res["checks"].append(_check("header", "ok", ("reply or sync request" if parts == 0 else "part %d of %d" % (part + 1, parts))
                                        + (", relayed" if relay else ""), (3, 3)))
    else:
        res["checks"].append(_check("header", "skipped", "byte 3 missing", (3, 3)))
        parts = None
    if n >= 9:
        f["nonce_hex"] = plain[4:9].hex()
    if n >= 26:
        f["ciphertext_hex"] = plain[9:26].hex()
    if n >= 32:
        f["tag_hex"] = plain[26:32].hex()
    if n < 32:
        res["checks"].append(_check("cmac", "skipped", "the 6-byte tag (bytes 26-31) is incomplete", (26, 31)))
        return
    if secret is None:
        res["checks"].append(_check("cmac", "skipped", "CMAC not checked: no passphrase", (26, 31)))
        return
    body = bytes(plain[:26])
    tag = bytes(plain[26:32])
    near = None
    for room in range(TXA_ROOMS):
        enc, mac = secret.room(room)
        want = aes_cmac(mac, body)[:6]
        if want == tag:
            res["checks"].append(_check("cmac", "ok", "room %d" % room, (26, 31)))
            f["room"] = room
            _plain_aes(res, plain, enc, parts)
            return
        if room == 0:
            near = want
    diff = [26 + i for i in range(6) if near[i] != tag[i]]
    where = ("tag byte %d differs" % diff[0]) if len(diff) == 1 else "%d of 6 tag bytes differ" % len(diff)
    res["checks"].append(_check("cmac", "fail", "no room 0-9 matches (room 0: %s; got %s, want %s). Wrong passphrase, or a wrong bit in bytes 0-25%s" % (
        where, tag.hex(), near.hex(), "" if len(diff) != 1 else ", or in byte %d" % diff[0]), (26, 31)))


def _plain_aes(res, plain, enc, parts):
    f = res["fields"]
    p = aes_ctr(enc, plain)
    if parts:
        text = _until_zero(p)
        f["kind"] = "message"
        f["text"], f["text_radio"] = show_text(text), radio_text(text)
        return
    kind = p[2]
    if kind == 0:
        f["kind"] = "reply"
        f["answers_sender"], f["answers_number"] = p[0], p[1]
        name = _until_zero(p[3:17])
        f["name"] = show_text(name)
    elif kind == 1:
        f["kind"] = "sync"
        body = p[3:17]
        pairs = []
        for i in range(0, 14, 2):
            if body[i] == 0 and body[i + 1] == 0:
                break
            pairs.append([body[i], body[i + 1]])
        f["pairs"] = pairs
    else:
        f["kind"] = "unknown"
        res["notes"].append("kind %d is neither a reply (0) nor a sync request (1)" % kind)


# ---------------------------------------------------------------------------------------------------------------------
# Transform search
# ---------------------------------------------------------------------------------------------------------------------


def _family_valid(plain, secret, fmt_want):
    """Is `plain` (de-whitened 32 bytes) a valid packet? 5RM: magic, checksum, trailer. AES: magic, a header that makes
    sense and, with a passphrase, the CMAC (without one, a plausible header is all that can be said)."""
    if plain[0] == MAGIC_5RM and fmt_want in ("auto", "5rm"):
        if plain[29] == _sum(plain) and plain[30] == 0x55 and plain[31] == 0x55:
            parts = plain[3] & 15
            if parts <= 2 and (parts == 0 or plain[3] >> 4 < parts):
                return "5rm", True
        return None, False
    if plain[0] == MAGIC_AES and fmt_want in ("auto", "aes"):
        parts = plain[3] & 7
        if parts > 5 or (parts and plain[3] >> 4 >= parts):
            return None, False
        if secret is None:
            return "aes", False
        tag = bytes(plain[26:32])
        for room in range(TXA_ROOMS):
            if aes_cmac(secret.room(room)[1], bytes(plain[:26]))[:6] == tag:
                return "aes", True
        return None, False
    return None, False


def _search(body, fmt, secret):
    """Look for a transform that makes `body` (32 bytes) a valid packet. Returns (finding, decode of the transformed bytes).
    First the byte transforms with the right LFSR start, then the other LFSR starts on the plain bytes and on each transform.
    Without a passphrase an AES packet can only be called plausible (magic and header), and only with the right start."""
    plausible = None
    transforms = _transforms()
    passes = [(t, [LFSR_START]) for t in transforms]
    others = [s for s in range(256) if s != LFSR_START]
    passes += [(t, others) for t in [(False, False, False)] + transforms]
    for (swap, rev, inv), starts in passes:
        data = _undo(body, swap, rev, inv)
        for start in starts:
            plain = whiten(data, start)
            kind, strong = _family_valid(plain, secret, fmt)
            if kind and strong:
                return _finding(swap, rev, inv, start), _decode_transformed(data, start, kind, secret)
            if kind and start == LFSR_START and plausible is None:
                plausible = (swap, rev, inv, data, kind)
    if plausible:
        swap, rev, inv, data, kind = plausible
        fnd = _finding(swap, rev, inv, LFSR_START)
        fnd["text"] += " (AES: magic and header fit, CMAC not checked without a passphrase)"
        return fnd, _decode_transformed(data, LFSR_START, kind, secret)
    return None, None


def _finding(swap, rev, inv, start):
    parts = []
    if swap or rev or inv:
        parts.append(_transform_name(swap, rev, inv))
    if start != LFSR_START:
        parts.append("LFSR start 0x%02x%s" % (start, " (not whitened)" if start == 0 else ""))
    what = " and ".join(parts)
    text = "valid after: " + what
    if start != LFSR_START and not (swap or rev or inv):
        text += ": the sender used another LFSR start"
    return {"transform": what, "pairs_swapped": swap, "bits_reversed": rev, "inverted": inv, "lfsr_start": start, "text": text}


def _decode_transformed(data, start, kind, secret):
    """Decode `data` (already back in FIFO order) with the given LFSR start, as a normal packet."""
    res = _result(data, kind)
    plain = whiten(data, start)
    _length_check(res, len(data))
    res["checks"].append(_check("whitening", "ok", "byte 0 is %s with start 0x%02x" % (_hexb(plain[0]), start), (0, 0)))
    if kind == "5rm":
        _fields_5rm(res, plain)
    else:
        _fields_aes(res, plain, secret)
    return _finish(res)


# ---------------------------------------------------------------------------------------------------------------------
# K5 (72-byte FIFO payload, on-air bytes)
# ---------------------------------------------------------------------------------------------------------------------


def _decode_k5(raw):
    res = _result(raw, "k5")
    n = len(raw)
    if n == K5_LEN:
        res["checks"].append(_check("length", "ok", "72 bytes"))
    else:
        res["checks"].append(_check("length", "fail", "%d bytes, want 72 (36 FIFO words)" % n))
    end = raw.find(b"\0")
    if end < 0:
        res["checks"].append(_check("terminator", "fail", "no 0 in %d bytes: the text has no end" % n, (0, max(0, n - 1))))
        text = raw
    else:
        res["checks"].append(_check("terminator", "ok", "0 at byte %d" % end, (end, end)))
        text = raw[:end]
    bad = [i for i, b in enumerate(text) if not printable(b)]
    if bad:
        res["checks"].append(_check("printable", "fail", "byte %d is %s, outside 0x20-0x7e; the receiving app drops the packet" % (
            bad[0], _hexb(text[bad[0]])), (bad[0], bad[0])))
    else:
        res["checks"].append(_check("printable", "ok", "all %d text bytes" % len(text)))
    if end == 0:
        res["checks"].append(_check("text length", "fail", "empty text; the receiving app wants 1 to %d characters" % TXT_MAX, (0, 0)))
    elif len(text) > TXT_MAX:
        res["checks"].append(_check("text length", "fail", "%d characters, over %d; the receiving app drops it" % (len(text), TXT_MAX),
                                    (TXT_MAX, len(text) - 1)))
    else:
        res["checks"].append(_check("text length", "ok", "%d characters" % len(text)))
    if end >= 0:
        stray = [i for i in range(end + 1, n) if raw[i]]
        if stray:
            res["checks"].append(_check("after the text", "fail", "byte %d is %s: Open's sender zeroes everything after the terminator" % (
                stray[0], _hexb(raw[stray[0]])), (stray[0], stray[0])))
        else:
            res["checks"].append(_check("after the text", "ok", "bytes %d-%d are 0" % (end + 1, n - 1) if end + 1 < n else "nothing after it"))
    res["fields"] = {"text": show_text(text), "text_radio": radio_text(text), "length": len(text)}
    return _finish(res)


def _decode_k5_air(raw):
    res = _result(raw, "k5-air")
    n = len(raw)
    if n < K5_AIR_MIN:
        res["checks"].append(_check("length", "info", "%d bytes; on air a K5 packet is 72 bytes and a 2-byte CRC after the sync" % n))
    res["checks"].append(_check("chip scrambler", "skipped", "chip scrambler unknown: raw on-air bytes, not checked"))
    res["fields"] = {"raw_hex": raw.hex(), "length": n}
    return _finish(res)


# ---------------------------------------------------------------------------------------------------------------------
# Entry point for other stages
# ---------------------------------------------------------------------------------------------------------------------

FORMATS = ("auto", "5rm", "aes", "k5", "k5-air")


def decode_packet(raw, fmt="auto", secret=None, search=True):
    """Decode one packet's bytes (FIFO order). Returns a RESULT dict (see the module docstring)."""
    raw = bytes(raw)
    if fmt == "auto":
        n = len(raw)
        if n == K5_LEN:
            fmt = "k5"
        elif K5_AIR_MIN <= n <= K5_AIR_MAX:
            fmt = "k5-air"
    if fmt == "k5":
        return _decode_k5(raw)
    if fmt == "k5-air":
        return _decode_k5_air(raw)
    return _decode_family(raw, fmt, secret, search)


# ---------------------------------------------------------------------------------------------------------------------
# Text output
# ---------------------------------------------------------------------------------------------------------------------

_LABEL = {"ok": "ok", "fail": "FAIL", "skipped": "skipped", "info": "note"}
_VERDICT = {"ok": "OK", "fail": "FAIL", "unchecked": "NOT CHECKED"}


def _field_lines(res):
    f = res["fields"]
    fmt = res["format"]
    out = []
    if fmt in ("5rm", "aes") and "sender" in f:
        line = "sender 0x%02x  number 0x%02x" % (f["sender"], f["number"])
        if "parts" in f:
            line += "  " + ("reply or sync" if f["parts"] == 0 and fmt == "aes" else "reply" if f["parts"] == 0 else
                            "part %d of %d" % (f["part"] + 1, f["parts"]))
        if f.get("relay"):
            line += "  relayed"
        out.append(line)
    if fmt == "5rm" and f.get("reply") and "answers_sender" in f:
        out.append("answers sender 0x%02x, number 0x%02x" % (f["answers_sender"], f["answers_number"]))
    if fmt == "aes":
        if "nonce_hex" in f:
            out.append("nonce %s" % f["nonce_hex"])
        if "ciphertext_hex" in f:
            out.append("ciphertext %s  tag %s" % (f["ciphertext_hex"], f.get("tag_hex", "")))
        if "room" in f:
            out.append("room %d  %s" % (f["room"], f.get("kind", "")))
        if f.get("kind") == "reply":
            out.append("answers sender 0x%02x, number 0x%02x  name \"%s\"" % (f["answers_sender"], f["answers_number"], f["name"]))
        if f.get("kind") == "sync":
            if f["pairs"]:
                out.append("sync request, has: " + ", ".join("0x%02x/0x%02x" % tuple(p) for p in f["pairs"]) + " (sender/number; the rest are wanted)")
            else:
                out.append("sync request, has nothing (everything is wanted)")
    if "text" in f:
        out.append("text \"%s\"" % f["text"])
        if f["text"] != f["text_radio"]:
            out.append("shown on the radio as \"%s\"" % f["text_radio"])
    if fmt == "k5-air":
        out.append("raw %s" % f["raw_hex"])
    return out


def render_text(res, prefix=""):
    name = {"5rm": "5RM", "aes": "AES", "k5": "K5 FIFO", "k5-air": "K5 on air", "unknown": "unrecognised"}[res["format"]]
    lines = ["%s%s packet, %d bytes" % (prefix, name, res["input"]["length"])]
    for c in res["checks"]:
        where = " (%s)" % c["where"] if c["where"] else ""
        lines.append("  %s%s: %s%s" % (c["name"], where, _LABEL[c["status"]], ("  " + c["detail"]) if c["detail"] else ""))
    for l in _field_lines(res):
        lines.append("  " + l)
    for n in res["notes"]:
        lines.append("  note: " + n)
    if res["finding"]:
        lines.append("  finding: " + res["finding"]["text"])
        t = res["transformed"]
        if t:
            for l in _field_lines(t):
                lines.append("    " + l)
            for c in t["checks"]:
                if c["status"] in ("fail", "skipped"):
                    lines.append("    %s: %s  %s" % (c["name"], _LABEL[c["status"]], c["detail"]))
    verdict = _VERDICT[res["status"]]
    if res["status"] == "ok" and any(c["name"] == "cmac" and c["status"] == "skipped" and "no passphrase" in c["detail"] for c in res["checks"]):
        verdict += " (CMAC not checked)"
    lines.append("  result: " + verdict)
    return "\n".join(lines)


# ---------------------------------------------------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------------------------------------------------


class UsageError(Exception):
    pass


def parse_hex(text):
    t = text.lower().replace("0x", "")
    for ch in " \t\r\n:,-_":
        t = t.replace(ch, "")
    if len(t) % 2 or any(c not in "0123456789abcdef" for c in t):
        raise UsageError("not hex (an even number of hex digits is needed; %d characters, starts %r)" % (len(text), text[:8]))
    return bytes.fromhex(t)


def read_inputs(args):
    items = []
    for h in args.hex or []:
        items.append(parse_hex(h))
    if args.file:
        try:
            with open(args.file, "r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.split("#", 1)[0].strip()
                    if line:
                        items.append(parse_hex(line))
        except OSError as e:
            raise UsageError("cannot read %s: %s" % (args.file, e))
    if not items:
        raise UsageError("no input: give hex on the command line or --file")
    return items


def read_secret(args):
    if args.ask_passphrase and args.passphrase_file:
        raise UsageError("use one of --ask-passphrase and --passphrase-file")
    phrase = None
    if args.ask_passphrase:
        phrase = getpass.getpass("Passphrase: ")
    elif args.passphrase_file:
        try:
            with open(args.passphrase_file, "r", encoding="utf-8") as fh:
                phrase = fh.readline().rstrip("\r\n")
        except OSError as e:
            raise UsageError("cannot read %s: %s" % (args.passphrase_file, e))
    if phrase is None:
        return None
    return Secret(phrase.encode("utf-8"), rounds=args.rounds)


def exit_code(results):
    st = [r["status"] for r in results]
    if "fail" in st:
        return 1
    if "unchecked" in st:
        return 3
    return 0


def cmd_bytes(args):
    items = read_inputs(args)
    secret = read_secret(args)
    results = []
    for i, raw in enumerate(items):
        r = decode_packet(raw, args.format, secret)
        r["index"] = i
        results.append(r)
    if secret is not None and secret.truncated:
        for r in results:
            r["notes"].append("the passphrase is longer than 16 bytes; only the first 16 count, as in the radio")
    if args.json:
        print(json.dumps({"tool": TOOL, "version": VERSION, "schema": SCHEMA, "results": results}, indent=2))
    else:
        for r in results:
            print(render_text(r, "#%d  " % (r["index"] + 1) if len(results) > 1 else ""))
    return exit_code(results)


def build_parser():
    ap = argparse.ArgumentParser(prog="txtdecode.py", allow_abbrev=False,
                                 description="Decode Open UV5R Mini TEXT packets (receive only).")
    ap.add_argument("--version", action="version", version="txtdecode " + VERSION)
    sub = ap.add_subparsers(dest="cmd")
    b = sub.add_parser("bytes", allow_abbrev=False, help="bytes of one or more packets to fields")
    b.add_argument("hex", nargs="*", help="one packet as hex (spaces, colons and 0x are ignored)")
    b.add_argument("--file", help="a file of hex, one packet a line; # starts a comment")
    b.add_argument("--format", choices=FORMATS, default="auto")
    b.add_argument("--ask-passphrase", action="store_true", help="AES: read the passphrase from a hidden prompt")
    b.add_argument("--passphrase-file", help="AES: read the passphrase from the first line of this file")
    b.add_argument("--rounds", type=int, default=TXA_ROUNDS, help="AES: key derivation rounds (20000; fewer only for test vectors)")
    b.add_argument("--json", action="store_true", help="JSON output (shape in the module docstring)")
    return ap


def main(argv=None):
    ap = build_parser()
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    if args.cmd != "bytes":
        ap.print_usage(sys.stderr)
        return 2
    try:
        return cmd_bytes(args)
    except UsageError as e:
        print("txtdecode.py: error: %s" % e, file=sys.stderr)
        return 2


# ---------------------------------------------------------------------------------------------------------------------
# Later stages go below this line: audio, run, synth (stage 2) and analyse(keyup, ctx) (stage 3).
# ---------------------------------------------------------------------------------------------------------------------

if __name__ == "__main__":
    sys.exit(main())
