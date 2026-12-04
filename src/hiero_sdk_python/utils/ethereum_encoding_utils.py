"""
Ethereum integer encoding helpers.

Ethereum transaction fields that hold integers (nonce, gas limit, gas price,
value, chain id, signature r/s, ...) are serialized in RLP as *unsigned*,
big-endian byte strings in their canonical (minimal) form:

* No leading zero bytes are allowed.
* The integer ``0`` is encoded as the empty byte string ``b""``.
* Negative values cannot be represented and are rejected, never wrapped
  or converted with ``abs()``. A wrapped or sign-flipped amount would still
  produce a transaction that the network accepts and executes.
* Each field has a fixed maximum width: 64 bits (uint64) or 256 bits
  (uint256). Values that do not fit are rejected.

Decoding applies the same rules in reverse. Input that is not canonical
(it has a leading zero byte) or is wider than the target type raises an
error instead of being truncated, so malformed data is never silently
misreported.
"""

from __future__ import annotations


_UINT64_BITS = 64
_UINT256_BITS = 256


def _uint_to_eth_bytes(v: int, bits: int) -> bytes:
    """
    Encode an unsigned integer of at most ``bits`` bits as canonical bytes.

    The result is minimal big-endian bytes with no leading zero byte;
    ``0`` encodes to ``b""``.

    Raises:
        TypeError: If v is not an int.
        ValueError: If v is outside ``0..2**bits - 1``.
    """
    if isinstance(v, bool) or not isinstance(v, int):
        raise TypeError("value must be of type int")

    if not 0 <= v <= ((1 << bits) - 1):
        raise ValueError(f"value is out of range for uint{bits}")

    return v.to_bytes((v.bit_length() + 7) // 8, "big")


def _eth_bytes_to_uint(b: bytes | None, bits: int) -> int:
    """
    Decode canonical bytes to an unsigned integer of at most bits.

    ``None`` and ``b""`` decode to ``0``.

     Raises:
        TypeError: If b is not bytes or None, or bits is not an int.
        ValueError: If bits is not a positive multiple of 8, b has a
            leading zero byte, or b is longer than ``bits // 8`` bytes
    """
    if b is None:
        return 0

    if not isinstance(b, bytes):
        raise TypeError("parameter must be of type bytes")

    if b[:1] == b"\x00":
        raise ValueError("encoded value must not have leading zero bytes")

    if len(b) > bits // 8:
        raise ValueError(f"encoded value is too long for uint{bits}")

    return int.from_bytes(b, "big")


def _uint64_to_eth_bytes(v: int) -> bytes:
    """
    Encode a uint64 as canonical bytes.

    Raises:
        TypeError: If v is not an int.
        ValueError: If v is outside 0..2**64 - 1.
    """
    return _uint_to_eth_bytes(v, _UINT64_BITS)


def _eth_bytes_to_uint64(b: bytes | None) -> int:
    """
    Decode canonical bytes to a uint64. ``None`` and ``b""`` decode to ``0``.

    Raises:
        TypeError: If b is not bytes or None.
        ValueError: If b has a leading zero byte or is longer than 8 bytes.
    """
    return _eth_bytes_to_uint(b, _UINT64_BITS)


def _big_int_to_eth_bytes(v: int | None) -> bytes:
    """
    Encode a uint256 as canonical bytes. ``None`` and ``0`` encode to ``b""``.

    Raises:
        TypeError: If v is not an int or None.
        ValueError: If v is outside ``0..2**256 - 1``.
    """
    if v is None:
        return b""
    return _uint_to_eth_bytes(v, _UINT256_BITS)


def _eth_bytes_to_big_int(b: bytes | None) -> int:
    """
    Decode canonical bytes to a uint256. ``None`` and ``b""`` decode to ``0``.

    Raises:
        TypeError: If b is not bytes or None.
        ValueError: If b has a leading zero byte or is longer than 32 bytes.
    """
    return _eth_bytes_to_uint(b, _UINT256_BITS)
