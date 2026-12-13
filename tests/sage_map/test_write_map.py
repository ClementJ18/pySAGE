"""`write_map`'s compressed container: the shape the engine's decompressor accepts."""

import io
import struct

from sage_map.map import Map, parse_map, write_map
from sage_utils.refpack import decompress

BODY = b"CkMp" + bytes(range(256)) * 4


def _map_writing(monkeypatch, body: bytes, *, ea_header: bytes | None) -> Map:
    m = Map()
    m.ea_compression_header = ea_header
    monkeypatch.setattr(m, "write", lambda context: body)
    return m


def test_compressed_map_always_carries_the_ear_header(monkeypatch):
    # A map that was never compressed (a new one, or one saved with compression switched on)
    # has no source header to copy; the engine still needs `EAR\0` + size, or its map cache
    # sees no `CkMp` table and throws while listing maps.
    data = write_map(_map_writing(monkeypatch, BODY, ea_header=None), compress=True)
    assert data[:4] == b"EAR\0"
    assert struct.unpack("<I", data[4:8])[0] == len(BODY)
    assert decompress(data[8:]) == BODY


def test_compressed_map_with_a_source_header_is_unchanged(monkeypatch):
    header = b"EAR\0" + struct.pack("<I", len(BODY))
    data = write_map(_map_writing(monkeypatch, BODY, ea_header=header), compress=True)
    assert data[:8] == header
    assert decompress(data[8:]) == BODY


def test_uncompressed_map_is_written_raw(monkeypatch):
    assert write_map(_map_writing(monkeypatch, BODY, ea_header=None), compress=False) == BODY


def test_parse_map_reads_the_header_it_writes(monkeypatch):
    data = write_map(_map_writing(monkeypatch, BODY, ea_header=None), compress=True)
    file = io.BytesIO(data)
    assert file.read(8)[:4] == b"EAR\0"
    file.seek(0)
    monkeypatch.setattr(Map, "parse", lambda self, context: None)
    m = parse_map(file)
    assert m.compressed and m.ea_compression_header == data[:8]
