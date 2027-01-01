"""snapgram.nearby: our own fixed-layout call behind the nearby screen."""

import pathlib
import struct
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from snapgram_mtproto import rpc, tltypes
from snapgram_mtproto.accounts import Accounts
from snapgram_mtproto.rpc import Rpc
from snapgram_mtproto.tl import Reader, Writer

HERE = (51.5074, -0.1278)
ROOM = (51.5079, -0.1278)
STREET = (51.5124, -0.1278)
FAR = (51.5974, -0.1278)


def body(lat, lon):
    writer = Writer().uint32(0x5A17C0DF).uint32(0)
    writer.raw(struct.pack('<dd', lat, lon))
    return writer.build()


def signed_in(store):
    accounts = Accounts()
    numbers = []
    clients = []
    for email, position in (('ava@example.com', HERE), ('ben@example.com', ROOM),
                            ('cara@example.com', STREET), ('dan@example.com', FAR)):
        hash_ = accounts.send_code(email)
        account = accounts.sign_in(email, hash_, accounts.last_code(email))
        client = Rpc(store)
        client.account = account.to_tl()
        if position is not None:
            client.respond(body(*position), 1)
        numbers.append(account.number)
        clients.append(client)
    store.accounts = accounts
    return clients, numbers


def distances(reply):
    """Walks updates -> updatePeerLocated -> peerLocated from the raw reply."""
    reader = Reader(reply)
    if reader.uint32() == 0xF35C6D01:   # rpc_result
        reader.int64()                  # req_msg_id, then the bare result
    reader.uint32()                     # updates
    reader.uint32()                     # vector
    for _ in range(reader.uint32()):
        assert reader.uint32() == 0xB4AFCFB0, 'expected updatePeerLocated'
        reader.uint32()      # vector
        for _ in range(reader.uint32()):
            assert reader.uint32() == 0xCA461B5D, 'expected peerLocated'
            reader.uint32()  # peerUser
            yield reader.int64(), reader.int32(), reader.int32()


def test_nearby_lists_people_within_the_radius():
    """Ben is 50 m away and Cara 555 m, so only Ben may come back."""
    store = rpc.Store(accounts=None)
    clients, numbers = signed_in(store)
    reply, _ = clients[0].respond(body(51.50745, -0.1278), 1)
    found = [(number, distance) for number, _, distance in distances(reply)]
    assert found == [(numbers[1], 50)], found
    assert numbers[2] not in [number for number, _ in found]


def test_nearby_excludes_the_caller():
    store = rpc.Store(accounts=None)
    clients, numbers = signed_in(store)
    reply, _ = clients[1].respond(body(*ROOM), 1)
    assert numbers[1] not in [number for number, _, _ in distances(reply)]


def test_nearby_rejects_nonsense_coordinates():
    store = rpc.Store(accounts=None)
    clients, _ = signed_in(store)
    reply, _ = clients[0].respond(body(500.0, 10.0), 1)
    assert b'GEO_POINT_INVALID' in reply, reply


if __name__ == '__main__':
    test_nearby_lists_people_within_the_radius()
    test_nearby_excludes_the_caller()
    test_nearby_rejects_nonsense_coordinates()
    print('snapgram.nearby ok')
