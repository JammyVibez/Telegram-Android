"""Minimal TL serialization for the objects the handshake needs."""

import struct


class Writer:
    def __init__(self):
        self.buf = bytearray()

    def int32(self, value):
        self.buf += struct.pack('<i', value)
        return self

    def uint32(self, value):
        self.buf += struct.pack('<I', value)
        return self

    def int64(self, value):
        self.buf += struct.pack('<q', value)
        return self

    def raw(self, data):
        self.buf += data
        return self

    def tl_bytes(self, data):
        size = len(data)
        if size <= 253:
            self.buf += bytes([size])
            header = 1
        else:
            self.buf += bytes([254]) + size.to_bytes(3, 'little')
            header = 4
        self.buf += data
        self.buf += bytes((4 - (size + header) % 4) % 4)
        return self

    def vector_long(self, values):
        self.buf += b'\x15\xc4\xb5\x1c'
        self.int32(len(values))
        for value in values:
            self.int64(value)
        return self

    def build(self):
        return bytes(self.buf)


class Reader:
    def __init__(self, data):
        self.data = data
        self.pos = 0

    def take(self, size):
        end = self.pos + size
        if end > len(self.data):
            raise ValueError('truncated tl payload')
        chunk = self.data[self.pos:end]
        self.pos = end
        return chunk

    def int32(self):
        return struct.unpack('<i', self.take(4))[0]

    def uint32(self):
        return struct.unpack('<I', self.take(4))[0]

    def int64(self):
        return struct.unpack('<q', self.take(8))[0]

    def double(self):
        return struct.unpack('<d', self.take(8))[0]

    def tl_bytes(self):
        size = self.take(1)[0]
        header = 1
        if size == 254:
            size = int.from_bytes(self.take(3), 'little')
            header = 4
        elif size == 255:
            size = int.from_bytes(self.take(3), 'little')
            header = 4
        data = self.take(size)
        self.take((4 - (size + header) % 4) % 4)
        return data

    def vector_long(self):
        self.uint32()  # 0x1cb5c415
        return [self.int64() for _ in range(self.int32())]
