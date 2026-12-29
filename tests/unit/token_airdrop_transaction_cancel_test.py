from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from hiero_sdk_python.hapi.services import timestamp_pb2, token_cancel_airdrop_pb2
from hiero_sdk_python.hapi.services.schedulable_transaction_body_pb2 import (
    SchedulableTransactionBody,
)
from hiero_sdk_python.hapi.services.transaction_pb2 import TransactionBody
from hiero_sdk_python.tokens.nft_id import NftId
from hiero_sdk_python.tokens.token_airdrop_pending_id import PendingAirdropId
from hiero_sdk_python.tokens.token_airdrop_transaction_cancel import TokenCancelAirdropTransaction
from hiero_sdk_python.transaction.transaction import Transaction
from hiero_sdk_python.transaction.transaction_id import TransactionId


pytestmark = pytest.mark.unit


def generate_transaction_id(account_id_proto):
    """Generate a unique transaction ID based on the account ID and the current timestamp."""
    import time

    current_time = time.time()
    timestamp_seconds = int(current_time)
    timestamp_nanos = int((current_time - timestamp_seconds) * 1e9)

    tx_timestamp = timestamp_pb2.Timestamp(seconds=timestamp_seconds, nanos=timestamp_nanos)

    return TransactionId(valid_start=tx_timestamp, account_id=account_id_proto)


def test_constructor_for_token_cancel_airdrop(mock_account_ids):
    """Test constructor of TokenCancelAirdropTransaction"""
    sender, receiver, _, token_id_1, token_id_2 = mock_account_ids
    nft_id = NftId(token_id_2, 10)
    pending_airdrops = [
        PendingAirdropId(sender_id=sender, receiver_id=receiver, token_id=token_id_1),
        PendingAirdropId(sender_id=sender, receiver_id=receiver, nft_id=nft_id),
    ]
    # Without any param
    cancel_airdrop_tx_1 = TokenCancelAirdropTransaction()
    assert cancel_airdrop_tx_1.pending_airdrops == []

    # With default list of pending airdrops id
    cancel_airdrop_tx_2 = TokenCancelAirdropTransaction(pending_airdrops=pending_airdrops)
    assert len(cancel_airdrop_tx_2.pending_airdrops) == 2
    assert cancel_airdrop_tx_2.pending_airdrops == pending_airdrops


def test_build_transaction_body(mock_account_ids):
    """Test building the token cancel airdrop transaction body with valid params."""
    sender_id, receiver_id, node_account_id, token_id_1, token_id_2 = mock_account_ids
    nft_id = NftId(token_id_2, 10)

    token_pending_airdrop = PendingAirdropId(sender_id=sender_id, receiver_id=receiver_id, token_id=token_id_1)
    nft_pending_airdrop = PendingAirdropId(sender_id=sender_id, receiver_id=receiver_id, nft_id=nft_id)

    cancel_airdrop_tx = TokenCancelAirdropTransaction()
    cancel_airdrop_tx.add_pending_airdrop(token_pending_airdrop)
    cancel_airdrop_tx.add_pending_airdrop(nft_pending_airdrop)
    cancel_airdrop_tx.transaction_id = generate_transaction_id(sender_id)
    cancel_airdrop_tx.set_node_account_ids([node_account_id])
    transaction_body = cancel_airdrop_tx.build_transaction_body()

    assert len(transaction_body.tokenCancelAirdrop.pending_airdrops) == 2
    pending_airdrops = transaction_body.tokenCancelAirdrop.pending_airdrops

    assert pending_airdrops[0].sender_id.shardNum == sender_id.shard
    assert pending_airdrops[0].sender_id.realmNum == sender_id.realm
    assert pending_airdrops[0].sender_id.accountNum == sender_id.num
    assert pending_airdrops[0].receiver_id.shardNum == receiver_id.shard
    assert pending_airdrops[0].receiver_id.realmNum == receiver_id.realm
    assert pending_airdrops[0].receiver_id.accountNum == receiver_id.num
    assert pending_airdrops[0].fungible_token_type.shardNum == token_id_1.shard
    assert pending_airdrops[0].fungible_token_type.realmNum == token_id_1.realm
    assert pending_airdrops[0].fungible_token_type.tokenNum == token_id_1.num
    assert pending_airdrops[0].HasField("non_fungible_token") == False

    assert pending_airdrops[1].sender_id.shardNum == sender_id.shard
    assert pending_airdrops[1].sender_id.realmNum == sender_id.realm
    assert pending_airdrops[1].sender_id.accountNum == sender_id.num
    assert pending_airdrops[1].receiver_id.shardNum == receiver_id.shard
    assert pending_airdrops[1].receiver_id.realmNum == receiver_id.realm
    assert pending_airdrops[1].receiver_id.accountNum == receiver_id.num
    assert pending_airdrops[1].non_fungible_token.serial_number == 10
    assert pending_airdrops[1].non_fungible_token.token_ID.shardNum == token_id_2.shard
    assert pending_airdrops[1].non_fungible_token.token_ID.realmNum == token_id_2.realm
    assert pending_airdrops[1].non_fungible_token.token_ID.tokenNum == token_id_2.num
    assert pending_airdrops[1].HasField("fungible_token_type") == False


def test_transaction_for_invalid_params(mock_account_ids):
    """Test building the token cancel airdrop transaction body with invalid params."""
    sender_id, receiver_id, node_account_id, token_id, _ = mock_account_ids
    sample_pending_airdrop = PendingAirdropId(
        sender_id=sender_id,
        receiver_id=receiver_id,
        token_id=token_id,
    )

    cancel_airdrop_tx_1 = TokenCancelAirdropTransaction()
    cancel_airdrop_tx_1.transaction_id = generate_transaction_id(sender_id)
    cancel_airdrop_tx_1.set_node_account_ids([node_account_id])

    transaction_body = cancel_airdrop_tx_1.build_transaction_body()

    assert len(transaction_body.tokenCancelAirdrop.pending_airdrops) == 0

    cancel_airdrop_tx_2 = TokenCancelAirdropTransaction()
    for _ in range(11):
        cancel_airdrop_tx_2.add_pending_airdrop(sample_pending_airdrop)

    cancel_airdrop_tx_2.transaction_id = generate_transaction_id(sender_id)
    cancel_airdrop_tx_2.set_node_account_ids([node_account_id])

    transaction_body = cancel_airdrop_tx_2.build_transaction_body()

    assert len(transaction_body.tokenCancelAirdrop.pending_airdrops) == 11


def test_set_pending_airdrops(mock_account_ids):
    """Test set_pending_airdrops() method"""
    sender, receiver, _, token_id_1, token_id_2 = mock_account_ids
    token_pending_airdrop = PendingAirdropId(sender_id=sender, receiver_id=receiver, token_id=token_id_1)
    nft_id = NftId(token_id_2, 10)
    token_pending_airdrop = PendingAirdropId(sender_id=sender, receiver_id=receiver, token_id=token_id_1)
    nft_pending_airdrop = PendingAirdropId(sender_id=sender, receiver_id=receiver, nft_id=nft_id)

    cancel_airdrop_tx = TokenCancelAirdropTransaction()
    assert len(cancel_airdrop_tx.pending_airdrops) == 0

    cancel_airdrop_tx.set_pending_airdrops([token_pending_airdrop, nft_pending_airdrop])
    assert len(cancel_airdrop_tx.pending_airdrops) == 2
    assert cancel_airdrop_tx.pending_airdrops[0].sender_id.shard == sender.shard
    assert cancel_airdrop_tx.pending_airdrops[0].sender_id.realm == sender.realm
    assert cancel_airdrop_tx.pending_airdrops[0].sender_id.num == sender.num
    assert cancel_airdrop_tx.pending_airdrops[0].receiver_id.shard == receiver.shard
    assert cancel_airdrop_tx.pending_airdrops[0].receiver_id.realm == receiver.realm
    assert cancel_airdrop_tx.pending_airdrops[0].receiver_id.num == receiver.num
    assert cancel_airdrop_tx.pending_airdrops[0].token_id.shard == token_id_1.shard
    assert cancel_airdrop_tx.pending_airdrops[0].token_id.realm == token_id_1.realm
    assert cancel_airdrop_tx.pending_airdrops[0].token_id.num == token_id_1.num
    assert cancel_airdrop_tx.pending_airdrops[0].nft_id is None
    assert cancel_airdrop_tx.pending_airdrops[1].sender_id.shard == sender.shard
    assert cancel_airdrop_tx.pending_airdrops[1].sender_id.realm == sender.realm
    assert cancel_airdrop_tx.pending_airdrops[1].sender_id.num == sender.num
    assert cancel_airdrop_tx.pending_airdrops[1].receiver_id.shard == receiver.shard
    assert cancel_airdrop_tx.pending_airdrops[1].receiver_id.realm == receiver.realm
    assert cancel_airdrop_tx.pending_airdrops[1].receiver_id.num == receiver.num
    assert cancel_airdrop_tx.pending_airdrops[1].nft_id.serial_number == 10
    assert cancel_airdrop_tx.pending_airdrops[1].nft_id.token_id.shard == token_id_2.shard
    assert cancel_airdrop_tx.pending_airdrops[1].nft_id.token_id.realm == token_id_2.realm
    assert cancel_airdrop_tx.pending_airdrops[1].nft_id.token_id.num == token_id_2.num
    assert cancel_airdrop_tx.pending_airdrops[1].token_id is None


def test_add_pending_airdrop(mock_account_ids):
    """Test add_pending_airdrop() method"""
    sender, receiver, _, token_id_1, token_id_2 = mock_account_ids
    token_pending_airdrop = PendingAirdropId(sender_id=sender, receiver_id=receiver, token_id=token_id_1)
    nft_id = NftId(token_id_2, 10)
    token_pending_airdrop = PendingAirdropId(sender_id=sender, receiver_id=receiver, token_id=token_id_1)
    nft_pending_airdrop = PendingAirdropId(sender_id=sender, receiver_id=receiver, nft_id=nft_id)

    cancel_airdrop_tx = TokenCancelAirdropTransaction()
    assert len(cancel_airdrop_tx.pending_airdrops) == 0

    cancel_airdrop_tx.add_pending_airdrop(pending_airdrop=token_pending_airdrop)
    cancel_airdrop_tx.add_pending_airdrop(pending_airdrop=nft_pending_airdrop)
    assert len(cancel_airdrop_tx.pending_airdrops) == 2
    assert cancel_airdrop_tx.pending_airdrops[0].sender_id.shard == sender.shard
    assert cancel_airdrop_tx.pending_airdrops[0].sender_id.realm == sender.realm
    assert cancel_airdrop_tx.pending_airdrops[0].sender_id.num == sender.num
    assert cancel_airdrop_tx.pending_airdrops[0].receiver_id.shard == receiver.shard
    assert cancel_airdrop_tx.pending_airdrops[0].receiver_id.realm == receiver.realm
    assert cancel_airdrop_tx.pending_airdrops[0].receiver_id.num == receiver.num
    assert cancel_airdrop_tx.pending_airdrops[0].token_id.shard == token_id_1.shard
    assert cancel_airdrop_tx.pending_airdrops[0].token_id.realm == token_id_1.realm
    assert cancel_airdrop_tx.pending_airdrops[0].token_id.num == token_id_1.num
    assert cancel_airdrop_tx.pending_airdrops[0].nft_id is None
    assert cancel_airdrop_tx.pending_airdrops[1].sender_id.shard == sender.shard
    assert cancel_airdrop_tx.pending_airdrops[1].sender_id.realm == sender.realm
    assert cancel_airdrop_tx.pending_airdrops[1].sender_id.num == sender.num
    assert cancel_airdrop_tx.pending_airdrops[1].receiver_id.shard == receiver.shard
    assert cancel_airdrop_tx.pending_airdrops[1].receiver_id.realm == receiver.realm
    assert cancel_airdrop_tx.pending_airdrops[1].receiver_id.num == receiver.num
    assert cancel_airdrop_tx.pending_airdrops[1].nft_id.serial_number == 10
    assert cancel_airdrop_tx.pending_airdrops[1].nft_id.token_id.shard == token_id_2.shard
    assert cancel_airdrop_tx.pending_airdrops[1].nft_id.token_id.realm == token_id_2.realm
    assert cancel_airdrop_tx.pending_airdrops[1].nft_id.token_id.num == token_id_2.num
    assert cancel_airdrop_tx.pending_airdrops[1].token_id is None


def test_clear_pending_airdrops(mock_account_ids):
    """Test clear_pending_airdrops() method"""
    sender, receiver, _, token_id_1, token_id_2 = mock_account_ids
    token_pending_airdrop = PendingAirdropId(sender_id=sender, receiver_id=receiver, token_id=token_id_1)
    nft_id = NftId(token_id_2, 10)
    token_pending_airdrop = PendingAirdropId(sender_id=sender, receiver_id=receiver, token_id=token_id_1)
    nft_pending_airdrop = PendingAirdropId(sender_id=sender, receiver_id=receiver, nft_id=nft_id)

    cancel_airdrop_tx = TokenCancelAirdropTransaction()
    assert len(cancel_airdrop_tx.pending_airdrops) == 0

    cancel_airdrop_tx.set_pending_airdrops([token_pending_airdrop, nft_pending_airdrop])
    assert len(cancel_airdrop_tx.pending_airdrops) == 2

    cancel_airdrop_tx.clear_pending_airdrops()
    assert len(cancel_airdrop_tx.pending_airdrops) == 0


def test_setters_require_not_frozen(mock_account_ids, mock_client):
    """Test that the pending airdrop setters raise once the transaction is frozen."""
    sender, receiver, _, token_id_1, token_id_2 = mock_account_ids
    token_pending_airdrop = PendingAirdropId(sender_id=sender, receiver_id=receiver, token_id=token_id_1)
    nft_pending_airdrop = PendingAirdropId(sender_id=sender, receiver_id=receiver, nft_id=NftId(token_id_2, 10))

    cancel_airdrop_tx = TokenCancelAirdropTransaction()
    cancel_airdrop_tx.add_pending_airdrop(token_pending_airdrop)
    cancel_airdrop_tx.transaction_id = generate_transaction_id(sender)
    cancel_airdrop_tx.freeze_with(mock_client)

    with pytest.raises(Exception, match="Transaction is immutable"):
        cancel_airdrop_tx.set_pending_airdrops([nft_pending_airdrop])

    with pytest.raises(Exception, match="Transaction is immutable"):
        cancel_airdrop_tx.add_pending_airdrop(nft_pending_airdrop)

    with pytest.raises(Exception, match="Transaction is immutable"):
        cancel_airdrop_tx.clear_pending_airdrops()

    # The list still matches the body bytes built by freeze_with()
    assert cancel_airdrop_tx.pending_airdrops == [token_pending_airdrop]


def test_sign_transaction(mock_account_ids, mock_client):
    """Test signing the token cancel airdrop transaction with a private key."""
    sender, receiver, _, token_id, _ = mock_account_ids
    pending_airdrop = PendingAirdropId(sender_id=sender, receiver_id=receiver, token_id=token_id)

    cancel_airdrop_tx = TokenCancelAirdropTransaction()
    cancel_airdrop_tx.add_pending_airdrop(pending_airdrop)
    cancel_airdrop_tx.transaction_id = generate_transaction_id(sender)

    private_key = MagicMock()
    private_key.sign.return_value = b"signature"
    private_key.public_key().to_bytes_raw.return_value = b"public_key"
    # Freeze the transaction
    cancel_airdrop_tx.freeze_with(mock_client)
    # Sign the transaction
    cancel_airdrop_tx.sign(private_key)

    node_id = mock_client.network.current_node._account_id
    body_bytes = cancel_airdrop_tx._transaction_body_bytes[cancel_airdrop_tx.transaction_id][node_id]

    assert body_bytes in cancel_airdrop_tx._signature_map, "Body bytes should be a key in the signature map dictionary"
    assert len(cancel_airdrop_tx._signature_map[body_bytes].sigPair) == 1
    sig_pair = cancel_airdrop_tx._signature_map[body_bytes].sigPair[0]
    assert sig_pair.pubKeyPrefix == b"public_key"
    assert sig_pair.ed25519 == b"signature"


def test_to_proto(mock_account_ids, mock_client):
    """Test converting the token cancel airdrop transaction to protobuf format after signing."""
    sender, receiver, _, token_id, _ = mock_account_ids
    pending_airdrop = PendingAirdropId(sender_id=sender, receiver_id=receiver, token_id=token_id)

    cancel_airdrop_tx = TokenCancelAirdropTransaction()
    cancel_airdrop_tx.add_pending_airdrop(pending_airdrop)
    cancel_airdrop_tx.transaction_id = generate_transaction_id(sender)

    private_key = MagicMock()
    private_key.sign.return_value = b"signature"
    private_key.public_key().to_bytes_raw.return_value = b"public_key"

    cancel_airdrop_tx.freeze_with(mock_client)
    cancel_airdrop_tx.sign(private_key)
    proto = cancel_airdrop_tx._to_proto()

    assert proto.signedTransactionBytes
    assert len(proto.signedTransactionBytes) > 0


def test_build_scheduled_body(mock_account_ids):
    """Test building a scheduled transaction body for token cancel airdrop transaction."""
    sender_id, receiver_id, _, token_id, token_id_2 = mock_account_ids

    token_pending_airdrop = PendingAirdropId(sender_id=sender_id, receiver_id=receiver_id, token_id=token_id)
    nft_pending_airdrop = PendingAirdropId(sender_id=sender_id, receiver_id=receiver_id, nft_id=NftId(token_id_2, 10))

    cancel_airdrop_tx = TokenCancelAirdropTransaction()
    cancel_airdrop_tx.add_pending_airdrop(token_pending_airdrop)
    cancel_airdrop_tx.add_pending_airdrop(nft_pending_airdrop)

    schedulable_body = cancel_airdrop_tx.build_scheduled_body()

    # Verify the schedulable body has the correct structure and fields
    assert isinstance(schedulable_body, SchedulableTransactionBody)
    assert schedulable_body.HasField("tokenCancelAirdrop")
    assert len(schedulable_body.tokenCancelAirdrop.pending_airdrops) == 2

    # Verify the pending airdrop fields
    proto_pending_airdrop = schedulable_body.tokenCancelAirdrop.pending_airdrops[0]
    assert proto_pending_airdrop.sender_id == sender_id._to_proto()
    assert proto_pending_airdrop.receiver_id == receiver_id._to_proto()
    assert proto_pending_airdrop.fungible_token_type == token_id._to_proto()
    assert proto_pending_airdrop.HasField("non_fungible_token") == False

    proto_pending_airdrop = schedulable_body.tokenCancelAirdrop.pending_airdrops[1]
    assert proto_pending_airdrop.sender_id == sender_id._to_proto()
    assert proto_pending_airdrop.receiver_id == receiver_id._to_proto()
    assert proto_pending_airdrop.non_fungible_token.token_ID == token_id_2._to_proto()
    assert proto_pending_airdrop.non_fungible_token.serial_number == 10
    assert proto_pending_airdrop.HasField("fungible_token_type") == False


def test_token_cancel_airdrop_transaction_from_protobuf(mock_account_ids):
    """TokenCancelAirdropTransaction should deserialize fields from protobuf correctly."""
    sender_id, receiver_id, _, token_id, token_id_2 = mock_account_ids
    token_pending_airdrop = PendingAirdropId(sender_id=sender_id, receiver_id=receiver_id, token_id=token_id)
    nft_pending_airdrop = PendingAirdropId(sender_id=sender_id, receiver_id=receiver_id, nft_id=NftId(token_id_2, 10))

    transaction = TokenCancelAirdropTransaction().set_pending_airdrops([token_pending_airdrop, nft_pending_airdrop])
    body = transaction._build_proto_body()

    transaction_body = TransactionBody()
    transaction_body.tokenCancelAirdrop.CopyFrom(body)

    parsed = TokenCancelAirdropTransaction._from_protobuf(transaction_body)

    assert len(parsed.pending_airdrops) == 2
    assert parsed.pending_airdrops[0] == token_pending_airdrop
    assert parsed.pending_airdrops[1] == nft_pending_airdrop


def test_token_cancel_airdrop_from_protobuf_empty_body():
    """Test _from_protobuf correctly restores empty body with empty list."""
    tx_body = TransactionBody()
    tx_body.tokenCancelAirdrop.CopyFrom(token_cancel_airdrop_pb2.TokenCancelAirdropTransactionBody())

    restored = TokenCancelAirdropTransaction._from_protobuf(tx_body)
    assert restored.pending_airdrops == []


def test_token_cancel_airdrop_from_protobuf_without_token_cancel_airdrop():
    """Test _from_protobuf correctly handles transaction_body without tokenCancelAirdrop."""
    tx_body = TransactionBody()

    restored = TokenCancelAirdropTransaction._from_protobuf(tx_body)
    assert restored.pending_airdrops == []


def test_token_cancel_airdrop_from_bytes_round_trip(mock_account_ids, token_id, nft_id, mock_client):
    """Test serialization round-trip via Transaction.from_bytes()."""
    sender_id, receiver_id, _, _, _ = mock_account_ids
    token_pending = PendingAirdropId(sender_id=sender_id, receiver_id=receiver_id, token_id=token_id)
    nft_pending = PendingAirdropId(sender_id=sender_id, receiver_id=receiver_id, nft_id=nft_id)

    tx1 = TokenCancelAirdropTransaction().set_pending_airdrops([token_pending, nft_pending])
    tx1.freeze_with(mock_client)
    data = tx1.to_bytes()
    tx2 = Transaction.from_bytes(data)

    assert isinstance(tx2, TokenCancelAirdropTransaction)
    assert len(tx2.pending_airdrops) == 2
    assert tx2.pending_airdrops[0] == token_pending
    assert tx2.pending_airdrops[1] == nft_pending
    assert tx2.to_bytes() == data


def test_token_cancel_airdrop_from_bytes_round_trip_unconfigured(mock_client):
    """Test round-trip preserves unconfigured cancel airdrop transaction with optional fields unset."""
    tx1 = TokenCancelAirdropTransaction()
    tx1.freeze_with(mock_client)
    data = tx1.to_bytes()
    tx2 = Transaction.from_bytes(data)

    assert isinstance(tx2, TokenCancelAirdropTransaction)
    assert tx2.pending_airdrops == []
    assert tx2.to_bytes() == data
