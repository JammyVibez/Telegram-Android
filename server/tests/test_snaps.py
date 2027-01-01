"""Snaps: a message with a lifetime disappears on schedule, for everyone."""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from snapgram_mtproto.messaging import Conversations

AVA, BEN = 100000, 100001


def test_snap_expires_for_both_sides():
    now = [1000.0]
    chats = Conversations(clock=lambda: now[0])
    chats.send(AVA, BEN, 'look at this', ttl=10)

    assert len(chats.history(AVA, BEN)) == 1
    assert len(chats.history(BEN, AVA)) == 1
    assert chats.unread(BEN, AVA) == 1

    now[0] = 1010.0
    assert chats.history(AVA, BEN) == []
    assert chats.history(BEN, AVA) == []
    assert chats.unread(BEN, AVA) == 0


def test_plain_message_survives():
    now = [1000.0]
    chats = Conversations(clock=lambda: now[0])
    chats.send(AVA, BEN, 'keep this')
    now[0] = 1000.0 + 86400 * 30
    assert [m.text for m in chats.history(BEN, AVA)] == ['keep this']


def test_read_tracking_is_per_recipient():
    chats = Conversations()
    chats.send(AVA, BEN, 'one')
    chats.send(BEN, AVA, 'two')
    assert chats.unread(BEN, AVA) == 1
    assert chats.unread(AVA, BEN) == 1
    assert chats.mark_read(BEN, AVA) == 1
    assert chats.unread(BEN, AVA) == 0
    assert chats.mark_read(BEN, AVA) == 0


if __name__ == '__main__':
    test_snap_expires_for_both_sides()
    test_plain_message_survives()
    test_read_tracking_is_per_recipient()
    print('snaps ok')
