"""M0 acceptance: a real Telegram client completes our handshake.

Telethon is an independent MTProto 2.0 implementation, so a successful
key exchange here means req_pq_multi, req_DH_params, the RSA signature,
AES-IGE and the new_nonce_hash are all byte-correct.
"""

import asyncio
import hashlib
import logging
import pathlib
import struct
import sys
import time
from collections import defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from telethon.crypto import rsa as telethon_rsa
from telethon.network.authenticator import do_authentication
from telethon.network.connection import ConnectionTcpFull
from telethon.network.mtprotoplainsender import MTProtoPlainSender

from snapgram_mtproto import crypto, keys, server, session

LOG = logging.getLogger('test.m0')


async def handshake_and_ping(host, port):
    loggers = defaultdict(lambda: LOG)
    connection = ConnectionTcpFull(host, port, dc_id=2, loggers=loggers)
    await connection.connect()
    try:
        plain = MTProtoPlainSender(connection, loggers=loggers)
        auth_key, _offset = await do_authentication(plain)
        LOG.info('client finished handshake, key %d bytes', len(auth_key.key))
        assert len(auth_key.key) == 256

        # Session layer: encrypted ping must come back as pong. This also proves
        # both sides derived the same auth_key.
        session_id = int.from_bytes(b'\x11' * 8, 'little', signed=True)
        salt = b'\x00' * 8
        ping_id = 0x1122334455667788
        body = struct.pack('<iq', session.PING, ping_id)
        msg_id = int(time.time() * 2 ** 32)
        plaintext = salt + b'\x11' * 8 + struct.pack('<qii', msg_id, 1, len(body)) + body
        plaintext += bytes((-len(plaintext)) % 16 or 16)

        cipher = crypto.encrypt_message(plaintext, auth_key.key, server_to_client=False)
        packet = hashlib.sha1(auth_key.key).digest()[-8:] + \
            crypto.msg_key(plaintext, auth_key.key, False) + cipher

        await connection.send(packet)

        header = await connection.recv()
        # Full transport reply: length(4) + seq(4) + body + crc32(4) is stripped
        # by Connection.recv, so this is auth_key_id + msg_key + ciphertext.
        reply_key_id = header[:8]
        assert reply_key_id == hashlib.sha1(auth_key.key).digest()[-8:], 'wrong key id on reply'
        reply_plain = crypto.decrypt_message(
            header[24:], auth_key.key, header[8:24], server_to_client=True)
        reply_body = reply_plain[8 + 8 + 8 + 4 + 4:]
        answer, answered_id = struct.unpack('<iq', reply_body[:12])
        assert answer == session.PONG, 'expected pong, got %#x' % answer
        assert answered_id == ping_id, 'pong carries the wrong ping id'
        LOG.info('session layer ok: pong received')
        return auth_key
    finally:
        await connection.disconnect()


async def main():
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    rsa_key = keys.load_or_create()
    # The stock client only knows Telegram's keys; ours has to be registered
    # the same way the Android app gets it (see point_client_at_snapgram.py).
    telethon_rsa.add_key(keys.public_pem(rsa_key), old=False)

    async def on_client(reader, writer):
        await server.serve_client(reader, writer, rsa_key, store, auth_keys)

    auth_keys = server.AuthKeys()
    store = server.Store(host='127.0.0.1', port=443)
    srv = await asyncio.start_server(on_client, '127.0.0.1', 0)
    port = srv.sockets[0].getsockname()[1]
    LOG.info('test server on port %d', port)
    async with srv:
        await handshake_and_ping('127.0.0.1', port)
    LOG.info('M0 PASSED')


if __name__ == '__main__':
    asyncio.run(main())
