"""snapgram.sendSnap: a TTL over the wire, and the Snap dying on schedule."""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from snapgram_mtproto import rpc, tltypes
from snapgram_mtproto.accounts import Accounts
from snapgram_mtproto.rpc import Rpc
from snapgram_mtproto.tl import Writer

AVA, BEN = 100000, 100001


def body(peer, ttl, text):
    writer = Writer()
    writer.uint32(0x5A17C0DE).uint32(0).uint32(0xDDE8A54C)
    writer.int64(peer).int64(0).int32(ttl)
    writer.tl_bytes(text.encode('utf-8'))
    return writer.build()


def _register(accounts, email):
    hash_ = accounts.send_code(email)
    code = accounts.last_code(email)
    return accounts.sign_in(email, hash_, code)


def signed_in(store):
    accounts = Accounts()
    ava = _register(accounts, 'ava@example.com')
    ben = _register(accounts, 'ben@example.com')
    store.accounts = accounts
    rpc_client = Rpc(store)
    rpc_client.account = ava.to_tl()
    return rpc_client, ben.number


def test_snap_is_stored_with_a_lifetime():
    store = rpc.Store(accounts=None)
    client, ben = signed_in(store)
    client.respond(body(ben, 30, 'look'), 1)
    snaps = store.conversations.history(AVA, ben)
    assert len(snaps) == 1 and snaps[0].ttl == 30


def test_snap_needs_a_ttl():
    store = rpc.Store(accounts=None)
    client, ben = signed_in(store)
    reply, _ = client.respond(body(ben, 0, 'look'), 1)
    assert b'SNAP_TTL_INVALID' in reply, reply


def test_snap_disappears_when_it_expires():
    now = [1000.0]
    store = rpc.Store(accounts=None)
    store.conversations._clock = lambda: now[0]
    client, ben = signed_in(store)
    client.respond(body(ben, 10, 'look'), 1)
    assert len(store.conversations.history(BEN, AVA)) == 1
    now[0] += 10
    assert store.conversations.history(BEN, AVA) == []


if __name__ == '__main__':
    test_snap_is_stored_with_a_lifetime()
    test_snap_needs_a_ttl()
    test_snap_disappears_when_it_expires()
    print('snaps over the wire ok')
