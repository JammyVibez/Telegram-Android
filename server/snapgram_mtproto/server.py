"""Snapgram's MTProto server.

M0: a client completes the Diffie-Hellman handshake and gets a working
encrypted session. RPCs beyond ping/pong answer with rpc_error until the
corresponding milestone lands (docs/snapgram-backend.md).

Run with:  python3 -m snapgram_mtproto.server --port 8443
"""

import argparse
import asyncio
import hashlib
import logging

from . import keys, transport
from .handshake import Handshake, HandshakeError
from .accounts import Accounts
from .rpc import Rpc, Store
from .session import Session

log = logging.getLogger('snapgram.mtproto')


def _unwrap_plain(packet):
    """Unencrypted MTProto message: auth_key_id(8) + msg_id(8) + length(4) + body."""
    if len(packet) < 20 or packet[:8] != bytes(8):
        raise HandshakeError('expected an unencrypted message')
    length = int.from_bytes(packet[16:20], 'little')
    return packet[20:20 + length]


def _wrap_plain(body):
    return bytes(8) + _next_msg_id().to_bytes(8, 'little') + \
        len(body).to_bytes(4, 'little') + body


def _next_msg_id():
    import time
    return int(time.time() * 2 ** 32)


class AuthKeys:
    """Auth keys survive TCP reconnects, as they must: clients keep the key."""

    def __init__(self):
        self._keys = {}

    def add(self, auth_key):
        self._keys[hashlib.sha1(auth_key).digest()[-8:]] = auth_key

    def find(self, key_id):
        return self._keys.get(key_id)


class Connection:
    def __init__(self, rsa_key, store, auth_keys):
        self.handshake = Handshake(rsa_key)
        self.session = None
        self.rpc = Rpc(store)
        self.auth_keys = auth_keys
        self.store = store
        self.codec = None
        self.writer = None
        self.push_lock = asyncio.Lock()
        self.pushed_bytes = 0

    async def push(self, body):
        """Sends an update nobody asked for, framed like any other reply."""
        if self.session is None or self.writer is None:
            return
        async with self.push_lock:
            framed = self.codec.write(self.session.encrypt(body))
            self.writer.write(framed)
            await self.writer.drain()
            self.pushed_bytes += len(framed)

    def feed(self, payload):
        if self.session is None:
            known = self.auth_keys.find(payload[:8])
            if known is not None:
                self.session = Session(known, self._rpc)
                return self.session.handle(payload)
            body = _unwrap_plain(payload)
            reply = self.handshake.handle(body)
            if reply is not None:
                reply = _wrap_plain(reply)
            if self.handshake.auth_key is not None:
                self.auth_keys.add(self.handshake.auth_key)
                self.session = Session(self.handshake.auth_key, self._rpc)
                log.info('auth key established (%d bytes)', len(self.handshake.auth_key))
            return reply
        return self.session.handle(payload)

    def _rpc(self, body, msg_id):
        reply, self.rpc.layer = self.rpc.respond(body, msg_id)
        if self.rpc.account is not None:
            self.store.live.register(self.rpc.account['id'], self)
        return reply


async def serve_client(reader, writer, rsa_key, store, auth_keys):
    peer = writer.get_extra_info('peername')
    connection = Connection(rsa_key, store, auth_keys)
    try:
        codec = await transport.negotiate(reader)
        connection.codec = codec
        connection.writer = writer
        log.info('client connected from %s using %s', peer, type(codec).__name__)
        while True:
            payload = await codec.read(reader)
            if not payload:
                continue
            reply = connection.feed(payload)
            if reply:
                writer.write(codec.write(reply))
                await writer.drain()
    except (asyncio.IncompleteReadError, ConnectionResetError):
        pass
    except HandshakeError as error:
        log.warning('handshake failed: %s', error)
    except Exception:
        log.exception('connection error')
    finally:
        store.live.unregister(connection)
        writer.close()
        log.info('client %s disconnected', peer)


async def run(host, port, rsa_key, store=None, auth_keys=None):
    store = store or Store(host='127.0.0.1', port=port)
    auth_keys = auth_keys or AuthKeys()
    server = await asyncio.start_server(
        lambda r, w: serve_client(r, w, rsa_key, store, auth_keys), host, port)
    log.info('snapgram mtproto listening on %s:%d', host, port)
    async with server:
        await server.serve_forever()


def main():
    parser = argparse.ArgumentParser(description='Snapgram MTProto server (M0-M1)')
    parser.add_argument('--host', default='0.0.0.0')
    parser.add_argument('--port', type=int, default=8443)
    parser.add_argument('--key', default=str(keys.KEY_PATH))
    parser.add_argument('--public-host', default='127.0.0.1',
                        help='host handed to clients in help.getConfig')
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    # Until SMPail exists the code goes to the log; that is also how the
    # development builds read it.
    accounts = Accounts(deliver_code=lambda who, code:
                        log.info('login code for %s is %s', who, code))
    store = Store(host=args.public_host, port=args.port, accounts=accounts)
    asyncio.run(run(args.host, args.port, keys.load_or_create(args.key), store))


if __name__ == '__main__':
    main()
