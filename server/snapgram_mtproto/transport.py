"""TCP transports the Telegram clients speak: abridged, intermediate and full."""

import struct
from zlib import crc32

ABRIDGED_MAGIC = 0xef


class FullTransport:
    """length(4) + seq(4) + body + crc32(4). No magic; used by Telethon and desktop."""

    def __init__(self, pending=b''):
        self.seq = 0
        self.pending = pending

    async def read(self, reader):
        header = self.pending + await reader.readexactly(8 - len(self.pending))
        self.pending = b''
        length, _seq = struct.unpack('<ii', header)
        if length < 8:
            raise ValueError('bad full packet length %d' % length)
        rest = await reader.readexactly(length - 8)
        body, checksum = rest[:-4], struct.unpack('<I', rest[-4:])[0]
        if crc32(header + body) != checksum:
            raise ValueError('bad packet checksum')
        return body

    def write(self, data):
        self.seq += 1
        header = struct.pack('<ii', len(data) + 12, self.seq)
        payload = header + data
        return payload + struct.pack('<I', crc32(payload))


class AbridgedTransport:
    """Android's default: 0xef magic, then a word count."""

    async def read(self, reader):
        first = (await reader.readexactly(1))[0]
        if first < 0x7f:
            words = first
        else:
            words = int.from_bytes(await reader.readexactly(3), 'little')
        return await reader.readexactly(words * 4)

    def write(self, data):
        if len(data) % 4:
            raise ValueError('abridged transport needs whole words')
        words = len(data) // 4
        if words < 0x7f:
            return bytes([words]) + data
        return b'\x7f' + words.to_bytes(3, 'little') + data


class IntermediateTransport:
    """4 byte length prefix, no sequence number."""

    def __init__(self):
        self.pending = b''

    async def read(self, reader):
        length = struct.unpack('<i', await reader.readexactly(4))[0]
        return await reader.readexactly(length)

    def write(self, data):
        return struct.pack('<i', len(data)) + data


async def negotiate(reader):
    """Picks the transport from the first bytes the client sends."""
    first = await reader.readexactly(1)
    if first[0] == ABRIDGED_MAGIC:
        return AbridgedTransport()
    if first[0] in (0xee, 0xdd):
        magic = first + await reader.readexactly(3)
        if magic in (b'\xee\xee\xee\xee', b'\xdd\xdd\xdd\xdd'):
            return IntermediateTransport()
        raise ValueError('unknown transport magic %r' % magic)
    # Full transport: those four bytes are the packet length, already consumed.
    return FullTransport(pending=first + await reader.readexactly(3))
