"""Server side MTProto handshake: req_pq_multi -> req_DH_params -> set_client_DH_params.

Produces the shared auth_key that every later message is encrypted with.
"""

import hashlib
import os
import time

from Crypto.Util.number import getPrime

from . import crypto, dh
from .keys import key_fingerprint
from .tl import Reader, Writer

REQ_PQ_MULTI = 0xbe7e8ef1
REQ_DH_PARAMS = 0xd712e4be
SET_CLIENT_DH_PARAMS = 0xf5045f1f
PQ_INNER_DATA = 0x83c95aec
CLIENT_DH_INNER_DATA = 0x6643b654

RES_PQ = 0x05162463
SERVER_DH_PARAMS_OK = 0xd0e8075c
SERVER_DH_INNER_DATA = 0xb5890dba
DH_GEN_OK = 0x3bcbf734

PADDING = 16


class HandshakeError(Exception):
    pass


class Handshake:
    """One connection's unencrypted phase. Feed it packets, get replies back."""

    def __init__(self, rsa_key):
        self.rsa = rsa_key
        self.fingerprint = key_fingerprint(rsa_key)
        self.nonce = None
        self.server_nonce = None
        self.new_nonce = None
        self.p = None
        self.q = None
        self.b = None
        self.g_b = None
        self.auth_key = None
        self.server_salt = None

    def handle(self, payload):
        if len(payload) < 4:
            raise HandshakeError('short plain packet')
        constructor = int.from_bytes(payload[:4], 'little')
        if constructor == REQ_PQ_MULTI:
            return self._req_pq(payload)
        if constructor == REQ_DH_PARAMS:
            return self._req_dh_params(payload)
        if constructor == SET_CLIENT_DH_PARAMS:
            return self._set_client_dh_params(payload)
        raise HandshakeError('unexpected constructor %#x' % constructor)

    def _req_pq(self, payload):
        reader = Reader(payload)
        reader.int32()
        self.nonce = reader.take(16)
        self.server_nonce = os.urandom(16)

        self.p = _random_prime_component()
        self.q = _random_prime_component()
        pq = self.p * self.q

        return (Writer()
                .uint32(RES_PQ)
                .raw(self.nonce)
                .raw(self.server_nonce)
                .tl_bytes(pq.to_bytes((pq.bit_length() + 7) // 8, 'big'))
                .vector_long([self.fingerprint])
                .build())

    def _req_dh_params(self, payload):
        reader = Reader(payload)
        reader.int32()
        nonce = reader.take(16)
        server_nonce = reader.take(16)
        client_p = reader.tl_bytes()
        client_q = reader.tl_bytes()
        fingerprint = reader.int64()
        encrypted = reader.tl_bytes()

        if nonce != self.nonce or server_nonce != self.server_nonce:
            raise HandshakeError('nonce mismatch in req_DH_params')
        if fingerprint != self.fingerprint:
            raise HandshakeError('unknown key fingerprint %#x' % fingerprint)
        if int.from_bytes(client_p, 'big') * int.from_bytes(client_q, 'big') != self.p * self.q:
            raise HandshakeError('client p*q does not match the pq we sent')

        plain = self._decrypt_rsa(encrypted)
        signature, data = plain[:20], plain[20:]
        reader = Reader(data)
        if reader.uint32() != PQ_INNER_DATA:
            raise HandshakeError('expected p_q_inner_data')
        reader.tl_bytes()  # pq, already checked through p and q
        reader.tl_bytes()
        reader.tl_bytes()
        if reader.take(16) != self.nonce or reader.take(16) != self.server_nonce:
            raise HandshakeError('nonce mismatch in p_q_inner_data')
        self.new_nonce = reader.take(32)
        # The signature covers exactly the serialized inner data, not the padding.
        if hashlib.sha1(data[:reader.pos]).digest() != signature:
            raise HandshakeError('bad RSA signature over p_q_inner_data')

        self.b = dh.random_b()
        self.g_b = dh.g_b_for(self.b)

        inner_data = (Writer()
                      .uint32(SERVER_DH_INNER_DATA)
                      .raw(self.nonce)
                      .raw(self.server_nonce)
                      .int32(dh.DH_GENERATOR)
                      .tl_bytes(dh.int_to_256(dh.DH_PRIME))
                      .tl_bytes(dh.int_to_256(self.g_b))
                      .int32(int(time.time()))
                      .build())

        answer = hashlib.sha1(inner_data).digest() + inner_data
        answer += os.urandom(_padding_for(len(answer)))
        key, iv = crypto.aes_key_iv_from_nonce(self.server_nonce, self.new_nonce)

        return (Writer()
                .uint32(SERVER_DH_PARAMS_OK)
                .raw(self.nonce)
                .raw(self.server_nonce)
                .tl_bytes(crypto.ige_encrypt(answer, key, iv))
                .build())

    def _set_client_dh_params(self, payload):
        reader = Reader(payload)
        reader.int32()
        nonce = reader.take(16)
        server_nonce = reader.take(16)
        encrypted = reader.tl_bytes()
        if nonce != self.nonce or server_nonce != self.server_nonce:
            raise HandshakeError('nonce mismatch in set_client_DH_params')

        key, iv = crypto.aes_key_iv_from_nonce(self.server_nonce, self.new_nonce)
        answer = crypto.ige_decrypt(encrypted, key, iv)
        signature, data = answer[:20], answer[20:]
        reader = Reader(data)
        if reader.uint32() != CLIENT_DH_INNER_DATA:
            raise HandshakeError('expected client_DH_inner_data')
        reader.take(16)
        reader.take(16)
        reader.int64()  # retry_id
        g_a = int.from_bytes(reader.tl_bytes(), 'big')
        if hashlib.sha1(data[:reader.pos]).digest() != signature:
            raise HandshakeError('bad signature on client_DH_inner_data')
        _check_dh_value(g_a)

        self.auth_key = dh.auth_key_from(g_a, self.b)
        self.server_salt = self.auth_key[:8]

        return (Writer()
                .uint32(DH_GEN_OK)
                .raw(self.nonce)
                .raw(self.server_nonce)
                .raw(dh.new_nonce_hash(self.new_nonce, self.auth_key, 1))
                .build())

    def _decrypt_rsa(self, encrypted):
        if len(encrypted) != dh.PUBLIC_KEY_SIZE:
            raise HandshakeError('unexpected RSA block size %d' % len(encrypted))
        plain = crypto.rsa_decrypt(encrypted, (self.rsa.n, self.rsa.d))
        if plain[0] != 0:
            raise HandshakeError('RSA plaintext is not left padded')
        return plain[1:]


def _padding_for(size):
    """MTProto wants a 16 byte multiple with at least 12 bytes of padding."""
    remainder = size % PADDING
    padding = PADDING - remainder if remainder else PADDING
    if padding < 12:
        padding += PADDING
    return padding


def _random_prime_component():
    """A 31 bit prime factor of pq; the client factors the product itself."""
    return getPrime(31)


def _check_dh_value(value):
    safety = 2 ** (2048 - 64)
    if not safety <= value <= dh.DH_PRIME - safety:
        raise HandshakeError('g_a is outside the safe range')
