"""M2 acceptance: two Snapgram accounts talk to each other through the stock RPCs.

Everything here is what the stock UI calls: contacts.getContacts to fill the
contact list, messages.sendMessage to send, messages.getHistory to open a chat,
messages.readHistory for read receipts, and messages.getDialogs for the chat list
with unread counters.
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

LOG = logging.getLogger('test.m2')


async def sign_in(client, accounts, email):
    sent = await client(functions.auth.SendCodeRequest(
        phone_number=email, api_id=1, api_hash='0' * 32,
        settings=types.CodeSettings()))
    code = accounts.last_code(email)
    authorization = await client(functions.auth.SignInRequest(
        phone_number=email, phone_code_hash=sent.phone_code_hash, phone_code=code))
    return authorization.user.id


def peer(number):
    return types.InputPeerUser(user_id=number, access_hash=0)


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
        LOG.info('accounts: ava #%d, ben #%d', ava_number, ben_number)

        nearest = await ava(functions.help.GetNearestDcRequest())
        LOG.info('nearest dc %s', nearest.country)
        assert nearest.this_dc == nearest.nearest_dc

        pinned = await ava(functions.messages.GetPinnedDialogsRequest(folder_id=0))
        assert pinned.dialogs == [], pinned

        contacts = await ava(functions.contacts.GetContactsRequest(hash=0))
        numbers = {u.id for u in contacts.users}
        assert ben_number in numbers, numbers
        LOG.info('contact list has %d people', len(contacts.users))

        sent = await ava(functions.messages.SendMessageRequest(
            peer=peer(ben_number), message='hi Ben'))
        update = sent.updates[0]
        assert isinstance(update, types.UpdateNewMessage), update
        assert update.message.message == 'hi Ben'
        LOG.info('sendMessage returned updateNewMessage id %d', update.message.id)

        history = await ben(functions.messages.GetHistoryRequest(
            peer=peer(ava_number), offset_id=0, offset_date=0, add_offset=0,
            limit=20, max_id=0, min_id=0, hash=0))
        assert [m.message for m in history.messages] == ['hi Ben'], history.messages
        LOG.info('getHistory sees the message on the other account')

        dialogs = await ben(functions.messages.GetDialogsRequest(
            offset_peer=types.InputPeerEmpty(), offset_id=0, offset_date=0,
            limit=10, hash=0))
        unread = {d.peer.user_id: d.unread_count for d in dialogs.dialogs}
        assert unread.get(ava_number) == 1, unread
        LOG.info('chat list shows 1 unread')

        read = await ben(functions.messages.ReadHistoryRequest(
            peer=peer(ava_number), max_id=0))
        assert read.pts_count == 1, read
        after = await ben(functions.messages.GetDialogsRequest(
            offset_peer=types.InputPeerEmpty(), offset_id=0, offset_date=0,
            limit=10, hash=0))
        unread = {d.peer.user_id: d.unread_count for d in after.dialogs}
        assert unread.get(ava_number) == 0, unread
        LOG.info('read receipt clears the counter')

        LOG.info('M2 PASSED')
    finally:
        await ava.disconnect()
        await ben.disconnect()
        srv.close()
        await srv.wait_closed()


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO,
                        format='%(asctime)s %(levelname)s %(message)s')
    asyncio.run(main())
