"""MTProto cryptography: AES-IGE, RSA and 2.0 message keys."""

import hashlib

from Crypto.Cipher import AES


def _xor(a, b):
    return bytes(x ^ y for x, y in zip(a, b))


def ige_encrypt(data, key, iv):
    if len(data) % 16:
        raise ValueError('AES-IGE needs whole blocks')
    aes = AES.new(key, AES.MODE_ECB)
    out = bytearray()
    prev_c, prev_p = iv[:16], iv[16:]
    for i in range(0, len(data), 16):
        block = data[i:i + 16]
        c = _xor(aes.encrypt(_xor(block, prev_c)), prev_p)
        out += c
        prev_p, prev_c = block, c
    return bytes(out)


def ige_decrypt(data, key, iv):
    if len(data) % 16:
        raise ValueError('AES-IGE needs whole blocks')
    aes = AES.new(key, AES.MODE_ECB)
    out = bytearray()
    prev_c, prev_p = iv[:16], iv[16:]
    for i in range(0, len(data), 16):
        block = data[i:i + 16]
        p = _xor(aes.decrypt(_xor(block, prev_p)), prev_c)
        out += p
        prev_p, prev_c = p, block
    return bytes(out)


def aes_key_iv_from_nonce(server_nonce, new_nonce):
    """Key material for server_DH_params_ok / set_client_DH_params payloads."""
    hash1 = hashlib.sha1(new_nonce + server_nonce).digest()
    hash2 = hashlib.sha1(server_nonce + new_nonce).digest()
    hash3 = hashlib.sha1(new_nonce + new_nonce).digest()
    key = hash1 + hash2[:12]
    iv = hash2[12:20] + hash3 + new_nonce[:4]
    return key, iv


def rsa_decrypt(cipher_text, private_key):
    """Telegram RSA: no padding, the plaintext starts with SHA1(data + new_nonce)."""
    n, d = private_key
    plain = pow(int.from_bytes(cipher_text, 'big'), d, n).to_bytes(256, 'big')
    return plain


def msg_key(plaintext, auth_key, server_to_client):
    """MTProto 2.0 message key: bytes 8..24 of SHA256(auth_key[88:120] + payload)."""
    digest = hashlib.sha256(auth_key[88:120] + plaintext).digest()
    return digest[8:24]


def _message_aes_key_iv(msg_key_bytes, auth_key, server_to_client):
    x, y = (8, 0) if server_to_client else (0, 8)
    sha_a = hashlib.sha256(msg_key_bytes + auth_key[x:x + 36]).digest()
    sha_b = hashlib.sha256(auth_key[y:y + 36] + msg_key_bytes).digest()
    key = sha_a[:8] + sha_b[8:24] + sha_a[24:32]
    iv = sha_b[:8] + sha_a[8:24] + sha_b[24:32]
    return key, iv


def encrypt_message(plaintext, auth_key, server_to_client=True):
    key, iv = _message_aes_key_iv(
        msg_key(plaintext, auth_key, server_to_client), auth_key, server_to_client)
    return ige_encrypt(plaintext, key, iv)


def decrypt_message(cipher_text, auth_key, msg_key_bytes, server_to_client=False):
    """Decrypts a message; msg_key travels in the header, key directions differ."""
    key, iv = _message_aes_key_iv(msg_key_bytes, auth_key, server_to_client)
    plaintext = ige_decrypt(cipher_text, key, iv)
    if hashlib.sha256(auth_key[88:120] + plaintext).digest()[8:24] != msg_key_bytes:
        raise ValueError('message key mismatch')
    return plaintext
