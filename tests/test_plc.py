import struct

from insect_frass_vision.plc import PlcPoint, S7BlockWriter, S7CoordinateWriter
from insect_frass_vision.infer import PointWindow


def test_plc_point_binary_layout():
    payload = S7CoordinateWriter.encode(PlcPoint(12.5, -3.25, 0.9, 42))
    assert len(payload) == 17
    x, y, confidence, sequence, valid = struct.unpack(">fffIB", payload)
    assert x == 12.5
    assert y == -3.25
    assert abs(confidence - 0.9) < 1e-6
    assert sequence == 42
    assert valid == 1


def test_plc_default_data_block_is_db11():
    writer = S7CoordinateWriter("192.0.2.1")
    assert writer.db_number == 11


def test_point_window_averages_valid_detections():
    window = PointWindow(started_at=10.0)
    window.add({"center_px": [10.0, 20.0], "confidence": 0.8})
    window.add(None)
    window.add({"center_px": [14.0, 24.0], "confidence": 0.6})

    assert not window.ready(10.4, 0.5)
    assert window.ready(10.5, 0.5)
    assert window.take(10.5) == (12.0, 22.0, 0.7, 2)
    assert window.samples == []


class FakeClient:
    def __init__(self, control: int):
        self.control = control

    def get_connected(self):
        return True

    def db_read(self, db_number, start, size):
        return bytes((self.control,))

    def db_write(self, db_number, start, data):
        self.control = data[0]


def test_plc_done_and_valid_bits_are_independent():
    writer = S7CoordinateWriter("127.0.0.1")
    writer._client = FakeClient(control=0b10)

    assert writer.read_done() is True
    assert writer.set_point_valid(True)
    assert writer._client.control == 0b11
    assert writer.set_point_valid(False)
    assert writer._client.control == 0b10


def test_plc_block_binary_layout():
    payload = S7BlockWriter.encode_block([(1.5, 2.5), (3.5, 4.5)], sequence=7)
    assert len(payload) == 264
    assert payload[:8] == struct.pack(">iHBB", 7, 2, 1, 0)
    assert payload[8:24] == struct.pack(">ffff", 1.5, 2.5, 3.5, 4.5)
