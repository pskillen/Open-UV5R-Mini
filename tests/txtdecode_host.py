#!/usr/bin/env python3
r"""Test tools/txtdecode.py (stage 1, bytes to fields): the Python AES and CMAC against FIPS-197 and RFC 4493, packets made by
the firmware's own encoder (src/radio/txt.c, txtaes.c, through tests/txtvec_host.c), corrupted copies of them, the K5
payload and the command line. Standard library only. A gcc is needed for the drift guard only; without one that part is
skipped with a line.

    python tests/txtdecode_host.py
    python tests/txtdecode_host.py --print-table    prints VECTOR_TABLE again from the firmware's encoder (needs gcc)
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import txtdecode as td  # noqa: E402

PHRASE = b'CORRECT HORSE'
PRINTABLE = ''.join(chr(c) for c in range(0x20, 0x7F))

# name: (txtvec arguments, key derivation rounds, what the decoder must show)
SPECS = {
    '5rm-hello': (['5rm', '0x12', '0x34', '0', '1', 'HELLO'], 0,
                  dict(sender=0x12, number=0x34, part=0, parts=1, text='HELLO')),
    '5rm-two-1': (['5rm', '0x12', '0x35', '0', '2', 'WILD MOTH 37:THIS IS A TE'], 0,
                  dict(sender=0x12, number=0x35, part=0, parts=2, text='WILD MOTH 37:THIS IS A TE')),
    '5rm-two-2': (['5rm', '0x12', '0x35', '1', '2', 'ST OF TWO PARTS'], 0,
                  dict(sender=0x12, number=0x35, part=1, parts=2, text='ST OF TWO PARTS')),
    '5rm-reply': (['5rm-reply', '0x56', '0x35', '0x12', '0x35'], 0,
                  dict(sender=0x56, number=0x35, parts=0, reply=True, answers_sender=0x12, answers_number=0x35)),
    '5rm-empty': (['5rm', '0', '0', '0', '1', ''], 0, dict(sender=0, number=0, parts=1, text='')),
    '5rm-full': (['5rm', '0x12', '0x34', '0', '1', 'ABCDEFGHIJKLMNOPQRSTUVWXY'], 0,
                 dict(text='ABCDEFGHIJKLMNOPQRSTUVWXY')),
    '5rm-chars-1': (['5rm', '1', '1', '0', '1', PRINTABLE[0:25]], 0, dict(text=PRINTABLE[0:25].replace('\\', '\\\\'))),
    '5rm-chars-2': (['5rm', '1', '2', '0', '1', PRINTABLE[25:50]], 0, dict(text=PRINTABLE[25:50].replace('\\', '\\\\'))),
    '5rm-chars-3': (['5rm', '1', '3', '0', '1', PRINTABLE[50:75]], 0, dict(text=PRINTABLE[50:75].replace('\\', '\\\\'))),
    '5rm-chars-4': (['5rm', '1', '4', '0', '1', PRINTABLE[75:95]], 0, dict(text=PRINTABLE[75:95].replace('\\', '\\\\'))),
    'aes-part': (['aes', 'CORRECT HORSE', '0', '0908070605', '1', '2', '0', '1', '0', 'SEVENTEEN LETTERS'], 20000,
                 dict(sender=1, number=2, part=0, parts=1, relay=False, room=0, kind='message', text='SEVENTEEN LETTERS',
                      nonce_hex='0908070605')),
    'aes-part-3': (['aes', 'CORRECT HORSE', '9', '0a0b0c0d0e', '4', '7', '2', '3', '0', 'ROOM NINE'], 1000,
                   dict(sender=4, number=7, part=2, parts=3, relay=False, room=9, kind='message', text='ROOM NINE')),
    'aes-relay': (['aes', 'CORRECT HORSE', '3', '0102030405', '9', '2', '1', '3', '1', 'PASSED ON'], 1000,
                  dict(sender=9, number=2, part=1, parts=3, relay=True, room=3, kind='message', text='PASSED ON')),
    'aes-reply': (['aes-reply', 'CORRECT HORSE', '0', '0a0b0c0d0e', '7', '2', '1', '2', 'WILD MOTH 37'], 1000,
                  dict(sender=7, number=2, parts=0, room=0, kind='reply', answers_sender=1, answers_number=2,
                       name='WILD MOTH 37')),
    'aes-sync': (['aes-sync', 'CORRECT HORSE', '0', '1112131415', '7', '9', '0102030401020304'], 1000,
                 dict(sender=7, number=9, parts=0, room=0, kind='sync', pairs=[[1, 2], [3, 4], [1, 2], [3, 4]])),
}

# The firmware's own bytes, as TXT_Seal and TXA_Seal leave them: (FIFO order, after the whitening is undone).
# Made by `python tests/txtdecode_host.py --print-table`; the drift guard below checks them against a fresh build.
VECTOR_TABLE = {
    '5rm-hello': (
        '10459a40ca5c7e28878d070e1c3870e0dda753a651a259b279f2f9efc3517e03',
        'b512340148454c4c4f0000000000000000000000000000000000000000ca5555'),
    '5rm-two-1': (
        '10459b43d5507e20e8c0485a541843d7e7f31bef028210e159b3d9bb86297e03',
        'b512350257494c44204d4f54482033373a544849532049532041205445b25555'),
    '5rm-two-2': (
        '10459b53d14d122b8ead5359531820a18ff300a651a259b279f2f9efc3137e03',
        'b51235125354204f462054574f20504152545300000000000000000000885555'),
    '5rm-reply': (
        '10019b41902c3264c88d070e1c3870e0dda753a651a259b279f2f9efc37a7e03',
        'b556350012350000000000000000000000000000000000000000000000e15555'),
    '5rm-empty': (
        '1057ae4082193264c88d070e1c3870e0dda753a651a259b279f2f9efc38b7e03',
        'b500000100000000000000000000000000000000000000000000000000105555'),
    '5rm-full': (
        '10459a40c35b71208dcb404655723bac90e91cf600f00ae62ca4aeb79a407e03',
        'b51234014142434445464748494a4b4c4d4e4f50515253545556575859db5555'),
    '5rm-chars-1': (
        '1056af40a2381047eca8212934115acbf18a7d8961936b814dc7cfd8fbc57e03',
        'b5010101202122232425262728292a2b2c2d2e2f3031323334353637385e5555'),
    '5rm-chars-2': (
        '1056ac40bb230958f5b3384e5d7a33a498e114ee18e812fe34bcb6bf924b7e03',
        'b5010201393a3b3c3d3e3f404142434445464748494a4b4c4d4e4f5051d05555'),
    '5rm-chars-3': (
        '1056ad40d04a66319eda5f5746632cbd83f833c733c13dd71f959186a9d97e03',
        'b501030152535455565758595a5b5c5d5e5f606162636465666768696a425555'),
    '5rm-chars-4': (
        '1056aa40e9755f0aa7fd767c6f4c0596aadf2adc2ade24cc79f2f9efc3b47e03',
        'b50104016b6c6d6e6f707172737475767778797a7b7c7d7e00000000002f5555'),
    'aes-part': (
        '6056ac408b113562cd9bca5e1f390e82c4ac2f50fc0f065382f7127b75e33203',
        'c5010201090807060516cd5003017e62190b7cf6adad5fe1fb05eb94b6781955'),
    'aes-part-3': (
        '6053a96288123e69c6fe4c627a0ee6bd07cd3fafb5d51989e20dba7b3626bcee',
        'c50407230a0b0c0d0e734b6c6636965dda6a6c09e477403b9bff4394f5bd97b8'),
    'aes-relay': (
        '605eac5a831b3160cd61c86a2cd73e715e619bb2de8421a9f703df851d6f7c43',
        'c509021b0102030405eccf6430ef4e9183c6c8148f26781b8ef1266adef45715'),
    'aes-reply': (
        '6050ac4188123e69c628f8c11fb8ef6bc2ed8cb7d59f95f63cb09ac13205662c',
        'c50702000a0b0c0d0ea5ffcf03809f8b1f4adf11843dcc444542632ef19e4d7a'),
    'aes-sync': (
        '6050a741930b2170dd3b883dc274a28c634686e1877faed9cdbd3825f4be3d07',
        'c50709001112131415b68f33de4cd26cbee1d547d6ddf76bb44fc1ca37251651'),
}   # end of VECTOR_TABLE

bad = 0


def check(ok, what):
    global bad
    bad += not ok
    print('%s  %s' % ('ok  ' if ok else 'FAIL', what))
    return ok


def build_txtvec():
    out = os.path.join(ROOT, 'build', 'host')
    os.makedirs(out, exist_ok=True)
    exe = os.path.join(out, 'txtvec' + ('.exe' if os.name == 'nt' else ''))
    subprocess.run(['gcc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror', '-I', os.path.join(ROOT, 'src'),
                    os.path.join(ROOT, 'tests', 'txtvec_host.c'), os.path.join(ROOT, 'src', 'radio', 'txt.c'),
                    os.path.join(ROOT, 'src', 'radio', 'txtaes.c'), '-o', exe], check=True)
    return exe


def run_txtvec(exe, name):
    args, rounds, _ = SPECS[name]
    env = dict(os.environ)
    if rounds:
        env['TXVEC_ROUNDS'] = str(rounds)
    r = subprocess.run([exe] + args, capture_output=True, text=True, env=env, check=True)
    lines = dict(l.split(None, 1) for l in r.stdout.splitlines())
    return lines['air'].strip(), lines['plain'].strip()


def print_table():
    exe = build_txtvec()
    for name in SPECS:
        air, plain = run_txtvec(exe, name)
        print("    %r: (\n        %r,\n        %r)," % (name, air, plain))


def vec(name):
    return bytes.fromhex(VECTOR_TABLE[name][0])


def secret(rounds, cache={}):
    if rounds not in cache:
        cache[rounds] = td.Secret(PHRASE, rounds)
    return cache[rounds]


def dec(raw, fmt='auto', sec=None, search=True):
    return td.decode_packet(raw, fmt, sec, search)


def failing(res):
    return [(c['name'], c['byte']) for c in res['checks'] if c['status'] == 'fail']


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = td.main(argv)
    return rc, out.getvalue(), err.getvalue()


# --- the AES and CMAC --------------------------------------------------------------------------------------------------
def test_aes():
    key = bytes.fromhex('000102030405060708090a0b0c0d0e0f')
    got = td.AES128(key).encrypt(bytes.fromhex('00112233445566778899aabbccddeeff'))
    check(got.hex() == '69c4e0d86a7b0430d8cdb78070b4c55a', 'AES-128, FIPS-197 C.1')
    key = bytes.fromhex('2b7e151628aed2a6abf7158809cf4f3c')
    m = bytes.fromhex('6bc1bee22e409f96e93d7e117393172aae2d8a571e03ac9c9eb76fac45af8e5130c81c46a35ce411e5fbc1191a0a52eff69f2445df4f9b17ad2b417be66c3710')
    aes = td.AES128(key)
    for n, tag in ((0, 'bb1d6929e95937287fa37d129b756746'), (16, '070a16b46b4d4144f79bdd9dd04a287c'),
                   (40, 'dfa66747de9ae63030ca32611497c827'), (64, '51f0bebf7e3b9d92fc49741779363cfe')):
        check(td.aes_cmac(aes, m[:n]).hex() == tag, 'AES-CMAC, RFC 4493, %d bytes' % n)


# --- the firmware's packets ----------------------------------------------------------------------------------------------
def test_vectors():
    ks = td.whiten(bytes(32))
    check(ks.hex() == 'a557ae41821932' '64c88d070e1c3870e0dda753a651a259b279f2f9efc39b2b56',
          'whitening keystream is TXT_Scramble of zeros')
    for name, (args, rounds, want) in SPECS.items():
        air, plain = VECTOR_TABLE[name]
        check(td.whiten(bytes.fromhex(air)).hex() == plain, '%s: whitening gives the firmware\'s plain bytes' % name)
        sec = secret(rounds) if rounds else None
        r = dec(bytes.fromhex(air), sec=sec)
        f = r['fields']
        ok = r['status'] == 'ok' and r['format'] == args[0].split('-')[0] and all(f.get(k) == v for k, v in want.items())
        check(ok, '%s: %s, fields as made' % (name, r['format']))
        if not ok:
            print('      got', r['status'], f, failing(r))
    # AES without a passphrase: header, nonce, ciphertext and tag, and CMAC not checked
    r = dec(vec('aes-part'))
    f = r['fields']
    check(r['status'] == 'ok' and f['sender'] == 1 and f['nonce_hex'] == '0908070605' and len(f['ciphertext_hex']) == 34
          and len(f['tag_hex']) == 12 and 'text' not in f, 'AES without a passphrase: header only')
    check(any(c['name'] == 'cmac' and c['status'] == 'skipped' and 'no passphrase' in c['detail'] for c in r['checks']),
          'AES without a passphrase: says the CMAC was not checked')
    # the wrong passphrase
    r = dec(vec('aes-part'), sec=td.Secret(b'CORRECT HORSF', 1000))
    check(r['status'] == 'fail' and failing(r) == [('cmac', [26, 31])], 'AES with the wrong passphrase: CMAC fails')
    # the right passphrase with the wrong number of rounds
    r = dec(vec('aes-part-3'), sec=td.Secret(PHRASE, 999))
    check(r['status'] == 'fail', 'AES with the wrong key derivation rounds: refused')
    # a 5RM reply's message number is the answered one, a text with odd bytes is shown escaped
    plain = bytearray(td.whiten(vec('5rm-hello')))
    plain[4:9] = b'A\x01\xff\\B'
    plain[29] = (0x5A + sum(plain[:29])) & 0xFF
    r = dec(td.whiten(bytes(plain)))
    check(r['status'] == 'ok' and r['fields']['text'] == 'A\\x01\\xff\\\\B' and r['fields']['text_radio'] == 'A??\\B',
          '5RM text: non-printables as \\xNN and as the radio shows them')


# --- corruptions ---------------------------------------------------------------------------------------------------------
def flip(raw, i, bit):
    b = bytearray(raw)
    b[i] ^= 1 << bit
    return bytes(b)


def test_corruptions():
    for name, sec in (('5rm-two-1', None), ('5rm-reply', None), ('aes-part-3', secret(1000)), ('aes-reply', secret(1000))):
        raw = vec(name)
        aes = name.startswith('aes')
        wrong = []
        for i in range(32):
            for bit in range(8):
                r = dec(flip(raw, i, bit), sec=sec)
                names = failing(r)
                if r['status'] != 'fail' or r['finding'] is not None:
                    wrong.append((i, bit, 'status %s' % r['status']))
                elif i == 0:
                    if ('whitening', [0, 0]) not in names:
                        wrong.append((i, bit, names))
                elif aes:
                    if ('cmac', [26, 31]) not in names:
                        wrong.append((i, bit, names))
                elif i <= 29:
                    if ('checksum', [29, 29]) not in names:
                        wrong.append((i, bit, names))
                elif ('trailer', [i, i]) not in names or ('trailer', [61 - i, 61 - i]) in names:
                    wrong.append((i, bit, names))
        check(not wrong, '%s: one bit wrong in each of 32 bytes is named at the right check, never OK' % name)
        if wrong:
            print('      ', wrong[:5])
    # without a passphrase an AES bit flip in byte 0 is the only one that can be seen
    check(all(dec(flip(vec('aes-part'), 0, b))['status'] == 'fail' for b in range(8)), 'AES, no passphrase: byte 0 wrong is refused')

    p = bytearray(td.whiten(vec('5rm-hello')))
    p[29] = (p[29] + 1) & 0xFF
    r = dec(td.whiten(bytes(p)))
    line = td.render_text(r)
    check(r['status'] == 'fail' and 'checksum (byte 29): FAIL  got 0xcb, bytes 0-28 give 0xca' in line, 'checksum off by one: the line names the byte and both values')
    p = bytearray(td.whiten(vec('5rm-hello')))
    p[31] = 0x54
    r = dec(td.whiten(bytes(p)))
    check(r['status'] == 'fail' and failing(r) == [('trailer', [31, 31])], 'trailer 55 54: byte 31')
    p = bytearray(td.whiten(vec('5rm-hello')))
    p[3] = 0x03
    p[29] = (0x5A + sum(p[:29])) & 0xFF
    r = dec(td.whiten(bytes(p)))
    check(r['status'] == 'fail' and failing(r) == [('header', [3, 3])], '3 parts with a good checksum: header byte 3')
    p = bytearray(td.whiten(vec('5rm-hello')))
    p[3] = 0x21
    p[29] = (0x5A + sum(p[:29])) & 0xFF
    r = dec(td.whiten(bytes(p)))
    check(r['status'] == 'fail' and failing(r) == [('header', [3, 3])], 'part 3 of 1 with a good checksum: header byte 3')

    # transforms are findings, never applied
    good = vec('5rm-two-1')
    cases = {
        'pairs swapped': td.swap_pairs(good),
        'bits reversed': td.reverse_bits(good),
        'pairs swapped and bits reversed': td.swap_pairs(td.reverse_bits(good)),
        'all bits inverted': td.invert(good),
        'pairs swapped and all bits inverted': td.invert(td.swap_pairs(good)),
    }
    for want, raw in cases.items():
        r = dec(raw)
        fnd = r['finding']
        t = r['transformed']
        check(r['status'] == 'fail' and fnd is not None and fnd['transform'] == want and fnd['lfsr_start'] == 0xA5
              and t is not None and t['status'] == 'ok' and t['fields']['text'] == 'WILD MOTH 37:THIS IS A TE'
              and ('whitening', [0, 0]) in failing(r), 'finding: valid after %s, result stays FAIL' % want)
    raw = td.whiten(td.whiten(good), 0x3C)
    r = dec(raw)
    check(r['status'] == 'fail' and r['finding'] and r['finding']['lfsr_start'] == 0x3C and r['finding']['transform'] == 'LFSR start 0x3c'
          and 'another LFSR start' in r['finding']['text'], 'finding: LFSR start 0x3c')
    r = dec(td.whiten(td.whiten(good), 0))
    check(r['status'] == 'fail' and r['finding'] and r['finding']['lfsr_start'] == 0 and 'not whitened' in r['finding']['text'],
          'finding: not whitened (start 0)')
    r = dec(td.swap_pairs(vec('aes-part-3')), sec=secret(1000))
    check(r['status'] == 'fail' and r['finding'] and r['finding']['transform'] == 'pairs swapped' and r['transformed']['fields']['text'] == 'ROOM NINE',
          'finding with an AES packet and its passphrase: pairs swapped')
    r = dec(td.swap_pairs(vec('aes-part-3')))
    check(r['status'] == 'fail' and r['finding'] and 'CMAC not checked' in r['finding']['text'], 'finding with an AES packet and no passphrase: plausible only')
    r = dec(td.whiten(td.whiten(vec('aes-part-3')), 0x3C), sec=secret(1000))
    check(r['status'] == 'fail' and r['finding'] and r['finding']['lfsr_start'] == 0x3C, 'finding with an AES packet and its passphrase: LFSR start')
    noise = dec(bytes(range(7, 39)))
    check(noise['status'] == 'fail' and noise['finding'] is None, 'noise: fail, no finding')
    r = dec(flip(good, 0, 3))
    check('one bit from 0xb5' in td.render_text(r), 'byte 0 one bit from the magic: the line says so')

    # length
    r = dec(good[:31])
    check(r['status'] == 'fail' and ('length', [31, 31]) in failing(r) and any(c['name'] == 'trailer' and c['status'] == 'skipped' for c in r['checks']),
          'truncated to 31: length names byte 31, trailer not checked')
    r = dec(good[:16])
    check(r['status'] == 'fail' and ('length', [16, 31]) in failing(r), 'truncated to 16: length fails')
    r = dec(good + b'\x00')
    check(r['status'] == 'ok' and any(c['name'] == 'length' and c['status'] == 'info' and c['byte'] == [32, 32] for c in r['checks']),
          'a 33rd byte: noted at byte 32, the packet still checks')
    r = dec(good + bytes(3))
    check(r['status'] == 'fail' and ('length', [32, 34]) in failing(r), '35 bytes: length fails')
    r = dec(b'\x55' * 32)
    check(r['status'] == 'fail' and r['checks'][-1]['name'] == 'not whitened' and 'self-check' in r['checks'][-1]['detail'],
          '32 x 0x55: named as the AES self-check failure frame')
    r = dec(b'')
    check(r['status'] != 'ok', 'no bytes: not OK')
    r = dec(vec('aes-part'), fmt='5rm')
    check(r['status'] == 'fail' and ('whitening', [0, 0]) in failing(r), '--format 5rm on an AES packet: fail at byte 0')


# --- K5 -------------------------------------------------------------------------------------------------------------------
def test_k5():
    good = b's' + bytes(71)
    r = dec(good)
    check(r['status'] == 'ok' and r['format'] == 'k5' and r['fields']['text'] == 's' and r['fields']['length'] == 1, 'K5: "s" and 71 zeros (text_emu.mjs)')
    r = dec(b'Hi there' + bytes(64))
    check(r['status'] == 'ok' and r['fields']['text'] == 'Hi there', 'K5: Hi there')
    r = dec(b'A' * 50 + bytes(22))
    check(r['status'] == 'ok' and r['fields']['length'] == 50, 'K5: 50 characters is the most')
    r = dec(b'A' * 51 + bytes(21))
    check(r['status'] == 'fail' and ('text length', [50, 50]) in failing(r), 'K5: 51 characters, byte 50')
    r = dec(b'A' * 72)
    check(r['status'] == 'fail' and ('terminator', [0, 71]) in failing(r), 'K5: no terminator')
    r = dec(b'AB\x01D' + bytes(68))
    check(r['status'] == 'fail' and failing(r) == [('printable', [2, 2])], 'K5: a control character at byte 2')
    r = dec(b'AB' + bytes(1) + b'x' + bytes(68))
    check(r['status'] == 'fail' and failing(r) == [('after the text', [3, 3])], 'K5: a byte after the terminator, byte 3')
    r = dec(bytes(72))
    check(r['status'] == 'fail' and failing(r) == [('text length', [0, 0])], 'K5: empty text')
    r = dec(b'\x81' * 72)
    check(r['status'] == 'fail', 'K5: 72 x 0x81 (the rubbish of text_emu.mjs)')
    r = dec(good, fmt='k5')
    check(r['status'] == 'ok', 'K5: --format k5')
    r = dec(good[:71], fmt='k5')
    check(r['status'] == 'fail' and ('length', None) in failing(r), 'K5: 71 bytes fail the length')
    air = bytes(range(76))
    r = dec(air)
    check(r['status'] == 'unchecked' and r['format'] == 'k5-air' and r['fields']['raw_hex'] == air.hex()
          and 'chip scrambler unknown' in r['checks'][-1]['detail'], 'K5 on air: raw bytes, not checked')


# --- the command line ---------------------------------------------------------------------------------------------------
def test_cli():
    h = VECTOR_TABLE['5rm-hello'][0]
    rc, out, _ = run_cli(['bytes', h])
    check(rc == 0 and 'text "HELLO"' in out and 'result: OK' in out, 'cli: a good packet exits 0')
    rc, out, _ = run_cli(['bytes', ' '.join(h[i:i + 2] for i in range(0, 64, 2))])
    check(rc == 0, 'cli: hex with spaces')
    rc, out, _ = run_cli(['bytes', h[:-2] + '00'])
    check(rc == 1 and 'trailer (byte 31): FAIL' in out, 'cli: a bad packet exits 1 and names the check')
    rc, out, err = run_cli(['bytes', 'xyz'])
    check(rc == 2 and 'not hex' in err, 'cli: not hex exits 2')
    rc, out, err = run_cli(['bytes'])
    check(rc == 2, 'cli: no input exits 2')
    import tempfile
    with tempfile.TemporaryDirectory() as d0:
        # a name that is also an existing file: an abbreviation of --passphrase-file would read it
        pf0 = os.path.join(d0, 'secret')
        with open(pf0, 'w') as fh:
            fh.write('x\n')
        rc, out, err = run_cli(['bytes', h, '--passphrase', pf0])
        check(rc == 2 and 'unrecognized arguments' in err and 'cannot read' not in err and pf0 not in err.replace('--passphrase ' + pf0, ''),
              'cli: --passphrase is not read as an abbreviation of --passphrase-file')
        rc, out, err = run_cli(['bytes', '--pass', pf0, h])
        check(rc == 2 and 'cannot read' not in err, 'cli: --pass is not an abbreviation either')
    rc, out, err = run_cli(['bytes', 'Quartz-secret-9' + 'z' * 30])
    check(rc == 2 and 'Quartz-secret-9z' not in err, 'cli: a passphrase typed for hex is not echoed back')
    rc, out, err = run_cli([])
    check(rc == 2, 'cli: no command exits 2')
    rc, out, err = run_cli(['bytes', '--passphrase-file', '/nonexistent/x', h])
    check(rc == 2, 'cli: a missing passphrase file exits 2')
    rc, out, _ = run_cli(['bytes', (b'\x01' * 76).hex()])
    check(rc == 3 and 'NOT CHECKED' in out, 'cli: K5 on air exits 3')
    rc, out, _ = run_cli(['bytes', (b'Hi' + bytes(70)).hex(), h])
    check(rc == 0 and out.count('#') == 2, 'cli: two packets, numbered')
    rc, out, _ = run_cli(['bytes', (b'Hi' + bytes(70)).hex(), (b'\x01' * 76).hex()])
    check(rc == 3, 'cli: a K5 packet that checks and one that cannot: 3')
    rc, out, _ = run_cli(['bytes', (b'Hi' + bytes(70)).hex(), h[:-2] + '00', (b'\x01' * 76).hex()])
    check(rc == 1, 'cli: a failure outranks "not checked"')
    rc, out, _ = run_cli(['bytes', VECTOR_TABLE['aes-part'][0]])
    check(rc == 0 and 'result: OK (CMAC not checked)' in out, 'cli: AES without a passphrase: result says the CMAC was not checked')
    # the AES passphrase from a file, at the real 20000 rounds
    with tempfile.TemporaryDirectory() as d:
        pf = os.path.join(d, 'phrase')
        with open(pf, 'w') as fh:
            fh.write('CORRECT HORSE\n')
        t0 = time.time()
        rc, out, _ = run_cli(['bytes', VECTOR_TABLE['aes-part'][0], '--passphrase-file', pf])
        dt = time.time() - t0
        check(rc == 0 and 'text "SEVENTEEN LETTERS"' in out and 'room 0' in out, 'cli: AES with --passphrase-file, 20000 rounds')
        print('      key derivation and decode, 20000 rounds, pure Python: %.2f s' % dt)
        pf2 = os.path.join(d, 'phrase1000')
        with open(pf2, 'w') as fh:
            fh.write('CORRECT HORSE\n')
        rc, out, _ = run_cli(['bytes', VECTOR_TABLE['aes-sync'][0], '--passphrase-file', pf2, '--rounds', '1000'])
        check('sync request, has: 0x01/0x02, 0x03/0x04' in out and 'wants' not in out, 'cli: sync request text says "has", not "wants"')
        rc, out, _ = run_cli(['bytes', VECTOR_TABLE['aes-part'][0], '--passphrase-file', pf])
        check('result: OK\n' in out + '\n' and 'CMAC not checked' not in out, 'cli: AES with the passphrase: plain OK')
        lf = os.path.join(d, 'list')
        with open(lf, 'w') as fh:
            fh.write('# two packets\n%s\n\n%s  # reply\n' % (VECTOR_TABLE['5rm-two-1'][0], VECTOR_TABLE['5rm-two-2'][0]))
        rc, out, _ = run_cli(['bytes', '--file', lf, '--json'])
        j = json.loads(out)
        check(rc == 0 and [r['fields']['part'] for r in j['results']] == [0, 1], 'cli: --file, one packet a line, comments')
    rc, out, _ = run_cli(['bytes', h, '--json'])
    j = json.loads(out)
    r = j['results'][0]
    check(j['tool'] == 'txtdecode' and j['schema'] == 1 and j['version'] == td.VERSION and
          set(r) == {'index', 'label', 'input', 'format', 'status', 'checks', 'fields', 'finding', 'transformed', 'notes'}
          and set(r['checks'][0]) == {'name', 'where', 'byte', 'status', 'detail'}, 'cli: --json has the documented shape')


# --- drift guard ---------------------------------------------------------------------------------------------------------
def test_drift():
    if not shutil.which('gcc'):
        print('skip  drift guard: no gcc on PATH, the committed vectors were not compared with the firmware\'s encoder')
        return
    exe = build_txtvec()
    ok = True
    for name in SPECS:
        got = run_txtvec(exe, name)
        if got != VECTOR_TABLE[name]:
            ok = False
            print('      %s differs: firmware gives %s, table has %s' % (name, got, VECTOR_TABLE[name]))
    check(ok, 'drift guard: txtvec rebuilt with gcc gives the committed vectors (%d)' % len(SPECS))
    ks = subprocess.run([exe, 'keystream'], capture_output=True, text=True, check=True).stdout.split()
    check(bytes(int(x, 16) for x in ks) == td.whiten(bytes(32)), 'drift guard: the firmware\'s keystream equals whiten()')
    if not ok:
        print('      refresh: python tests/txtdecode_host.py --print-table, and paste it into VECTOR_TABLE')


def main():
    if '--print-table' in sys.argv:
        print_table()
        return 0
    test_aes()
    test_vectors()
    test_corruptions()
    test_k5()
    test_cli()
    test_drift()
    print('%s' % ('all ok' if not bad else '%d FAILED' % bad))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
