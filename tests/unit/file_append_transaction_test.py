from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from hiero_sdk_python.account.account_id import AccountId
from hiero_sdk_python.exceptions import PrecheckError, ReceiptStatusError
from hiero_sdk_python.file.file_append_transaction import FileAppendTransaction
from hiero_sdk_python.file.file_id import FileId
from hiero_sdk_python.hapi.services import (
    file_append_pb2,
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
from hiero_sdk_python.hbar import Hbar
from hiero_sdk_python.response_code import ResponseCode
from hiero_sdk_python.timestamp import Timestamp
from hiero_sdk_python.transaction.transaction import Transaction
from hiero_sdk_python.transaction.transaction_id import TransactionId
from hiero_sdk_python.transaction.transaction_receipt import TransactionReceipt
from hiero_sdk_python.transaction.transaction_response import TransactionResponse
from tests.unit.mock_server import mock_hedera_servers


pytestmark = pytest.mark.unit


def test_constructor_with_parameters():
    """Test creating a file append transaction with constructor parameters."""
    file_id = FileId(0, 0, 12345)
    contents = b"Test append content"

    file_tx = FileAppendTransaction(
        file_id=file_id,
        contents=contents,
        max_chunks=10,
        chunk_size=2048,
    )

    assert file_tx.file_id == file_id
    assert file_tx.contents == contents
    assert file_tx.max_chunks == 10
    assert file_tx.chunk_size == 2048
    assert file_tx._default_transaction_fee == Hbar(5).to_tinybars()


def test_set_methods():
    """Test the set methods of FileAppendTransaction."""
    file_id = FileId(0, 0, 12345)
    contents = b"Test content"

    file_tx = FileAppendTransaction()

    test_cases = [
        ("set_file_id", file_id, "file_id"),
        ("set_contents", contents, "contents"),
        ("set_max_chunks", 15, "max_chunks"),
        ("set_chunk_size", 1024, "chunk_size"),
    ]

    for method_name, value, attr_name in test_cases:
        tx_after_set = getattr(file_tx, method_name)(value)
        assert tx_after_set is file_tx
        assert getattr(file_tx, attr_name) == value


def test_get_required_chunks():
    """Test calculating required chunks for different content sizes."""
    # Empty content
    file_tx = FileAppendTransaction()
    assert file_tx.get_required_chunks() == 1

    # Small content (fits in one chunk)
    file_tx.set_contents(b"Small content")
    assert file_tx.get_required_chunks() == 1

    # Large content (requires multiple chunks)
    large_content = b"Large content " * 100  # ~1400 bytes
    file_tx.set_contents(large_content)
    assert file_tx.get_required_chunks() == 1  # Default chunk size is 4096

    # Set smaller chunk size to test multiple chunks
    file_tx.set_chunk_size(100)
    assert file_tx.get_required_chunks() > 1


def test_freeze_with_generates_transaction_ids():
    """Test that freeze_with generates transaction IDs for all chunks."""
    content = b"Large content that needs multiple chunks"
    file_tx = FileAppendTransaction(file_id=FileId(0, 0, 12345), contents=content, chunk_size=10)

    # Mock client and transaction_id
    mock_client = MagicMock()
    mock_transaction_id = TransactionId(account_id=MagicMock(), valid_start=Timestamp(0, 1))
    file_tx.transaction_id = mock_transaction_id

    file_tx.freeze_with(mock_client)

    # Should have generated transaction IDs for all chunks
    expected_chunks = file_tx.get_required_chunks()
    assert len(file_tx._transaction_ids) == expected_chunks

    # First transaction ID should be the original
    assert file_tx._transaction_ids.get(0) == mock_transaction_id

    # Subsequent transaction IDs should have incremented timestamps
    for i in range(1, len(file_tx._transaction_ids)):
        expected_nanos = mock_transaction_id.valid_start.nanos + i
        assert file_tx._transaction_ids.get(i).valid_start.nanos == expected_nanos


def test_validate_chunking():
    """Test chunking validation."""
    large_content = b"Large content " * 1000  # ~14000 bytes
    file_tx = FileAppendTransaction(contents=large_content, chunk_size=100, max_chunks=5)

    # Should raise error when required chunks > max_chunks
    with pytest.raises(
        ValueError, match="Message requires 140 chunks but max_chunks=5. Increase limit with set_max_chunks()."
    ):
        file_tx._validate_chunking()


def test_multi_chunk_execution():
    """Test that multi-chunk execution works correctly."""
    # Create content that requires multiple chunks
    content = b"Chunk1Chunk2Chunk3"  # 18 bytes
    file_tx = FileAppendTransaction(
        file_id=FileId(0, 0, 12345),
        contents=content,
        chunk_size=6,  # 6 bytes per chunk = 3 chunks
    )

    # Mock client and responses
    mock_client = MagicMock()
    mock_receipt = MagicMock(spec=TransactionReceipt)
    mock_receipt.status = ResponseCode.SUCCESS

    # Mock the execute method to return our mock receipt
    with patch.object(Transaction, "execute", return_value=mock_receipt):
        receipt = file_tx.execute(mock_client)

        # Should return the first receipt
        assert receipt == mock_receipt

        # Should have called execute 3 times (once per chunk)
        assert Transaction.execute.call_count == 3


def test_build_transaction_body_missing_file_id():
    """Test build_transaction_body raises error when file ID is missing."""
    file_tx = FileAppendTransaction()

    with pytest.raises(ValueError, match="Missing required FileID"):
        file_tx.build_transaction_body()


def test_build_scheduled_body():
    """Test building a schedulable file append transaction body."""
    file_id = FileId(0, 0, 12345)
    contents = b"Test schedulable content"

    file_tx = FileAppendTransaction(file_id=file_id, contents=contents, chunk_size=100)

    # Build the scheduled body
    schedulable_body = file_tx.build_scheduled_body()

    # Verify the correct type is returned
    assert isinstance(schedulable_body, SchedulableTransactionBody)

    # Verify the transaction was built with file append type
    assert schedulable_body.HasField("fileAppend")

    # Verify fields in the schedulable body
    assert schedulable_body.fileAppend.fileID == file_id._to_proto()
    assert schedulable_body.fileAppend.contents == contents[:100]  # First chunk


def test_file_append_tx_execute_without_wait_for_receipt(file_id):
    """Test should return TransactionResponse when wait_for_receipt=False."""
    content = "Hello Hiero"

    tx_response = transaction_response_pb2.TransactionResponse(nodeTransactionPrecheckCode=ResponseCode.OK)

    response_sequence = [tx_response]  # No receipt

    with mock_hedera_servers([response_sequence]) as client:
        tx = FileAppendTransaction().set_file_id(file_id).set_contents(content).freeze_with(client)

        response = tx.execute(client, wait_for_receipt=False)

        assert isinstance(response, TransactionResponse)


def test_file_append_tx_execute_with_wait_for_receipt(file_id):
    """Test should return TransactionReceipt when wait_for_receipt=True."""
    content = "Hello Hiero"

    tx_response = transaction_response_pb2.TransactionResponse(nodeTransactionPrecheckCode=ResponseCode.OK)

    receipt_response = response_pb2.Response(
        transactionGetReceipt=transaction_get_receipt_pb2.TransactionGetReceiptResponse(
            header=response_header_pb2.ResponseHeader(nodeTransactionPrecheckCode=ResponseCode.OK),
            receipt=transaction_receipt_pb2.TransactionReceipt(status=ResponseCode.SUCCESS),
        )
    )

    response_sequence = [tx_response, receipt_response]

    with mock_hedera_servers([response_sequence]) as client:
        tx = FileAppendTransaction().set_file_id(file_id).set_contents(content).freeze_with(client)

        response = tx.execute(client, wait_for_receipt=True)

        assert isinstance(response, TransactionReceipt)


def test_file_append_tx_execute_all_without_wait_for_receipt(file_id):
    """Test should return list of TransactionResponse when wait_for_receipt=False."""
    content = "Hello Hiero"

    tx_response = transaction_response_pb2.TransactionResponse(nodeTransactionPrecheckCode=ResponseCode.OK)

    response_sequence = [tx_response]  # No receipt

    with mock_hedera_servers([response_sequence]) as client:
        tx = FileAppendTransaction().set_file_id(file_id).set_contents(content).freeze_with(client)

        responses = tx.execute_all(client, wait_for_receipt=False)

        assert isinstance(responses, list)
        assert isinstance(responses[0], TransactionResponse)


def test_file_append_tx_execute_all_with_wait_for_receipt(file_id):
    """Test should return list of TransactionReceipt when wait_for_receipt=True."""
    content = "Hello Hiero"

    tx_response = transaction_response_pb2.TransactionResponse(nodeTransactionPrecheckCode=ResponseCode.OK)

    receipt_response = response_pb2.Response(
        transactionGetReceipt=transaction_get_receipt_pb2.TransactionGetReceiptResponse(
            header=response_header_pb2.ResponseHeader(nodeTransactionPrecheckCode=ResponseCode.OK),
            receipt=transaction_receipt_pb2.TransactionReceipt(status=ResponseCode.SUCCESS),
        )
    )

    response_sequence = [tx_response, receipt_response]

    with mock_hedera_servers([response_sequence]) as client:
        tx = FileAppendTransaction().set_file_id(file_id).set_contents(content).freeze_with(client)

        responses = tx.execute_all(client, wait_for_receipt=True)

        assert isinstance(responses, list)
        assert isinstance(responses[0], TransactionReceipt)


def test_file_append_tx_execute_throw_error_when_transaction_fails(file_id):
    """Test execute tx should throw error if transaction fails."""
    tx_response = transaction_response_pb2.TransactionResponse(
        nodeTransactionPrecheckCode=ResponseCode.INSUFFICIENT_TX_FEE
    )

    response_sequence = [tx_response]
    with mock_hedera_servers([response_sequence]) as client:
        tx = FileAppendTransaction().set_file_id(file_id).set_contents("Hello Hiero").freeze_with(client)

        with pytest.raises(PrecheckError, match="Transaction failed precheck"):
            tx.execute(client)


def test_file_append_tx_execute_all_throw_error_when_transaction_fails(file_id):
    """Test execute_all tx should throw error if transaction fails."""
    tx_response = transaction_response_pb2.TransactionResponse(
        nodeTransactionPrecheckCode=ResponseCode.INSUFFICIENT_TX_FEE
    )

    response_sequence = [tx_response]
    with mock_hedera_servers([response_sequence]) as client:
        tx = FileAppendTransaction().set_file_id(file_id).set_contents("Hello Hiero").freeze_with(client)

        with pytest.raises(PrecheckError, match="Transaction failed precheck"):
            tx.execute_all(client)


def test_execute_raises_error_when_validation_enabled(file_id):
    """Test execute raises error for failing transactions when validate_status is True."""
    ok_response = transaction_response_pb2.TransactionResponse(nodeTransactionPrecheckCode=ResponseCode.OK)

    receipt_response = response_pb2.Response(
        transactionGetReceipt=transaction_get_receipt_pb2.TransactionGetReceiptResponse(
            header=response_header_pb2.ResponseHeader(nodeTransactionPrecheckCode=ResponseCode.OK),
            receipt=transaction_receipt_pb2.TransactionReceipt(status=ResponseCode.INVALID_SIGNATURE),
        )
    )

    response_sequence = [[ok_response, receipt_response]]

    with mock_hedera_servers(response_sequence) as client:
        tx = FileAppendTransaction().set_file_id(file_id).set_contents("Hello Hiero").freeze_with(client)

        with pytest.raises(ReceiptStatusError) as e:
            tx.execute(client, validate_status=True)

        assert e.value.status == ResponseCode.INVALID_SIGNATURE


def test_execute_returns_failed_receipt_when_validation_disabled(file_id):
    """Test execute returns the failing receipt by default when validation is disabled."""
    ok_response = transaction_response_pb2.TransactionResponse(nodeTransactionPrecheckCode=ResponseCode.OK)

    receipt_response = response_pb2.Response(
        transactionGetReceipt=transaction_get_receipt_pb2.TransactionGetReceiptResponse(
            header=response_header_pb2.ResponseHeader(nodeTransactionPrecheckCode=ResponseCode.OK),
            receipt=transaction_receipt_pb2.TransactionReceipt(status=ResponseCode.INVALID_SIGNATURE),
        )
    )

    response_sequence = [[ok_response, receipt_response]]

    with mock_hedera_servers(response_sequence) as client:
        tx = FileAppendTransaction().set_file_id(file_id).set_contents("Hello Hiero").freeze_with(client)

        receipt = tx.execute(client)

        assert receipt.status == ResponseCode.INVALID_SIGNATURE


def test_file_append_execute_all_raises_error_with_validation(file_id):
    """Test execute_all raises error when validate_status is True and a chunk fails."""
    content = "A" * 1024

    tx_response = transaction_response_pb2.TransactionResponse(nodeTransactionPrecheckCode=ResponseCode.OK)

    receipt_response = response_pb2.Response(
        transactionGetReceipt=transaction_get_receipt_pb2.TransactionGetReceiptResponse(
            header=response_header_pb2.ResponseHeader(nodeTransactionPrecheckCode=ResponseCode.OK),
            receipt=transaction_receipt_pb2.TransactionReceipt(status=ResponseCode.INVALID_FILE_ID),
        )
    )

    response_sequence = [tx_response, receipt_response] * 4

    with mock_hedera_servers([response_sequence]) as client:
        tx = FileAppendTransaction().set_file_id(file_id).set_contents(content).freeze_with(client)

        with pytest.raises(ReceiptStatusError) as e:
            tx.execute_all(client, validate_status=True)

        assert e.value.status == ResponseCode.INVALID_FILE_ID


def test_file_append_execute_all_returns_receipt_without_validation(file_id):
    """Test execute_all returns failing receipts normally when validation is disabled."""
    content = "A" * 1024

    tx_response = transaction_response_pb2.TransactionResponse(nodeTransactionPrecheckCode=ResponseCode.OK)

    receipt_response = response_pb2.Response(
        transactionGetReceipt=transaction_get_receipt_pb2.TransactionGetReceiptResponse(
            header=response_header_pb2.ResponseHeader(nodeTransactionPrecheckCode=ResponseCode.OK),
            receipt=transaction_receipt_pb2.TransactionReceipt(status=ResponseCode.INVALID_FILE_ID),
        )
    )

    response_sequence = [tx_response, receipt_response] * 4  # 4 chunks

    with mock_hedera_servers([response_sequence]) as client:
        tx = FileAppendTransaction().set_file_id(file_id).set_contents(content).freeze_with(client)

        receipts = tx.execute_all(client)

        assert receipts[0].status == ResponseCode.INVALID_FILE_ID


def test_chunk_transaction_id_nanosecond_overflow(file_id):
    """Test that multi-chunk transaction IDs handle nanosecond overflow correctly."""
    base_seconds = 1770911831
    base_nanos = 999_999_999

    start_timestamp = timestamp_pb2.Timestamp(seconds=base_seconds, nanos=base_nanos)
    tx_id = TransactionId(account_id=AccountId(0, 0, 2), valid_start=start_timestamp)

    tx = (
        FileAppendTransaction()
        .set_file_id(file_id)
        .set_contents("a" * 20)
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


def test_body_bytes_for_each_chunk_and_node_on_freeze(mock_client, file_id):
    """Test body bytes are created for each chunk and network node when frozen."""
    tx = (
        FileAppendTransaction().set_file_id(file_id).set_chunk_size(10).set_contents(bytes(20))  # 2 chunks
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


def test_body_bytes_for_each_chunk_and_node_on_manual_freeze(file_id):
    """Test body bytes are created for each chunk and manually configured node when frozen."""
    node_ids = [AccountId.from_string("0.0.3"), AccountId.from_string("0.0.4")]
    tx = (
        FileAppendTransaction().set_file_id(file_id).set_chunk_size(10).set_contents(bytes(20))  # 2 chunks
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


def test_file_append_transaction_creates_proper_chunk_content(file_id, mock_client):
    """Test file content is correctly added to each chunk transaction."""
    content = "ABCD"
    tx = (
        FileAppendTransaction()
        .set_file_id(file_id)
        .set_contents(content)
        .set_chunk_size(1)  # intentionally one so we can check the content
    )

    tx.freeze_with(mock_client)

    transaction_bytes = tx._transaction_body_bytes
    assert len(transaction_bytes) == 4
    assert len(set(tx._transaction_ids)) == 4

    expected = ["A", "B", "C", "D"]

    # check initial_transaciton_id and first transaction_id is same
    assert tx._initial_transaction_id == tx._transaction_ids.get(0)

    for index, transaction_id in enumerate(tx._transaction_ids):
        for node_bytes in transaction_bytes[transaction_id].values():
            body = transaction_pb2.TransactionBody()
            body.ParseFromString(node_bytes)

            assert body.fileAppend.contents.decode("utf-8") == expected[index]
            assert body.transactionID == transaction_id._to_proto()


def test_file_append_transaction_create_proper_content(file_id, mock_client):
    """Test file content is correctly added to transaction."""
    content = "ABCD"
    tx = FileAppendTransaction().set_file_id(file_id).set_contents(content).set_chunk_size(1024)

    tx.freeze_with(mock_client)

    transaction_bytes = tx._transaction_body_bytes
    assert len(transaction_bytes) == 1
    assert len(set(tx._transaction_ids)) == 1

    transaction_id = tx._transaction_ids.current

    # check initial_transaciton_id and transaction_id is same
    assert tx._initial_transaction_id == transaction_id

    for node_bytes in transaction_bytes[transaction_id].values():
        body = transaction_pb2.TransactionBody()
        body.ParseFromString(node_bytes)

        assert body.fileAppend.contents.decode("utf-8") == content
        assert body.transactionID == transaction_id._to_proto()


def test_schedule_transaction_rejects_message_exceeding_chunk_size(file_id):
    """Test that scheduling fails when the message exceeds the chunk size."""
    tx = FileAppendTransaction().set_file_id(file_id).set_chunk_size(10).set_contents(bytes(20))

    with pytest.raises(
        RuntimeError,
        match=f"Cannot schedule FileAppendTransaction because the contents "
        f"exceeds the maximum chunk size of {tx.chunk_size} bytes",
    ):
        tx.schedule()


@pytest.mark.parametrize("restored", [False, True])
def test_build_scheduled_body_rejects_multi_chunk_append(file_id, restored):
    """Test that the scheduled body builder rejects local and restored multi-chunk appends."""
    tx = FileAppendTransaction(file_id=file_id, contents=b"AAAABBBBCCCC", chunk_size=4)

    if restored:
        tx.set_transaction_id(TransactionId.generate(AccountId(0, 0, 2)))
        tx.set_node_account_ids([AccountId(0, 0, 3)])
        tx = Transaction.from_bytes(tx.freeze().to_bytes())

    with pytest.raises(RuntimeError, match="maximum chunk size"):
        tx.build_scheduled_body()


def test_build_scheduled_body_accepts_restored_single_chunk_above_default_size(file_id):
    """Test that a restored single chunk is accepted even though chunk_size is not serialized."""
    contents = bytes(5000)
    tx = FileAppendTransaction(file_id=file_id, contents=contents, chunk_size=6000)
    tx.set_transaction_id(TransactionId.generate(AccountId(0, 0, 2)))
    tx.set_node_account_ids([AccountId(0, 0, 3)])

    restored = Transaction.from_bytes(tx.freeze().to_bytes())

    assert restored.build_scheduled_body().fileAppend.contents == contents


@pytest.mark.parametrize("contents", [True, 0, 0.1, {}, []])
def test_set_contents_with_invalid_types(contents):
    """Test that set_contents raises TypeError for invalid content types."""
    file_tx = FileAppendTransaction()
    with pytest.raises(TypeError, match="contents must be of type bytes or str"):
        file_tx.set_contents(contents)


def test_set_contents_accepts_bytearray():
    """Test that set_contents accepts bytearray and stores it as bytes."""
    file_tx = FileAppendTransaction()
    file_tx.set_contents(bytearray(b"buffered content"))

    assert file_tx.contents == b"buffered content"
    assert isinstance(file_tx.contents, bytes)


def test_serialization_non_chunk_transaction_non_freeze(file_id):
    """Test that FileAppendTransaction can serialize non frozen and non chunk transaction"""
    content = "Hello! Hiero"

    tx1 = FileAppendTransaction().set_file_id(file_id).set_contents(content).set_chunk_size(100).set_max_chunks(10)

    assert tx1.file_id == file_id
    assert tx1.contents == content.encode("utf-8")
    assert tx1.chunk_size == 100
    assert tx1.max_chunks == 10

    tx_bytes = tx1.to_bytes()

    assert tx_bytes is not None

    tx2 = Transaction.from_bytes(tx_bytes)

    assert isinstance(tx2, FileAppendTransaction)
    assert not tx2._transaction_body_bytes
    assert tx2.file_id == tx1.file_id
    assert tx2.contents == tx1.contents

    # These values are not serialized because they are not part of FileAppendTransactionBody they should fallback to default values.
    assert tx2.chunk_size != tx1.chunk_size
    assert tx2.chunk_size == 4096
    assert tx2.max_chunks != tx1.max_chunks
    assert tx2.max_chunks == 20


def test_serialization_chunk_transaction_non_freeze(file_id):
    """Test that FileAppendTransaction can serialize non frozen and chunk transaction"""
    content = "A" * 8192  # create 2 chucks

    tx1 = FileAppendTransaction().set_file_id(file_id).set_contents(content)

    assert tx1.file_id == file_id
    assert tx1.contents == content.encode("utf-8")

    tx_bytes = tx1.to_bytes()

    assert tx_bytes is not None

    tx2 = Transaction.from_bytes(tx_bytes)

    assert isinstance(tx2, FileAppendTransaction)
    assert not tx2._transaction_body_bytes
    assert tx2.file_id == tx1.file_id
    assert tx2.contents == tx1.contents


def test_serialization_non_chunk_transaction_freeze(file_id):
    """Test that FileAppendTransaction can serialize frozen and non chunk transaction"""
    transaction_id = TransactionId.generate(AccountId(0, 0, 3))
    content = "Hello! Hiero"

    tx1 = (
        FileAppendTransaction()
        .set_file_id(file_id)
        .set_contents(content)
        .set_chunk_size(100)
        .set_max_chunks(10)
        .set_transaction_id(transaction_id)
        .set_node_account_ids([AccountId(0, 0, 4), AccountId(0, 0, 5)])
        .freeze()
    )

    assert tx1.file_id == file_id
    assert tx1.contents == content.encode("utf-8")
    assert tx1.chunk_size == 100
    assert tx1.max_chunks == 10

    assert tx1._transaction_body_bytes

    assert tx1.transaction_id == transaction_id
    assert len(tx1._transaction_ids) == 1  # single chunk

    tx_bytes = tx1.to_bytes()

    assert tx_bytes is not None

    tx2 = Transaction.from_bytes(tx_bytes)

    assert isinstance(tx2, FileAppendTransaction)
    assert tx2.file_id == tx1.file_id
    assert tx2.contents == tx1.contents

    assert tx2.chunk_size != tx1.chunk_size
    assert tx2.chunk_size == 4096
    assert tx2.max_chunks != tx1.max_chunks
    assert tx2.max_chunks == 20

    assert tx2._transaction_body_bytes

    assert tx2.transaction_id == transaction_id
    assert len(tx2._transaction_ids) == 1  # single chunk
    for index, transaction_id in enumerate(tx1._transaction_ids.get_list()):
        assert tx2._transaction_ids.get(index) == transaction_id
    assert tx2.node_account_ids == tx1.node_account_ids


def test_serialization_chunk_transaction_freeze(file_id):
    """Test that FileAppendTransaction can serialize frozen and chunk transaction"""
    transaction_id = TransactionId.generate(AccountId(0, 0, 3))
    content = "A" * 8192  # create 2 chucks

    tx1 = (
        FileAppendTransaction()
        .set_file_id(file_id)
        .set_contents(content)
        .set_transaction_id(transaction_id)
        .set_node_account_ids([AccountId(0, 0, 4), AccountId(0, 0, 5)])
        .freeze()
    )

    assert tx1.file_id == file_id
    assert tx1.contents == content.encode("utf-8")

    assert tx1._transaction_body_bytes

    assert tx1.transaction_id == transaction_id
    assert len(tx1._transaction_ids) == 2  # 2 chunks

    tx_bytes = tx1.to_bytes()

    assert tx_bytes is not None

    tx2 = Transaction.from_bytes(tx_bytes)

    assert isinstance(tx2, FileAppendTransaction)
    assert tx2.file_id == tx1.file_id

    # On freeze, the chunked tx content will be only the first chunk content.
    # the chunk execution is handle by the _transaction_bytes and _transaction_ids
    assert tx2.contents != tx1.contents
    assert tx2.contents == tx1.contents[0:4096]

    assert tx2._transaction_body_bytes

    assert tx2.transaction_id == transaction_id
    assert len(tx2._transaction_ids) == 2  # 2 chunk

    for index, transaction_id in enumerate(tx1._transaction_ids.get_list()):
        assert tx2._transaction_ids.get(index) == transaction_id

    assert tx2.node_account_ids == tx1.node_account_ids
    assert tx1._transaction_body_bytes == tx2._transaction_body_bytes
    assert tx1._signature_map == tx2._signature_map


def test_validate_transaction_bodies_for_chunk_file_append_tx():
    """Test validation of chunked file append transaction bodies."""
    # Chunk transaction IDs share the payer and have increasing valid starts, as freeze() generates them
    transaction_id_1 = TransactionId.from_string("0.0.2@1700000000.0")
    transaction_id_2 = TransactionId.from_string("0.0.2@1700000000.1")

    chunk_1 = file_append_pb2.FileAppendTransactionBody(
        fileID=FileId.from_string("0.0.101")._to_proto(), contents=b"Hello"
    )

    chunk_2 = file_append_pb2.FileAppendTransactionBody(
        fileID=FileId.from_string("0.0.101")._to_proto(), contents=b"World"
    )

    body1 = transaction_pb2.TransactionBody()
    body1.transactionID.CopyFrom(transaction_id_1._to_proto())
    body1.nodeAccountID.CopyFrom(AccountId(0, 0, 3)._to_proto())
    body1.transactionFee = 100
    body1.fileAppend.CopyFrom(chunk_1)

    body2 = transaction_pb2.TransactionBody()
    body2.transactionID.CopyFrom(transaction_id_1._to_proto())
    body2.nodeAccountID.CopyFrom(AccountId(0, 0, 4)._to_proto())
    body2.transactionFee = 100
    body2.fileAppend.CopyFrom(chunk_1)

    body3 = transaction_pb2.TransactionBody()
    body3.transactionID.CopyFrom(transaction_id_2._to_proto())
    body3.nodeAccountID.CopyFrom(AccountId(0, 0, 3)._to_proto())
    body3.transactionFee = 100
    body3.fileAppend.CopyFrom(chunk_2)

    body4 = transaction_pb2.TransactionBody()
    body4.transactionID.CopyFrom(transaction_id_2._to_proto())
    body4.nodeAccountID.CopyFrom(AccountId(0, 0, 4)._to_proto())
    body4.transactionFee = 100
    body4.fileAppend.CopyFrom(chunk_2)

    Transaction._validate_transaction_bodies(
        transaction_type="fileAppend",
        transaction_ids=[transaction_id_1, transaction_id_2],
        node_ids=[
            AccountId(0, 0, 3),
            AccountId(0, 0, 4),
        ],
        bodies=[body1, body2, body3, body4],
    )


def test_invalid_transaction_bodies_for_chunk_file_append_tx():
    """Test validation of chunked file append transaction invalid bodies."""
    transaction_id_1 = TransactionId.generate(AccountId(0, 0, 2))
    transaction_id_2 = TransactionId.generate(AccountId(0, 0, 2))

    chunk_1 = file_append_pb2.FileAppendTransactionBody(
        fileID=FileId.from_string("0.0.101")._to_proto(), contents=b"Hello"
    )

    chunk_2 = file_append_pb2.FileAppendTransactionBody(
        fileID=FileId.from_string("0.0.102")._to_proto(), contents=b"World"
    )

    body1 = transaction_pb2.TransactionBody()
    body1.transactionID.CopyFrom(transaction_id_1._to_proto())
    body1.nodeAccountID.CopyFrom(AccountId(0, 0, 3)._to_proto())
    body1.transactionFee = 100
    body1.fileAppend.CopyFrom(chunk_1)

    body2 = transaction_pb2.TransactionBody()
    body2.transactionID.CopyFrom(transaction_id_1._to_proto())
    body2.nodeAccountID.CopyFrom(AccountId(0, 0, 4)._to_proto())
    body2.transactionFee = 100
    body2.fileAppend.CopyFrom(chunk_1)

    body3 = transaction_pb2.TransactionBody()
    body3.transactionID.CopyFrom(transaction_id_2._to_proto())
    body3.nodeAccountID.CopyFrom(AccountId(0, 0, 3)._to_proto())
    body3.transactionFee = 100
    body3.fileAppend.CopyFrom(chunk_2)

    body4 = transaction_pb2.TransactionBody()
    body4.transactionID.CopyFrom(transaction_id_2._to_proto())
    body4.nodeAccountID.CopyFrom(AccountId(0, 0, 4)._to_proto())
    body4.transactionFee = 100
    body4.fileAppend.CopyFrom(chunk_2)

    with pytest.raises(ValueError, match="Failed to validate transaction bodies"):
        Transaction._validate_transaction_bodies(
            transaction_type="fileAppend",
            transaction_ids=[transaction_id_1, transaction_id_2],
            node_ids=[
                AccountId(0, 0, 3),
                AccountId(0, 0, 4),
            ],
            bodies=[body1, body2, body3, body4],
        )


def _round_trip_append(tx, mock_client):
    """Freeze and deserialize an append transaction, checking byte identity."""
    tx.freeze_with(mock_client)
    original_bytes = tx.to_bytes()

    restored = Transaction.from_bytes(original_bytes)

    assert isinstance(restored, FileAppendTransaction)
    assert restored.to_bytes() == original_bytes
    return restored


@pytest.mark.parametrize(
    "target_id",
    [FileId(), FileId(1, 2, 345)],
    ids=["present-zero", "nonzero-components"],
)
def test_from_bytes_restores_all_fields(mock_client, target_id):
    """Restore the append file ID, binary contents, and transaction memo."""
    tx = FileAppendTransaction(
        file_id=target_id,
        contents=b"\x00\xffAppend payload",
    )

    tx.set_transaction_memo("Append transaction memo")

    restored = _round_trip_append(tx, mock_client)

    assert restored.file_id == target_id
    assert restored.contents == tx.contents
    assert restored.memo == tx.memo
    assert restored.get_required_chunks() == 1


@pytest.mark.parametrize("contents", [None, b""])
def test_from_bytes_empty_contents_remain_executable(mock_client, file_id, contents):
    """Restore empty contents as one chunk and exercise mocked execution."""
    tx = FileAppendTransaction(file_id=file_id, contents=contents)

    assert tx.get_required_chunks() == 1
    restored = _round_trip_append(tx, mock_client)

    assert restored.file_id == file_id
    assert restored.contents == b""
    assert restored.get_required_chunks() == 1

    response = MagicMock()
    with patch.object(Transaction, "execute", return_value=response) as execute:
        responses = restored.execute_all(mock_client)

    assert responses == [response]
    execute.assert_called_once()


def test_from_bytes_preserves_all_frozen_chunks(mock_client, file_id):
    """Preserve every frozen chunk while exposing the first body's contents."""
    tx = FileAppendTransaction(file_id=file_id, contents=b"AAAABBBBCCCC", chunk_size=4)
    restored = _round_trip_append(tx, mock_client)

    assert tx.get_required_chunks() == 3
    assert len(tx._transaction_ids) == 3

    assert restored.contents == b"AAAA"
    assert restored.file_id == file_id
    assert len(restored._transaction_ids) == 3
    assert restored.get_required_chunks() == 1
    assert restored._transaction_body_bytes == tx._transaction_body_bytes

    assert restored._validate_chunking() == 1
    assert restored._total_chunks == 1


def test_from_bytes_preserves_a_large_single_chunk(mock_client, file_id):
    """Preserve a frozen chunk larger than the restored default chunk size."""
    contents = b"x" * 6000
    tx = FileAppendTransaction(file_id=file_id, contents=contents, chunk_size=6000)

    restored = _round_trip_append(tx, mock_client)

    assert restored.contents == contents
    assert len(restored._transaction_ids) == 1

    assert restored.chunk_size == 4096
    assert restored.get_required_chunks() == 2
    assert restored._validate_chunking() == 2
    assert restored._total_chunks == 2


def test_from_protobuf_restores_absent_file_id():
    """Preserve an absent append file ID instead of creating a zero-valued ID."""
    body = transaction_pb2.TransactionBody(fileAppend=file_append_pb2.FileAppendTransactionBody())

    restored = FileAppendTransaction._from_protobuf(body)

    assert restored.file_id is None
    assert restored.contents == b""
    assert restored.get_required_chunks() == 1
