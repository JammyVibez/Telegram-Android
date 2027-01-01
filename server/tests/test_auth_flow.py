"""Auth acceptance: Snapgram's own login over the Telegram auth RPCs.

The stock UI logs in with auth.sendCode/auth.signIn, so those two calls are where
Snapgram's email sign-up has to live. This drives them with an independent
client: an email goes in, a code comes out of the delivery hook, and a Snapgram
Number comes back as the account id.
"""

import asyncio
import logging
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from telethon import TelegramClient, errors, functions, types
from telethon.crypto import rsa as telethon_rsa
from telethon.network import ConnectionTcpAbridged
from telethon.sessions import MemorySession

from snapgram_mtproto import keys, rpc, server
from snapgram_mtproto.accounts import Accounts

LOG = logging.getLogger('test.auth')
EMAIL = 'ava@example.com'


async def main():
    key = keys.load_or_create()
    telethon_rsa.add_key(keys.public_pem(key), old=False)

    sent_codes = []
    accounts = Accounts(deliver_code=lambda identifier, code: sent_codes.append((identifier, code)))
    store = rpc.Store(host='127.0.0.1', port=443, accounts=accounts)
    auth_keys = server.AuthKeys()
    srv = await asyncio.start_server(
        lambda r, w: server.serve_client(r, w, key, store, auth_keys), '127.0.0.1', 0)
    port = srv.sockets[0].getsockname()[1]

    client = TelegramClient(MemorySession(), 1, '0123456789abcdef' * 2,
                            connection=ConnectionTcpAbridged)
    client.session.set_dc(2, '127.0.0.1', port)
    try:
        await client.connect()

        sent = await client(functions.auth.SendCodeRequest(
            phone_number=EMAIL, api_id=1, api_hash='0' * 32,
            settings=types.CodeSettings()))
        assert sent_codes and sent_codes[0][0] == EMAIL, sent_codes
        code = sent_codes[0][1]
        LOG.info('code delivered to %s', EMAIL)

        wrong = '00000' if code != '00000' else '11111'
        try:
            await client(functions.auth.SignInRequest(
                phone_number=EMAIL, phone_code_hash=sent.phone_code_hash,
                phone_code=wrong))
            raise AssertionError('a wrong code was accepted')
        except errors.PhoneCodeInvalidError:
            LOG.info('wrong code rejected with PHONE_CODE_INVALID')

        authorization = await client(functions.auth.SignInRequest(
            phone_number=EMAIL, phone_code_hash=sent.phone_code_hash,
            phone_code=code))
        LOG.info('signed in as #%d %s', authorization.user.id,
                 authorization.user.first_name)
        assert authorization.user.id >= Accounts.FIRST_NUMBER
        number = authorization.user.id

        me = await client(functions.users.GetUsersRequest(id=[types.InputUserSelf()]))
        assert me[0].id == number, me
        LOG.info('users.getUsers resolves the Snapgram Number')

        # Signing in again resolves the same account instead of minting a new one.
        second = await client(functions.auth.SendCodeRequest(
            phone_number=EMAIL, api_id=1, api_hash='0' * 32,
            settings=types.CodeSettings()))
        again = await client(functions.auth.SignInRequest(
            phone_number=EMAIL, phone_code_hash=second.phone_code_hash,
            phone_code=sent_codes[-1][1]))
        assert again.user.id == number, (again.user.id, number)
        LOG.info('second sign-in returns the same number')

        LOG.info('AUTH PASSED')
    finally:
        await client.disconnect()
        srv.close()
        await srv.wait_closed()


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO,
                        format='%(asctime)s %(levelname)s %(message)s')
    asyncio.run(main())
