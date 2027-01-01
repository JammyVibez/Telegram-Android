"""Declarative TL objects, so RPC results are data rather than hand-written bytes.

A spec is (constructor id, [(name, type, default, bit), ...]) in wire order.
Types are primitives, a spec name (nested object), ('vector', name), 'flagset'
(the computed flags word) or 'raw' (already encoded bytes). A non-None `bit`
marks an optional field and sets that flag bit when present.

Constructor ids move between layers, so specs are keyed by layer with a shared
fallback: layer 233 is what Telethon speaks, 237 is what this Android client
speaks.
"""

import struct

from .tl import Writer

PRIMITIVES = {'int', 'uint', 'long', 'double', 'bool', 'string', 'bytes'}

_shared = {}
_layered = {}


class Spec:
    __slots__ = ('name', 'ctor', 'fields')

    def __init__(self, name, ctor, fields):
        self.name = name
        self.ctor = ctor
        self.fields = fields


def define(name, ctor, *fields, layers=None):
    spec = Spec(name, ctor, [_field(f) for f in fields])
    if layers is None:
        if name in _shared:
            raise ValueError('duplicate spec %s' % name)
        _shared[name] = spec
    else:
        for layer in layers:
            _layered[(layer, name)] = spec


def _field(entry):
    name, ftype = entry[0], entry[1]
    default = entry[2] if len(entry) > 2 else None
    bit = entry[3] if len(entry) > 3 else None
    return (name, ftype, default, bit)


def spec_for(name, layer):
    found = _layered.get((layer, name)) or _shared.get(name)
    if found is None:
        raise KeyError('no TL spec for %s at layer %s' % (name, layer))
    return found


def encode(name, values=None, layer=233):
    writer = Writer()
    _write_object(writer, name, values or {}, layer)
    return writer.build()


def vector(item_type, items, layer=233):
    writer = Writer()
    _write(writer, ('vector', item_type), items, layer)
    return writer.build()


def _write_object(writer, name, values, layer):
    spec = spec_for(name, layer)
    words = [0, 0]
    for field, _ftype, default, bit in spec.fields:
        if bit is not None and values.get(field, default) is not None:
            word, offset = bit if isinstance(bit, tuple) else (1, bit)
            words[word - 1] |= 1 << offset
    writer.uint32(spec.ctor)
    word = 0
    for field, ftype, default, bit in spec.fields:
        if ftype == 'flagset':
            writer.uint32(words[word])
            word += 1
            continue
        value = values.get(field, default)
        if bit is not None and value is None:
            continue
        if bit is not None and ftype == 'bool':
            continue  # true-typed flags travel only in the flags word
        _write(writer, ftype, value, layer)


def _write(writer, ftype, value, layer):
    if isinstance(ftype, tuple) and ftype[0] == 'vector':
        items = value or ()
        writer.uint32(0x1CB5C415).uint32(len(items))
        for item in items:
            _write(writer, ftype[1], item, layer)
    elif ftype in PRIMITIVES:
        _write_primitive(writer, ftype, value)
    elif ftype == 'raw':
        writer.raw(value or b'')
    elif ftype == 'object':
        writer.raw(value or b'')
    else:
        _write_object(writer, ftype, value or {}, layer)


def _write_primitive(writer, ftype, value):
    if ftype in ('int', 'uint'):
        writer.uint32(value & 0xFFFFFFFF)
    elif ftype == 'long':
        writer.int64(value or 0)
    elif ftype == 'double':
        writer.raw(struct.pack('<d', value))
    elif ftype == 'bool':
        writer.uint32(0x997275B5 if value else 0xBC799737)
    elif ftype == 'string':
        writer.tl_bytes(value.encode('utf-8'))
    elif ftype == 'bytes':
        writer.tl_bytes(value or b'')
    else:
        raise ValueError('unknown tl type %s' % ftype)


# --- objects served by M1 -----------------------------------------------------

define('dcOption', 0x18B7A10D,
       ('flags', 'flagset'), ('id', 'int'), ('ip_address', 'string'), ('port', 'int'))

define('config', 0xCC1A241E,
       ('flags', 'flagset'),
       ('date', 'int'), ('expires', 'int'), ('test_mode', 'bool'), ('this_dc', 'int'),
       ('dc_options', ('vector', 'dcOption')), ('dc_txt_domain_name', 'string'),
       ('chat_size_max', 'int'), ('megagroup_size_max', 'int'),
       ('forwarded_count_max', 'int'), ('online_update_period_ms', 'int'),
       ('offline_blur_timeout_ms', 'int'), ('offline_idle_timeout_ms', 'int'),
       ('online_cloud_timeout_ms', 'int'), ('notify_cloud_delay_ms', 'int'),
       ('notify_default_delay_ms', 'int'), ('push_chat_period_ms', 'int'),
       ('push_chat_limit', 'int'), ('edit_time_limit', 'int'),
       ('revoke_time_limit', 'int'), ('revoke_pm_time_limit', 'int'),
       ('rating_e_decay', 'int'), ('stickers_recent_limit', 'int'),
       ('channels_read_media_period', 'int'), ('call_receive_timeout_ms', 'int'),
       ('call_ring_timeout_ms', 'int'), ('call_connect_timeout_ms', 'int'),
       ('call_packet_timeout_ms', 'int'), ('me_url_prefix', 'string'),
       ('caption_length_max', 'int'), ('message_length_max', 'int'),
       ('webfile_dc_id', 'int'))

define('updates.state', 0xA56C2A3E,
       ('pts', 'int'), ('qts', 'int'), ('date', 'int'), ('seq', 'int'),
       ('unread_count', 'int'))

define('contacts.contact', 0x145ADE0B, ('user_id', 'long'), ('mutual', 'bool'))

define('contacts.contacts', 0xEAE87E42,
       ('contacts', ('vector', 'contacts.contact')), ('saved_count', 'int'),
       ('users', ('vector', 'user')))

define('messages.messages', 0x1D73E7EA,
       ('messages', ('vector', 'message')), ('topics', ('vector', 'forumTopic')),
       ('chats', ('vector', 'chat')), ('users', ('vector', 'user')))

define('messages.peerDialogs', 0x3371C354,
       ('dialogs', ('vector', 'dialog')), ('messages', ('vector', 'message')),
       ('chats', ('vector', 'chat')), ('users', ('vector', 'user')),
       ('state', 'raw'))

define('messages.affectedMessages', 0x84D19185, ('pts', 'int'), ('pts_count', 'int'))

define('help.nearestDc', 0x8E1A1775, ('country', 'string'), ('this_dc', 'int'),
       ('nearest_dc', 'int'))

define('peerLocated', 0xCA461B5D, ('peer', 'peerUser'), ('expires', 'int'),
       ('distance', 'int'))

define('updatePeerLocated', 0xB4AFCFB0, ('peers', ('vector', 'peerLocated')))

define('updateNewMessage', 0x1F2B0AFD, ('message', 'message'), ('pts', 'int'),
       ('pts_count', 'int'))

define('updates', 0x74AE4240,
       ('updates', ('vector', 'raw')), ('users', ('vector', 'user')),
       ('chats', ('vector', 'chat')), ('date', 'int'), ('seq', 'int'))

define('auth.sentCodeTypeSms', 0xC000BBA2, ('length', 'int'))

define('auth.sentCode', 0x5E002502,
       ('flags', 'flagset'), ('type', 'auth.sentCodeTypeSms'),
       ('phone_code_hash', 'string'))

define('auth.authorization', 0x2EA2C0D4, ('flags', 'flagset'), ('user', 'user'))

define('auth.loggedOut', 0xC3A2835F, ('flags', 'flagset'))

define('updates.differenceEmpty', 0x5D75A138, ('date', 'int'), ('seq', 'int'))

define('peerUser', 0x59511722, ('user_id', 'long'))
define('peerChat', 0x36B091DE, ('chat_id', 'long'))

define('peerNotifySettings', 0x99622C0C, ('flags', 'flagset'))

define('user', 0xB1B8CC83,
       ('flags', 'flagset'), ('flags2', 'flagset'), ('id', 'long'),
       ('access_hash', 'long', 0, 0), ('first_name', 'string', None, 1),
       ('last_name', 'string', None, 2), ('username', 'string', None, 3))

define('message', 0x7600B9D3,
       ('flags', 'flagset'), ('flags2', 'flagset'), ('id', 'int'), ('peer_id', 'peerUser'),
       ('date', 'int'), ('message', 'string'), ('out', 'bool', None, 1))

define('dialog', 0xFC89F7F3,
       ('flags', 'flagset'), ('peer', 'peerUser'), ('top_message', 'int'),
       ('read_inbox_max_id', 'int'), ('read_outbox_max_id', 'int'),
       ('unread_count', 'int'), ('unread_mentions_count', 'int'),
       ('unread_reactions_count', 'int'), ('unread_poll_votes_count', 'int'),
       ('notify_settings', 'peerNotifySettings'))

_dialog_vectors = (
    ('dialogs', ('vector', 'dialog')), ('messages', ('vector', 'message')),
    ('chats', ('vector', 'peerChat')), ('users', ('vector', 'user')))

define('messages.dialogs', 0x15BA6C40, *_dialog_vectors)
define('messages.dialogs', 0x2DFDD993, ('flags', 'flagset'), *_dialog_vectors, layers=[237])

define('rpc_error', 0x2144CA19, ('error_code', 'int'), ('error_message', 'string'))

define('rpc_result', 0xF35C6D01, ('req_msg_id', 'long'), ('result', 'object'))
