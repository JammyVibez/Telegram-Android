"""Snapgram accounts: an email in, a Snapgram Number out.

Telegram clients log in with `auth.sendCode` and `auth.signIn`, and the stock UI
only shows those two screens. Snapgram takes an email where Telegram takes a
phone number, mails a code, and mints the account on first successful sign-in.

Codes are generated here and delivered by whatever transport is configured; the
store keeps the last code per identifier so tests (and development) can read it.
"""

import random
import secrets

MAX_CODE_ATTEMPTS = 5


class Account:
    __slots__ = ('number', 'identifier', 'first_name', 'access_hash')

    def __init__(self, number, identifier, first_name, access_hash):
        self.number = number
        self.identifier = identifier
        self.first_name = first_name
        self.access_hash = access_hash

    def to_tl(self):
        return {'id': self.number, 'access_hash': self.access_hash,
                'first_name': self.first_name}


class PendingCode:
    __slots__ = ('phone_code_hash', 'code', 'attempts')

    def __init__(self, phone_code_hash, code):
        self.phone_code_hash = phone_code_hash
        self.code = code
        self.attempts = 0


class AccountsError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


class Accounts:
    """In-memory account store with Snapgram Number allocation."""

    FIRST_NUMBER = 100000

    def __init__(self, deliver_code=None):
        self._by_identifier = {}
        self._pending = {}
        self._next_number = self.FIRST_NUMBER
        self._deliver = deliver_code or (lambda identifier, code: None)

    def send_code(self, identifier):
        identifier = identifier.strip().lower()
        code = '%05d' % random.SystemRandom().randrange(100000)
        pending = PendingCode(secrets.token_hex(16), code)
        self._pending[identifier] = pending
        self._deliver(identifier, code)
        return pending.phone_code_hash

    def sign_in(self, identifier, phone_code_hash, code):
        identifier = identifier.strip().lower()
        pending = self._pending.get(identifier)
        if pending is None or pending.phone_code_hash != phone_code_hash:
            raise AccountsError(400, 'PHONE_CODE_EXPIRED')
        pending.attempts += 1
        if pending.attempts > MAX_CODE_ATTEMPTS:
            raise AccountsError(400, 'PHONE_CODE_EXPIRED')
        if code != pending.code:
            raise AccountsError(400, 'PHONE_CODE_INVALID')

        del self._pending[identifier]
        account = self._by_identifier.get(identifier)
        if account is None:
            account = Account(number=self._allocate_number(),
                              identifier=identifier,
                              first_name=_display_name(identifier),
                              access_hash=secrets.randbits(63))
            self._by_identifier[identifier] = account
        return account

    def last_code(self, identifier):
        pending = self._pending.get((identifier or '').strip().lower())
        return None if pending is None else pending.code

    def find(self, identifier):
        return self._by_identifier.get((identifier or '').strip().lower())

    def by_number(self, number):
        for account in self._by_identifier.values():
            if account.number == number:
                return account
        return None

    def everyone(self):
        return sorted(self._by_identifier.values(), key=lambda a: a.number)

    def _allocate_number(self):
        number = self._next_number
        self._next_number += 1
        return number


def _display_name(identifier):
    local = identifier.split('@')[0]
    return (local[:1].upper() + local[1:]) or 'Snapgram'
