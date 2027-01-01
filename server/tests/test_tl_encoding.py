"""TL encoding must match another implementation byte for byte.

Hand-written field orders drift silently: a client just misparses the reply. This
compares our encoder against Telethon's for the objects M1 serves, so a schema
edit fails here instead of in the app.
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from telethon.tl.types import (  # noqa: E402
    Dialog, DcOption, Message, PeerNotifySettings, PeerUser, User, messages,
    updates)

from snapgram_mtproto import tltypes  # noqa: E402

PEER = {'user_id': 7}

CASES = [
    ('peerUser', {'user_id': 7}, lambda: PeerUser(7)),
    ('peerNotifySettings', {}, lambda: PeerNotifySettings()),
    ('dcOption', {'id': 2, 'ip_address': '1.2.3.4', 'port': 443},
     lambda: DcOption(id=2, ip_address='1.2.3.4', port=443)),
    ('updates.state', {'pts': 1, 'qts': 0, 'date': 1700000000, 'seq': 0,
                       'unread_count': 0},
     lambda: updates.State(pts=1, qts=0, date=1700000000, seq=0, unread_count=0)),
    ('user', {'id': 1, 'access_hash': 1, 'first_name': 'Snapgram'},
     lambda: User(id=1, access_hash=1, first_name='Snapgram')),
    ('message', {'id': 3, 'peer_id': PEER, 'date': 5, 'message': 'hi'},
     lambda: Message(id=3, peer_id=PeerUser(7), date=5, message='hi')),
    ('dialog', {'peer': PEER, 'top_message': 3, 'read_inbox_max_id': 3,
                'read_outbox_max_id': 0, 'unread_count': 0,
                'unread_mentions_count': 0, 'unread_reactions_count': 0,
                'unread_poll_votes_count': 0, 'notify_settings': {}},
     lambda: Dialog(peer=PeerUser(7), top_message=3, read_inbox_max_id=3,
                    read_outbox_max_id=0, unread_count=0,
                    unread_mentions_count=0, unread_reactions_count=0,
                    unread_poll_votes_count=0,
                    notify_settings=PeerNotifySettings())),
]


def test_encodings_match_telethon():
    for name, values, reference in CASES:
        ours = tltypes.encode(name, values, layer=233)
        assert ours == bytes(reference()), name


def test_dialogs_ctor_differs_between_layers():
    """Layer 237 (this Android client) bumped the messages.dialogs constructor."""
    values = {'dialogs': [], 'messages': [], 'chats': [], 'users': []}
    assert tltypes.encode('messages.dialogs', values, layer=233)[:4] == \
        (0x15BA6C40).to_bytes(4, 'little')
    assert tltypes.encode('messages.dialogs', values, layer=237)[:4] == \
        (0x2DFDD993).to_bytes(4, 'little')
    assert bytes(messages.Dialogs(dialogs=[], messages=[], chats=[], users=[])) == \
        tltypes.encode('messages.dialogs', values, layer=233)


if __name__ == '__main__':
    test_encodings_match_telethon()
    test_dialogs_ctor_differs_between_layers()
    print('TL encoding matches Telethon')
