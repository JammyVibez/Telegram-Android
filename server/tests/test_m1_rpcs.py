"""M1 acceptance: a real client reads config, state and dialogs from us.

Telethon is an independent MTProto implementation, so decoding our replies
proves the TL encoding, the rpc_result framing and the layer handshake are
correct rather than merely self-consistent.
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

LOG = logging.getLogger('test.m1')


async def start(store, key):
    keys_ = server.AuthKeys()
    srv = await asyncio.start_server(
        lambda r, w: server.serve_client(r, w, key, store, keys_), '127.0.0.1', 0)
    return srv, srv.sockets[0].getsockname()[1]


async def main():
    key = keys.load_or_create()
    telethon_rsa.add_key(keys.public_pem(key), old=False)

    srv, port = await start(rpc.Store(host='127.0.0.1', port=443), key)
    LOG.info('server on %d', port)
    client = TelegramClient(MemorySession(), 1, '0123456789abcdef' * 2,
                            connection=ConnectionTcpAbridged)
    client.session.set_dc(2, '127.0.0.1', port)
    try:
        await client.connect()
        LOG.info('connected')

        config = await client(functions.help.GetConfigRequest())
        LOG.info('config: dc %s:%s, %d options',
                 config.dc_options[0].ip_address, config.dc_options[0].port,
                 len(config.dc_options))
        assert config.dc_options[0].port == 443, config.dc_options[0]
        assert config.me_url_prefix == 'https://snapgram.app'
        assert config.message_length_max == 4096

        state = await client(functions.updates.GetStateRequest())
        LOG.info('state: pts=%s date=%s', state.pts, state.date)
        assert state.pts == 1

        dialogs = await client(functions.messages.GetDialogsRequest(
            offset_peer=types.InputPeerEmpty(), offset_id=0, offset_date=0,
            limit=10, hash=0))
        LOG.info('dialogs: %d dialogs, %d users, %d messages',
                 len(dialogs.dialogs), len(dialogs.users), len(dialogs.messages))
        assert len(dialogs.dialogs) == 1
        assert dialogs.dialogs[0].top_message == 1
        assert dialogs.messages[0].message == 'Welcome to Snapgram.'
        names = {u.first_name for u in dialogs.users}
        assert 'Echo' in names, names

        LOG.info('M1 PASSED')
    finally:
        await client.disconnect()
        srv.close()
        await srv.wait_closed()


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO,
                        format='%(asctime)s %(levelname)s %(message)s')
    asyncio.run(main())
