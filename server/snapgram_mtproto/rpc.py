"""RPC dispatch for M1: config, state and the dialog list.

The store is a seeded in-memory stand-in for the Snapgram database. It exists so
the protocol work can be tested end to end; swapping it for real storage must not
touch the encoding.
"""

import asyncio
import struct
import time

from . import tltypes
from .accounts import AccountsError
from .messaging import Conversations
from .nearby import LocationIndex
from .tl import Reader

INVOKE_WITH_LAYER = 0xDA9B0D0D
INIT_CONNECTION = 0xC1CD5EA9
MSGS_ACK = 0x62D6B459

GET_CONFIG = 0xC4F9186B
UPDATES_GET_STATE = 0xEDD4882A
MESSAGES_GET_DIALOGS = 0xA0F4CB4F
HELP_GET_NEAREST_DC = 0x1FB33026
CONTACTS_GET_CONTACTS = 0x5DD69E12
CONTACTS_GET_LOCATED = 0xD348BC44
INPUT_GEO_POINT = 0x48222FAF
MESSAGES_GET_PINNED_DIALOGS = 0xD6B94DF2
MESSAGES_SEND_MESSAGE = 0xFEF48F62
MESSAGES_GET_HISTORY = 0x4423E6C5
MESSAGES_READ_HISTORY = 0x0E306D3A
SNAPGRAM_SEND_SNAP = 0x5A17C0DE
SNAPGRAM_NEARBY = 0x5A17C0DF

INPUT_PEER_SELF = 0x7DA07EC9
INPUT_PEER_EMPTY = 0x7F3B18EA
INPUT_PEER_USER = (0xDDE8A54C, 0x7B8E7DE6)

AUTH_SEND_CODE = 0xA677244F
AUTH_SIGN_IN = 0x8D52A951
AUTH_LOG_OUT = 0x3E72BA19
USERS_GET_USERS = 0x0D91A548
UPDATES_GET_DIFFERENCE = 0x19C2F763

INPUT_USER_SELF = 0xF7C1B13F
INPUT_USER = 0xF21158C6

CONFIG_VALUES = dict(
    date=0, expires=0, test_mode=False, this_dc=2,
    dc_txt_domain_name='snapgram.app',
    chat_size_max=200, megagroup_size_max=200, forwarded_count_max=100,
    online_update_period_ms=120000, offline_blur_timeout_ms=2000,
    offline_idle_timeout_ms=30000, online_cloud_timeout_ms=300000,
    notify_cloud_delay_ms=30000, notify_default_delay_ms=1500,
    push_chat_period_ms=60000, push_chat_limit=2, edit_time_limit=172800,
    revoke_time_limit=2147483647, revoke_pm_time_limit=2147483647,
    rating_e_decay=2419200, stickers_recent_limit=200,
    channels_read_media_period=604800, call_receive_timeout_ms=20000,
    call_ring_timeout_ms=90000, call_connect_timeout_ms=30000,
    call_packet_timeout_ms=10000, me_url_prefix='https://snapgram.app',
    caption_length_max=1024, message_length_max=4096, webfile_dc_id=2)


def _skip(reader):
    reader.uint32()
    raise AccountsError(400, 'REPLY_NOT_SUPPORTED')


class LiveSessions:
    """Which sockets are logged in as which account, so updates can be pushed."""

    def __init__(self):
        self._by_account = {}
        self.pushed = []

    def register(self, number, connection):
        self._by_account.setdefault(number, set()).add(connection)

    def sessions_of(self, number):
        return list(self._by_account.get(number, ()))

    def unregister(self, connection):
        for connections in self._by_account.values():
            connections.discard(connection)

    def push_to(self, number, body, exclude=None):
        """Fire and forget: the sender's RPC must not wait on other people."""
        self.pushed.append(number)
        for connection in list(self._by_account.get(number, ())):
            if connection is exclude or connection.session is None:
                continue
            asyncio.get_running_loop().create_task(connection.push(body))


class Store:
    """Seeded stand-in for the Snapgram database."""

    def __init__(self, host='127.0.0.1', port=8443, dc_id=2, accounts=None):
        self.accounts = accounts
        self.conversations = Conversations()
        self.live = LiveSessions()
        self.locations = LocationIndex()
        self.host = host
        self.port = port
        self.dc_id = dc_id
        self.self_user = {'id': 1, 'access_hash': 1, 'first_name': 'Snapgram'}
        self.peer = {'id': 2, 'access_hash': 2, 'first_name': 'Echo',
                     'last_name': 'Bot', 'username': 'echobot'}
        self.messages = [{'id': 1, 'peer': 2, 'text': 'Welcome to Snapgram.',
                          'date': 0}]

    def config(self, layer):
        now = int(time.time())
        values = dict(CONFIG_VALUES)
        values['date'] = now
        values['expires'] = now + 86400
        values['this_dc'] = self.dc_id
        values['webfile_dc_id'] = self.dc_id
        values['dc_options'] = [{'id': self.dc_id, 'ip_address': self.host,
                                 'port': self.port}]
        return tltypes.encode('config', values, layer)

    def state(self, layer):
        return tltypes.encode('updates.state', {
            'pts': len(self.messages), 'qts': 0, 'date': int(time.time()),
            'seq': 0, 'unread_count': 0}, layer)

    def users(self, query, layer, account=None):
        wanted = _input_user_ids(query)
        known = {u['id']: u for u in (self.self_user, self.peer)}
        if account is not None:
            known[account['id']] = account
        found = []
        if not wanted:
            found.append(account or self.self_user)
        for user_id in wanted:
            if user_id == 0:
                found.append(account or self.self_user)
            elif user_id in known and known[user_id] not in found:
                found.append(known[user_id])
        return tltypes.vector('user', found, layer)

    def conversations_dialogs(self, owner, layer):
        """Dialogs built from real conversations, newest first."""
        dialogs, messages, users = [], [], []
        for peer in self.conversations.peers(owner):
            last = self.conversations.last_message(owner, peer)
            if last is None:
                continue
            dialogs.append({'peer': {'user_id': peer}, 'top_message': last.id,
                            'read_inbox_max_id': last.id,
                            'read_outbox_max_id': last.id,
                            'unread_count': self.conversations.unread(owner, peer),
                            'unread_mentions_count': 0,
                            'unread_reactions_count': 0,
                            'unread_poll_votes_count': 0,
                            'notify_settings': {}})
            messages.append(last.to_tl(owner))
            account = self.accounts.by_number(peer) if self.accounts else None
            users.append(account.to_tl() if account else {'id': peer,
                                                          'first_name': 'Snapgram'})
        return dialogs, messages, users

    def dialogs(self, layer, account=None):
        messages = [{'id': m['id'], 'peer_id': {'user_id': m['peer']},
                     'date': m['date'], 'message': m['text']} for m in self.messages]
        top = max((m['id'] for m in self.messages), default=0)
        dialog = {'peer': {'user_id': self.peer['id']}, 'top_message': top,
                  'read_inbox_max_id': top, 'read_outbox_max_id': 0,
                  'unread_count': 0, 'unread_mentions_count': 0,
                  'unread_reactions_count': 0, 'unread_poll_votes_count': 0,
                  'notify_settings': {}}
        users = [self.self_user, self.peer]
        dialogs = [dialog]
        if account is not None:
            mine, my_messages, my_users = self.conversations_dialogs(account['id'], layer)
            dialogs = mine + dialogs
            messages = my_messages + messages
            users = my_users + [self.peer]
            if account not in users:
                users.insert(0, account)
        return tltypes.encode('messages.dialogs', {
            'dialogs': dialogs, 'messages': messages, 'chats': [],
            'users': users}, layer)


class Rpc:
    def __init__(self, store, layer=233):
        self.store = store
        self.layer = layer
        self.account = None

    def respond(self, body, req_msg_id):
        """body: a TL request (possibly wrapped); returns the rpc_result bytes."""
        query, layer = _unwrap(body, self.layer)
        try:
            result = self._dispatch(query, layer)
        except AccountsError as error:
            result = _rpc_error(error.code, error.message, layer)
        return tltypes.encode('rpc_result', {'req_msg_id': req_msg_id,
                                             'result': result}, layer), layer

    def _require_account(self):
        if self.account is None:
            raise AccountsError(401, 'AUTH_KEY_UNREGISTERED')
        return self.account

    def _contacts(self, layer):
        me = self._require_account()
        contacts, users = [], []
        if self.store.accounts is not None:
            for account in self.store.accounts.everyone():
                if account.number == me['id']:
                    continue
                contacts.append({'user_id': account.number, 'mutual': True})
                users.append(account.to_tl())
        return tltypes.encode('contacts.contacts', {
            'contacts': contacts, 'saved_count': len(contacts),
            'users': users}, layer)

    def _located(self, query, layer, exclude=None):
        """Sharing your position is what makes you findable: Telegram's own rule."""
        me = self._require_account()
        reader = Reader(query)
        reader.uint32()
        flags = reader.uint32()
        if reader.uint32() != INPUT_GEO_POINT:
            raise AccountsError(400, 'GEO_POINT_INVALID')
        # inputGeoPoint carries a flags word in some builds and not others, so
        # try both shapes rather than trusting a layer number.
        raw = reader.take(20)
        lat, lon = struct.unpack('<dd', raw[len(raw) - 16:])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            lat, lon = struct.unpack('<dd', raw[:16])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise AccountsError(400, 'GEO_POINT_INVALID')
        if flags & 1:
            reader.int32()  # self_expires, we expire positions on our own clock
        return self._located_payload(me, lat, lon, layer)

    def _located_payload(self, me, lat, lon, layer):
        self.store.locations.update(me['id'], lat, lon)

        peers, users = [], []
        for number, distance in self.store.locations.nearby(
                lat, lon, radius_m=500, exclude=[me['id']]):
            peers.append({'peer': {'user_id': number},
                          'expires': int(time.time()) + 300,
                          'distance': int(round(distance))})
            account = self.store.accounts.by_number(number) if self.store.accounts else None
            if account is not None:
                users.append(account.to_tl())
        update = tltypes.encode('updatePeerLocated', {'peers': peers}, layer)
        return tltypes.encode('updates', {
            'updates': [update], 'users': users, 'chats': [],
            'date': int(time.time()), 'seq': 0}, layer)

    def _peer(self, reader):
        me = self._require_account()
        ctor = reader.uint32()
        if ctor == INPUT_PEER_SELF:
            return me['id']
        if ctor in INPUT_PEER_USER:
            peer = reader.int64()
            reader.int64()  # access_hash
            return peer
        raise AccountsError(400, 'PEER_ID_INVALID')

    def _send_message(self, query, layer):
        me = self._require_account()
        reader = Reader(query)
        reader.uint32()
        flags = reader.uint32()
        peer = self._peer(reader)
        if flags & 1:
            _skip(reader)  # reply_to is a boxed object; we keep no threads yet
        text = reader.tl_bytes().decode('utf-8')
        message = self.store.conversations.send(me['id'], peer, text)
        if self.store.accounts is not None and self.store.accounts.by_number(peer) is None:
            raise AccountsError(400, 'PEER_ID_INVALID')
        update = tltypes.encode('updateNewMessage', {
            'message': message.to_tl(me['id']), 'pts': message.id,
            'pts_count': 1}, layer)
        users = [me]
        peer_account = self.store.accounts.by_number(peer) if self.store.accounts else None
        if peer_account is not None:
            users.append(peer_account.to_tl())
        body = tltypes.encode('updates', {
            'updates': [update], 'users': users, 'chats': [],
            'date': message.date, 'seq': 0}, layer)
        self.store.live.push_to(peer, body)
        return body

    def _nearby(self, query, layer):
        """Our own nearby call: same answer as getLocated, fixed layout."""
        me = self._require_account()
        reader = Reader(query)
        reader.uint32()
        reader.uint32()  # flags
        lat = reader.double()
        lon = reader.double()
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise AccountsError(400, 'GEO_POINT_INVALID')
        return self._located_payload(me, lat, lon, layer)

    def _send_snap(self, query, layer):
        """A Snap is our own method: Telegram's schema has nowhere to put a TTL."""
        me = self._require_account()
        reader = Reader(query)
        reader.uint32()
        reader.uint32()  # flags
        peer = self._peer(reader)
        ttl = reader.int32()
        text = reader.tl_bytes().decode('utf-8')
        if ttl <= 0:
            raise AccountsError(400, 'SNAP_TTL_INVALID')
        if self.store.accounts is not None and self.store.accounts.by_number(peer) is None:
            raise AccountsError(400, 'PEER_ID_INVALID')
        message = self.store.conversations.send(me['id'], peer, text, ttl=ttl)
        update = tltypes.encode('updateNewMessage', {
            'message': message.to_tl(me['id']), 'pts': message.id, 'pts_count': 1}, layer)
        body = tltypes.encode('updates', {
            'updates': [update], 'users': [me], 'chats': [],
            'date': message.date, 'seq': 0}, layer)
        self.store.live.push_to(peer, body)
        return body

    def _history(self, query, layer):
        me = self._require_account()
        reader = Reader(query)
        reader.uint32()
        peer = self._peer(reader)
        result = []
        for message in self.store.conversations.history(me['id'], peer, limit=50):
            result.append(message.to_tl(me['id']))
        users = [me]
        peer_account = self.store.accounts.by_number(peer) if self.store.accounts else None
        if peer_account is not None:
            users.append(peer_account.to_tl())
        return tltypes.encode('messages.messages', {
            'messages': result, 'topics': [], 'chats': [], 'users': users}, layer)

    def _read_history(self, query, layer):
        me = self._require_account()
        reader = Reader(query)
        reader.uint32()
        peer = self._peer(reader)
        count = self.store.conversations.mark_read(me['id'], peer)
        return tltypes.encode('messages.affectedMessages', {
            'pts': self.store.conversations.last_message(me['id'], peer).id
            if count else 0, 'pts_count': count}, layer)

    def _dispatch(self, query, layer):
        ctor = int.from_bytes(query[:4], 'little')
        if ctor == AUTH_SEND_CODE:
            identifier = _read_send_code(query)
            phone_code_hash = self.store.accounts.send_code(identifier)
            return tltypes.encode('auth.sentCode', {
                'type': {'length': 5}, 'phone_code_hash': phone_code_hash}, layer)
        if ctor == AUTH_SIGN_IN:
            identifier, phone_code_hash, code = _read_sign_in(query)
            account = self.store.accounts.sign_in(identifier, phone_code_hash, code)
            self.account = account.to_tl()
            return tltypes.encode('auth.authorization', {'user': self.account}, layer)
        if ctor == AUTH_LOG_OUT:
            self.account = None
            return tltypes.encode('auth.loggedOut', {}, layer)
        if ctor == GET_CONFIG:
            return self.store.config(layer)
        if ctor == UPDATES_GET_STATE:
            return self.store.state(layer)
        if ctor == MESSAGES_GET_DIALOGS:
            return self.store.dialogs(layer, self.account)
        if ctor == HELP_GET_NEAREST_DC:
            return tltypes.encode('help.nearestDc', {
                'country': 'SG', 'this_dc': self.store.dc_id,
                'nearest_dc': self.store.dc_id}, layer)
        if ctor == CONTACTS_GET_CONTACTS:
            return self._contacts(layer)
        if ctor == CONTACTS_GET_LOCATED:
            return self._located(query, layer, exclude=self)
        if ctor == MESSAGES_GET_PINNED_DIALOGS:
            return tltypes.encode('messages.peerDialogs', {
                'dialogs': [], 'messages': [], 'chats': [], 'users': [],
                'state': self.store.state(layer)}, layer)
        if ctor == MESSAGES_SEND_MESSAGE:
            return self._send_message(query, layer)
        if ctor == MESSAGES_GET_HISTORY:
            return self._history(query, layer)
        if ctor == MESSAGES_READ_HISTORY:
            return self._read_history(query, layer)
        if ctor == SNAPGRAM_SEND_SNAP:
            return self._send_snap(query, layer)
        if ctor == SNAPGRAM_NEARBY:
            return self._nearby(query, layer)
        if ctor == USERS_GET_USERS:
            return self.store.users(query, layer, self.account)
        if ctor == UPDATES_GET_DIFFERENCE:
            return tltypes.encode('updates.differenceEmpty', {
                'date': int(time.time()), 'seq': 0}, layer)
        return _rpc_error(500, 'SNAPGRAM_UNIMPLEMENTED_%08X' % ctor, layer)


def _read_send_code(query):
    # auth.sendCode#a677244f phone_number:string api_id:int api_hash:string settings
    # -- no flags field, and the settings object is irrelevant to us.
    reader = Reader(query)
    reader.uint32()
    return reader.tl_bytes().decode('utf-8')


def _read_sign_in(query):
    reader = Reader(query)
    reader.uint32()
    reader.uint32()  # flags
    identifier = reader.tl_bytes().decode('utf-8')
    phone_code_hash = reader.tl_bytes().decode('utf-8')
    code = reader.tl_bytes().decode('utf-8')
    return identifier, phone_code_hash, code


def _input_user_ids(query):
    """Reads users.getUsers' id vector; 0 stands for inputUserSelf."""
    reader = Reader(query)
    reader.uint32()
    reader.uint32()  # vector constructor
    count = reader.uint32()
    ids = []
    for _ in range(count):
        ctor = reader.uint32()
        if ctor == INPUT_USER_SELF:
            ids.append(0)
        elif ctor == INPUT_USER:
            ids.append(reader.int64())
            reader.int64()  # access_hash
        else:
            ids.append(None)
    return [i for i in ids if i is not None]


def _rpc_error(code, text, layer):
    return tltypes.encode('rpc_error', {'error_code': code, 'error_message': text}, layer)


def _unwrap(body, default_layer):
    """Strips invokeWithLayer/initConnection; returns (query bytes, layer)."""
    ctor = int.from_bytes(body[:4], 'little')
    if ctor == INVOKE_WITH_LAYER:
        # invokeWithLayer#da9b0d0d layer:int query:!X, wrapped around
        # initConnection around the real request.
        layer = int.from_bytes(body[4:8], 'little', signed=True)
        return _unwrap(body[8:], layer)
    if ctor == INIT_CONNECTION:
        return _strip_init_connection(body), default_layer
    return body, default_layer


def _strip_init_connection(body):
    """initConnection#c1cd5ea9 flags api_id, six strings, [proxy], [params], query."""
    reader = Reader(body)
    reader.uint32()
    flags = reader.uint32()
    reader.uint32()  # api_id
    for _ in range(6):
        reader.tl_bytes()
    if flags & 1:
        reader.uint32()  # inputClientProxy constructor
        reader.tl_bytes()  # host
        reader.uint32()  # port
    if flags & 2:
        reader.tl_bytes()  # params: JSONValue serialised as a string
    return reader.data[reader.pos:]
