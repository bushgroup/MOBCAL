"""mobcal.io.block: the 76-byte record, its name, the settings it carries, and who owns which
block."""

import struct

import pytest

from mobcal.io.block import (
    BLOCKS_PER_SET,
    CHUNK_MARKER,
    GENERATOR_CODE,
    Block,
    BlockError,
    Chunk,
    all_chunk_names,
    all_names,
    block_name,
    block_of_claim,
    chunk_claim_name,
    chunk_name,
    chunk_of_claim,
    chunk_range,
    chunk_size,
    chunks_per_block,
    claim_name,
    expected_names,
    owned,
)
from mobcal.settings import DEFAULTS, Settings


def test_write_and_read_back(tmp_path):
    b = Block(2, 7, 13, 5013489, 0.12345678901234567, 9.87654321e-3, 1)
    p = b.write(tmp_path)
    assert p == tmp_path / "block-002-00127.dat" and p.stat().st_size == 76
    assert b.k == 127 and b.name == block_name(2, 127)  # velocity-major: (13 - 1) * 10 + 7
    assert Block.cycle_point(127) == (7, 13) and Block.cycle_point(1) == (1, 1)
    assert Block.cycle_point(400) == (10, 40)
    assert Block.read(p) == b and b.generator == "ranlux"  # the doubles survive to the bit
    assert Block.read(p).settings == DEFAULTS


def test_the_generator_is_the_fifth_integer(tmp_path):
    assert GENERATOR_CODE == {"ranlux": 1, "philox": 2}  # i5 in the program
    b = Block(1, 1, 1, 5013489, 1.0, 2.0, 0, "philox")
    data = b.write(tmp_path).read_bytes()
    assert struct.unpack("<6i", data[:24]) == (68, 1, 1, 1, 5013489, 2)
    assert Block.read(tmp_path / b.name) == b
    with pytest.raises(BlockError, match="generator 'rand'"):
        Block(1, 1, 1, 1, 1.0, 1.0, 0, "rand")
    (tmp_path / b.name).write_bytes(data[:20] + struct.pack("<i", 3) + data[24:])
    with pytest.raises(BlockError, match="generator code 3"):
        Block.read(tmp_path / b.name)


def test_the_settings_follow_the_generator(tmp_path):
    # imp itn inp inum inor as default integers, then the temperature as a REAL*8, exactly as
    # the program writes them after the generator; the block index follows the block's itn.
    s = Settings(298.15, 25, 3, 7, 200, 5)
    b = Block(1, 2, 4, 5013486, 1.0, 2.0, 0, "ranlux", s)
    assert b.k == (4 - 1) * 3 + 2 and b.name == "block-001-00011.dat"
    assert Block.cycle_point(11, cycles=3) == (2, 4)
    data = b.write(tmp_path).read_bytes()
    assert struct.unpack("<5i", data[24:44]) == (25, 3, 7, 200, 5)
    assert struct.unpack("<d", data[44:52]) == (298.15,)
    back = Block.read(tmp_path / b.name)
    assert back == b and back.settings == s
    # Settings a program would refuse are refused on the way in.
    bad = data[:24] + struct.pack("<5i", 25, 101, 7, 200, 5) + data[44:]
    (tmp_path / b.name).write_bytes(bad)
    with pytest.raises(BlockError, match="itn is 101"):
        Block.read(tmp_path / b.name)


def test_a_file_of_the_wrong_size_or_framing_is_refused(tmp_path):
    p = tmp_path / "block-001-00001.dat"
    p.write_bytes(b"\0" * 75)
    with pytest.raises(BlockError, match="75 bytes, not 76"):
        Block.read(p)
    good = Block(1, 1, 1, 1, 1.0, 1.0, 0).write(tmp_path).read_bytes()
    p.write_bytes(b"\7" + good[1:])
    with pytest.raises(BlockError, match="record markers"):
        Block.read(p)


def test_round_robin_shares():
    assert BLOCKS_PER_SET == 400
    assert [len(expected_names(1, 3, w)) for w in (1, 2, 3)] == [134, 133, 133]
    assert len(expected_names(2, 1, 1)) == 800
    assert expected_names(1, 3, 0) == []  # the combining run owns nothing
    assert owned(1, 3, 1) and owned(2, 3, 2) and owned(4, 3, 1) and not owned(1, 3, 2)
    names = expected_names(1, 400, 400)
    assert names == ["block-001-00400.dat"]
    # At other settings the share is of itn * inp blocks.
    assert [len(expected_names(1, 4, w, 21)) for w in (1, 2, 3, 4)] == [6, 5, 5, 5]
    assert expected_names(1, 21, 21, 21) == ["block-001-00021.dat"]


def test_the_claimed_dealings_names():
    # Under the claimed dealing no worker owes a fixed list: the run owes every block, once.
    every = all_names(2, 21)
    assert len(every) == 42 and every[0] == "block-001-00001.dat"
    assert every[-1] == "block-002-00021.dat"
    assert all_names(1) == expected_names(1, 1, 1)
    assert claim_name(1, 7) == "claim-001-00007"
    assert block_of_claim("claim-002-00400") == "block-002-00400.dat"
    assert [block_of_claim(claim_name(s, k)) for s in (1, 2) for k in range(1, 22)] == every


def test_a_chunk_file_round_trips_and_is_named_by_set_block_and_chunk(tmp_path):
    s = DEFAULTS.replace(itn=3, inp=7, imp=100)
    values = tuple((i / 10, i / 20) for i in range(10))
    c = Chunk(2, 3, 5, 5013489, 30, 4, values, 2, 7, "philox", s)
    assert (c.k, c.name, c.first) == (15, "chunk-002-00015-000004.dat", 91)
    p = c.write(tmp_path)
    # 76 bytes of header, 24 a trajectory, 16 of failures and count, as the program frames them
    assert p.stat().st_size == 76 + 24 * 10 + 16
    assert Chunk.read(p) == c
    assert chunk_name(2, 15, 4) == p.name and chunk_claim_name(2, 15, 4) == "claim-002-00015-000004"
    assert chunk_of_claim("claim-002-00015-000004") == p.name
    p.write_bytes(p.read_bytes()[:-24])
    with pytest.raises(BlockError, match="not a chunk file of 10 trajectories"):
        Chunk.read(p)


def test_the_chunks_of_a_block():
    assert [chunks_per_block(100, m) for m in (1, 25, 30, 99, 100, 250)] == [100, 4, 4, 2, 1, 1]
    assert [chunk_range(100, 30, j) for j in (1, 2, 3, 4)] == [(1, 30), (31, 60), (61, 90),
                                                               (91, 100)]
    assert chunk_range(100, 250, 1) == (1, 100)
    every = all_chunk_names(2, 21, 100, 30)
    assert len(every) == 2 * 21 * 4 and every[0] == "chunk-001-00001-000001.dat"
    assert every[-1] == "chunk-002-00021-000004.dat" and every == sorted(every)


def test_the_marker_holds_the_chunk_size(tmp_path):
    p = tmp_path / CHUNK_MARKER
    p.write_text("250\n", encoding="ascii")
    assert chunk_size(p) == 250
    for bad in ("", "many\n", "0\n"):
        p.write_text(bad, encoding="ascii")
        with pytest.raises(BlockError):
            chunk_size(p)
