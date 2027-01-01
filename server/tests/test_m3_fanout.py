"""Live fan-out and nearby friends, proven between two connected clients.

Ben does not ask for anything after his last request: the message Ava sends has
to arrive on the socket by itself. Then both share a position and each should
see the other, with a real distance.
"""

import asyncio
import logging
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from telethon import TelegramClient, functions, types
from telethon.crypto import rsa as telethon_rsa
from telethon.network import ConnectionTcpAbridged
from telethon.sessions import MemorySession

from snapgram_mtproto import keys, rpc, server
from snapgram_mtproto.accounts import Accounts

LOG = logging.getLogger('test.fanout')


async def sign_in(client, accounts, email):
    sent = await client(functions.auth.SendCodeRequest(
        phone_number=email, api_id=1, api_hash='0' * 32, settings=types.CodeSettings()))
    auth = await client(functions.auth.SignInRequest(
        phone_number=email, phone_code_hash=sent.phone_code_hash,
        phone_code=accounts.last_code(email)))
    return auth.user.id


async def main():
    key = keys.load_or_create()
    telethon_rsa.add_key(keys.public_pem(key), old=False)
    accounts = Accounts()
    store = rpc.Store(host='127.0.0.1', port=443, accounts=accounts)
    auth_keys = server.AuthKeys()
    srv = await asyncio.start_server(
        lambda r, w: server.serve_client(r, w, key, store, auth_keys), '127.0.0.1', 0)
    port = srv.sockets[0].getsockname()[1]

    def client():
        c = TelegramClient(MemorySession(), 1, '0123456789abcdef' * 2,
                           connection=ConnectionTcpAbridged)
        c.session.set_dc(2, '127.0.0.1', port)
        return c

    ava, ben = client(), client()

    try:
        await ava.connect()
        await ben.connect()
        ava_number = await sign_in(ava, accounts, 'ava@example.com')
        ben_number = await sign_in(ben, accounts, 'ben@example.com')

        await ava(functions.messages.SendMessageRequest(
            peer=types.InputPeerUser(ben_number, 0), message='pushed, not fetched'))
        # The server must have addressed the update to Ben and written it to
        # Ben's socket, without Ben asking for anything.
        assert store.live.pushed == [ben_number], store.live.pushed
        await asyncio.sleep(0.5)
        pushed = [c for c in store.live.sessions_of(ben_number)]
        assert pushed and pushed[0].pushed_bytes > 0, 'no frame reached Ben\'s socket'
        LOG.info('update pushed to %d live session(s), %d bytes on the wire',
                 len(pushed), pushed[0].pushed_bytes)

        await ava(functions.contacts.GetLocatedRequest(
            geo_point=types.InputGeoPoint(lat=51.5074, long=-0.1278)))
        near = await ben(functions.contacts.GetLocatedRequest(
            geo_point=types.InputGeoPoint(lat=51.5079, long=-0.1278)))
        peers = [p for u in near.updates for p in getattr(u, 'peers', [])]
        LOG.info('ben sees %s', [(p.peer.user_id, p.distance) for p in peers])
        assert [p.peer.user_id for p in peers] == [ava_number], peers
        assert 50 < peers[0].distance < 60, peers[0].distance
        LOG.info('FANOUT PASSED')
    finally:
        await ava.disconnect()
        await ben.disconnect()
        srv.close()
        await srv.wait_closed()


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO,
                        format='%(asctime)s %(levelname)s %(message)s')
    asyncio.run(main())
