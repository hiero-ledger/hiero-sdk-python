"""
Unit tests for Transaction.freeze() and Transaction.to_bytes() methods.

These tests verify the new functionality for freezing transactions and
converting them to bytes without executing them, including edge cases
and expected behavior.
"""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from hiero_sdk_python.account.account_create_transaction import AccountCreateTransaction
from hiero_sdk_python.account.account_id import AccountId
from hiero_sdk_python.crypto.private_key import PrivateKey
from hiero_sdk_python.hapi.sdk.transaction_list_pb2 import TransactionList
from hiero_sdk_python.hapi.services import transaction_pb2
from hiero_sdk_python.hapi.services.transaction_response_pb2 import (
    TransactionResponse as TransactionResponseProto,
)
from hiero_sdk_python.hbar import Hbar
from hiero_sdk_python.transaction.transaction import Transaction
from hiero_sdk_python.transaction.transaction_id import TransactionId
from hiero_sdk_python.transaction.transfer_transaction import TransferTransaction


pytestmark = pytest.mark.unit


def test_freeze_without_transaction_id_raises_error():
    """Test that freeze() raises ValueError when transaction_id is not set."""
    transaction = TransferTransaction()
    transaction.set_node_account_ids([AccountId.from_string("0.0.3")])

    with pytest.raises(ValueError, match="Transaction ID must be set before freezing"):
        transaction.freeze()


def test_freeze_without_node_account_id_raises_error():
    """Test that freeze() raises ValueError when node_account_id is not set."""
    transaction = TransferTransaction()
    transaction.transaction_id = TransactionId.generate(AccountId.from_string("0.0.1234"))

    with pytest.raises(ValueError, match="Node account ID must be set before freezing"):
        transaction.freeze()


def test_freeze_with_valid_parameters():
    """Test that freeze() works correctly when all required parameters are set."""
    operator_id = AccountId.from_string("0.0.1234")
    node_id = AccountId.from_string("0.0.3")
    receiver_id = AccountId.from_string("0.0.5678")
    transaction_id = TransactionId.generate(operator_id)

    transaction = (
        TransferTransaction().add_hbar_transfer(operator_id, -100_000_000).add_hbar_transfer(receiver_id, 100_000_000)
    )

    transaction.set_transaction_id(transaction_id)
    transaction.set_node_account_ids([node_id])

    # Should not raise any errors
    result = transaction.freeze()

    # Should return self for method chaining
    assert result is transaction

    # Should have transaction body bytes set
    assert len(transaction._transaction_body_bytes) > 0
    assert set(transaction._transaction_body_bytes.keys()) == {transaction_id}

    assert node_id in transaction._transaction_body_bytes[transaction_id]


@pytest.mark.parametrize(
    "valid_amount,expected",
    [
        (1, 100_000_000),
        (0.1, 10_000_000),
        (Decimal("0.1"), 10_000_000),
        (Hbar(1), 100_000_000),
        (Hbar(0), 0),
    ],
)
def test_set_max_transaction_fee_valid_param(valid_amount, expected):
    """Transaction.set_max_transaction_fee should accept various numeric types and Hbar."""
    tx = TransferTransaction()

    returned = tx.set_max_transaction_fee(valid_amount)
    assert tx.transaction_fee == expected
    assert returned is tx


@pytest.mark.parametrize("invalid_amount", ["1", True, False, None, object()])
def test_set_max_transaction_fee_invalid_param(invalid_amount):
    """Transaction.set_max_transaction_fee should reject invalid types."""
    tx = TransferTransaction()

    with pytest.raises(TypeError):
        tx.set_max_transaction_fee(invalid_amount)


@pytest.mark.parametrize("negative_amount", [-1, -0.1, Decimal("-0.1"), Hbar(-1)])
def test_set_max_transaction_fee_negative_value(negative_amount):
    """Transaction.set_max_transaction_fee should reject negative values."""
    tx = TransferTransaction()

    with pytest.raises(ValueError):
        tx.set_max_transaction_fee(negative_amount)
    # checking state un modified
    assert len(tx._transaction_body_bytes) == 0


def test_freeze_is_idempotent():
    """Test that calling freeze() multiple times doesn't cause issues."""
    operator_id = AccountId.from_string("0.0.1234")
    node_id = AccountId.from_string("0.0.3")
    receiver_id = AccountId.from_string("0.0.5678")

    transaction = (
        TransferTransaction().add_hbar_transfer(operator_id, -100_000_000).add_hbar_transfer(receiver_id, 100_000_000)
    )

    transaction.transaction_id = TransactionId.generate(operator_id)
    transaction.set_node_account_ids([node_id])

    # Freeze multiple times
    transaction.freeze()
    transaction.freeze()
    transaction.freeze()

    # Should still work fine
    assert len(transaction._transaction_body_bytes) > 0


def test_to_bytes_returns_bytes():
    """Test that to_bytes() returns bytes after freezing and signing."""
    operator_id = AccountId.from_string("0.0.1234")
    node_id = AccountId.from_string("0.0.3")
    receiver_id = AccountId.from_string("0.0.5678")

    # Generate a private key for signing
    private_key = PrivateKey.generate()

    transaction = (
        TransferTransaction().add_hbar_transfer(operator_id, -100_000_000).add_hbar_transfer(receiver_id, 100_000_000)
    )

    transaction.transaction_id = TransactionId.generate(operator_id)
    transaction.set_node_account_ids([node_id])

    # Freeze and sign the transaction
    transaction.freeze()
    transaction.sign(private_key)

    # Get bytes
    transaction_bytes = transaction.to_bytes()

    # Verify it's bytes
    assert isinstance(transaction_bytes, bytes)
    assert len(transaction_bytes) > 0


def test_to_bytes_produces_consistent_output():
    """Test that calling to_bytes() multiple times produces the same output."""
    operator_id = AccountId.from_string("0.0.1234")
    node_id = AccountId.from_string("0.0.3")
    receiver_id = AccountId.from_string("0.0.5678")

    private_key = PrivateKey.generate()

    transaction = (
        TransferTransaction().add_hbar_transfer(operator_id, -100_000_000).add_hbar_transfer(receiver_id, 100_000_000)
    )

    transaction.transaction_id = TransactionId.generate(operator_id)
    transaction.set_node_account_ids([node_id])

    transaction.freeze()
    transaction.sign(private_key)

    # Get bytes multiple times
    bytes1 = transaction.to_bytes()
    bytes2 = transaction.to_bytes()
    bytes3 = transaction.to_bytes()

    # All should be identical
    assert bytes1 == bytes2
    assert bytes2 == bytes3


def test_cannot_modify_transaction_after_freeze():
    """Test that transaction cannot be modified after freezing."""
    operator_id = AccountId.from_string("0.0.1234")
    node_id = AccountId.from_string("0.0.3")
    receiver_id = AccountId.from_string("0.0.5678")

    transaction = (
        TransferTransaction().add_hbar_transfer(operator_id, -100_000_000).add_hbar_transfer(receiver_id, 100_000_000)
    )

    transaction.transaction_id = TransactionId.generate(operator_id)
    transaction.set_node_account_ids([node_id])
    transaction.freeze()

    # Attempting to add more transfers should raise an error
    with pytest.raises(Exception, match="Transaction is immutable"):
        transaction.add_hbar_transfer(AccountId.from_string("0.0.9999"), 50_000_000)


def test_from_bytes_invalid_input():
    """Test that from_bytes() raises ValueError for invalid input."""
    # Test with non-bytes input
    with pytest.raises(ValueError, match="must be bytes"):
        TransferTransaction.from_bytes("not bytes")

    # Test with empty bytes
    with pytest.raises(ValueError, match="cannot be empty"):
        TransferTransaction.from_bytes(b"")

    # Test with invalid protobuf bytes
    with pytest.raises(ValueError, match="Failed to parse"):
        TransferTransaction.from_bytes(b"invalid protobuf data")


def test_from_bytes_accepts_single_transaction_bytes():
    """Test that from_bytes() still restores a single serialized Transaction (not a TransactionList)."""
    node_id = AccountId.from_string("0.0.3")
    transaction = (
        TransferTransaction()
        .add_hbar_transfer(AccountId.from_string("0.0.1234"), -100_000_000)
        .add_hbar_transfer(AccountId.from_string("0.0.5678"), 100_000_000)
        .set_transaction_id(TransactionId.generate(AccountId.from_string("0.0.1234")))
        .set_node_account_ids([node_id])
        .freeze()
    )
    single_transaction_bytes = (
        TransactionList.FromString(transaction.to_bytes()).transaction_list[0].SerializeToString()
    )

    restored_transaction = Transaction.from_bytes(single_transaction_bytes)

    assert isinstance(restored_transaction, TransferTransaction)
    assert restored_transaction.transaction_id == transaction.transaction_id
    assert restored_transaction.node_account_ids == [node_id]


def test_from_bytes_surfaces_transaction_list_validation_error():
    """Test that from_bytes() reports why a TransactionList is invalid instead of a fallback parse error."""
    transaction_id = TransactionId.generate(AccountId.from_string("0.0.1234"))
    node_ids = [AccountId.from_string("0.0.3")]
    transfer = TransferTransaction().set_transaction_id(transaction_id).set_node_account_ids(node_ids).freeze()
    account_create = (
        AccountCreateTransaction()
        .set_key_without_alias(PrivateKey.generate_ed25519())
        .set_transaction_id(transaction_id)
        .set_node_account_ids(node_ids)
        .freeze()
    )
    mixed_list = TransactionList(
        transaction_list=[
            *TransactionList.FromString(transfer.to_bytes()).transaction_list,
            *TransactionList.FromString(account_create.to_bytes()).transaction_list,
        ]
    )

    with pytest.raises(ValueError, match="TransactionList contains different transaction types"):
        Transaction.from_bytes(mixed_list.SerializeToString())


def test_freeze_and_sign_workflow():
    """Test the complete workflow: create -> freeze -> sign -> to_bytes."""
    operator_id = AccountId.from_string("0.0.1234")
    node_id = AccountId.from_string("0.0.3")
    receiver_id = AccountId.from_string("0.0.5678")

    private_key = PrivateKey.generate()

    # Create transaction
    transaction = (
        TransferTransaction()
        .add_hbar_transfer(operator_id, -100_000_000)
        .add_hbar_transfer(receiver_id, 100_000_000)
        .set_transaction_memo("Test transaction")
    )

    # Set required IDs
    transaction.transaction_id = TransactionId.generate(operator_id)
    transaction.set_node_account_ids([node_id])

    # Freeze
    transaction.freeze()

    # Sign
    transaction.sign(private_key)

    # Convert to bytes
    transaction_bytes = transaction.to_bytes()

    # Verify
    assert isinstance(transaction_bytes, bytes)
    assert len(transaction_bytes) > 0

    # Verify the transaction is signed
    assert transaction.is_signed_by(private_key.public_key())


def test_from_bytes_round_trip_unsigned():
    """Test round-trip serialization of unsigned transaction."""
    operator_id = AccountId.from_string("0.0.1234")
    node_id = AccountId.from_string("0.0.3")
    receiver_id = AccountId.from_string("0.0.5678")

    # Create and freeze transaction
    transaction = (
        TransferTransaction()
        .add_hbar_transfer(operator_id, -100_000_000)
        .add_hbar_transfer(receiver_id, 100_000_000)
        .set_transaction_memo("Test memo")
    )

    transaction.transaction_id = TransactionId.generate(operator_id)
    transaction.set_node_account_ids([node_id])
    transaction.freeze()

    # Serialize to bytes
    transaction_bytes = transaction.to_bytes()

    # Deserialize from bytes
    restored_transaction = TransferTransaction.from_bytes(transaction_bytes)

    # Verify common fields
    assert restored_transaction.transaction_id == transaction.transaction_id
    assert restored_transaction._node_account_ids.current == transaction._node_account_ids.current
    assert restored_transaction.memo == transaction.memo
    # When transaction_fee is None, it uses the default fee in the protobuf
    # So the restored transaction will have the default fee value
    assert restored_transaction.transaction_fee == 100_000_000  # Default fee for TransferTransaction

    # Verify transfers
    assert len(restored_transaction.hbar_transfers) == 2
    assert restored_transaction.hbar_transfers[0].account_id == operator_id
    assert restored_transaction.hbar_transfers[0].amount == -100_000_000
    assert restored_transaction.hbar_transfers[1].account_id == receiver_id
    assert restored_transaction.hbar_transfers[1].amount == 100_000_000

    # Verify transaction is frozen
    assert len(restored_transaction._transaction_body_bytes) > 0

    # Verify round-trip produces identical bytes
    restored_bytes = restored_transaction.to_bytes()
    assert transaction_bytes == restored_bytes


def test_from_bytes_round_trip_signed():
    """Test round-trip serialization of signed transaction."""
    operator_id = AccountId.from_string("0.0.1234")
    node_id = AccountId.from_string("0.0.3")
    receiver_id = AccountId.from_string("0.0.5678")

    private_key = PrivateKey.generate()

    # Create, freeze, and sign transaction
    transaction = (
        TransferTransaction()
        .add_hbar_transfer(operator_id, -200_000_000)
        .add_hbar_transfer(receiver_id, 200_000_000)
        .set_transaction_memo("Signed transaction")
    )

    transaction.transaction_id = TransactionId.generate(operator_id)
    transaction.set_node_account_ids([node_id])
    transaction.freeze()
    transaction.sign(private_key)

    # Serialize to bytes
    transaction_bytes = transaction.to_bytes()

    # Deserialize from bytes
    restored_transaction = TransferTransaction.from_bytes(transaction_bytes)

    # Verify fields
    assert restored_transaction.transaction_id == transaction.transaction_id
    assert restored_transaction._node_account_ids.current == transaction._node_account_ids.current
    assert restored_transaction.memo == "Signed transaction"

    # Verify transfers
    assert len(restored_transaction.hbar_transfers) == 2

    # Verify signature is preserved
    assert restored_transaction.is_signed_by(private_key.public_key())

    # Verify round-trip produces identical bytes
    restored_bytes = restored_transaction.to_bytes()
    assert transaction_bytes == restored_bytes


def test_from_bytes_round_trip_multiple_signatures():
    """Test round-trip serialization with multiple signatures."""
    operator_id = AccountId.from_string("0.0.1234")
    node_id = AccountId.from_string("0.0.3")
    receiver_id = AccountId.from_string("0.0.5678")

    key1 = PrivateKey.generate()
    key2 = PrivateKey.generate()
    key3 = PrivateKey.generate()

    # Create transaction
    transaction = (
        TransferTransaction().add_hbar_transfer(operator_id, -300_000_000).add_hbar_transfer(receiver_id, 300_000_000)
    )

    transaction.transaction_id = TransactionId.generate(operator_id)
    transaction.set_node_account_ids([node_id])
    transaction.freeze()

    # Sign with multiple keys
    transaction.sign(key1)
    transaction.sign(key2)
    transaction.sign(key3)

    # Serialize to bytes
    transaction_bytes = transaction.to_bytes()

    # Deserialize from bytes
    restored_transaction = TransferTransaction.from_bytes(transaction_bytes)

    # Verify all signatures are preserved
    assert restored_transaction.is_signed_by(key1.public_key())
    assert restored_transaction.is_signed_by(key2.public_key())
    assert restored_transaction.is_signed_by(key3.public_key())

    # Verify round-trip produces identical bytes
    restored_bytes = restored_transaction.to_bytes()
    assert transaction_bytes == restored_bytes


def test_from_bytes_preserves_all_common_fields():
    """Test that from_bytes preserves all common transaction fields."""
    operator_id = AccountId.from_string("0.0.1234")
    node_id = AccountId.from_string("0.0.3")
    receiver_id = AccountId.from_string("0.0.5678")

    # Create transaction with all common fields set
    transaction = (
        TransferTransaction()
        .add_hbar_transfer(operator_id, -100_000_000)
        .add_hbar_transfer(receiver_id, 100_000_000)
        .set_transaction_memo("Comprehensive test")
    )

    transaction.transaction_id = TransactionId.generate(operator_id)
    transaction.set_node_account_ids([node_id])
    transaction._transaction_fee = 5_000_000  # Custom fee
    assert transaction.set_transaction_valid_duration(180) is transaction  # 3 minutes - using setter
    transaction.generate_record = True

    transaction.freeze()

    # Serialize and deserialize
    transaction_bytes = transaction.to_bytes()
    restored_transaction = TransferTransaction.from_bytes(transaction_bytes)

    # Verify all common fields
    assert restored_transaction.transaction_id == transaction.transaction_id
    assert restored_transaction._node_account_ids.current == transaction._node_account_ids.current
    assert restored_transaction.transaction_fee == 5_000_000
    assert restored_transaction.transaction_valid_duration == 180
    assert restored_transaction.generate_record == True
    assert restored_transaction.memo == "Comprehensive test"

    # Verify round-trip
    assert transaction.to_bytes() == restored_transaction.to_bytes()


def test_from_bytes_external_signing_workflow():
    """Test the external signing workflow: create unsigned -> restore -> sign -> restore."""
    operator_id = AccountId.from_string("0.0.1234")
    node_id = AccountId.from_string("0.0.3")
    receiver_id = AccountId.from_string("0.0.5678")

    # Step 1: Create unsigned transaction (e.g., on online system)
    transaction = (
        TransferTransaction().add_hbar_transfer(operator_id, -100_000_000).add_hbar_transfer(receiver_id, 100_000_000)
    )

    transaction.transaction_id = TransactionId.generate(operator_id)
    transaction.set_node_account_ids([node_id])
    transaction.freeze()

    unsigned_bytes = transaction.to_bytes()

    # Step 2: Restore on signing system (e.g., HSM or hardware wallet)
    tx_for_signing = TransferTransaction.from_bytes(unsigned_bytes)

    # Verify it's not signed yet
    private_key = PrivateKey.generate()
    assert not tx_for_signing.is_signed_by(private_key.public_key())

    # Sign the transaction
    tx_for_signing.sign(private_key)
    assert tx_for_signing.is_signed_by(private_key.public_key())

    signed_bytes = tx_for_signing.to_bytes()

    # Step 3: Restore signed transaction on original system
    final_tx = TransferTransaction.from_bytes(signed_bytes)

    # Verify signature is preserved
    assert final_tx.is_signed_by(private_key.public_key())

    # Verify all fields are still correct
    assert final_tx.transaction_id == transaction.transaction_id
    assert final_tx._node_account_ids.current == transaction._node_account_ids.current
    assert len(final_tx.hbar_transfers) == 2


def test_to_bytes_works_without_signatures():
    """Test that to_bytes() works on a frozen but unsigned transaction."""
    operator_id = AccountId.from_string("0.0.1234")
    node_id = AccountId.from_string("0.0.3")
    receiver_id = AccountId.from_string("0.0.5678")

    transaction = (
        TransferTransaction().add_hbar_transfer(operator_id, -100_000_000).add_hbar_transfer(receiver_id, 100_000_000)
    )

    transaction.transaction_id = TransactionId.generate(operator_id)
    transaction.set_node_account_ids([node_id])

    # Freeze but DON'T sign
    transaction.freeze()

    # Should still work - returns unsigned transaction bytes
    unsigned_bytes = transaction.to_bytes()

    assert isinstance(unsigned_bytes, bytes)
    assert len(unsigned_bytes) > 0


def test_freeze_only_builds_for_single_node():
    """Test that freeze() only builds transaction body for one node."""
    operator_id = AccountId.from_string("0.0.1234")
    node_id = AccountId.from_string("0.0.3")
    receiver_id = AccountId.from_string("0.0.5678")

    transaction = (
        TransferTransaction().add_hbar_transfer(operator_id, -100_000_000).add_hbar_transfer(receiver_id, 100_000_000)
    )

    transaction.set_transaction_id(TransactionId.generate(operator_id))
    transaction.set_node_account_ids([node_id])
    transaction.freeze()

    # Should only have one node in the transaction body bytes map
    assert len(transaction._transaction_body_bytes) == 1

    trasaction_id = transaction._transaction_ids.current
    assert trasaction_id in transaction._transaction_body_bytes
    assert node_id in transaction._transaction_body_bytes[trasaction_id]


def test_signed_and_unsigned_bytes_are_different():
    """Test that signed and unsigned transaction bytes differ."""
    operator_id = AccountId.from_string("0.0.1234")
    node_id = AccountId.from_string("0.0.3")
    receiver_id = AccountId.from_string("0.0.5678")

    private_key = PrivateKey.generate()

    transaction = (
        TransferTransaction().add_hbar_transfer(operator_id, -100_000_000).add_hbar_transfer(receiver_id, 100_000_000)
    )

    transaction.transaction_id = TransactionId.generate(operator_id)
    transaction.set_node_account_ids([node_id])
    transaction.freeze()

    # Get unsigned bytes
    unsigned_bytes = transaction.to_bytes()

    # Sign the transaction
    transaction.sign(private_key)

    # Get signed bytes
    signed_bytes = transaction.to_bytes()

    # They should be different (signed has signatures)
    assert unsigned_bytes != signed_bytes
    assert len(signed_bytes) > len(unsigned_bytes)


def test_multiple_signatures_increase_size():
    """Test that adding multiple signatures increases byte size."""
    operator_id = AccountId.from_string("0.0.1234")
    node_id = AccountId.from_string("0.0.3")
    receiver_id = AccountId.from_string("0.0.5678")

    key1 = PrivateKey.generate()
    key2 = PrivateKey.generate()
    key3 = PrivateKey.generate()

    transaction = (
        TransferTransaction().add_hbar_transfer(operator_id, -100_000_000).add_hbar_transfer(receiver_id, 100_000_000)
    )

    transaction.transaction_id = TransactionId.generate(operator_id)
    transaction.set_node_account_ids([node_id])
    transaction.freeze()

    # Get bytes with one signature
    transaction.sign(key1)
    bytes_1_sig = transaction.to_bytes()

    # Add second signature
    transaction.sign(key2)
    bytes_2_sig = transaction.to_bytes()

    # Add third signature
    transaction.sign(key3)
    bytes_3_sig = transaction.to_bytes()

    # Each should be larger than the previous
    assert len(bytes_2_sig) > len(bytes_1_sig)
    assert len(bytes_3_sig) > len(bytes_2_sig)


def test_changing_node_after_freeze_fails():
    """Test that changing node_account_id after freeze causes error."""
    operator_id = AccountId.from_string("0.0.1234")
    node_id_1 = AccountId.from_string("0.0.3")
    node_id_2 = AccountId.from_string("0.0.4")
    receiver_id = AccountId.from_string("0.0.5678")

    transaction = (
        TransferTransaction().add_hbar_transfer(operator_id, -100_000_000).add_hbar_transfer(receiver_id, 100_000_000)
    )

    transaction.transaction_id = TransactionId.generate(operator_id)
    transaction.set_node_account_ids([node_id_1])
    transaction.freeze()

    # This should fail as node_account_ids list is locked
    with pytest.raises(Exception, match="list is immutable"):
        transaction.set_node_account_ids([node_id_2])


def test_unsigned_transaction_can_be_signed_after_to_bytes():
    """Test that you can call to_bytes(), then sign, then to_bytes() again."""
    operator_id = AccountId.from_string("0.0.1234")
    node_id = AccountId.from_string("0.0.3")
    receiver_id = AccountId.from_string("0.0.5678")

    private_key = PrivateKey.generate()

    transaction = (
        TransferTransaction().add_hbar_transfer(operator_id, -100_000_000).add_hbar_transfer(receiver_id, 100_000_000)
    )

    transaction.transaction_id = TransactionId.generate(operator_id)
    transaction.set_node_account_ids([node_id])
    transaction.freeze()

    # Get unsigned bytes
    unsigned_bytes = transaction.to_bytes()

    # Sign the transaction
    transaction.sign(private_key)

    # Get signed bytes - should work fine
    signed_bytes = transaction.to_bytes()

    assert unsigned_bytes != signed_bytes
    assert isinstance(signed_bytes, bytes)


def test_transaction_freeze_with_node_ids(mock_client):
    """
    Test freeze_with() correctly initializes transaction bytes using provided node_account_ids().
    """
    # Case 1 Single node_account_id
    single_node_id = AccountId(0, 0, 3)
    tx = TransferTransaction()
    tx.set_node_account_ids([single_node_id])

    tx.freeze_with(mock_client)

    assert tx.node_account_ids == [single_node_id]
    assert len(tx._transaction_body_bytes) == 1

    transaction_id = tx._transaction_ids.current
    assert set(tx._transaction_body_bytes.keys()) == {transaction_id}

    # Verify creates transaction_bytes for single node_id

    node_body_bytes = tx._transaction_body_bytes[transaction_id]
    assert node_body_bytes
    assert len(node_body_bytes) == 1
    assert set(node_body_bytes.keys()) == {single_node_id}

    # Case 2 node_account_id list
    node_account_ids = [AccountId(0, 0, 3), AccountId(0, 0, 4)]
    tx = TransferTransaction()
    tx.node_account_ids = node_account_ids

    tx.freeze_with(mock_client)

    assert tx.node_account_ids == node_account_ids
    assert len(tx._transaction_body_bytes) == 1

    transaction_id = tx._transaction_ids.current
    assert set(tx._transaction_body_bytes.keys()) == {transaction_id}
    # Verify creates transaction_bytes for two node_ids

    node_body_bytes = tx._transaction_body_bytes[transaction_id]
    assert node_body_bytes
    assert len(node_body_bytes) == 2
    assert set(node_body_bytes.keys()) == set(node_account_ids)


def test_transaction_freeze_with_node_ids_without_client():
    """
    Test freeze() correctly initializes transaction bytes using provided node_account_ids().
    """
    operator_id = AccountId.from_string("0.0.1234")
    transaction_id = TransactionId.generate(operator_id)

    # Case 1 Single node_account_id
    single_node_id = AccountId(0, 0, 3)
    tx = TransferTransaction()
    tx.set_transaction_id(transaction_id)
    tx.set_node_account_ids([single_node_id])

    tx.freeze()

    assert tx.node_account_ids == [single_node_id]

    # Verify creates transaction_bytes for single node_id
    assert len(tx._transaction_body_bytes) == 1
    assert set(tx._transaction_body_bytes.keys()) == {transaction_id}

    node_body_bytes = tx._transaction_body_bytes[transaction_id]
    assert node_body_bytes
    assert len(node_body_bytes) == 1
    assert set(node_body_bytes.keys()) == {single_node_id}

    # Case 2 node_account_id list
    node_account_ids = [AccountId(0, 0, 3), AccountId(0, 0, 4)]
    transaction_id = TransactionId.generate(operator_id)

    tx = TransferTransaction()
    tx.set_transaction_id(transaction_id)
    tx.set_node_account_ids(node_account_ids)

    tx.freeze()

    assert tx.node_account_ids == node_account_ids
    # Verify creates transaction_bytes for two node_ids
    node_body_bytes = tx._transaction_body_bytes[transaction_id]
    assert node_body_bytes
    assert len(node_body_bytes) == 2
    assert set(node_body_bytes.keys()) == set(node_account_ids)


def test_transaction_freeze_without_node_ids(mock_client):
    """
    Test freeze_with() initializes transaction bytes using clients network node id.
    """
    tx = TransferTransaction()
    tx.freeze_with(mock_client)

    assert len(tx.node_account_ids) == len(mock_client.network.nodes)
    assert tx.node_account_ids == [node._account_id for node in mock_client.network.nodes]

    # Verify creates transaction_bytes for client network nodes
    assert len(tx._transaction_body_bytes) == 1
    node_body_bytes = tx._transaction_body_bytes[tx._transaction_ids.current]

    assert len(node_body_bytes) == len(mock_client.network.nodes)
    assert set(node_body_bytes.keys()) == set(node._account_id for node in mock_client.network.nodes)


def test_map_response_raises_if_proto_request_is_not_transaction():
    """
    Test _map_response raises ValueError when provided proto is not a transaction_pb2.Transaction.
    """
    tx = TransferTransaction()

    mock_response = TransactionResponseProto()
    mock_node_id = None
    invalid_proto_request = object()

    with pytest.raises(TypeError, match="Expected Transaction but got"):
        tx._map_response(
            response=mock_response,
            node_id=mock_node_id,
            proto_request=invalid_proto_request,
        )


def test_to_bytes_with_base_fields():
    """Test serialization and deserialization of an unfrozen transaction with base fields"""
    tx = (
        AccountCreateTransaction()
        .set_key_without_alias(PrivateKey.generate_ecdsa())
        .set_initial_balance(1)
        .set_account_memo("test_account")
    )

    restored_tx = Transaction.from_bytes(tx.to_bytes())

    assert restored_tx.key.to_bytes() == tx.key.to_bytes()
    assert restored_tx.initial_balance == tx.initial_balance
    assert restored_tx.account_memo == tx.account_memo
    assert restored_tx.transaction_id is None
    assert len(restored_tx.node_account_ids) == 0
    assert not restored_tx._transaction_body_bytes


def test_to_bytes_without_freeze_multiple_node_account_ids():
    """Test serialization and deserialization of an unfrozen transaction with multiple node account IDs."""
    tx = (
        AccountCreateTransaction()
        .set_key_without_alias(PrivateKey.generate_ecdsa())
        .set_initial_balance(1)
        .set_account_memo("test_account")
        .set_transaction_id(TransactionId.generate(AccountId(0, 0, 1)))
        .set_node_account_ids([AccountId(0, 0, 3), AccountId(0, 0, 4)])
    )

    restored_tx = Transaction.from_bytes(tx.to_bytes())

    assert restored_tx.key.to_bytes() == tx.key.to_bytes()
    assert restored_tx.initial_balance == tx.initial_balance
    assert restored_tx.account_memo == tx.account_memo
    assert restored_tx.transaction_id == tx.transaction_id
    assert restored_tx.node_account_ids == tx.node_account_ids
    assert not restored_tx._transaction_body_bytes
    assert restored_tx._transaction_ids._locked is False
    assert restored_tx._node_account_ids._locked is False


# Deprecated
def test_to_bytes_without_freeze_single_node_account_id():
    """Test serialization and deserialization of an unfrozen transaction with a single node account ID."""
    tx = (
        AccountCreateTransaction()
        .set_key_without_alias(PrivateKey.generate_ecdsa())
        .set_initial_balance(1)
        .set_account_memo("test_account")
        .set_transaction_id(TransactionId.generate(AccountId(0, 0, 1)))
        .set_node_account_id(AccountId(0, 0, 3))
    )

    restored_tx = Transaction.from_bytes(tx.to_bytes())

    assert restored_tx.key.to_bytes() == tx.key.to_bytes()
    assert restored_tx.initial_balance == tx.initial_balance
    assert restored_tx.account_memo == tx.account_memo
    assert restored_tx.transaction_id == tx.transaction_id
    assert restored_tx.node_account_ids == tx.node_account_ids
    assert not restored_tx._transaction_body_bytes
    assert restored_tx._transaction_ids._locked is False
    assert restored_tx._node_account_ids._locked is False


def test_to_bytes_after_freeze_multiple_node_account_ids():
    """Test serialization and deserialization of a frozen transaction with multiple node account IDs."""
    tx = (
        AccountCreateTransaction()
        .set_key_without_alias(PrivateKey.generate_ecdsa())
        .set_initial_balance(1)
        .set_account_memo("test_account")
        .set_transaction_id(TransactionId.generate(AccountId(0, 0, 1)))
        .set_node_account_ids([AccountId(0, 0, 3), AccountId(0, 0, 4)])
        .freeze()
    )

    restored_tx = Transaction.from_bytes(tx.to_bytes())

    assert restored_tx.key.to_bytes() == tx.key.to_bytes()
    assert restored_tx.initial_balance == tx.initial_balance
    assert restored_tx.account_memo == tx.account_memo
    assert restored_tx.transaction_id == tx.transaction_id
    assert restored_tx.node_account_ids == tx.node_account_ids

    assert restored_tx._transaction_body_bytes == tx._transaction_body_bytes
    assert restored_tx._signature_map == tx._signature_map
    assert restored_tx._transaction_ids._locked is True
    assert restored_tx._node_account_ids._locked is True


# Deprecated
def test_to_bytes_after_freeze_single_node_account_id():
    """Test serialization and deserialization of a frozen transaction with a single node account ID."""
    tx = (
        AccountCreateTransaction()
        .set_key_without_alias(PrivateKey.generate_ecdsa())
        .set_initial_balance(1)
        .set_account_memo("test_account")
        .set_transaction_id(TransactionId.generate(AccountId(0, 0, 1)))
        .set_node_account_id(AccountId(0, 0, 3))
        .freeze()
    )

    restored_tx = Transaction.from_bytes(tx.to_bytes())

    assert restored_tx.key.to_bytes() == tx.key.to_bytes()
    assert restored_tx.initial_balance == tx.initial_balance
    assert restored_tx.account_memo == tx.account_memo
    assert restored_tx.transaction_id == tx.transaction_id
    assert restored_tx.node_account_ids == tx.node_account_ids

    assert restored_tx._transaction_body_bytes == tx._transaction_body_bytes
    assert restored_tx._signature_map == tx._signature_map
    assert restored_tx._transaction_ids._locked is True
    assert restored_tx._node_account_ids._locked is True


def test_to_bytes_after_freeze_and_sign_multiple_node_account_ids():
    """Test serialization and deserialization of a signed frozen transaction with multiple node account IDs."""
    private_key = PrivateKey.generate_ecdsa()

    tx = (
        AccountCreateTransaction()
        .set_key_without_alias(private_key.public_key())
        .set_initial_balance(1)
        .set_account_memo("test_account")
        .set_transaction_id(TransactionId.generate(AccountId(0, 0, 1)))
        .set_node_account_ids([AccountId(0, 0, 3), AccountId(0, 0, 4)])
    )

    tx.freeze()
    tx.sign(private_key)

    restored_tx = Transaction.from_bytes(tx.to_bytes())

    assert restored_tx.key.to_bytes() == tx.key.to_bytes()
    assert restored_tx.initial_balance == tx.initial_balance
    assert restored_tx.account_memo == tx.account_memo
    assert restored_tx.transaction_id == tx.transaction_id
    assert restored_tx.node_account_ids == tx.node_account_ids

    assert restored_tx._transaction_body_bytes == tx._transaction_body_bytes
    assert restored_tx._signature_map == tx._signature_map
    assert restored_tx._transaction_ids._locked is True
    assert restored_tx._node_account_ids._locked is True


# Deprecated
def test_to_bytes_after_freeze_and_sign_single_node_account_id():
    """Test serialization and deserialization of a signed frozen transaction with a single node account ID."""
    private_key = PrivateKey.generate_ecdsa()

    tx = (
        AccountCreateTransaction()
        .set_key_without_alias(private_key.public_key())
        .set_initial_balance(1)
        .set_account_memo("test_account")
        .set_transaction_id(TransactionId.generate(AccountId(0, 0, 1)))
        .set_node_account_id(AccountId(0, 0, 3))
    )

    tx.freeze()
    tx.sign(private_key)

    restored_tx = Transaction.from_bytes(tx.to_bytes())

    assert restored_tx.key.to_bytes() == tx.key.to_bytes()
    assert restored_tx.initial_balance == tx.initial_balance
    assert restored_tx.account_memo == tx.account_memo
    assert restored_tx.transaction_id == tx.transaction_id
    assert restored_tx.node_account_ids == tx.node_account_ids

    assert restored_tx._transaction_body_bytes == tx._transaction_body_bytes
    assert restored_tx._signature_map == tx._signature_map
    assert restored_tx._transaction_ids._locked is True
    assert restored_tx._node_account_ids._locked is True


def test_to_bytes_after_freeze_with_client(mock_client):
    """Test serialization and deserialization of a transaction frozen with a client."""
    tx = (
        AccountCreateTransaction()
        .set_key_without_alias(PrivateKey.generate_ecdsa())
        .set_initial_balance(1)
        .set_account_memo("test_account")
    )

    tx.freeze_with(mock_client)

    restored_tx = Transaction.from_bytes(tx.to_bytes())

    assert restored_tx.key.to_bytes() == tx.key.to_bytes()
    assert restored_tx.initial_balance == tx.initial_balance
    assert restored_tx.account_memo == tx.account_memo
    assert restored_tx.transaction_id == tx.transaction_id
    assert restored_tx.node_account_ids == tx.node_account_ids

    assert restored_tx._transaction_body_bytes == tx._transaction_body_bytes
    assert restored_tx._signature_map == tx._signature_map
    assert restored_tx._transaction_ids._locked is True
    assert restored_tx._node_account_ids._locked is True


def test_to_bytes_after_freeze_with_client_and_sign_multiple_node_account_ids(mock_client):
    """Test serialization and deserialization of a signed transaction frozen with a client."""
    private_key = PrivateKey.generate_ecdsa()

    tx = (
        AccountCreateTransaction()
        .set_key_without_alias(private_key.public_key())
        .set_initial_balance(1)
        .set_account_memo("test_account")
    )

    tx.freeze_with(mock_client)
    tx.sign(private_key)

    restored_tx = Transaction.from_bytes(tx.to_bytes())

    assert restored_tx.key.to_bytes() == tx.key.to_bytes()
    assert restored_tx.initial_balance == tx.initial_balance
    assert restored_tx.account_memo == tx.account_memo
    assert restored_tx.transaction_id == tx.transaction_id
    assert restored_tx.node_account_ids == tx.node_account_ids

    assert restored_tx._transaction_body_bytes == tx._transaction_body_bytes
    assert restored_tx._signature_map == tx._signature_map
    assert restored_tx._transaction_ids._locked is True
    assert restored_tx._node_account_ids._locked is True


def test_fee_resolution_transaction_precedence(mock_client):
    """Transaction fee explicitly set should take precedence over client default."""
    tx = TransferTransaction()
    tx.set_max_transaction_fee(Hbar(10))

    # client has different default
    mock_client.set_default_max_transaction_fee(Hbar(5))

    before = tx.transaction_fee
    tx.freeze_with(mock_client)

    assert tx.transaction_fee == 1_000_000_000
    assert tx.transaction_fee == before


def test_fee_resolution_client_default_used_when_transaction_missing(mock_client):
    """When transaction fee is not set, client.default_max_transaction_fee should be used."""
    tx = TransferTransaction()
    # leave tx.transaction_fee as None

    mock_client.set_default_max_transaction_fee(Hbar(7))

    tx.freeze_with(mock_client)

    assert tx.transaction_fee == 700_000_000


def test_fee_resolution_falls_back_to_transaction_default(mock_client):
    """When neither transaction nor client provide a fee, fallback to transaction default Hbar(1)."""
    tx = TransferTransaction()
    tx.set_transaction_id(TransactionId.generate(AccountId.from_string("0.0.1234")))
    # Ensure client default is None
    mock_client.default_max_transaction_fee = None

    tx.freeze_with(mock_client)

    assert tx.transaction_fee == 100_000_000  # Default fee for TransferTransaction


def test_resolved_fee_serialized_into_transaction_body(mock_client):
    """The resolved fee must reach the serialized proto transactionFee."""
    tx = TransferTransaction()

    tx.set_max_transaction_fee(Hbar(2))

    body = tx.build_base_scheduled_body()

    assert body.transactionFee == Hbar(2).to_tinybars()


def test_max_transaction_fee_survives_to_bytes_round_trip(mock_client):
    """An explicitly set max fee must survive a to_bytes -> from_bytes round trip."""
    tx = TransferTransaction()

    tx.set_max_transaction_fee(Hbar(2))

    tx.freeze_with(mock_client)  # Serlize  to_bytes()
    data = tx.to_bytes()

    restored = TransferTransaction.from_bytes(data)  # Deserialize from_bytes().
    assert restored._transaction_fee == Hbar(2).to_tinybars()


def test_explicit_zero_fee_is_honored_on_direct_and_scheduled_paths(mock_client):
    """An explicit zero fee must reach both the direct and scheduled body unchanged."""
    tx = TransferTransaction()
    tx.set_max_transaction_fee(Hbar(0))

    scheduled_body = tx.build_base_scheduled_body()
    assert scheduled_body.transactionFee == 0

    tx.freeze_with(mock_client)

    transaction_id = tx._transaction_ids.current
    node_account_id = tx._node_account_ids.current
    body_bytes = tx._transaction_body_bytes[transaction_id][node_account_id]

    body = transaction_pb2.TransactionBody()
    body.ParseFromString(body_bytes)

    assert body.transactionFee == 0


def test_freeze_with_bare_magicmock_client_resolves_default_fee():
    """Freezing against a bare MagicMock client must not raise and must fall back to the per-type default fee."""
    tx = TransferTransaction()
    tx.set_transaction_id(TransactionId.generate(AccountId.from_string("0.0.1234")))
    tx.set_node_account_ids([AccountId.from_string("0.0.3")])

    tx.freeze_with(MagicMock())

    assert tx.transaction_fee == 100_000_000  # TransferTransaction per-type default, Hbar(1)
