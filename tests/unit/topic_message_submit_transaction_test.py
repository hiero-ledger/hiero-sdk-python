"""Tests for the TopicMessageSubmitTransaction functionality."""

from __future__ import annotations

import re
from unittest.mock import MagicMock, patch

import pytest

from hiero_sdk_python.account.account_id import AccountId
from hiero_sdk_python.consensus.topic_id import TopicId
from hiero_sdk_python.consensus.topic_message_submit_transaction import TopicMessageSubmitTransaction
from hiero_sdk_python.crypto.private_key import PrivateKey
from hiero_sdk_python.exceptions import PrecheckError, ReceiptStatusError
from hiero_sdk_python.hapi.sdk.transaction_list_pb2 import TransactionList
from hiero_sdk_python.hapi.services import (
    consensus_submit_message_pb2,
    response_header_pb2,
    response_pb2,
    timestamp_pb2,
    transaction_get_receipt_pb2,
    transaction_pb2,
    transaction_receipt_pb2,
    transaction_response_pb2,
)
from hiero_sdk_python.hapi.services.schedulable_transaction_body_pb2 import (
    SchedulableTransactionBody,
)
from hiero_sdk_python.response_code import ResponseCode
from hiero_sdk_python.schedule.schedule_create_transaction import ScheduleCreateTransaction
from hiero_sdk_python.tokens.custom_fixed_fee import CustomFixedFee
from hiero_sdk_python.transaction.custom_fee_limit import CustomFeeLimit
from hiero_sdk_python.transaction.transaction import Transaction
from hiero_sdk_python.transaction.transaction_id import TransactionId
from hiero_sdk_python.transaction.transaction_receipt import TransactionReceipt
from hiero_sdk_python.transaction.transaction_response import TransactionResponse
from tests.unit.mock_server import mock_hedera_servers


pytestmark = pytest.mark.unit


@pytest.fixture
def message():
    """Fixture to provide a test message."""
    return "Hello from topic submit!"


@pytest.fixture
def custom_fee_limit():
    """Fixture for a CustomFeeLimit object."""
    return CustomFeeLimit()


def _round_trip(tx, signed=False):
    """Return a restored transaction after checking common fields, signatures, and byte identity."""
    tx.set_transaction_id(TransactionId.from_string("0.0.2@1700000000.123"))
    tx.set_node_account_ids([AccountId(0, 0, 3), AccountId(0, 0, 4)])
    tx.set_transaction_memo("Outer transaction memo")
    tx.transaction_fee = 12345678
    tx.freeze()

    if signed:
        tx.sign(PrivateKey.generate_ed25519())

    encoded = tx.to_bytes()
    restored = Transaction.from_bytes(encoded)

    assert type(restored) is type(tx)
    assert restored.memo == tx.memo
    assert restored.transaction_id == tx.transaction_id
    assert restored.transaction_fee == tx.transaction_fee
    assert restored._transaction_body_bytes == tx._transaction_body_bytes
    assert restored._signature_map == tx._signature_map
    assert restored.to_bytes() == encoded
    return restored


def test_constructor_and_setters(topic_id, message, custom_fee_limit):
    """Test constructor and all setter methods."""
    max_chunks = 2
    chunk_size = 128

    # Test constructor with parameters
    tx = TopicMessageSubmitTransaction(topic_id=topic_id, message=message, chunk_size=chunk_size, max_chunks=max_chunks)
    assert tx.topic_id == topic_id
    assert tx.message == message
    assert tx.chunk_size == chunk_size
    assert tx.max_chunks == max_chunks

    # Test constructor with default values
    tx_default = TopicMessageSubmitTransaction()
    assert tx_default.topic_id is None
    assert tx_default.message is None
    assert tx_default.chunk_size == 1024
    assert tx_default.max_chunks == 20

    # Test set_topic_id
    result = tx_default.set_topic_id(topic_id)
    assert tx_default.topic_id == topic_id
    assert result is tx_default

    # Test set_message
    result = tx_default.set_message(message)
    assert tx_default.message == message
    assert result is tx_default

    # Test set_chunk_size
    result = tx_default.set_chunk_size(chunk_size)
    assert tx_default.chunk_size == chunk_size
    assert result is tx_default

    # Test set_max_chunks
    result = tx_default.set_max_chunks(max_chunks)
    assert tx_default.max_chunks == max_chunks
    assert result is tx_default

    # Test set_custom_fee_limits
    custom_fee_limits = [custom_fee_limit]
    result = tx_default.set_custom_fee_limits(custom_fee_limits)
    assert tx_default.custom_fee_limits == custom_fee_limits
    assert result is tx_default

    # Test set_custom_fee_limits to empty list
    result = tx_default.set_custom_fee_limits([])
    assert tx_default.custom_fee_limits == []
    assert result is tx_default

    # Test add_custom_fee_limit
    result = tx_default.add_custom_fee_limit(custom_fee_limit)
    assert len(tx_default.custom_fee_limits) == 1
    assert tx_default.custom_fee_limits[0] == custom_fee_limit
    assert result is tx_default

    # Test clear_custom_fee_limits
    result = tx_default.clear_custom_fee_limits()
    assert tx_default.custom_fee_limits == []
    assert result is tx_default


def test_set_methods_require_not_frozen(mock_client, topic_id, message, custom_fee_limit):
    """Test that setter methods raise exception when transaction is frozen."""
    max_chunks = 2
    chunk_size = 128

    tx = TopicMessageSubmitTransaction(topic_id=topic_id, message=message)
    tx.freeze_with(mock_client)

    test_cases = [
        ("set_topic_id", topic_id),
        ("set_message", message),
        ("set_custom_fee_limits", [custom_fee_limit]),
        ("add_custom_fee_limit", custom_fee_limit),
        ("set_chunk_size", chunk_size),
        ("set_max_chunks", max_chunks),
    ]

    for method_name, value in test_cases:
        with pytest.raises(Exception, match="Transaction is immutable; it has been frozen"):
            getattr(tx, method_name)(value)


def test_clear_custom_fee_limits_requires_not_frozen(mock_client, topic_id, message, custom_fee_limit):
    """Test that clear_custom_fee_limits() raises when the transaction is frozen."""
    tx = TopicMessageSubmitTransaction(topic_id=topic_id, message=message)
    tx.add_custom_fee_limit(custom_fee_limit)
    tx.freeze_with(mock_client)

    with pytest.raises(Exception, match="Transaction is immutable; it has been frozen"):
        tx.clear_custom_fee_limits()


def test_method_chaining(topic_id, message, custom_fee_limit):
    """Test method chaining functionality."""
    tx = TopicMessageSubmitTransaction()
    max_chunks = 2
    chunk_size = 128

    result = (
        tx.set_topic_id(topic_id)
        .set_message(message)
        .set_custom_fee_limits([custom_fee_limit])
        .add_custom_fee_limit(custom_fee_limit)
        .set_chunk_size(chunk_size)
        .set_max_chunks(max_chunks)
    )

    assert result is tx
    assert tx.topic_id == topic_id
    assert tx.message == message
    assert len(tx.custom_fee_limits) == 2
    assert tx.chunk_size == chunk_size
    assert tx.max_chunks == max_chunks

    result = tx.clear_custom_fee_limits()
    assert result is tx
    assert tx.custom_fee_limits == []


def test_get_method():
    """Test retrieving the gRPC method for the transaction."""
    tx = TopicMessageSubmitTransaction()

    mock_channel = MagicMock()
    mock_topic_stub = MagicMock()
    mock_channel.topic = mock_topic_stub

    method = tx._get_method(mock_channel)

    assert method.query is None
    assert method.transaction == mock_topic_stub.submitMessage


# This test uses fixtures (topic_id, message) as parameters
def test_build_scheduled_body(topic_id, message):
    """Test building a schedulable TopicMessageSubmitTransaction body."""
    # Create transaction with all required fields
    tx = TopicMessageSubmitTransaction()
    tx.set_topic_id(topic_id)
    tx.set_message(message)

    # Build the scheduled body
    schedulable_body = tx.build_scheduled_body()

    # Verify the correct type is returned
    assert isinstance(schedulable_body, SchedulableTransactionBody)

    # Verify the transaction was built with topic message submit type
    assert schedulable_body.HasField("consensusSubmitMessage")

    # Verify fields in the schedulable body
    assert schedulable_body.consensusSubmitMessage.topicID.topicNum == 1234
    assert schedulable_body.consensusSubmitMessage.message == bytes(message, "utf-8")


# This test uses fixtures (topic_id, message) as parameters
def test_execute_topic_message_submit_transaction(topic_id, message):
    """Test executing the TopicMessageSubmitTransaction successfully with mock server."""
    # Create success response for the transaction submission
    tx_response = transaction_response_pb2.TransactionResponse(nodeTransactionPrecheckCode=ResponseCode.OK)

    # Create receipt response with SUCCESS status
    receipt_response = response_pb2.Response(
        transactionGetReceipt=transaction_get_receipt_pb2.TransactionGetReceiptResponse(
            header=response_header_pb2.ResponseHeader(nodeTransactionPrecheckCode=ResponseCode.OK),
            receipt=transaction_receipt_pb2.TransactionReceipt(status=ResponseCode.SUCCESS),
        )
    )

    response_sequences = [
        [tx_response, receipt_response],
    ]

    with mock_hedera_servers(response_sequences) as client:
        tx = TopicMessageSubmitTransaction().set_topic_id(topic_id).set_message(message)

        try:
            receipt = tx.execute(client)
        except Exception as e:
            pytest.fail(f"Should not raise exception, but raised: {e}")

        # Verify the receipt contains the expected values
        assert receipt.status == ResponseCode.SUCCESS


# This test uses fixture topic_id as parameter
def test_topic_message_submit_transaction_with_large_message(topic_id):
    """Test sending a large message (multi-chunk, same node)."""
    # Create a large message (just under the typical 4KB limit)
    large_message = "A" * 4000

    # Create a single node response sequence for all chunks
    tx_response = transaction_response_pb2.TransactionResponse(nodeTransactionPrecheckCode=ResponseCode.OK)

    receipt_response = response_pb2.Response(
        transactionGetReceipt=transaction_get_receipt_pb2.TransactionGetReceiptResponse(
            header=response_header_pb2.ResponseHeader(nodeTransactionPrecheckCode=ResponseCode.OK),
            receipt=transaction_receipt_pb2.TransactionReceipt(status=ResponseCode.SUCCESS),
        )
    )

    # For simplicity, assume 4 chunks are required
    # All chunks go to the same node, so repeat the same responses for that node
    response_sequence = [tx_response, receipt_response] * 4  # 4 chunks

    with mock_hedera_servers([response_sequence]) as client:
        tx = TopicMessageSubmitTransaction().set_topic_id(topic_id).set_message(large_message).freeze_with(client)

        try:
            receipt = tx.execute(client)
        except Exception as e:
            pytest.fail(f"Should not raise exception, but raised: {e}")

        # Verify the receipt contains the expected values
        assert receipt.status == ResponseCode.SUCCESS


def test_topic_message_submit_execute_all_multi_chunk_success(topic_id):
    """Test multi-chunk transaction should return list of receipts for each chunk."""
    # Create a large message (just under the typical 4KB limit)
    large_message = "A" * 4000

    # Create a single node response sequence for all chunks
    tx_response = transaction_response_pb2.TransactionResponse(nodeTransactionPrecheckCode=ResponseCode.OK)

    receipt_response = response_pb2.Response(
        transactionGetReceipt=transaction_get_receipt_pb2.TransactionGetReceiptResponse(
            header=response_header_pb2.ResponseHeader(nodeTransactionPrecheckCode=ResponseCode.OK),
            receipt=transaction_receipt_pb2.TransactionReceipt(status=ResponseCode.SUCCESS),
        )
    )

    # For simplicity, assume 4 chunks are required
    # All chunks go to the same node, so repeat the same responses for that node
    response_sequence = [tx_response, receipt_response] * 4  # 4 chunks

    with mock_hedera_servers([response_sequence]) as client:
        tx = TopicMessageSubmitTransaction().set_topic_id(topic_id).set_message(large_message).freeze_with(client)

        try:
            receipts = tx.execute_all(client)
        except Exception as e:
            pytest.fail(f"Should not raise exception, but raised: {e}")

        assert isinstance(receipts, list)
        assert len(receipts) == 4
        for receipt in receipts:
            assert receipt.status == ResponseCode.SUCCESS


def test_topic_message_submit_execute_all_single_chunk(topic_id):
    """Test single chunk transaction should return list with one receipt."""
    message = "Hello Hiero"

    tx_response = transaction_response_pb2.TransactionResponse(nodeTransactionPrecheckCode=ResponseCode.OK)

    receipt_response = response_pb2.Response(
        transactionGetReceipt=transaction_get_receipt_pb2.TransactionGetReceiptResponse(
            header=response_header_pb2.ResponseHeader(nodeTransactionPrecheckCode=ResponseCode.OK),
            receipt=transaction_receipt_pb2.TransactionReceipt(status=ResponseCode.SUCCESS),
        )
    )

    response_sequence = [tx_response, receipt_response]

    with mock_hedera_servers([response_sequence]) as client:
        tx = TopicMessageSubmitTransaction().set_topic_id(topic_id).set_message(message).freeze_with(client)

        try:
            receipts = tx.execute_all(client)
        except Exception as e:
            pytest.fail(f"Should not raise exception, but raised: {e}")

        # Verify the receipt contains the expected values
        assert isinstance(receipts, list)
        assert len(receipts) == 1
        for receipt in receipts:
            assert receipt.status == ResponseCode.SUCCESS


def test_topic_message_submit_execute_without_wait_for_receipt(topic_id):
    """Test should return TransactionResponse when wait_for_receipt=False."""
    message = "Hello Hiero"

    tx_response = transaction_response_pb2.TransactionResponse(nodeTransactionPrecheckCode=ResponseCode.OK)

    response_sequence = [tx_response]  # No receipt

    with mock_hedera_servers([response_sequence]) as client:
        tx = TopicMessageSubmitTransaction().set_topic_id(topic_id).set_message(message).freeze_with(client)

        response = tx.execute(client, wait_for_receipt=False)

        assert isinstance(response, TransactionResponse)


def test_topic_message_submit_execute_with_wait_for_receipt(topic_id):
    """Test should return TransactionReceipt when wait_for_receipt=True."""
    message = "Hello Hiero"

    tx_response = transaction_response_pb2.TransactionResponse(nodeTransactionPrecheckCode=ResponseCode.OK)

    receipt_response = response_pb2.Response(
        transactionGetReceipt=transaction_get_receipt_pb2.TransactionGetReceiptResponse(
            header=response_header_pb2.ResponseHeader(nodeTransactionPrecheckCode=ResponseCode.OK),
            receipt=transaction_receipt_pb2.TransactionReceipt(status=ResponseCode.SUCCESS),
        )
    )

    response_sequence = [tx_response, receipt_response]

    with mock_hedera_servers([response_sequence]) as client:
        tx = TopicMessageSubmitTransaction().set_topic_id(topic_id).set_message(message).freeze_with(client)

        response = tx.execute(client, wait_for_receipt=True)

        assert isinstance(response, TransactionReceipt)


def test_topic_message_submit_execute_all_without_wait_for_receipt(topic_id):
    """Test should return list of TransactionResponse when wait_for_receipt=False."""
    message = "Hello Hiero"

    tx_response = transaction_response_pb2.TransactionResponse(nodeTransactionPrecheckCode=ResponseCode.OK)

    response_sequence = [tx_response]  # No receipt

    with mock_hedera_servers([response_sequence]) as client:
        tx = TopicMessageSubmitTransaction().set_topic_id(topic_id).set_message(message).freeze_with(client)

        responses = tx.execute_all(client, wait_for_receipt=False)

        assert isinstance(responses, list)
        assert isinstance(responses[0], TransactionResponse)


def test_topic_message_submit_execute_all_with_wait_for_receipt(topic_id):
    """Test should return list of TransactionReceipt when wait_for_receipt=True."""
    message = "Hello Hiero"

    tx_response = transaction_response_pb2.TransactionResponse(nodeTransactionPrecheckCode=ResponseCode.OK)

    receipt_response = response_pb2.Response(
        transactionGetReceipt=transaction_get_receipt_pb2.TransactionGetReceiptResponse(
            header=response_header_pb2.ResponseHeader(nodeTransactionPrecheckCode=ResponseCode.OK),
            receipt=transaction_receipt_pb2.TransactionReceipt(status=ResponseCode.SUCCESS),
        )
    )

    response_sequence = [tx_response, receipt_response]

    with mock_hedera_servers([response_sequence]) as client:
        tx = TopicMessageSubmitTransaction().set_topic_id(topic_id).set_message(message).freeze_with(client)

        responses = tx.execute_all(client, wait_for_receipt=True)

        assert isinstance(responses, list)
        assert isinstance(responses[0], TransactionReceipt)


def test_topic_message_submit_execute_throw_error_when_transaction_fails(topic_id):
    """Test execute tx should throw error if transaction fails."""
    tx_response = transaction_response_pb2.TransactionResponse(
        nodeTransactionPrecheckCode=ResponseCode.INSUFFICIENT_TX_FEE
    )

    response_sequence = [tx_response]
    with mock_hedera_servers([response_sequence]) as client:
        tx = TopicMessageSubmitTransaction().set_topic_id(topic_id).set_message("Hello Hiero").freeze_with(client)

        with pytest.raises(PrecheckError, match="Transaction failed precheck"):
            tx.execute(client)


def test_topic_message_submit_execute_all_throw_error_when_transaction_fails(topic_id):
    """Test execute_all tx should throw error if transaction fails."""
    tx_response = transaction_response_pb2.TransactionResponse(
        nodeTransactionPrecheckCode=ResponseCode.INSUFFICIENT_TX_FEE
    )

    response_sequence = [tx_response]
    with mock_hedera_servers([response_sequence]) as client:
        tx = TopicMessageSubmitTransaction().set_topic_id(topic_id).set_message("Hello Hiero").freeze_with(client)

        with pytest.raises(PrecheckError, match="Transaction failed precheck"):
            tx.execute_all(client)


def test_topic_submit_execute_all_raises_error_with_validation(topic_id):
    """Test execute_all raises error when validate_status is True and a chunk fails."""
    message = "Hello Hiero"

    tx_response = transaction_response_pb2.TransactionResponse(nodeTransactionPrecheckCode=ResponseCode.OK)

    receipt_response = response_pb2.Response(
        transactionGetReceipt=transaction_get_receipt_pb2.TransactionGetReceiptResponse(
            header=response_header_pb2.ResponseHeader(nodeTransactionPrecheckCode=ResponseCode.OK),
            receipt=transaction_receipt_pb2.TransactionReceipt(status=ResponseCode.INVALID_SIGNATURE),
        )
    )

    response_sequence = [tx_response, receipt_response]

    with mock_hedera_servers([response_sequence]) as client:
        tx = TopicMessageSubmitTransaction().set_topic_id(topic_id).set_message(message).freeze_with(client)

        with pytest.raises(ReceiptStatusError) as e:
            tx.execute_all(client, validate_status=True)

        assert e.value.status == ResponseCode.INVALID_SIGNATURE


def test_topic_submit_execute_all_returns_failed_receipt_by_default(topic_id):
    """Test execute_all returns failing receipts normally when validation is disabled."""
    message = "A" * 1024

    tx_response = transaction_response_pb2.TransactionResponse(nodeTransactionPrecheckCode=ResponseCode.OK)

    receipt_response = response_pb2.Response(
        transactionGetReceipt=transaction_get_receipt_pb2.TransactionGetReceiptResponse(
            header=response_header_pb2.ResponseHeader(nodeTransactionPrecheckCode=ResponseCode.OK),
            receipt=transaction_receipt_pb2.TransactionReceipt(status=ResponseCode.INVALID_SIGNATURE),
        )
    )

    response_sequence = [tx_response, receipt_response] * 4  # 4 chunks

    with mock_hedera_servers([response_sequence]) as client:
        tx = TopicMessageSubmitTransaction().set_topic_id(topic_id).set_message(message).freeze_with(client)

        receipt = tx.execute_all(client)

        assert receipt[0].status == ResponseCode.INVALID_SIGNATURE


def test_topic_submit_execute_raises_error_with_validation(topic_id):
    """Test execute raises error for failing messages when validate_status is True."""
    message = "A" * 1024

    tx_response = transaction_response_pb2.TransactionResponse(nodeTransactionPrecheckCode=ResponseCode.OK)

    receipt_response = response_pb2.Response(
        transactionGetReceipt=transaction_get_receipt_pb2.TransactionGetReceiptResponse(
            header=response_header_pb2.ResponseHeader(nodeTransactionPrecheckCode=ResponseCode.OK),
            receipt=transaction_receipt_pb2.TransactionReceipt(status=ResponseCode.INVALID_SIGNATURE),
        )
    )

    response_sequence = [tx_response, receipt_response] * 4

    with mock_hedera_servers([response_sequence]) as client:
        tx = TopicMessageSubmitTransaction().set_topic_id(topic_id).set_message(message).freeze_with(client)

        with pytest.raises(ReceiptStatusError) as e:
            tx.execute(client, validate_status=True)

        assert e.value.status == ResponseCode.INVALID_SIGNATURE


def test_topic_submit_execute_returns_failed_receipt_by_default(topic_id):
    """Test execute returns the failing receipt by default when validation is disabled."""
    message = "Hello Hiero"

    tx_response = transaction_response_pb2.TransactionResponse(nodeTransactionPrecheckCode=ResponseCode.OK)

    receipt_response = response_pb2.Response(
        transactionGetReceipt=transaction_get_receipt_pb2.TransactionGetReceiptResponse(
            header=response_header_pb2.ResponseHeader(nodeTransactionPrecheckCode=ResponseCode.OK),
            receipt=transaction_receipt_pb2.TransactionReceipt(status=ResponseCode.INVALID_SIGNATURE),
        )
    )

    response_sequence = [tx_response, receipt_response]

    with mock_hedera_servers([response_sequence]) as client:
        tx = TopicMessageSubmitTransaction().set_topic_id(topic_id).set_message(message).freeze_with(client)

        receipt = tx.execute(client)

        assert receipt.status == ResponseCode.INVALID_SIGNATURE


def test_topic_submit_message_raises_error_on_freeze(topic_id):
    """Test transaction raises error on freeze when the transaction_id and node_id not set"""
    tx = TopicMessageSubmitTransaction().set_topic_id(topic_id).set_message("Hello Hiero")

    with pytest.raises(ValueError):
        tx.freeze()


def test_chunk_transaction_id_nanosecond_overflow(topic_id):
    """Test that multi-chunk transaction IDs handle nanosecond overflow correctly."""
    base_seconds = 1770911831
    base_nanos = 999_999_999

    start_timestamp = timestamp_pb2.Timestamp(seconds=base_seconds, nanos=base_nanos)
    tx_id = TransactionId(account_id=AccountId(0, 0, 2), valid_start=start_timestamp)

    tx = (
        TopicMessageSubmitTransaction()
        .set_topic_id(topic_id)
        .set_message("a" * 20)
        .set_chunk_size(10)
        .set_transaction_id(tx_id)
        .set_node_account_ids([AccountId(0, 0, 3)])
        .freeze()
    )

    # First chunk is exactly equal initial ID
    assert tx._transaction_ids.get(0).valid_start.seconds == base_seconds
    assert tx._transaction_ids.get(0).valid_start.nanos == base_nanos

    # Second chunk seconds=base_seconds + 1, nanos=0
    assert tx._transaction_ids.get(1).valid_start.seconds == base_seconds + 1
    assert tx._transaction_ids.get(1).valid_start.nanos == 0


def test_build_proto_body_omits_topic_id_when_not_provided():
    """Test that transaction body created without topic id when no topic id provided."""
    transaction = TopicMessageSubmitTransaction().set_message("Hello Hiero")
    tx_body = transaction._build_proto_body()

    assert tx_body is not None
    assert not tx_body.HasField("topicID")


def test_execute_raises_when_message_is_not_set(topic_id, mock_client):
    """Test that transaction fails when no message is set."""
    transaction = TopicMessageSubmitTransaction().set_topic_id(topic_id)

    with pytest.raises(ValueError, match="Missing required fields: message"):
        transaction.freeze_with(mock_client)


def test_execute_raises_when_message_is_empty(topic_id, mock_client):
    """Test that transaction fails when empty message is set."""
    transaction = TopicMessageSubmitTransaction().set_topic_id(topic_id).set_message("")

    with pytest.raises(ValueError, match="Missing required fields: message"):
        transaction.freeze_with(mock_client)


def test_chunk_info_for_multiple_chunks(topic_id, mock_client):
    """Test chunkInfo is included when total chunks are greater than one."""
    tx = (
        TopicMessageSubmitTransaction().set_topic_id(topic_id).set_chunk_size(10).set_message(bytes(20))  # 2 chunks
    )
    tx.freeze_with(mock_client)

    assert tx._transaction_body_bytes
    for _, node_body_bytes in tx._transaction_body_bytes.items():
        for _, body_bytes in node_body_bytes.items():
            body = transaction_pb2.TransactionBody()
            body.ParseFromString(body_bytes)

            assert body.consensusSubmitMessage.HasField("chunkInfo")


def test_no_chunk_info_for_single_chunk(topic_id, mock_client):
    """Test chunkInfo is not included when there is only one chunk."""
    tx = (
        TopicMessageSubmitTransaction().set_topic_id(topic_id).set_chunk_size(10).set_message(bytes(10))  # 1 chunks
    )
    tx.freeze_with(mock_client)

    assert tx._transaction_body_bytes
    for _, node_body_bytes in tx._transaction_body_bytes.items():
        for _, body_bytes in node_body_bytes.items():
            body = transaction_pb2.TransactionBody()
            body.ParseFromString(body_bytes)

            assert not body.consensusSubmitMessage.HasField("chunkInfo")


def test_body_bytes_for_each_chunk_and_node_on_freeze(mock_client, topic_id):
    """Test transaction body bytes are created for each chunk and network node when freezing with a client."""
    tx = (
        TopicMessageSubmitTransaction().set_topic_id(topic_id).set_chunk_size(10).set_message(bytes(20))  # 2 chunks
    )

    tx.freeze_with(mock_client)

    expected_node_ids = {node._account_id for node in mock_client.network.nodes}

    assert tx._transaction_body_bytes
    assert len(tx._transaction_body_bytes) == 2
    assert set(tx._transaction_body_bytes.keys()) == set(tx._transaction_ids)

    for transaction_id, node_body_bytes in tx._transaction_body_bytes.items():
        assert set(node_body_bytes.keys()) == expected_node_ids

        for node_id, body_bytes in node_body_bytes.items():
            body = transaction_pb2.TransactionBody()
            body.ParseFromString(body_bytes)

            assert body.transactionID == transaction_id._to_proto()
            assert body.nodeAccountID == node_id._to_proto()

    assert tx._transaction_ids._locked is True
    assert tx._transaction_ids.index == 0

    assert tx._node_account_ids._locked is True
    assert tx._node_account_ids.index == 0


def test_body_bytes_for_each_chunk_and_node_on_manual_freeze(topic_id):
    """Test transaction body bytes are created for each chunk and manually configured node ID."""
    node_ids = [AccountId.from_string("0.0.3"), AccountId.from_string("0.0.4")]
    tx = (
        TopicMessageSubmitTransaction().set_topic_id(topic_id).set_chunk_size(10).set_message(bytes(20))  # 2 chunks
    )
    tx.set_node_account_ids(node_ids)
    tx.set_transaction_id(TransactionId.generate(AccountId.from_string("0.0.3")))
    tx.freeze()

    assert tx._transaction_body_bytes
    assert len(tx._transaction_body_bytes) == 2
    assert set(tx._transaction_body_bytes.keys()) == set(tx._transaction_ids)

    for transaction_id, node_body_bytes in tx._transaction_body_bytes.items():
        assert set(node_body_bytes.keys()) == set(node_ids)

        for node_id, body_bytes in node_body_bytes.items():
            body = transaction_pb2.TransactionBody()
            body.ParseFromString(body_bytes)

            assert body.transactionID == transaction_id._to_proto()
            assert body.nodeAccountID == node_id._to_proto()

    assert tx._transaction_ids._locked is True
    assert tx._transaction_ids.index == 0

    assert tx._node_account_ids._locked is True
    assert tx._node_account_ids.index == 0


def test_message_submit_transaction_creates_proper_chunk_content(topic_id, mock_client):
    """Test message submit transaction content is correctly added to each chunk transaction."""
    message = "ABCD"
    tx = (
        TopicMessageSubmitTransaction()
        .set_topic_id(topic_id)
        .set_message(message)
        .set_chunk_size(1)  # intentionally one so we can check the content
    )

    tx.freeze_with(mock_client)

    transaction_bytes = tx._transaction_body_bytes
    assert len(transaction_bytes) == 4
    assert len(set(tx._transaction_ids)) == 4

    expected = ["A", "B", "C", "D"]

    for index, transaction_id in enumerate(tx._transaction_ids):
        for node_bytes in transaction_bytes[transaction_id].values():
            body = transaction_pb2.TransactionBody()
            body.ParseFromString(node_bytes)

            proto = body.consensusSubmitMessage
            assert proto.HasField("chunkInfo")
            assert proto.chunkInfo.initialTransactionID == tx._initial_transaction_id._to_proto()
            assert proto.chunkInfo.total == 4  # no of chunks
            assert proto.chunkInfo.number == index + 1
            assert body.consensusSubmitMessage.message.decode("utf-8") == expected[index]
            assert body.transactionID == transaction_id._to_proto()


def test_message_submit_transaction_create_proper_content(topic_id, mock_client):
    """Test message submit transaction content is correctly added to transaction."""
    message = "ABCD"
    tx = TopicMessageSubmitTransaction().set_topic_id(topic_id).set_message(message).set_chunk_size(1024)

    tx.freeze_with(mock_client)

    transaction_bytes = tx._transaction_body_bytes
    assert len(transaction_bytes) == 1
    assert len(set(tx._transaction_ids)) == 1

    transaction_id = tx._transaction_ids.current

    for node_bytes in transaction_bytes[transaction_id].values():
        body = transaction_pb2.TransactionBody()
        body.ParseFromString(node_bytes)

        proto = body.consensusSubmitMessage
        assert not proto.HasField("chunkInfo")
        assert body.consensusSubmitMessage.message.decode("utf-8") == message
        assert body.transactionID == transaction_id._to_proto()


def test_schedule_transaction_rejects_message_exceeding_chunk_size(topic_id):
    """Test that scheduling fails when the message requires multiple chunks."""
    tx = TopicMessageSubmitTransaction().set_topic_id(topic_id).set_chunk_size(10).set_message(bytes(20))

    with pytest.raises(
        RuntimeError,
        match=re.escape(
            f"Cannot schedule TopicMessageSubmitTransaction because the message "
            f"requires {tx._total_chunks} chunks (chunk size: {tx.chunk_size} bytes)"
        ),
    ):
        tx.schedule()


def test_manual_frezee_generate_all_transaction_body_bytes(topic_id):
    """Test freeze() generate all required transaction body bytes."""
    transaction_id = TransactionId.generate(AccountId(0, 0, 1))
    node_account_ids = [AccountId(0, 0, 4), AccountId(0, 0, 5)]

    message = "A" * 20  # will create 2 chunks

    transaction = (
        TopicMessageSubmitTransaction()
        .set_topic_id(topic_id)
        .set_chunk_size(10)
        .set_message(message)
        .set_transaction_id(transaction_id)
        .set_node_account_ids(node_account_ids)
    )

    # single transaction_id which is set
    assert len(transaction._transaction_ids) == 1
    assert not transaction._transaction_body_bytes

    transaction.freeze()

    # generated transaction ids == number of chunks i.e 2 (20/10)
    assert len(transaction._transaction_ids) == 2

    transaction_ids = transaction._transaction_ids

    assert transaction_ids.get(0) == transaction_id

    for i, _ in enumerate(transaction_ids):
        assert transaction_ids.get(i).account_id == transaction_id.account_id
        assert transaction_ids.get(i).valid_start.nanos == transaction_id.valid_start.nanos + i

    # create body bytes for each transaction_id and every node_account_ids
    assert len(transaction._transaction_body_bytes) == 2
    for transaction_id in transaction._transaction_ids:
        assert len(transaction._transaction_body_bytes[transaction_id]) == len(node_account_ids)


def test_serialize_chunk_transaction_preserve_signature_map(topic_id):
    """Test serialize chunk transaction preserve signature maps."""
    transaction_id = TransactionId.generate(AccountId(0, 0, 1))
    node_account_ids = [AccountId(0, 0, 4), AccountId(0, 0, 5)]
    key = PrivateKey.generate_ecdsa()

    message = "A" * 20  # will create 2 chunks

    tx1 = (
        TopicMessageSubmitTransaction()
        .set_topic_id(topic_id)
        .set_chunk_size(10)
        .set_message(message)
        .set_transaction_id(transaction_id)
        .set_node_account_ids(node_account_ids)
        .freeze()
        .sign(key)
    )

    assert tx1._signature_map

    for transaction_id in tx1._transaction_ids:
        for node_id in node_account_ids:
            body_bytes = tx1._transaction_body_bytes[transaction_id][node_id]
            sig_pairs = tx1._signature_map[body_bytes].sigPair

            assert len(sig_pairs) == 1

            pubkey_prefixes = {sp.pubKeyPrefix for sp in sig_pairs}
            assert pubkey_prefixes == {key.public_key().to_bytes_raw()}

    # will create transaction_bytes like
    # {tx_id1: {node_id1: bytes, node_id2: bytes}, tx_id2: {node_id1: bytes, node_id2: bytes}}

    tx_bytes = tx1.to_bytes()
    tx2 = Transaction.from_bytes(tx_bytes)

    assert isinstance(tx2, TopicMessageSubmitTransaction)

    assert tx2._signature_map

    for transaction_id in tx2._transaction_ids:
        for node_id in node_account_ids:
            body_bytes = tx2._transaction_body_bytes[transaction_id][node_id]
            sig_pairs = tx2._signature_map[body_bytes].sigPair

            assert len(sig_pairs) == 1

            pubkey_prefixes = {sp.pubKeyPrefix for sp in sig_pairs}
            assert pubkey_prefixes == {key.public_key().to_bytes_raw()}

    assert tx1._transaction_body_bytes == tx2._transaction_body_bytes
    assert tx1._signature_map == tx2._signature_map


def test_signing_serialize_chunk_transaction_sign_all_available_bytes(topic_id):
    """Test that signing the serialize chunk transaction sign all available bytes."""
    transaction_id = TransactionId.generate(AccountId(0, 0, 1))
    node_account_ids = [AccountId(0, 0, 4), AccountId(0, 0, 5)]

    message = "A" * 20  # will create 2 chunks

    tx1 = (
        TopicMessageSubmitTransaction()
        .set_topic_id(topic_id)
        .set_chunk_size(10)
        .set_message(message)
        .set_transaction_id(transaction_id)
        .set_node_account_ids(node_account_ids)
        .freeze()
    )

    assert not tx1._signature_map

    # will create transaction_bytes like
    # {tx_id1: {node_id1: bytes, node_id2: bytes}, tx_id2: {node_id1: bytes, node_id2: bytes}}

    tx_bytes = tx1.to_bytes()
    tx2 = Transaction.from_bytes(tx_bytes)

    assert isinstance(tx2, TopicMessageSubmitTransaction)

    key = PrivateKey.generate_ecdsa()

    tx2.sign(key)

    assert tx2._signature_map
    assert tx1._transaction_body_bytes == tx2._transaction_body_bytes
    assert tx1._signature_map != tx2._signature_map

    for transaction_id in tx2._transaction_ids:
        for node_id in node_account_ids:
            body_bytes = tx2._transaction_body_bytes[transaction_id][node_id]
            sig_pairs = tx2._signature_map[body_bytes].sigPair

            assert len(sig_pairs) == 1

            pubkey_prefixes = {sp.pubKeyPrefix for sp in sig_pairs}
            assert pubkey_prefixes == {key.public_key().to_bytes_raw()}


def test_validate_transaction_bodies_for_chunk_message_submit_tx():
    """Test validation of chunked message submit transaction bodies."""
    # Chunk transaction IDs share the payer and have increasing valid starts, as freeze() generates them
    transaction_id_1 = TransactionId.from_string("0.0.2@1700000000.0")
    transaction_id_2 = TransactionId.from_string("0.0.2@1700000000.1")

    chunk_1 = consensus_submit_message_pb2.ConsensusSubmitMessageTransactionBody(
        topicID=TopicId.from_string("0.0.1")._to_proto(),
        message=b"Hello",
        chunkInfo=consensus_submit_message_pb2.ConsensusMessageChunkInfo(
            initialTransactionID=transaction_id_1._to_proto(), total=2, number=1
        ),
    )

    chunk_2 = consensus_submit_message_pb2.ConsensusSubmitMessageTransactionBody(
        topicID=TopicId.from_string("0.0.1")._to_proto(),
        message=b"World",
        chunkInfo=consensus_submit_message_pb2.ConsensusMessageChunkInfo(
            initialTransactionID=transaction_id_1._to_proto(), total=2, number=2
        ),
    )

    body1 = transaction_pb2.TransactionBody()
    body1.transactionID.CopyFrom(transaction_id_1._to_proto())
    body1.nodeAccountID.CopyFrom(AccountId(0, 0, 3)._to_proto())
    body1.transactionFee = 100
    body1.consensusSubmitMessage.CopyFrom(chunk_1)

    body2 = transaction_pb2.TransactionBody()
    body2.transactionID.CopyFrom(transaction_id_1._to_proto())
    body2.nodeAccountID.CopyFrom(AccountId(0, 0, 4)._to_proto())
    body2.transactionFee = 100
    body2.consensusSubmitMessage.CopyFrom(chunk_1)

    body3 = transaction_pb2.TransactionBody()
    body3.transactionID.CopyFrom(transaction_id_2._to_proto())
    body3.nodeAccountID.CopyFrom(AccountId(0, 0, 3)._to_proto())
    body3.transactionFee = 100
    body3.consensusSubmitMessage.CopyFrom(chunk_2)

    body4 = transaction_pb2.TransactionBody()
    body4.transactionID.CopyFrom(transaction_id_2._to_proto())
    body4.nodeAccountID.CopyFrom(AccountId(0, 0, 4)._to_proto())
    body4.transactionFee = 100
    body4.consensusSubmitMessage.CopyFrom(chunk_2)

    Transaction._validate_transaction_bodies(
        transaction_type="consensusSubmitMessage",
        transaction_ids=[transaction_id_1, transaction_id_2],
        node_ids=[
            AccountId(0, 0, 3),
            AccountId(0, 0, 4),
        ],
        bodies=[body1, body2, body3, body4],
    )


def test_invalid_transaction_bodies_for_chunk_message_submit_tx():
    """Test validation of chunked message submit transaction invalid bodies."""
    transaction_id_1 = TransactionId.generate(AccountId(0, 0, 2))
    transaction_id_2 = TransactionId.generate(AccountId(0, 0, 2))

    chunk_1 = consensus_submit_message_pb2.ConsensusSubmitMessageTransactionBody(
        topicID=TopicId.from_string("0.0.1")._to_proto(),
        message=b"Hello",
        chunkInfo=consensus_submit_message_pb2.ConsensusMessageChunkInfo(
            initialTransactionID=TransactionId.generate(AccountId.from_string("0.0.2"))._to_proto(), total=2, number=1
        ),
    )

    chunk_2 = consensus_submit_message_pb2.ConsensusSubmitMessageTransactionBody(
        topicID=TopicId.from_string("0.0.2")._to_proto(),
        message=b"World",
        chunkInfo=consensus_submit_message_pb2.ConsensusMessageChunkInfo(
            initialTransactionID=TransactionId.generate(AccountId.from_string("0.0.2"))._to_proto(), total=2, number=1
        ),
    )

    body1 = transaction_pb2.TransactionBody()
    body1.transactionID.CopyFrom(transaction_id_1._to_proto())
    body1.nodeAccountID.CopyFrom(AccountId(0, 0, 3)._to_proto())
    body1.transactionFee = 100
    body1.consensusSubmitMessage.CopyFrom(chunk_1)

    body2 = transaction_pb2.TransactionBody()
    body2.transactionID.CopyFrom(transaction_id_1._to_proto())
    body2.nodeAccountID.CopyFrom(AccountId(0, 0, 4)._to_proto())
    body2.transactionFee = 100
    body2.consensusSubmitMessage.CopyFrom(chunk_1)

    body3 = transaction_pb2.TransactionBody()
    body3.transactionID.CopyFrom(transaction_id_2._to_proto())
    body3.nodeAccountID.CopyFrom(AccountId(0, 0, 3)._to_proto())
    body3.transactionFee = 100
    body3.consensusSubmitMessage.CopyFrom(chunk_2)

    body4 = transaction_pb2.TransactionBody()
    body4.transactionID.CopyFrom(transaction_id_2._to_proto())
    body4.nodeAccountID.CopyFrom(AccountId(0, 0, 4)._to_proto())
    body4.transactionFee = 100
    body4.consensusSubmitMessage.CopyFrom(chunk_2)

    with pytest.raises(ValueError, match="Failed to validate transaction bodies"):
        Transaction._validate_transaction_bodies(
            transaction_type="consensusSubmitMessage",
            transaction_ids=[transaction_id_1, transaction_id_2],
            node_ids=[
                AccountId(0, 0, 3),
                AccountId(0, 0, 4),
            ],
            bodies=[body1, body2, body3, body4],
        )


@pytest.mark.parametrize("message", [b"\x00\xffbinary", "Hello 🌍"])
@pytest.mark.parametrize("signed", [False, True])
def test_from_bytes_restores_single_chunk_fields(message, signed):
    """Verify binary and UTF-8 messages, topic IDs, and custom fee limits survive a round trip."""
    limits = [CustomFeeLimit(payer_id=AccountId(0, 0, 77), custom_fees=[CustomFixedFee(amount=13)])]
    tx = TopicMessageSubmitTransaction(topic_id=TopicId(0, 0, 123), message=message).set_custom_fee_limits(limits)

    restored = _round_trip(tx, signed)

    assert restored.topic_id == TopicId(0, 0, 123)
    assert restored.message == (message.encode("utf-8") if isinstance(message, str) else message)
    assert restored.custom_fee_limits == limits
    assert restored.get_required_chunks() == 1


def test_from_bytes_preserves_absent_topic_id():
    """Verify a missing topic ID remains None while the message is preserved."""
    tx = TopicMessageSubmitTransaction(message=b"Message without topic ID")
    restored = _round_trip(tx)

    assert restored.topic_id is None
    assert restored.message == b"Message without topic ID"
    assert restored.custom_fee_limits == []


def test_from_protobuf_preserves_empty_fields():
    """Verify an empty submit body restores empty message bytes and unset optional fields."""
    body = transaction_pb2.TransactionBody()
    body.consensusSubmitMessage.SetInParent()

    restored = TopicMessageSubmitTransaction._from_protobuf(body)

    assert restored.topic_id is None
    assert restored.message == b""
    assert restored.custom_fee_limits == []
    assert restored.get_required_chunks() == 1


@pytest.mark.parametrize("signed", [False, True])
@pytest.mark.parametrize(
    "message, chunk_size, expected_message, frozen_chunks",
    [
        (b"AAAABBBBCCCC", 4, b"AAAA", 3),
        (b"x" * 1500, 1500, b"x" * 1500, 1),
    ],
)
def test_from_bytes_preserves_frozen_chunks(message, chunk_size, expected_message, frozen_chunks, signed):
    """Match FileAppednTransaction's first-body inspection behavior."""
    tx = TopicMessageSubmitTransaction(
        topic_id=TopicId(0, 0, 123),
        message=message,
        chunk_size=chunk_size,
        max_chunks=7,
    )

    restored = _round_trip(tx, signed)

    assert restored.topic_id == tx.topic_id
    assert restored.message == expected_message
    assert len(restored._transaction_ids) == frozen_chunks
    assert restored.chunk_size == 1024
    assert restored.max_chunks == 20

    serialized = TransactionList.FromString(restored.to_bytes())
    assert len(serialized.transaction_list) == frozen_chunks * 2


def test_build_scheduled_body_rejects_multi_chunk_topic_message(topic_id: TopicId) -> None:
    """Calling build_scheduled_body() directly on a multi-chunk transaction must raise."""
    tx = (
        TopicMessageSubmitTransaction()
        .set_topic_id(topic_id)
        .set_chunk_size(16)
        .set_message("A" * 100)  # ceil(100 / 16) == 7 chunks
        .set_transaction_id(TransactionId.from_string("0.0.1@1700000000.0"))
        .set_node_account_ids([AccountId(0, 0, 3)])
    )

    with pytest.raises(RuntimeError, match="requires 7 chunks"):
        tx.build_scheduled_body()


def test_set_scheduled_transaction_rejects_multi_chunk(topic_id: TopicId) -> None:
    """The ScheduleCreateTransaction entry point must also reject multi-chunk bodies."""
    tx = (
        TopicMessageSubmitTransaction()
        .set_topic_id(topic_id)
        .set_chunk_size(16)
        .set_message("A" * 100)  # ceil(100 / 16) == 7 chunks
        .set_transaction_id(TransactionId.from_string("0.0.1@1700000000.0"))
        .set_node_account_ids([AccountId(0, 0, 3)])
    )
    schedule_tx = ScheduleCreateTransaction()

    with pytest.raises(RuntimeError, match="requires 7 chunks"):
        schedule_tx.set_scheduled_transaction(tx)


def test_schedule_recomputes_stale_chunk_count(topic_id: TopicId) -> None:
    """schedule() must recompute chunks from current contents, not a stale cache."""
    tx = (
        TopicMessageSubmitTransaction()
        .set_topic_id(topic_id)
        .set_chunk_size(16)
        .set_message("short")  # cached _total_chunks == 1
        .set_transaction_id(TransactionId.from_string("0.0.1@1700000000.0"))
        .set_node_account_ids([AccountId(0, 0, 3)])
    )
    assert tx._total_chunks == 1

    # Mutate the message directly, bypassing set_message() so the cache goes stale.
    tx.message = "A" * 100  # now requires 7 chunks
    assert tx._total_chunks == 1  # stale

    with pytest.raises(RuntimeError, match="requires 7 chunks"):
        tx.schedule()


def test_build_scheduled_body_accepts_single_chunk_topic_message(topic_id: TopicId) -> None:
    """A single-chunk topic message must still be schedulable."""
    tx = (
        TopicMessageSubmitTransaction()
        .set_topic_id(topic_id)
        .set_message("short message")
        .set_transaction_id(TransactionId.from_string("0.0.1@1700000000.0"))
        .set_node_account_ids([AccountId(0, 0, 3)])
    )

    body = tx.build_scheduled_body()
    assert body is not None


@pytest.mark.parametrize("entry_point", ["schedule", "build_scheduled_body", "set_scheduled_transaction"])
@pytest.mark.parametrize("operation", ["none", "freeze", "execute"])
def test_scheduling_rejects_restored_multi_chunk_message(topic_id, entry_point, operation):
    tx = TopicMessageSubmitTransaction(topic_id=topic_id, message=b"AAAABBBBCCCC", chunk_size=4)
    restored = _round_trip(tx)
    if operation == "freeze":
        restored.freeze()
    elif operation == "execute":
        with patch.object(Transaction, "execute"):
            restored.execute_all(MagicMock())

    assert restored.message == b"AAAA"
    assert restored.get_required_chunks() == 1
    with pytest.raises(RuntimeError, match="requires 3 chunks"):
        if entry_point == "set_scheduled_transaction":
            ScheduleCreateTransaction().set_scheduled_transaction(restored)
        else:
            getattr(restored, entry_point)()


@pytest.mark.parametrize("entry_point", ["build_scheduled_body", "set_scheduled_transaction"])
@pytest.mark.parametrize("operation", ["none", "freeze", "execute"])
def test_scheduling_accepts_restored_large_single_chunk_message(topic_id, entry_point, operation):
    message = b"x" * 1500
    restored = _round_trip(TopicMessageSubmitTransaction(topic_id=topic_id, message=message, chunk_size=1500))
    if operation == "freeze":
        restored.freeze()
    elif operation == "execute":
        with patch.object(Transaction, "execute"):
            restored.execute_all(MagicMock())

    assert restored.get_required_chunks() == 2
    if entry_point == "set_scheduled_transaction":
        body = ScheduleCreateTransaction().set_scheduled_transaction(restored).schedulable_body
    else:
        body = restored.build_scheduled_body()

    assert body.consensusSubmitMessage.message == message
    assert not body.consensusSubmitMessage.HasField("chunkInfo")
