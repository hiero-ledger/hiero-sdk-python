from __future__ import annotations

import pytest

from hiero_sdk_python.utils.ethereum_encoding_utils import (
    _big_int_to_eth_bytes,
    _eth_bytes_to_big_int,
    _eth_bytes_to_uint64,
    _uint64_to_eth_bytes,
)


pytestmark = pytest.mark.unit


UINT64_MAX = 2**64 - 1
UINT256_MAX = 2**256 - 1


UINT64_VECTORS = [
    (0, ""),
    (1, "01"),
    (10, "0a"),
    (0x7F, "7f"),
    (0x80, "80"),
    (0xFF, "ff"),
    (0x100, "0100"),
    (0xFFF, "0fff"),
    (0xFFFF, "ffff"),
    (0xDEADBEEF, "deadbeef"),
    (UINT64_MAX, "ff" * 8),
]

BIG_INT_VECTORS = [
    *UINT64_VECTORS,
    (10**18, "0de0b6b3a7640000"),
    (2**64, "010000000000000000"),
    (10**30, "0c9f2c9cd04674edea40000000"),
    (2**128 - 1, "ff" * 16),
    (UINT256_MAX, "ff" * 32),
]


# _uint64_to_eth_bytes


@pytest.mark.parametrize(("value", "encoded_hex"), UINT64_VECTORS)
def test_uint64_encoding(value, encoded_hex):
    """Test uint64 encoding."""
    encoded_bytes = _uint64_to_eth_bytes(value)

    assert encoded_bytes is not None
    assert not encoded_bytes.startswith(b"\x00")
    assert encoded_bytes.hex() == encoded_hex


@pytest.mark.parametrize("value", [-1, -(2**63), UINT64_MAX + 1, UINT64_MAX + 2, 2**100])
def test_uint64_encoding_rejects_out_of_range_values(value):
    """Test that uint64 encoding rejects values outside the valid range."""
    with pytest.raises(ValueError, match="value is out of range for uint64"):
        _uint64_to_eth_bytes(value)


@pytest.mark.parametrize("value", ["1", b"1", True, 0.1, None, {}, []])
def test_uint64_encoding_rejects_invalid_type(value):
    """Test that uint64 encoding rejects invalid type."""
    with pytest.raises(TypeError, match="value must be of type int"):
        _uint64_to_eth_bytes(value)


# _eth_bytes_to_uint64


@pytest.mark.parametrize("value", [b"", None])
def test_eth_bytes_to_uint64_handle_none_and_empty(value):
    """Test bytes to uint64 decoding handles empty and None bytes."""
    decoded_value = _eth_bytes_to_uint64(value)
    assert decoded_value == 0


@pytest.mark.parametrize("value", [bytes.fromhex("01" + "00" * 8), bytes.fromhex("ff" * 9)])
def test_eth_bytes_to_uint64_rejects_input_longer_than_8_bytes(value):
    """Test uint64 decoding raises instead of truncating, so 0x01 00..00 is not read as 0."""
    with pytest.raises(ValueError, match="encoded value is too long for uint64"):
        _eth_bytes_to_uint64(value)


@pytest.mark.parametrize("value", ["1", 1, True, 0.1, {}, []])
def test_eth_bytes_to_uint64_rejects_invalid_type(value):
    """Test that bytes to uint64 decoding rejects invalid type."""
    with pytest.raises(TypeError, match="parameter must be of type bytes"):
        _eth_bytes_to_uint64(value)


@pytest.mark.parametrize("value", [b"\x00", b"\x00\x01", b"\x00" * 8])
def test_eth_bytes_to_uint64_rejects_leading_zeros(value):
    """Test that bytes to uint64 decoding rejects leading zeros."""
    with pytest.raises(ValueError, match="encoded value must not have leading zero bytes"):
        _eth_bytes_to_uint64(value)


@pytest.mark.parametrize("value", [0, 1, 10, 256, 0xFFF, 0xDEADBEEF, UINT64_MAX])
def test_uint64_encoding_roundtrip(value):
    """Test uint64 encoding roundtrip."""
    encoded_bytes = _uint64_to_eth_bytes(value)
    decoded_value = _eth_bytes_to_uint64(encoded_bytes)

    assert decoded_value == value


# _big_int_to_eth_bytes


@pytest.mark.parametrize(("value", "encoded_hex"), BIG_INT_VECTORS)
def test_big_int_encoding(value, encoded_hex):
    """Test big int encoding."""
    encoded_bytes = _big_int_to_eth_bytes(value)

    assert encoded_bytes is not None
    assert not encoded_bytes.startswith(b"\x00")
    assert encoded_bytes.hex() == encoded_hex


def test_big_int_encoding_handle_none():
    """Test big int encoding handles none."""
    encoded_bytes = _big_int_to_eth_bytes(None)
    assert encoded_bytes is not None
    assert not encoded_bytes.startswith(b"\x00")
    assert encoded_bytes.hex() == ""


@pytest.mark.parametrize("value", [-1, -10, -(10**30), UINT256_MAX + 1])
def test_big_int_encoding_rejects_out_of_range_values(value):
    """Test big int encoding rejects negatives (no abs()) and values above 2**256 - 1."""
    with pytest.raises(ValueError, match="value is out of range for uint256"):
        _big_int_to_eth_bytes(value)


@pytest.mark.parametrize("value", ["1", b"1", True, 0.1, {}, []])
def test_big_int_encoding_rejects_invalid_type(value):
    """Test that big int encoding rejects invalid type."""
    with pytest.raises(TypeError, match="value must be of type int"):
        _big_int_to_eth_bytes(value)


# _eth_bytes_to_big_int


@pytest.mark.parametrize("value", [b"", None])
def test_eth_bytes_to_big_int_handle_none_and_empty(value):
    """Test bytes to big int decoding handles empty and None bytes."""
    decoded_value = _eth_bytes_to_big_int(value)
    assert decoded_value == 0


@pytest.mark.parametrize("value", ["1", 1, True, 0.1, {}, []])
def test_eth_bytes_to_big_int_rejects_invalid_type(value):
    """Test that bytes to big int decoding rejects invalid type."""
    with pytest.raises(TypeError, match="parameter must be of type bytes"):
        _eth_bytes_to_big_int(value)


@pytest.mark.parametrize("value", [b"\x00", b"\x00\x01", b"\x00\x80", b"\x00\x00\x01"])
def test_eth_bytes_to_big_int_rejects_leading_zeros(value):
    """Test that bytes to big int decoding rejects leading zeros."""
    with pytest.raises(ValueError, match="encoded value must not have leading zero bytes"):
        _eth_bytes_to_big_int(value)


def test_eth_bytes_to_big_int_rejects_input_longer_than_32_bytes():
    """Test big int decoding rejects input wider than 32 bytes."""
    with pytest.raises(ValueError, match="encoded value is too long for uint256"):
        _eth_bytes_to_big_int(bytes.fromhex("01" + "00" * 32))


@pytest.mark.parametrize(
    "value", [0, 1, 10, 128, 0xDEADBEEF, 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF, 1000000000000000000, UINT256_MAX]
)
def test_big_int_roundtrip(value):
    """Test big int encoding roundtrip."""
    encoded_bytes = _big_int_to_eth_bytes(value)
    decoded_value = _eth_bytes_to_big_int(encoded_bytes)

    assert decoded_value == value
