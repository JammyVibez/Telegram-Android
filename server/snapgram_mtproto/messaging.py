"""Conversations, messages and Snaps.

A Snap is a message with a lifetime: it disappears from history once its TTL
passes, for the sender as well as the recipient. Expiry is evaluated on read, so
no timer thread is needed and a message can never be served after it is dead.

Everything lives in memory for now; the interface is what a store has to answer,
so swapping in SQLite later touches this file only.
"""

import time


class Message:
    __slots__ = ('id', 'peer', 'sender', 'text', 'date', 'ttl', 'read')

    def __init__(self, msg_id, peer, sender, text, date, ttl=None):
        self.id = msg_id
        self.peer = peer
        self.sender = sender
        self.text = text
        self.date = date
        self.ttl = ttl
        self.read = False

    @property
    def is_snap(self):
        return self.ttl is not None

    def expires_at(self):
        return None if self.ttl is None else self.date + self.ttl

    def is_alive(self, now):
        expires = self.expires_at()
        return expires is None or now < expires

    def to_tl(self, owner):
        values = {'id': self.id,
                  'peer_id': {'user_id': self.peer},
                  'date': self.date,
                  'message': self.text}
        if self.sender != self.peer:
            values['from_id'] = {'user_id': self.sender}
        if self.sender != owner:
            values['out'] = False
        else:
            values['out'] = True
        return values


class Conversations:
    """Message store keyed by pair of Snapgram Numbers."""

    def __init__(self, clock=time.time):
        self._clock = clock
        self._messages = {}
        self._next_id = 100

    @staticmethod
    def key(a, b):
        return (a, b) if a < b else (b, a)

    def send(self, sender, peer, text, ttl=None):
        now = int(self._clock())
        message = Message(self._next_id, peer, sender, text, now, ttl)
        self._next_id += 1
        self._messages.setdefault(self.key(sender, peer), []).append(message)
        return message

    def history(self, owner, peer, limit=50, before_id=0):
        """Newest first, expired Snaps dropped."""
        now = self._clock()
        alive = [m for m in self._messages.get(self.key(owner, peer), [])
                 if m.is_alive(now) and (not before_id or m.id < before_id)]
        return alive[-limit:][::-1]

    def last_message(self, owner, peer):
        history = self.history(owner, peer, limit=1)
        return history[0] if history else None

    def unread(self, owner, peer):
        now = self._clock()
        return sum(1 for m in self._messages.get(self.key(owner, peer), [])
                   if m.sender != owner and not m.read and m.is_alive(now))

    def mark_read(self, owner, peer):
        count = 0
        for message in self._messages.get(self.key(owner, peer), []):
            if message.sender != owner and not message.read:
                message.read = True
                count += 1
        return count

    def peers(self, owner):
        peers = set()
        for (a, b) in self._messages:
            if a == owner:
                peers.add(b)
            elif b == owner:
                peers.add(a)
        return sorted(peers)
