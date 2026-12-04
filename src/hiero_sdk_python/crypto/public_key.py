"""This module handles Public key operations."""

from __future__ import annotations

import warnings
from typing import TYPE_CHECKING

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import (
    ec,
    ed25519,
    utils as asym_utils,
)

from hiero_sdk_python.contract.contract_id import ContractId
from hiero_sdk_python.crypto.evm_address import EvmAddress
from hiero_sdk_python.crypto.key import Key
from hiero_sdk_python.hapi.services import basic_types_pb2
from hiero_sdk_python.utils.crypto_utils import keccak256


if TYPE_CHECKING:
    from hiero_sdk_python.transaction.transaction import Transaction


def _warn_ed25519_ambiguity(caller_name: str) -> None:
    warnings.warn(
        f"{caller_name}: cannot distinguish Ed25519 private seeds from public keys. "
        "If using Ed25519, ensure you truly have a public key.",
        UserWarning,
        stacklevel=3,
    )


class PublicKey(Key):
    """
    Represents a public key.
    Supports multiple key formats: raw bytes, DER-encoded keys,
    hex strings, and a protobuf (“proto”) representation.

    """

    def __init__(self, public_key: ec.EllipticCurvePublicKey | ed25519.Ed25519PublicKey) -> None:
        """Initializes a PublicKey from a cryptography PublicKey object."""
        self._public_key: ec.EllipticCurvePublicKey | ed25519.Ed25519PublicKey = public_key

    #
    # ---------------------------------
    # Type-specific (Ed25519, ECDSA secp256k1, DER) from bytes loaders.
    # Designed to help the user correctly manage key types.
    # These are functionaly identical to the catch-all from_bytes method below.
    # ---------------------------------
    #

    @classmethod
    def from_bytes(cls, pub: bytes) -> PublicKey:
        """Catch-all method to load public keys from bytes (Ed25519, ECDSA, or DER)."""
        _warn_ed25519_ambiguity("PublicKey.from_bytes")

        # 1) 32-byte raw ⇒ Ed25519
        if len(pub) == 32:
            return cls._from_bytes_ed25519(pub)

        # 2) 33/65 bytes ⇒ ECDSA (secp256k1)
        if len(pub) in (33, 65):
            return cls.from_bytes_ecdsa(pub)

        # 3) Otherwise ⇒ DER, but wrap any failure
        try:
            return cls.from_der(pub)
        except ValueError as exc:
            raise ValueError("Failed to load public key") from exc

    @classmethod
    def from_bytes_ed25519(cls, pub: bytes) -> PublicKey:
        """
        Load an Ed25519 public key from public raw bytes.

        Args:
            pub (bytes): 32-byte raw Ed25519 public key point.

        Returns:
            PublicKey: A new instance wrapping the validated public key.

        Raises:
            ValueError: If `pub` is not exactly 32 bytes or fails point validation.
        """
        _warn_ed25519_ambiguity("PublicKey.from_bytes_ed25519")

        return cls._from_bytes_ed25519(pub)

    @classmethod
    def _from_bytes_ed25519(cls, pub: bytes) -> PublicKey:
        """
        Load an Ed25519 public key from public raw bytes.

        Args:
            pub (bytes): 32-byte raw Ed25519 public key point.

        Returns:
            PublicKey: A new instance wrapping the validated public key.

        Raises:
            ValueError: If `pub` is not exactly 32 bytes or fails point validation.
        """
        # 1) Enforce exact length for raw Ed25519 keys which are 32 bytes.
        if len(pub) != 32:
            raise ValueError(f"Ed25519 public key must be 32 bytes, got {len(pub)}.")

        # 2) Delegate to ed25519 cryptography library for curve-point validation
        try:
            ed_pub = ed25519.Ed25519PublicKey.from_public_bytes(pub)
        except Exception as e:
            # Error raised if bytes do not form a valid Ed25519 public point
            raise ValueError(f"Invalid Ed25519 public key bytes: {e}") from e
        # 3) Return the validated public key
        return cls(ed_pub)

    @classmethod
    def from_bytes_ecdsa(cls, pub: bytes) -> PublicKey:
        """
        Load a secp256k1 ECDSA public key from raw bytes.

        This method accepts only properly encoded public-key points:
          - Compressed: 33 bytes, prefix 0x02 or 0x03.
          - Uncompressed: 65 bytes, prefix 0x04.

        Note:
          - ECDSA private keys are 32-byte scalars and will be rejected.

        Args:
            pub (bytes): Raw public-key point in compressed or uncompressed form.

        Returns:
            PublicKey: Wrapped ECDSA (secp256k1) public key.

        Raises:
            ValueError: If length is not 33 or 65 bytes, or if point validation fails.
        """
        # 1) Enforce valid public bytes point lengths
        # (does not allow private-key scalars which are 32 bytes)
        if len(pub) not in (33, 65):
            raise ValueError(f"ECDSA (secp256k1) public key must be 33 or 65 bytes, got {len(pub)}.")

        # 2) Delegate to cryptography ec library for point decoding and validation
        try:
            ec_pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256K1(), pub)
        except Exception as e:
            # Raised if bytes do not correspond to a valid curve point
            raise ValueError(f"Invalid ECDSA public key bytes: {e}") from e

        # 3) Wrap and return
        return cls(ec_pub)

    @classmethod
    def from_der(cls, der_bytes: bytes) -> PublicKey:
        """
        Load a public key from DER-encoded SubjectPublicKeyInfo.

        This method automatically detects Ed25519 vs. secp256k1 ECDSA
        based on the OID found in the DER bytes. It strictly expects
        a DER-encoded **public** key (SubjectPublicKeyInfo).

        The `cryptography` library's `load_der_public_key` function
        rejects DER-encoded private keys, as their structure differs.

        *Warning* a ed25519 private key incorrectly passed as a public key
        and became DER-encoded will still be processed as a public key.

        Args:
            der_bytes (bytes): DER-encoded SubjectPublicKeyInfo.

        Returns:
            PublicKey: A wrapped key of the detected algorithm
            (Ed25519 or secp256k1 ECDSA).

        Raises:
            ValueError: If the DER bytes cannot be parsed as a public
            key, or if the curve/algorithm is unsupported. This
            includes cases where a private key is passed instead of a
            public key.
        """
        try:
            maybe_pub = serialization.load_der_public_key(der_bytes)
        except Exception as e:
            raise ValueError(f"Could not parse DER public key: {e}") from e

        # If its Ed25519, delegate to cryptography Ed25519 library for point decoding and validation
        # *Watch out!* Incorrectly passed private Ed25519 keys into DER will be treated as public.
        if isinstance(maybe_pub, ed25519.Ed25519PublicKey):
            return cls(maybe_pub)
        # If its ECDSA, delegate to cryptography ec library for point decoding and validation
        if isinstance(maybe_pub, ec.EllipticCurvePublicKey):
            if not isinstance(maybe_pub.curve, ec.SECP256K1):
                raise ValueError("Unsupported ECDSA curve (only secp256k1 allowed)")
            return cls(maybe_pub)

        raise ValueError("Unsupported public key type in DER (not Ed25519 or secp256k1 ECDSA)")

    #
    # -----------------------------------
    # Type-specific (Ed25519, ECDSA secp256k1, DER) hex loaders.
    # The benefit is greater user clarity to enable correct key handling.
    # -----------------------------------
    #

    @classmethod
    def from_string_ed25519(cls, hex_str: str) -> PublicKey:
        """Interpret the given string as a hex-encoded 32-byte Ed25519 public key."""
        _warn_ed25519_ambiguity("PublicKey.from_string_ed25519")

        # Sanitizing: The "0x" prefix denotes that a string represents a hex number.
        # Note: "0x" is not part of the binary or numeric value of the hex string.

        hex_str = hex_str.removeprefix("0x")
        # Python's .fromhex will throw if the hex string is malformed
        try:
            pub = bytes.fromhex(hex_str)
        except ValueError as exc:
            raise ValueError(f"Invalid hex string for Ed25519 public key: {hex_str!r}") from exc
        # 3) Delegate to the byte-level loader
        return cls._from_bytes_ed25519(pub)

    @classmethod
    def from_string_ecdsa(cls, hex_str: str) -> PublicKey:
        """
        Interpret the given string as a hex-encoded compressed/uncompressed
        ECDSA pubkey (33/65 bytes).

        Sanitizing. The "0x" prefix is used to denote that a string -
        represents a hexadecimal number.
        The "0x" itself isn't part of the binary or numerical
        value represented by the hexadecimal string
        """
        hex_str = hex_str.removeprefix("0x")
        try:
            # Python's .fromhex will throw if the hex string is malformed
            pub = bytes.fromhex(hex_str)
        except ValueError as exc:
            raise ValueError(f"Invalid hex string for ECDSA public key: {hex_str}") from exc
        return cls.from_bytes_ecdsa(pub)

    @classmethod
    def from_string_der(cls, hex_str: str) -> PublicKey:
        """Interpret the given string as hex-encoded DER bytes containing a public key."""
        # Sanitizing. The "0x" prefix is used to denote that a string
        # represents a hexadecimal number.
        # The "0x" itself isn't part of the binary or
        # numerical value represented by the hexadecimal string
        hex_str = hex_str.removeprefix("0x")
        try:
            # Python's .fromhex will throw if the hex string is malformed
            der_bytes = bytes.fromhex(hex_str)
        except ValueError as exc:
            raise ValueError(f"Invalid hex string for DER public key: {hex_str}") from exc
        return cls.from_der(der_bytes)

    #
    # -----------------------------------
    # Catch-all (Ed25519, ECDSA secp256k1, DER) hex loaders.
    # Used for convenience assuming correct key handling.
    # -----------------------------------
    #

    @classmethod
    def from_string(cls, hex_str: str) -> PublicKey:
        """
        Load a *public* key from a hex-encoded string. Catch-all method supporting:

          - Ed25519 raw (32 bytes → 64 hex chars)
          - secp256k1 ECDSA compressed (33 bytes → 66 hex chars)
          - secp256k1 ECDSA uncompressed (65 bytes → 130 hex chars)
          - DER-encoded SPKI (variable length)

        *Warning*: Raw Ed25519 private seeds are also 32 bytes and will be
        treated as valid public keys here.
        """
        _warn_ed25519_ambiguity("PublicKey.from_string")

        # 1) Remove the unecessary prefix and decode the hex
        hex_str = hex_str.removeprefix("0x")
        try:
            data = bytes.fromhex(hex_str)
        except ValueError as exc:
            raise ValueError(f"Invalid hex-encoded public key string: {hex_str!r}") from exc

        # 2) dispatch as ed25519 or ecdsa based on length
        n = len(data)
        if n == 32:
            # raw Ed25519
            # Warning! Incorrectly passed private ed25519 keys will be passed as public
            return cls._from_bytes_ed25519(data)
        if n in (33, 65):
            # raw secp256k1
            return cls.from_bytes_ecdsa(data)

        # 3) fallback: DER-encoded
        try:
            return cls.from_der(data)
        except ValueError as e:
            raise ValueError(f"Couldn’t parse DER public key: {e}") from e

    #
    # ---------------------------------
    # From proto
    # ---------------------------------
    #

    @classmethod
    def _from_proto(cls, proto: basic_types_pb2.Key) -> PublicKey:
        """Load a public key from a protobuf Key message."""
        if proto.ed25519:
            return cls._from_bytes_ed25519(proto.ed25519)
        if proto.ECDSA_secp256k1:
            return cls.from_bytes_ecdsa(proto.ECDSA_secp256k1)
        if proto.contractID.ByteSize() > 0:
            return ContractId._from_proto(proto.contractID)
        raise ValueError("Unsupported public key type in protobuf")

    #
    # ---------------------------------
    # To proto
    # ---------------------------------
    #

    def _to_proto(self) -> Key:
        """
        Returns the protobuf representation of the public key (key type is known).
        For Ed25519, uses the 'ed25519' field.
        For ECDSA, uses 'ECDSASecp256k1'.
        For DER, decode type first using from_der or from_bytes.

        Returns:
            Key: The protobuf Key message.
        """
        # get the raw public-key bytes (32/33/65 bytes depending on type)
        pub_bytes = self.to_bytes_raw()

        if self.is_ed25519():
            return basic_types_pb2.Key(ed25519=pub_bytes)
        return basic_types_pb2.Key(ECDSA_secp256k1=pub_bytes)

    def to_proto_key(self) -> basic_types_pb2.Key:
        """
        Convert the instance of PublicKey to the protobuf object of Key.

        Returns:
            basic_types_pb2.Key: The protobuf object of Key.
        """
        return self._to_proto()

    #
    # ---------------------------------
    # Utilities
    # ---------------------------------
    #

    def is_ed25519(self) -> bool:
        """Checks if this key (private or public) is Ed25519."""
        return isinstance(self._public_key, ed25519.Ed25519PublicKey)

    def is_ecdsa(self) -> bool:
        """Checks if this public key is ECDSA (secp256k1)."""
        return isinstance(self._public_key, ec.EllipticCurvePublicKey)

    #
    # ---------------------------------
    # Type-specific (Ed25519, ECDSA secp256k1) to raw bytes or DER.
    # ---------------------------------
    #

    def to_bytes_raw(self) -> bytes:
        """
        Catch-all for convenience.
        Serialize this PublicKey into its raw, algorithm-specific byte form.

        Ed25519 keys
        --------------
        - Always returns **32 bytes**.
        - These 32 bytes are the raw public-key point with no prefix or metadata.

        ECDSA (secp256k1) keys
        ------------------------
        - Returns the **compressed SEC1** form (33 bytes):
            1. A 1-byte prefix (0x02 or 0x03) indicating the parity of the Y coordinate
            2. A 32-byte big-endian X coordinate

        Returns:
            bytes:
            - If `is_ed25519() == True`, a 32-byte Ed25519 point.
            - Otherwise, a 33-byte compressed secp256k1 point.
        """
        if self.is_ed25519():
            return self.to_bytes_ed25519()
        # ECDSA
        return self.to_bytes_ecdsa()

    def to_bytes_ed25519(self) -> bytes:
        """
        Specific name for clarity.
        Returns the Ed25519 public key in 32-bytes raw form.
        """
        return self._public_key.public_bytes(encoding=serialization.Encoding.Raw, format=serialization.PublicFormat.Raw)

    def to_bytes_ecdsa(self, compressed: bool = True) -> bytes:
        """
        Specific name for clarity.
        Returns the ECDSA public key in compressed or uncompressed form.
        """
        format_ = (
            serialization.PublicFormat.CompressedPoint if compressed else serialization.PublicFormat.UncompressedPoint
        )
        return self._public_key.public_bytes(encoding=serialization.Encoding.X962, format=format_)

    def to_bytes_der(self) -> bytes:
        """Returns the DER-encoded public key."""
        return self._public_key.public_bytes(
            encoding=serialization.Encoding.DER, format=serialization.PublicFormat.SubjectPublicKeyInfo
        )

    @classmethod
    def _encode_vlq(cls, value: int) -> bytes:
        """
        Encode a value in Variable-Length Quantity (VLQ) format.
        """
        if value < 0:
            raise ValueError("VLQ value must be non-negative")
        if value == 0:
            return b"\x00"

        encoded = bytearray()
        while value > 0:
            encoded.insert(0, value & 0x7F)
            value >>= 7

        # Set the high bit (0x80) on all bytes except the last
        for i in range(len(encoded) - 1):
            encoded[i] |= 0x80

        return bytes(encoded)

    @classmethod
    def _encode_der_length(cls, length: int) -> bytes:
        """Encode a DER length field per X.690 standards."""
        if length < 0:
            raise ValueError("DER length must be non-negative")
        if length < 0x80:
            return bytes([length])

        length_bytes = length.to_bytes((length.bit_length() + 7) // 8, "big")
        return bytes([0x80 | len(length_bytes)]) + length_bytes

    @classmethod
    def _encode_der_oid(cls, oid: str) -> bytes:
        """
        Encode a dotted OID string into DER OID bytes including tag and length.
        """
        parts = [int(part) for part in oid.split(".")]

        is_valid = len(parts) >= 2 and parts[0] in (0, 1, 2) and parts[1] >= 0 and (parts[0] == 2 or parts[1] < 40)
        if not is_valid:
            raise ValueError(f"Invalid OID structure for '{oid}'")

        first, second = parts[0], parts[1]

        # Encode the combined root using VLQ to handle edge cases correctly
        encoded = bytearray(cls._encode_vlq(40 * first + second))

        for value in parts[2:]:
            encoded.extend(cls._encode_vlq(value))

        return bytes([0x06]) + cls._encode_der_length(len(encoded)) + bytes(encoded)

    @classmethod
    def _encode_der_sequence(cls, content: bytes) -> bytes:
        """Encode DER SEQUENCE tag, length, and content per X.690 standards."""
        return bytes([0x30]) + cls._encode_der_length(len(content)) + content

    @classmethod
    def _encode_der_bit_string(cls, content: bytes) -> bytes:
        """
        Encode DER BIT STRING tag, length, and content per X.690 standards.
        """
        payload = bytes([0x00]) + content
        return bytes([0x03]) + cls._encode_der_length(len(payload)) + payload

    def to_bytes_der_ecdsa_compressed(self) -> bytes:
        """
        Returns DER-encoded SubjectPublicKeyInfo for secp256k1 using a compressed SEC1 point.
        Raises:
            ValueError: If this key is not ECDSA secp256k1.
        """
        if not self.is_ecdsa():
            raise ValueError("Compressed ECDSA DER export is only supported for ECDSA keys")

        # id-ecPublicKey + secp256k1 OID algorithm identifier
        algorithm_id = self._encode_der_sequence(
            self._encode_der_oid("1.2.840.10045.2.1") + self._encode_der_oid("1.3.132.0.10")
        )
        compressed_point = self.to_bytes_ecdsa(compressed=True)
        subject_public_key = self._encode_der_bit_string(compressed_point)

        return self._encode_der_sequence(algorithm_id + subject_public_key)

    #
    # ---------------------------------
    # Type-specific (Ed25519, ECDSA secp256k1) to hex string.
    # ---------------------------------
    #

    def to_string_ed25519(self) -> str:
        """
        Specific naming for clarity.
        Returns the Ed25519 public key as raw hex-encoded public key.
        """
        return self.to_bytes_ed25519().hex()

    def to_string_ecdsa(self) -> str:
        """
        Specific naming for clarity.
        Returns the ECDSA public key as raw hex-encoded public key.
        """
        return self.to_bytes_ecdsa().hex()

    def to_string_der(self) -> str:
        """
        Specific naming for clarity.
        Hex-encoded DER form of the public key.
        """
        return self.to_bytes_der().hex()

    def to_string_der_ecdsa_compressed(self) -> str:
        """
        Returns DER SPKI hex for ECDSA secp256k1 using a compressed SEC1 point.
        """
        return self.to_bytes_der_ecdsa_compressed().hex()

    def to_string_raw(self) -> str:
        """
        Catch all ed25519 or ecdsa for convenience.
        Returns the raw public key as a hex-encoded string.

        Example:
        >>> hex_str = pk.to_string_raw()
        >>> len(hex_str)
        64   # for Ed25519
        """
        return self.to_bytes_raw().hex()

    def to_string(self) -> str:
        """
        Returns the public key as a hex string (raw).
        Matches old usage that calls to_string().
        """
        return self.to_string_raw()

    def to_evm_address(self):
        """
        Derives the EVM address corresponding to this ECDSA public key.

        Note:
            This address derivation is valid only for ECDSA secp256k1 keys.
            Calling this method on an Ed25519 key will raise a ValueError.

        Returns:
            EvmAddress: The derived EVM address.
        """
        if self.is_ed25519():
            raise ValueError("Cannot derive an EVM address from an Ed25519 key.")

        uncompressed_bytes = self.to_bytes_ecdsa(compressed=False)
        keccak_bytes = keccak256(uncompressed_bytes[1:])
        evm_address = keccak_bytes[-20:]

        return EvmAddress.from_bytes(evm_address)

    #
    # ----------------------------
    # Signatures
    # ----------------------------
    #

    def verify(self, signature: bytes, data: bytes) -> None:
        """
        Verifies a signature for the given data using this public key.
        Raises an exception if the signature is invalid.

        Args:
            signature (bytes): The signature to verify.
            data (bytes): The data that was signed.

        Raises:
            cryptography.exceptions.InvalidSignature: If the signature is invalid.
        """
        if self.is_ed25519():
            return self.verify_ed25519(signature, data)
        return self.verify_ecdsa(signature, data)

    def verify_ed25519(self, signature: bytes, data: bytes) -> None:
        """Verify an Ed25519 signature for clarity purposes. Raises InvalidSignature on failure."""
        if not isinstance(self._public_key, ed25519.Ed25519PublicKey):
            raise TypeError("Not an Ed25519 key")
        # Ed25519 has no external hash; the library does it internally.
        self._public_key.verify(signature, data)

    def verify_ecdsa(self, signature: bytes, data: bytes) -> None:
        """
        Verify an ECDSA (secp256k1) signature using SHA-256.

        Args:
            signature: DER-encoded signature bytes, or raw 64-byte signature (r + s concatenated, 32 bytes each)
            data:      The original message bytes.

        Raises:
            InvalidSignature: If the signature does not match.
        """
        if not isinstance(self._public_key, ec.EllipticCurvePublicKey):
            raise TypeError("Not an ECDSA key")

        # Convert raw 64-byte signature to DER format
        if len(signature) == 64:
            r = int.from_bytes(signature[:32], "big")
            s = int.from_bytes(signature[32:], "big")
            signature_der = asym_utils.encode_dss_signature(r, s)
        else:
            signature_der = signature

        data_hash = keccak256(data)
        self._public_key.verify(signature_der, data_hash, ec.ECDSA(asym_utils.Prehashed(hashes.SHA256())))

    def verify_transaction(self, transaction: Transaction) -> bool:
        """
        Verify that this public key has validly signed every body of a frozen transaction.

        Verification rules:
        - Reads ``transaction.signable_node_body_bytes_list``, which enforces that the
          transaction is frozen.
        - Returns ``False`` if ``signable_node_body_bytes_list`` is empty.
        - For every signable body (every chunk and node entry), looks up its
          ``SignatureMap`` in ``transaction._signature_map`` and finds all
          ``SignaturePair`` entries whose ``pubKeyPrefix`` exactly equals
          ``self.to_bytes_raw()``.
        - Returns ``False`` if any body is missing a ``SignatureMap`` or has no
          matching ``SignaturePair``.
        - For every matching ``SignaturePair``, requires the algorithm-specific
          ``signature`` oneof field (``"ed25519"`` for Ed25519 keys,
          ``"ECDSA_secp256k1"`` for ECDSA keys) and verifies the signature against
          that body's bytes via ``self.verify(signature, body_bytes)``.
        - Returns ``False`` if the oneof field is unset or does not match this key's
          algorithm, or if ``InvalidSignature`` is raised. Other exceptions propagate.
        - Returns ``True`` only if every body has at least one matching pair and all
          matching pairs verify.

        Limitations:
        - **Key policy**: Checks only this single public key's cryptographic
          signature(s). It does not evaluate account/entity key structures, ``KeyList``
          or threshold policies, or whether the network will authorize the transaction.
        - **Batch inner transactions**: Inspects only the outer transaction's own
          signable bodies and signatures. For a ``BatchTransaction``, it does not
          inspect or verify signatures on inner transactions.

        Args:
            transaction (Transaction): The frozen transaction to verify.

        Returns:
            bool: ``True`` if every signable body has at least one matching signature
            pair for this key and every matching pair verifies; ``False`` otherwise.

        Raises:
            Exception: If ``transaction`` is not frozen (from
                ``transaction.signable_node_body_bytes_list``), or any unexpected
                exception other than ``InvalidSignature`` raised during verification.
        """
        entries = transaction.signable_node_body_bytes_list
        if not entries:
            return False

        public_key_bytes = self.to_bytes_raw()
        expected_signature_field = "ed25519" if self.is_ed25519() else "ECDSA_secp256k1"

        for entry in entries:
            body_bytes = entry.signable_transaction_body_bytes
            sig_map = transaction._signature_map.get(body_bytes)
            if sig_map is None:
                return False

            matching_pairs = [pair for pair in sig_map.sigPair if pair.pubKeyPrefix == public_key_bytes]
            if not matching_pairs:
                return False

            for pair in matching_pairs:
                if pair.WhichOneof("signature") != expected_signature_field:
                    return False

                signature = getattr(pair, expected_signature_field)
                try:
                    self.verify(signature, body_bytes)
                except InvalidSignature:
                    return False

        return True

    def __repr__(self) -> str:
        """Returns a string representation of the PublicKey."""
        if self.is_ed25519():
            return f"<PublicKey (Ed25519) hex={self.to_string_raw()}>"
        return f"<PublicKey (ECDSA) hex={self.to_string_raw()}>"

    def __eq__(self, other: object) -> bool:
        """Compare two PublicKey objects for equality."""
        if not isinstance(other, PublicKey):
            return NotImplemented

        # Different algorithms can never be equal
        if self.is_ed25519() != other.is_ed25519():
            return False

        return self.to_bytes_raw() == other.to_bytes_raw()

    def __hash__(self) -> int:
        """Returns the hash value for the public key."""
        return hash((self.is_ed25519(), self.to_bytes_raw()))
