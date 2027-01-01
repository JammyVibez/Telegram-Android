"""Encrypted session: framing, message containers and the first RPCs."""

import hashlib
import time

from . import crypto
from .tl import Reader, Writer

MSG_CONTAINER = 0x73f1f8dc
NEW_SESSION_CREATED = 0x9ec20908
RPC_ERROR = 0x2144ca19
PING = 0x7abe77ec
MSGS_ACK = 0x62d6b459
PONG = 0x347773c5
GET_FUTURE_SALTS = 0x0af018f1
DESTROY_SESSION = 0xe7512126

# Monotonic-ish message ids: MTProto wants 2^32 * unix_time, and the low bits
# must stay even for content-related messages.
_msg_counter = 0


def server_msg_id():
    """Server messages must carry an odd id; clients reject even ones."""
    return next_msg_id() | 1


def next_msg_id():
    global _msg_counter
    _msg_counter = (_msg_counter + 4) & 0xFFFFFFFF
    now = int(time.time())
    return ((now << 32) | _msg_counter) & 0x7FFFFFFFFFFFFFFF


class Session:
    """One authenticated connection: decrypt, dispatch, encrypt."""

    def __init__(self, auth_key, on_rpc):
        self.auth_key = auth_key
        self.auth_key_id = hashlib.sha1(auth_key).digest()[-8:]
        self.on_rpc = on_rpc
        self.salt = None
        self.session_id = None

    def decrypt(self, packet):
        if len(packet) < 24:
            raise ValueError('short encrypted packet')
        if packet[:8] != self.auth_key_id:
            raise ValueError('unknown auth_key_id')
        payload = crypto.decrypt_message(packet[24:], self.auth_key, packet[8:24])
        reader = Reader(payload)
        self.salt = reader.take(8)
        self.session_id = reader.take(8)
        message = {'msg_id': reader.int64(), 'seq_no': reader.int32()}
        length = reader.int32()
        message['body'] = reader.take(length)
        return message

    def encrypt(self, body, salt=None, seq_no=1):
        if self.session_id is None:
            raise ValueError('no session yet')
        plain = (Writer()
                 .raw(salt or self.salt)
                 .raw(self.session_id)
                 .int64(server_msg_id())
                 .int32(seq_no)
                 .int32(len(body))
                 .raw(body)
                 .build())
        plain += _padding(len(plain))
        return self.auth_key_id + crypto.msg_key(plain, self.auth_key, True) + \
            crypto.encrypt_message(plain, self.auth_key)

    def handle(self, packet):
        """Decrypts one packet and returns an encrypted reply, or b''."""
        message = self.decrypt(packet)
        body = message['body']
        if not body:
            return b''
        if int.from_bytes(body[:4], 'little') == MSG_CONTAINER:
            replies = self._container_replies(body)
        else:
            reply = self._dispatch(body, message['msg_id'])
            replies = [reply] if reply else []
        if not replies:
            return b''
        if len(replies) == 1:
            return self.encrypt(replies[0])
        return self.encrypt(_container(replies))

    def _container_replies(self, body):
        reader = Reader(body)
        reader.uint32()
        count = reader.int32()
        replies = []
        for _ in range(count):
            inner_msg_id = reader.int64()
            reader.int32()  # inner seq_no
            size = reader.int32()
            reply = self._dispatch(reader.take(size), inner_msg_id)
            if reply:
                replies.append(reply)
        return replies

    def _dispatch(self, body, msg_id):
        constructor = int.from_bytes(body[:4], 'little')
        if constructor == PING:
            reader = Reader(body)
            reader.int32()
            ping_id = reader.int64()
            return Writer().uint32(PONG).int64(ping_id).int64(msg_id).build()
        if constructor == GET_FUTURE_SALTS:
            return _future_salts()
        if constructor == DESTROY_SESSION:
            # Telegram acknowledges a session teardown with new_session_created.
            return Writer().uint32(NEW_SESSION_CREATED).build()
        if constructor == MSGS_ACK:
            return b''
        return self.on_rpc(body, msg_id)

    def rpc_error(self, code, text):
        return (Writer().uint32(RPC_ERROR).int32(code).tl_bytes(text.encode()).build())


def _container(replies):
    writer = Writer().uint32(MSG_CONTAINER).int32(len(replies))
    for reply in replies:
        writer.int64(server_msg_id()).int32(1).int32(len(reply)).raw(reply)
    return writer.build()


def _future_salts():
    now = int(time.time())
    writer = Writer().uint32(0xae500895).int64(now).int32(1)
    writer.int64(now + 1800).int32(0)
    return writer.build()


def _padding(size):
    """MTProto wants the body padded to a 16 byte multiple, at least 12 bytes."""
    remainder = size % 16
    padding = 16 - remainder if remainder else 16
    if padding < 12:
        padding += 16
    return bytes(padding)
