"""The server's RSA identity.

Telegram clients pin server keys by fingerprint, so this one has to be shipped
in the app (see server/point_client_at_snapgram.py).
"""

import base64
import hashlib
import os
import pathlib

from Crypto.PublicKey import RSA

from .tl import Writer

KEY_PATH = pathlib.Path(__file__).resolve().parent.parent / 'keys' / 'server_rsa.pem'


def load_or_create(path=KEY_PATH):
    path = pathlib.Path(path)
    if path.exists():
        return RSA.import_key(path.read_bytes())
    path.parent.mkdir(parents=True, exist_ok=True)
    key = RSA.generate(2048)
    path.write_bytes(key.export_key('PEM'))
    os.chmod(path, 0o600)
    return key


def _der_length(size):
    if size < 0x80:
        return bytes([size])
    raw = size.to_bytes((size.bit_length() + 7) // 8, 'big')
    return bytes([0x80 | len(raw)]) + raw


def _der_integer(value):
    raw = value.to_bytes((value.bit_length() + 8) // 8, 'big')
    return b'\x02' + _der_length(len(raw)) + raw


def public_der(key):
    """PKCS#1 RSAPublicKey DER. Both Telegram and the client hash exactly this."""
    body = _der_integer(key.n) + _der_integer(key.e)
    return b'\x30' + _der_length(len(body)) + body


def public_pem(key):
    """PKCS#1 PEM, the form Telegram clients pin."""
    encoded = base64.b64encode(public_der(key)).decode()
    lines = [encoded[i:i + 64] for i in range(0, len(encoded), 64)]
    return ('-----BEGIN RSA PUBLIC KEY-----\n' + '\n'.join(lines) +
            '\n-----END RSA PUBLIC KEY-----\n').encode()


def _int_bytes(value):
    return value.to_bytes((value.bit_length() + 7) // 8, 'big')


def key_fingerprint(key):
    """Telegram fingerprints hash the TL-serialized modulus and exponent."""
    serialized = (Writer().tl_bytes(_int_bytes(key.n)).tl_bytes(_int_bytes(key.e)).build())
    digest = hashlib.sha1(serialized).digest()
    return int.from_bytes(digest[-8:], 'little', signed=True)
