"""Server side of Telegram's Diffie-Hellman key exchange."""

import hashlib
import os

# From the client's own allowlist: TMessagesProj/jni/tgnet/Handshake.cpp, isGoodPrime.
DH_PRIME = int(
    'c71caeb9c6b1c9048e6c522f70f13f73980d40238e3e21c14934d037563d930f'
    '48198a0aa7c14058229493d22530f4dbfa336f6e0ac925139543aed44cce7c3'
    '720fd51f69458705ac68cd4fe6b6b13abdc9746512969328454f18faf8c595f'
    '642477fe96bb2a941d5bcd1d4ac8cc49880708fa9b378e3c4f3a9060bee67c'
    'f9a4a4a695811051907e162753b56b0f6b410dba74d8a84b2a14b3144e0ef1'
    '284754fd17ed950d5965b4b9dd46582db1178d169c6bc465b0d6ff9ca3928f'
    'ef5b9ae4e418fc15e83ebea0f87fa9ff5eed70050ded2849f47bf959d95685'
    '0ce929851f0d8115f635b105ee2e4e15d04b2454bf6f4fadf034b10403119c'
    'd8e3b92fcc5b', 16)

DH_GENERATOR = 3
PUBLIC_KEY_SIZE = 256


def int_to_256(value):
    return value.to_bytes(PUBLIC_KEY_SIZE, 'big')


def random_b():
    """Server half of the exchange. 2048 bits, kept inside the safe range."""
    while True:
        candidate = int.from_bytes(os.urandom(256), 'big')
        if 1 < candidate < DH_PRIME - 1:
            return candidate


def g_b_for(b):
    return pow(DH_GENERATOR, b, DH_PRIME)


def auth_key_from(g_a, b):
    return pow(g_a, b, DH_PRIME).to_bytes(PUBLIC_KEY_SIZE, 'big')


def new_nonce_hash(new_nonce, auth_key, number):
    aux_hash = hashlib.sha1(auth_key).digest()[:8]
    digest = hashlib.sha1(new_nonce + bytes([number]) + aux_hash).digest()
    return digest[4:20]
