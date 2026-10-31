from __future__ import annotations

import struct
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class PlcPoint:
    x: float
    y: float
    confidence: float
    sequence: int
    valid: bool = True


class S7CoordinateWriter:
    """Write one vision point to a Siemens S7 data block.

    Layout (17 bytes): REAL X, REAL Y, REAL confidence, DINT sequence,
    followed by valid in bit 0 of byte 16. Siemens values are big-endian.
    """

    SIZE = 17
    CONTROL_OFFSET = 16
    POINT_VALID_MASK = 0x01
    POINT_DONE_MASK = 0x02

    def __init__(self, ip: str, db_number: int = 11, rack: int = 0, slot: int = 1,
                 start: int = 0, reconnect_seconds: float = 2.0):
        self.ip = ip
        self.db_number = db_number
        self.rack = rack
        self.slot = slot
        self.start = start
        self.reconnect_seconds = reconnect_seconds
        self._client = None
        self._last_attempt = 0.0

    @staticmethod
    def encode(point: PlcPoint) -> bytes:
        return struct.pack(">fffIB", point.x, point.y, point.confidence,
                           point.sequence & 0xFFFFFFFF, int(point.valid))

    @property
    def connected(self) -> bool:
        return bool(self._client is not None and self._client.get_connected())

    def connect(self) -> bool:
        now = time.monotonic()
        if self.connected:
            return True
        if now - self._last_attempt < self.reconnect_seconds:
            return False
        self._last_attempt = now
        try:
            import snap7
            self._client = snap7.client.Client()
            self._client.connect(self.ip, self.rack, self.slot)
            return self.connected
        except Exception as exc:
            print(f"PLC connection failed ({self.ip}): {exc}")
            self.close()
            return False

    def write(self, point: PlcPoint) -> bool:
        if not self.connect():
            return False
        try:
            self._client.db_write(self.db_number, self.start, self.encode(point))
            return True
        except Exception as exc:
            print(f"PLC write failed: {exc}")
            self.close()
            return False

    def read_done(self) -> bool | None:
        """Read DBX(start+16).1. None means the PLC could not be read."""
        if not self.connect():
            return None
        try:
            value = self._client.db_read(
                self.db_number, self.start + self.CONTROL_OFFSET, 1)[0]
            return bool(value & self.POINT_DONE_MASK)
        except Exception as exc:
            print(f"PLC read failed: {exc}")
            self.close()
            return None

    def set_point_valid(self, valid: bool) -> bool:
        """Change DBX(start+16).0 while preserving PLC-owned PointDone."""
        if not self.connect():
            return False
        try:
            address = self.start + self.CONTROL_OFFSET
            control = self._client.db_read(self.db_number, address, 1)[0]
            if valid:
                control |= self.POINT_VALID_MASK
            else:
                control &= ~self.POINT_VALID_MASK
            self._client.db_write(self.db_number, address, bytes((control,)))
            return True
        except Exception as exc:
            print(f"PLC control write failed: {exc}")
            self.close()
            return False

    def close(self) -> None:
        if self._client is not None:
            try:
                self._client.disconnect()
            except Exception:
                pass
            self._client = None


class S7BlockWriter(S7CoordinateWriter):
    """Write one fixed-capacity suction block to an S7 data block.

    Layout: DINT sequence, INT point_count, block_valid at byte 6 bit 0,
    block_done at byte 6 bit 1, one reserved byte, then 32 pairs of REAL X/Y.
    """

    MAX_POINTS = 32
    CONTROL_OFFSET = 6
    POINT_VALID_MASK = 0x01
    POINT_DONE_MASK = 0x02
    POINTS_OFFSET = 8
    SIZE = POINTS_OFFSET + MAX_POINTS * 8

    @classmethod
    def encode_block(cls, points: list[tuple[float, float]], sequence: int) -> bytes:
        if not points:
            raise ValueError("a suction block must contain at least one point")
        if len(points) > cls.MAX_POINTS:
            raise ValueError(f"a suction block supports at most {cls.MAX_POINTS} points")
        payload = bytearray(cls.SIZE)
        struct.pack_into(">iHBB", payload, 0, int(sequence), len(points), 1, 0)
        for index, (x, y) in enumerate(points):
            struct.pack_into(">ff", payload, cls.POINTS_OFFSET + index * 8,
                             float(x), float(y))
        return bytes(payload)

    def write_block(self, points: list[tuple[float, float]], sequence: int) -> bool:
        if not self.connect():
            return False
        try:
            self._client.db_write(self.db_number, self.start,
                                  self.encode_block(points, sequence))
            return True
        except Exception as exc:
            print(f"PLC block write failed: {exc}")
            self.close()
            return False
