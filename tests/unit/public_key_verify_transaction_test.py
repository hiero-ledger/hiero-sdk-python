"""Unit tests for PublicKey.verify_transaction."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from hiero_sdk_python.account.account_id import AccountId
from hiero_sdk_python.crypto.private_key import PrivateKey
from hiero_sdk_python.file.file_append_transaction import FileAppendTransaction
from hiero_sdk_python.hapi.services import basic_types_pb2
from hiero_sdk_python.transaction.transaction import Transaction
from hiero_sdk_python.transaction.transaction_id import TransactionId
from hiero_sdk_python.transaction.transfer_transaction import TransferTransaction


pytestmark = pytest.mark.unit

NODE_IDS = [AccountId(0, 0, 3), AccountId(0, 0, 4), AccountId(0, 0, 5)]
PAYER_ID = AccountId(0, 0, 1984)
KEY_FACTORIES = [PrivateKey.generate_ed25519, PrivateKey.generate_ecdsa]
KEY_IDS = ["ed25519", "ecdsa"]


def _transfer(node_ids: list[AccountId] = NODE_IDS) -> TransferTransaction:
    return (
        TransferTransaction()
        .add_hbar_transfer(PAYER_ID, -1)
        .add_hbar_transfer(AccountId(0, 0, 2), 1)
        .set_transaction_id(TransactionId.generate(PAYER_ID))
        .set_node_account_ids(node_ids)
    )


def _file_append(file_id, chunks: int = 3, node_ids: list[AccountId] = NODE_IDS[:2]) -> FileAppendTransaction:
    return (
        FileAppendTransaction()
        .set_file_id(file_id)
        .set_chunk_size(10)
        .set_contents(b"a" * 10 * chunks)
        .set_transaction_id(TransactionId.generate(PAYER_ID))
        .set_node_account_ids(node_ids)
    )


def _corrupt_bytes(data: bytes) -> bytes:
    mutated = bytearray(data)
    mutated[0] ^= 0xFF
    return bytes(mutated)


def _make_signature_pair(private_key: PrivateKey, body_bytes: bytes, signature: bytes | None = None):
    raw_pub = private_key.public_key().to_bytes_raw()
    sig = private_key.sign(body_bytes) if signature is None else signature
    if private_key.is_ed25519():
        return basic_types_pb2.SignaturePair(pubKeyPrefix=raw_pub, ed25519=sig)
    return basic_types_pb2.SignaturePair(pubKeyPrefix=raw_pub, ECDSA_secp256k1=sig)


@pytest.mark.parametrize("key_factory", KEY_FACTORIES, ids=KEY_IDS)
def test_verify_transaction_valid_multi_node(key_factory):
    """Test verify_transaction returns True when every node body is validly signed."""
    key = key_factory()
    tx = _transfer().freeze().sign(key)

    assert key.public_key().verify_transaction(tx) is True


@pytest.mark.parametrize("key_factory", KEY_FACTORIES, ids=KEY_IDS)
def test_verify_transaction_valid_after_sign_with_and_round_trip(key_factory):
    """Test verify_transaction returns True for external sign_with and after from_bytes round-trip."""
    key = key_factory()
    pub = key.public_key()
    tx = _transfer().freeze().sign_with(pub, key.sign)

    assert pub.verify_transaction(tx) is True

    restored = Transaction.from_bytes(tx.to_bytes())
    assert pub.verify_transaction(restored) is True


def test_verify_transaction_multi_signer_and_unrelated_keys():
    """Test verify_transaction verifies each signing key independently and rejects unrelated keys."""
    ed_key = PrivateKey.generate_ed25519()
    ecdsa_key = PrivateKey.generate_ecdsa()
    other_ed = PrivateKey.generate_ed25519()
    other_ecdsa = PrivateKey.generate_ecdsa()

    tx = _transfer().freeze().sign(ed_key).sign(ecdsa_key)

    assert ed_key.public_key().verify_transaction(tx) is True
    assert ecdsa_key.public_key().verify_transaction(tx) is True
    assert other_ed.public_key().verify_transaction(tx) is False
    assert other_ecdsa.public_key().verify_transaction(tx) is False


@pytest.mark.parametrize("key_factory", KEY_FACTORIES, ids=KEY_IDS)
def test_verify_transaction_unfrozen_raises(key_factory):
    """Test verify_transaction enforces the frozen check via signable_node_body_bytes_list."""
    key = key_factory()
    tx = _transfer()

    with pytest.raises(Exception, match="Transaction is not frozen"):
        key.public_key().verify_transaction(tx)


@pytest.mark.parametrize("key_factory", KEY_FACTORIES, ids=KEY_IDS)
def test_verify_transaction_empty_signable_body_list_returns_false(key_factory):
    """Test verify_transaction returns False when signable_node_body_bytes_list is empty."""
    key = key_factory()
    tx = _transfer().freeze()
    tx._transaction_body_bytes[tx.transaction_id].clear()

    assert tx.signable_node_body_bytes_list == []
    assert key.public_key().verify_transaction(tx) is False


@pytest.mark.parametrize("key_factory", KEY_FACTORIES, ids=KEY_IDS)
def test_verify_transaction_unsigned_frozen_returns_false(key_factory):
    """Test verify_transaction returns False on an unsigned frozen transaction."""
    key = key_factory()
    tx = _transfer().freeze()

    assert key.public_key().verify_transaction(tx) is False


@pytest.mark.parametrize("key_factory", KEY_FACTORIES, ids=KEY_IDS)
def test_verify_transaction_missing_sig_map_for_one_node_returns_false(key_factory):
    """Test verify_transaction returns False when one node body lacks a SignatureMap."""
    key = key_factory()
    tx = _transfer().freeze().sign(key)
    entries = tx.signable_node_body_bytes_list

    del tx._signature_map[entries[1].signable_transaction_body_bytes]

    assert key.public_key().verify_transaction(tx) is False


@pytest.mark.parametrize("key_factory", KEY_FACTORIES, ids=KEY_IDS)
def test_verify_transaction_missing_matching_pair_for_one_node_returns_false(key_factory):
    """Test verify_transaction returns False when one node has only another key's signature."""
    key = key_factory()
    other_key = key_factory()
    tx = _transfer().freeze().sign(key).sign(other_key)
    entries = tx.signable_node_body_bytes_list

    target_body = entries[2].signable_transaction_body_bytes
    tx._signature_map[target_body] = basic_types_pb2.SignatureMap(
        sigPair=[_make_signature_pair(other_key, target_body)]
    )

    assert key.public_key().verify_transaction(tx) is False
    assert other_key.public_key().verify_transaction(tx) is True


@pytest.mark.parametrize("key_factory", KEY_FACTORIES, ids=KEY_IDS)
def test_verify_transaction_corrupted_signature_on_one_node_returns_false(key_factory):
    """Test verify_transaction returns False when any node's signature fails verification."""
    key = key_factory()
    tx = _transfer().freeze().sign(key)
    entries = tx.signable_node_body_bytes_list

    target_body = entries[1].signable_transaction_body_bytes
    bad_sig = _corrupt_bytes(key.sign(target_body))
    tx._signature_map[target_body] = basic_types_pb2.SignatureMap(
        sigPair=[_make_signature_pair(key, target_body, signature=bad_sig)]
    )

    assert key.public_key().verify_transaction(tx) is False


@pytest.mark.parametrize("key_factory", KEY_FACTORIES, ids=KEY_IDS)
def test_verify_transaction_shortened_prefix_does_not_match(key_factory):
    """Test verify_transaction requires exact pubKeyPrefix equality with to_bytes_raw()."""
    key = key_factory()
    tx = _transfer().freeze()
    raw_pub = key.public_key().to_bytes_raw()

    for entry in tx.signable_node_body_bytes_list:
        body = entry.signable_transaction_body_bytes
        sig = key.sign(body)
        if key.is_ed25519():
            pair = basic_types_pb2.SignaturePair(pubKeyPrefix=raw_pub[:6], ed25519=sig)
        else:
            pair = basic_types_pb2.SignaturePair(pubKeyPrefix=raw_pub[:6], ECDSA_secp256k1=sig)
        tx._signature_map[body] = basic_types_pb2.SignatureMap(sigPair=[pair])

    assert key.public_key().verify_transaction(tx) is False


@pytest.mark.parametrize("key_factory", KEY_FACTORIES, ids=KEY_IDS)
@pytest.mark.parametrize("wrong_mode", ["opposite_algo", "contract", "unset"])
def test_verify_transaction_wrong_or_unset_signature_oneof_returns_false(key_factory, wrong_mode):
    """Test verify_transaction returns False when signature oneof is wrong or unset."""
    key = key_factory()
    tx = _transfer().freeze().sign(key)
    raw_pub = key.public_key().to_bytes_raw()
    target_body = tx.signable_node_body_bytes_list[0].signable_transaction_body_bytes
    valid_sig = key.sign(target_body)

    if wrong_mode == "opposite_algo":
        if key.is_ed25519():
            bad_pair = basic_types_pb2.SignaturePair(pubKeyPrefix=raw_pub, ECDSA_secp256k1=valid_sig)
        else:
            bad_pair = basic_types_pb2.SignaturePair(pubKeyPrefix=raw_pub, ed25519=valid_sig)
    elif wrong_mode == "contract":
        bad_pair = basic_types_pb2.SignaturePair(pubKeyPrefix=raw_pub, contract=valid_sig)
    else:
        bad_pair = basic_types_pb2.SignaturePair(pubKeyPrefix=raw_pub)

    tx._signature_map[target_body] = basic_types_pb2.SignatureMap(sigPair=[bad_pair])

    assert key.public_key().verify_transaction(tx) is False


@pytest.mark.parametrize("key_factory", KEY_FACTORIES, ids=KEY_IDS)
def test_verify_transaction_duplicate_pairs_all_valid_returns_true(key_factory):
    """Test verify_transaction returns True when duplicate matching pairs all verify."""
    key = key_factory()
    tx = _transfer().freeze().sign(key)
    target_body = tx.signable_node_body_bytes_list[0].signable_transaction_body_bytes

    tx._signature_map[target_body].sigPair.append(_make_signature_pair(key, target_body))

    assert key.public_key().verify_transaction(tx) is True


@pytest.mark.parametrize("key_factory", KEY_FACTORIES, ids=KEY_IDS)
@pytest.mark.parametrize("bad_position", ["second_corrupted", "first_corrupted", "second_wrong_oneof"])
def test_verify_transaction_duplicate_pairs_any_invalid_returns_false(key_factory, bad_position):
    """Test verify_transaction verifies every matching pair and rejects if any duplicate is invalid."""
    key = key_factory()
    tx = _transfer().freeze().sign(key)
    raw_pub = key.public_key().to_bytes_raw()
    target_body = tx.signable_node_body_bytes_list[0].signable_transaction_body_bytes

    good_pair = _make_signature_pair(key, target_body)
    if bad_position == "second_wrong_oneof":
        bad_pair = basic_types_pb2.SignaturePair(pubKeyPrefix=raw_pub, contract=b"bad")
        pairs = [good_pair, bad_pair]
    else:
        bad_sig = _corrupt_bytes(key.sign(target_body))
        bad_pair = _make_signature_pair(key, target_body, signature=bad_sig)
        pairs = [good_pair, bad_pair] if bad_position == "second_corrupted" else [bad_pair, good_pair]

    tx._signature_map[target_body] = basic_types_pb2.SignatureMap(sigPair=pairs)

    assert key.public_key().verify_transaction(tx) is False


@pytest.mark.parametrize("key_factory", KEY_FACTORIES, ids=KEY_IDS)
def test_verify_transaction_chunked_all_chunks_and_nodes_valid(key_factory, file_id):
    """Test verify_transaction returns True when every chunk x node body is validly signed."""
    key = key_factory()
    tx = _file_append(file_id, chunks=3, node_ids=NODE_IDS[:2]).freeze().sign(key)

    assert len(tx.signable_node_body_bytes_list) == 6
    assert key.public_key().verify_transaction(tx) is True


@pytest.mark.parametrize("key_factory", KEY_FACTORIES, ids=KEY_IDS)
@pytest.mark.parametrize("failure_mode", ["missing", "corrupted"])
def test_verify_transaction_chunked_single_body_failure_returns_false(key_factory, file_id, failure_mode):
    """Test verify_transaction checks all chunk x node bodies and fails if one body fails."""
    key = key_factory()
    tx = _file_append(file_id, chunks=3, node_ids=NODE_IDS[:2]).freeze().sign(key)
    entries = tx.signable_node_body_bytes_list
    assert len(entries) == 6

    target_body = entries[-1].signable_transaction_body_bytes
    if failure_mode == "missing":
        del tx._signature_map[target_body]
    else:
        bad_sig = _corrupt_bytes(key.sign(target_body))
        tx._signature_map[target_body] = basic_types_pb2.SignatureMap(
            sigPair=[_make_signature_pair(key, target_body, signature=bad_sig)]
        )

    assert key.public_key().verify_transaction(tx) is False


@pytest.mark.parametrize("key_factory", KEY_FACTORIES, ids=KEY_IDS)
def test_verify_transaction_propagates_non_invalid_signature_errors(key_factory):
    """Test verify_transaction lets exceptions other than InvalidSignature propagate."""
    key = key_factory()
    pub = key.public_key()
    tx = _transfer().freeze().sign(key)

    with (
        patch.object(pub, "verify", side_effect=RuntimeError("unexpected verification error")),
        pytest.raises(RuntimeError, match="unexpected verification error"),
    ):
        pub.verify_transaction(tx)
