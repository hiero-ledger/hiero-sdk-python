from __future__ import annotations

from unittest.mock import PropertyMock, patch

import pytest

from hiero_sdk_python.account.account_create_transaction import AccountCreateTransaction
from hiero_sdk_python.account.account_id import AccountId
from hiero_sdk_python.consensus.topic_message_submit_transaction import TopicMessageSubmitTransaction
from hiero_sdk_python.crypto.private_key import PrivateKey
from hiero_sdk_python.exceptions import ReceiptStatusError
from hiero_sdk_python.file.file_append_transaction import FileAppendTransaction
from hiero_sdk_python.file.file_create_transaction import FileCreateTransaction
from hiero_sdk_python.hapi.sdk.transaction_list_pb2 import TransactionList
from hiero_sdk_python.hapi.services import (
    basic_types_pb2,
    consensus_submit_message_pb2,
    response_header_pb2,
    response_pb2,
    transaction_get_receipt_pb2,
    transaction_pb2,
    transaction_receipt_pb2,
    transaction_response_pb2,
)
from hiero_sdk_python.hbar import Hbar
from hiero_sdk_python.response_code import ResponseCode
from hiero_sdk_python.timestamp import Timestamp
from hiero_sdk_python.tokens.token_id import TokenId
from hiero_sdk_python.tokens.token_mint_transaction import TokenMintTransaction
from hiero_sdk_python.transaction.transaction import Transaction
from hiero_sdk_python.transaction.transaction_id import TransactionId
from hiero_sdk_python.transaction.transaction_receipt import TransactionReceipt
from hiero_sdk_python.transaction.transaction_response import TransactionResponse
from tests.unit.mock_server import mock_hedera_servers


pytestmark = pytest.mark.unit


def test_execute_waits_for_receipt_receipt():
    """Test execute return TransactionReceipt when wait_for_receipt is True (default)."""
    ok_response = transaction_response_pb2.TransactionResponse(nodeTransactionPrecheckCode=ResponseCode.OK)

    receipt_response = response_pb2.Response(
        transactionGetReceipt=transaction_get_receipt_pb2.TransactionGetReceiptResponse(
            header=response_header_pb2.ResponseHeader(nodeTransactionPrecheckCode=ResponseCode.OK),
            receipt=transaction_receipt_pb2.TransactionReceipt(
                status=ResponseCode.SUCCESS,
                accountID=basic_types_pb2.AccountID(shardNum=0, realmNum=0, accountNum=1234),
            ),
        )
    )

    response_sequence = [[ok_response, receipt_response]]

    with mock_hedera_servers(response_sequence) as client:
        tx = AccountCreateTransaction().set_initial_balance(1).set_key_without_alias(PrivateKey.generate())

        # Default value of wait_for_receipt = True
        receipt = tx.execute(client, wait_for_receipt=True)

        assert isinstance(receipt, TransactionReceipt)
        assert receipt.status == ResponseCode.SUCCESS


def test_execute_without_wait_returns_transaction_response():
    """Test execute return TransactionResponse when wait_for_receipt is False."""
    ok_response = transaction_response_pb2.TransactionResponse(nodeTransactionPrecheckCode=ResponseCode.OK)

    receipt_response = response_pb2.Response(
        transactionGetReceipt=transaction_get_receipt_pb2.TransactionGetReceiptResponse(
            header=response_header_pb2.ResponseHeader(nodeTransactionPrecheckCode=ResponseCode.OK),
            receipt=transaction_receipt_pb2.TransactionReceipt(
                status=ResponseCode.SUCCESS,
                accountID=basic_types_pb2.AccountID(shardNum=0, realmNum=0, accountNum=1234),
            ),
        )
    )

    response_sequence = [[ok_response, receipt_response]]

    with mock_hedera_servers(response_sequence) as client:
        tx = AccountCreateTransaction().set_initial_balance(1).set_key_without_alias(PrivateKey.generate())

        # Explicitly pass wait_for_receipt=False to get TransactionResponse
        response = tx.execute(client, wait_for_receipt=False)

        assert isinstance(response, TransactionResponse)
        assert response.transaction is tx
        assert response.node_id == tx._node_account_ids.current
        assert response.validate_status is True


def test_execute_raises_error_when_validation_enabled_and_transaction_fails():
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
        tx = AccountCreateTransaction().set_initial_balance(1).set_key_without_alias(PrivateKey.generate())

        with pytest.raises(ReceiptStatusError) as e:
            tx.execute(client, validate_status=True)

        assert e.value.status == ResponseCode.INVALID_SIGNATURE


def test_execute_returns_receipt_without_error_when_validation_disabled():
    """Test execute returns a receipt normally on failure when validate_status is False."""
    ok_response = transaction_response_pb2.TransactionResponse(nodeTransactionPrecheckCode=ResponseCode.OK)

    receipt_response = response_pb2.Response(
        transactionGetReceipt=transaction_get_receipt_pb2.TransactionGetReceiptResponse(
            header=response_header_pb2.ResponseHeader(nodeTransactionPrecheckCode=ResponseCode.OK),
            receipt=transaction_receipt_pb2.TransactionReceipt(status=ResponseCode.INVALID_SIGNATURE),
        )
    )

    response_sequence = [[ok_response, receipt_response]]

    with mock_hedera_servers(response_sequence) as client:
        tx = AccountCreateTransaction().set_initial_balance(1).set_key_without_alias(PrivateKey.generate())

        receipt = tx.execute(client)

        assert receipt.status == ResponseCode.INVALID_SIGNATURE


def test_duplicate_signature_not_added():
    tx = TokenMintTransaction()
    tx.set_transaction_id(TransactionId.generate(AccountId(0, 0, 1234)))
    tx.set_node_account_ids([AccountId(0, 0, 3)])
    tx.set_token_id(TokenId(0, 0, 1))
    tx.set_amount(100)
    key = PrivateKey.generate_ed25519()
    tx.freeze()
    tx.sign(key)
    tx.sign(key)
    assert tx._signature_map, "signature_map should not be empty after freeze+sign"  # ← ADD HERE
    body_bytes = next(iter(tx._signature_map.keys()))
    sig_pairs = tx._signature_map[body_bytes].sigPair
    assert len(sig_pairs) == 1, "Expected 1 signature for duplicate key"


def test_multiple_keys_still_work():
    tx = TokenMintTransaction()
    tx.set_transaction_id(TransactionId.generate(AccountId(0, 0, 1234)))
    tx.set_node_account_ids([AccountId(0, 0, 3)])
    tx.set_token_id(TokenId(0, 0, 1))
    tx.set_amount(100)
    key1 = PrivateKey.generate_ed25519()
    key2 = PrivateKey.generate_ed25519()
    tx.freeze()
    tx.sign(key1)
    tx.sign(key2)
    assert tx._signature_map, "signature_map should not be empty after freeze+sign"
    body_bytes = next(iter(tx._signature_map.keys()))
    sig_pairs = tx._signature_map[body_bytes].sigPair
    assert len(sig_pairs) == 2, "Expected 2 signatures for different keys"
    pubkey_prefixes = {sp.pubKeyPrefix for sp in sig_pairs}
    expected_prefixes = {
        key1.public_key().to_bytes_raw(),
        key2.public_key().to_bytes_raw(),
    }
    assert pubkey_prefixes == expected_prefixes, "Signatures should match key1 and key2 exactly"


def test_same_size_for_identical_transactions(transaction_id, mock_account_ids):
    """Test two identical transactions should have the same size."""
    _, _, node_account_id, _, _ = mock_account_ids
    key = PrivateKey.generate()

    tx1 = (
        AccountCreateTransaction()
        .set_key_without_alias(key)
        .set_initial_balance(Hbar(2))
        .set_transaction_id(transaction_id)
        .set_node_account_ids([node_account_id])
        .freeze()
    )

    tx2 = (
        AccountCreateTransaction()
        .set_key_without_alias(key)
        .set_initial_balance(Hbar(2))
        .set_transaction_id(transaction_id)
        .set_node_account_ids([node_account_id])
        .freeze()
    )

    assert tx1.size == tx2.size


def test_signed_tx_have_larger_size(transaction_id, mock_account_ids):
    """Test signed Transaction should have larger size."""
    _, _, node_account_id, _, _ = mock_account_ids
    key = PrivateKey.generate()

    tx1 = (
        AccountCreateTransaction()
        .set_key_without_alias(key)
        .set_initial_balance(Hbar(2))
        .set_transaction_id(transaction_id)
        .set_node_account_ids([node_account_id])
        .freeze()
        .sign(PrivateKey.generate())
    )

    tx2 = (
        AccountCreateTransaction()
        .set_key_without_alias(key)
        .set_initial_balance(Hbar(2))
        .set_transaction_id(transaction_id)
        .set_node_account_ids([node_account_id])
        .freeze()
    )

    assert tx1.size > tx2.size


def test_tx_with_larger_content_should_have_larger_tx_body(transaction_id, mock_account_ids):
    """Test transaction with larger content should have larger transaction body."""
    _, _, node_account_id, _, _ = mock_account_ids

    tx1 = (
        FileCreateTransaction()
        .set_contents("smallBody")
        .set_transaction_id(transaction_id)
        .set_node_account_ids([node_account_id])
        .freeze()
    )

    tx2 = (
        FileCreateTransaction()
        .set_contents("veryLargeBody")
        .set_transaction_id(transaction_id)
        .set_node_account_ids([node_account_id])
        .freeze()
    )

    assert tx1.body_size < tx2.body_size


def test_tx_without_optional_fields_should_have_smaller_tx_body(transaction_id, mock_account_ids):
    """Test transaction with without optional fields should have smaller transaction body."""
    _, _, node_account_id, _, _ = mock_account_ids
    key = PrivateKey.generate()

    tx1 = (
        AccountCreateTransaction()
        .set_key_without_alias(key)
        .set_initial_balance(Hbar(2))
        .set_transaction_id(transaction_id)
        .set_node_account_ids([node_account_id])
        .freeze()
    )

    tx2 = (
        AccountCreateTransaction()
        .set_key_without_alias(key)
        .set_initial_balance(Hbar(2))
        .set_transaction_id(transaction_id)
        .set_node_account_ids([node_account_id])
        .set_alias(PrivateKey.generate_ecdsa().public_key().to_evm_address())
        .set_transaction_valid_duration(10)
        .freeze()
    )

    assert tx1.body_size < tx2.body_size


def test_file_append_chunk_tx_should_return_list_of_body_sizes(file_id, transaction_id, mock_account_ids):
    """Test file append tx should return array of body sizes for multi-chunk transaction."""
    _, _, node_account_id, _, _ = mock_account_ids
    chunk_size = 1024
    content = "a" * (chunk_size * 3)

    tx = (
        FileAppendTransaction()
        .set_file_id(file_id)
        .set_chunk_size(chunk_size)
        .set_contents(content)
        .set_transaction_id(transaction_id)
        .set_node_account_ids([node_account_id])
        .freeze()
    )

    sizes = tx.body_size_all_chunks
    assert isinstance(sizes, list)
    assert len(sizes) == 3
    assert tx._transaction_ids.index == 0


def test_chunk_tx_should_call_body_size_for_each_chunk(file_id, mock_account_ids, transaction_id):
    """Test file chunk tx should call body size for each chunks."""
    _, _, account_id, _, _ = mock_account_ids
    chunk_size = 1024
    content = "a" * (chunk_size * 3)

    tx = (
        FileAppendTransaction()
        .set_file_id(file_id)
        .set_chunk_size(chunk_size)
        .set_contents(content)
        .set_transaction_id(transaction_id)
        .set_node_account_ids([account_id])
        .freeze()
    )

    # mock to see the method call count
    with patch.object(
        FileAppendTransaction,
        "body_size",
        new_callable=PropertyMock,
        return_value=123,
    ) as mock_body_size:
        sizes = tx.body_size_all_chunks

    assert isinstance(sizes, list)
    assert len(sizes) == 3
    assert mock_body_size.call_count == 3
    assert tx._transaction_ids.index == 0


def test_file_append_single_chunk_tx_return_list_of_len_one(file_id, transaction_id, mock_account_ids):
    """Test file append tx should return array of one size for single-chunk transaction."""
    _, _, node_account_id, _, _ = mock_account_ids
    content = "small_content"

    tx = (
        FileAppendTransaction()
        .set_file_id(file_id)
        .set_contents(content)
        .set_transaction_id(transaction_id)
        .set_node_account_ids([node_account_id])
        .freeze()
    )

    sizes = tx.body_size_all_chunks
    assert isinstance(sizes, list)
    assert len(sizes) == 1
    assert tx._transaction_ids.index == 0


def test_message_submit_chunk_tx_should_return_list_of_body_sizes(topic_id, transaction_id, mock_account_ids):
    """Test topic message submit tx should return array of body sizes for multi-chunk transaction."""
    _, _, node_account_id, _, _ = mock_account_ids
    chunk_size = 1024
    message = "a" * (chunk_size * 3)

    tx = (
        TopicMessageSubmitTransaction()
        .set_topic_id(topic_id)
        .set_chunk_size(chunk_size)
        .set_message(message)
        .set_transaction_id(transaction_id)
        .set_node_account_ids([node_account_id])
        .freeze()
    )

    sizes = tx.body_size_all_chunks
    assert isinstance(sizes, list)
    assert len(sizes) == 3
    assert tx._current_chunk_index is None
    assert tx._transaction_ids.index == 0


def test_message_submit_single_chunk_tx_return_list_of_len_one(topic_id, transaction_id, mock_account_ids):
    """Test topic message submit tx should return array of one size for single-chunk transaction."""
    _, _, node_account_id, _, _ = mock_account_ids
    message = "small_content"

    tx = (
        TopicMessageSubmitTransaction()
        .set_topic_id(topic_id)
        .set_message(message)
        .set_transaction_id(transaction_id)
        .set_node_account_ids([node_account_id])
        .freeze()
    )

    sizes = tx.body_size_all_chunks
    assert isinstance(sizes, list)
    assert len(sizes) == 1
    assert tx._transaction_ids.index == 0


def test_tx_with_no_content_should_return_single_body_chunk(file_id, transaction_id, mock_account_ids):
    """Test should return single body chunk for transaction with no content."""
    _, _, node_account_id, _, _ = mock_account_ids

    tx = (
        FileAppendTransaction()
        .set_file_id(file_id)
        .set_contents(" ")
        .set_transaction_id(transaction_id)
        .set_node_account_ids([node_account_id])
        .freeze()
    )

    sizes = tx.body_size_all_chunks
    assert isinstance(sizes, list)
    assert len(sizes) == 1
    assert tx._transaction_ids.index == 0


def test_chunked_tx_return_proper_sizes(file_id, transaction_id, mock_account_ids):
    """Test should return proper sizes for FileAppend transactions when chunking occurs."""
    _, _, node_account_id, _, _ = mock_account_ids
    large_content = "a" * 2048

    large_tx = (
        FileAppendTransaction()
        .set_file_id(file_id)
        .set_contents(large_content)
        .set_transaction_id(transaction_id)
        .set_node_account_ids([node_account_id])
        .freeze()
    )

    large_size = large_tx.size

    small_content = "a" * 512

    small_tx = (
        FileAppendTransaction()
        .set_file_id(file_id)
        .set_contents(small_content)
        .set_transaction_id(transaction_id)
        .set_node_account_ids([node_account_id])
        .freeze()
    )

    small_size = small_tx.size

    # Size should be greater than single chunk size
    assert large_size > 1024
    # The larger chunked transaction should be bigger than the single-chunk transaction
    assert large_size > small_size
    assert large_tx._current_chunk_index is None


def test_chunked_tx_differ_size_if_chunk_are_not_equal(topic_id, transaction_id, mock_account_ids):
    """Test that the last chunk's size is different from the full chunks if the chunk size is not even."""
    _, _, node_account_id, _, _ = mock_account_ids
    chunk_size = 1024
    message = "a" * (chunk_size + 512)

    tx = (
        TopicMessageSubmitTransaction()
        .set_topic_id(topic_id)
        .set_chunk_size(chunk_size)
        .set_message(message)
        .set_transaction_id(transaction_id)
        .set_node_account_ids([node_account_id])
        .freeze()
    )

    sizes = tx.body_size_all_chunks
    assert len(sizes) == 2
    # The first chunk should be larger than the second because it carries more message data
    assert sizes[0] > sizes[1]


def test_high_volume_defaults_to_false():
    """Test that high_volume defaults to False."""
    transaction = AccountCreateTransaction()

    assert transaction.high_volume is False


def test_high_volume_can_be_serialized(mock_client):
    """Test that high_volume is preserved during serialization/deserialization."""

    transaction = AccountCreateTransaction().set_key_without_alias(PrivateKey.generate_ed25519()).set_high_volume(True)

    transaction.freeze_with(mock_client)

    transaction_bytes = transaction.to_bytes()
    transaction_from_bytes = Transaction.from_bytes(transaction_bytes)

    assert isinstance(transaction_from_bytes, AccountCreateTransaction)
    assert transaction_from_bytes.high_volume is True


def test_high_volume_cannot_change_after_freeze(transaction_id, mock_account_ids):
    """Test that high_volume cannot be modified after freezing."""
    _, _, node_account_id, _, _ = mock_account_ids

    transaction = (
        AccountCreateTransaction()
        .set_key_without_alias(PrivateKey.generate_ed25519())
        .set_transaction_id(transaction_id)
        .set_node_account_ids([node_account_id])
        .freeze()
    )

    with pytest.raises(Exception, match="Transaction is immutable; it has been frozen."):
        transaction.set_high_volume(True)


def test_high_volume_is_included_in_protobuf_output(
    transaction_id,
    mock_account_ids,
):
    """Test that high_volume is correctly serialized into protobuf output."""
    _, _, node_account_id, _, _ = mock_account_ids

    # Test with high_volume=True
    transaction = (
        AccountCreateTransaction()
        .set_key_without_alias(PrivateKey.generate_ed25519())
        .set_transaction_id(transaction_id)
        .set_node_account_ids([node_account_id])
        .set_high_volume(True)
        .freeze()
    )

    assert transaction._transaction_body_bytes

    node_body_bytes = next(iter(transaction._transaction_body_bytes.values()))
    body_bytes = next(iter(node_body_bytes.values()))

    body = transaction_pb2.TransactionBody()
    body.ParseFromString(body_bytes)

    assert body.high_volume is True

    # Test with high_volume=False
    transaction_false = (
        AccountCreateTransaction()
        .set_key_without_alias(PrivateKey.generate_ed25519())
        .set_transaction_id(transaction_id)
        .set_node_account_ids([node_account_id])
        .set_high_volume(False)
        .freeze()
    )

    node_bytes_false = next(iter(transaction_false._transaction_body_bytes.values()))
    body_bytes_false = next(iter(node_bytes_false.values()))

    body_false = transaction_pb2.TransactionBody()
    body_false.ParseFromString(body_bytes_false)

    assert body_false.high_volume is False


def test_transaction_fee_accepts_hbar():
    """Test that transaction_fee accepts an Hbar value and stores it as tinybars."""
    tx = AccountCreateTransaction()

    tx.transaction_fee = Hbar(1)

    assert tx._transaction_fee == Hbar(1).to_tinybars()


def test_transaction_fee_rejects_bool():
    """Test transaction_fee rejects boolean values."""
    tx = AccountCreateTransaction()

    with pytest.raises(TypeError, match="fee must be of type Hbar or int"):
        tx.transaction_fee = True


def test_transaction_fee_rejects_invalid_type():
    """Test transaction_fee rejects invalid types."""
    tx = AccountCreateTransaction()

    with pytest.raises(TypeError, match="fee must be of type Hbar or int"):
        tx.transaction_fee = "100"


def test_transaction_fee_rejects_negative_int():
    """Test transaction_fee rejects negative integer values."""
    tx = AccountCreateTransaction()

    with pytest.raises(ValueError, match="fee must be greater than or equal to 0"):
        tx.transaction_fee = -1


def test_transaction_default_max_fee(mock_account_ids):
    """Test default transaction fee is set if no transaction fee is set."""
    account_id = mock_account_ids[0]

    tx = TopicMessageSubmitTransaction()
    tx.set_node_account_ids([AccountId(0, 0, 3)])
    tx.operator_account_id = account_id

    tx_body = tx.build_base_transaction_body()

    assert tx_body is not None
    assert tx_body.transactionFee == Hbar(2).to_tinybars()


def test_set_transaction_id():
    """Test setting the transaction ID using the property and setter."""
    transaction_id = TransactionId.generate(AccountId.from_string("0.0.2"))

    # backward compatiblity
    tx = AccountCreateTransaction()
    assert tx.transaction_id is None
    assert tx._transaction_ids.is_empty

    tx.transaction_id = transaction_id

    assert tx.transaction_id == transaction_id
    assert tx._transaction_ids.current == transaction_id

    # using setter
    tx = AccountCreateTransaction()
    assert tx.transaction_id is None
    assert tx._transaction_ids.is_empty

    return_value = tx.set_transaction_id(transaction_id)
    assert tx.transaction_id == transaction_id
    assert tx._transaction_ids.current == transaction_id
    assert return_value is tx


@pytest.mark.parametrize("transaction_id", [None, "0.0.2", True, 1, 0.1, {}, []])
def test_set_transaction_id_invalid_type(transaction_id):
    """Test that setting an invalid transaction ID type raises a TypeError."""
    tx = AccountCreateTransaction()

    with pytest.raises(TypeError, match="transaction_id must be of type TransactionId"):
        tx.transaction_id = transaction_id

    with pytest.raises(TypeError, match="transaction_id must be of type TransactionId"):
        tx.set_transaction_id(transaction_id)


@pytest.mark.parametrize(
    "transaction_id",
    [TransactionId(), TransactionId(AccountId.from_string("0.0.2"), None), TransactionId(None, Timestamp.generate())],
)
def test_set_transaction_id_invalid_value(transaction_id):
    """Test that setting an invalid transaction ID value raises a ValueError."""
    tx = AccountCreateTransaction()

    with pytest.raises(ValueError, match="transaction_id must have account_id and a valid_start period"):
        tx.transaction_id = transaction_id

    with pytest.raises(ValueError, match="transaction_id must have account_id and a valid_start period"):
        tx.set_transaction_id(transaction_id)


def test_body_bytes_for_each_node_on_freeze(mock_client):
    """Test transaction body bytes are created for each network node when frozen."""
    tx = AccountCreateTransaction().set_key_without_alias(PrivateKey.generate_ecdsa())
    tx.freeze_with(mock_client)

    transaction_body_bytes = tx._transaction_body_bytes
    transaction_id = tx._transaction_ids.current

    assert transaction_body_bytes
    assert transaction_body_bytes.keys() == {transaction_id}

    node_body_bytes = tx._transaction_body_bytes[transaction_id]
    assert node_body_bytes.keys() == {node._account_id for node in mock_client.network.nodes}

    for node_id, body_bytes in node_body_bytes.items():
        body = transaction_pb2.TransactionBody()
        body.ParseFromString(body_bytes)
        assert body.transactionID == transaction_id._to_proto()
        assert body.nodeAccountID == node_id._to_proto()

    assert tx._transaction_ids._locked is True
    assert tx._transaction_ids.index == 0

    assert tx._node_account_ids._locked is True
    assert tx._node_account_ids.index == 0


def test_body_bytes_for_each_node_on_manual_freeze(mock_client):
    """Test transaction body bytes are created for each manually configured node when frozen."""
    node_ids = [AccountId(0, 0, 3), AccountId(0, 0, 4)]

    tx = AccountCreateTransaction().set_key_without_alias(PrivateKey.generate_ecdsa()).set_node_account_ids(node_ids)
    tx.freeze_with(mock_client)

    transaction_body_bytes = tx._transaction_body_bytes
    transaction_id = tx._transaction_ids.current

    assert transaction_body_bytes
    assert set(transaction_body_bytes.keys()) == {transaction_id}

    node_body_bytes = tx._transaction_body_bytes[transaction_id]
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


def test_changing_node_ids_after_freeze_raises_error(mock_client):
    """Test changing node account IDs after freezing raises an error."""
    node_ids_1 = [AccountId.from_string("0.0.3"), AccountId.from_string("0.0.4")]
    node_ids_2 = [AccountId.from_string("0.0.5"), AccountId.from_string("0.0.6")]

    # Using freeze_with(client)
    transaction1 = AccountCreateTransaction().set_key_without_alias(PrivateKey.generate_ecdsa())
    transaction1.freeze_with(mock_client)
    with pytest.raises(RuntimeError, match="list is immutable"):
        transaction1.set_node_account_ids([node_ids_2])

    # Using freeze()
    transaction2 = (
        AccountCreateTransaction()
        .set_key_without_alias(PrivateKey.generate_ecdsa())
        .set_node_account_ids(node_ids_1)
        .set_transaction_id(TransactionId.generate(AccountId.from_string("0.0.2")))
    )
    transaction2.freeze()
    with pytest.raises(RuntimeError, match="list is immutable"):
        transaction2.set_node_account_ids([node_ids_2])


def test_changing_transaction_id_after_freeze_raises_error(mock_client):
    """Test changing the transaction ID after freezing raises an error."""
    node_ids = [AccountId.from_string("0.0.3"), AccountId.from_string("0.0.4")]
    transaction_id_1 = TransactionId.generate(AccountId.from_string("0.0.100"))
    transaction_id_2 = TransactionId.generate(AccountId.from_string("0.0.101"))

    # Using freeze_with(client)
    transaction1 = AccountCreateTransaction().set_key_without_alias(PrivateKey.generate_ecdsa())
    transaction1.freeze_with(mock_client)
    with pytest.raises(Exception, match="Transaction is immutable; it has been frozen."):
        transaction1.set_transaction_id(transaction_id_1)

    # Using freeze()
    transaction2 = (
        AccountCreateTransaction()
        .set_key_without_alias(PrivateKey.generate_ecdsa())
        .set_node_account_ids(node_ids)
        .set_transaction_id(transaction_id_1)
    )
    transaction2.freeze()
    with pytest.raises(Exception, match="Transaction is immutable; it has been frozen."):
        transaction2.set_transaction_id(transaction_id_2)


@pytest.mark.parametrize("client", ["Client", True, 1, 0.1, {}, []])
def test_transaction_execute_with_invalid_client_param(client):
    """Test execute() raises TypeError when client is invalid."""
    tx = AccountCreateTransaction()

    with pytest.raises(TypeError, match="client must be an instance of Client"):
        tx.execute(client)


def test_transaction_execute_with_none_client_param(mock_client):
    """Test execute() raises TypeError when client is None."""
    tx = AccountCreateTransaction().freeze_with(mock_client)

    with pytest.raises(TypeError, match="client must be an instance of Client"):
        tx.execute(None)


@pytest.mark.parametrize("validate_status", ["True", 1, None, 0.1, {}, []])
def test_transaction_execute_with_invalid_validate_status_param(mock_client, validate_status):
    """Test execute() raises TypeError when validate_status is invalid."""
    tx = AccountCreateTransaction()

    with pytest.raises(TypeError, match="validate_status must be a boolean"):
        tx.execute(mock_client, validate_status=validate_status)


@pytest.mark.parametrize("wait_for_receipt", ["True", 1, None, 0.1, {}, []])
def test_transaction_execute_with_invalid_wait_for_receipt_param(mock_client, wait_for_receipt):
    """Test execute() raises TypeError when wait_for_receipt is invalid."""
    tx = AccountCreateTransaction()

    with pytest.raises(TypeError, match="wait_for_receipt must be a boolean"):
        tx.execute(mock_client, wait_for_receipt=wait_for_receipt)


@pytest.mark.parametrize("timeout", ["1.0", True, {}, []])
def test_transaction_execute_with_invalid_timeout_param(mock_client, timeout):
    """Test execute() raises TypeError when timeout is invalid."""
    tx = AccountCreateTransaction()

    with pytest.raises(TypeError, match="timeout must be a int or float"):
        tx.execute(mock_client, timeout=timeout)


def test_is_signed_by_returns_false_when_tx_not_frozen():
    """Test signed_by return false if the transaction is not frozen."""
    transaction = AccountCreateTransaction()
    key = PrivateKey.generate_ed25519().public_key()

    assert transaction.is_signed_by(key) is False


def test_is_signed_by_returns_false_when_signature_map_is_missing():
    """Test signed by return false when the transaction is not signed by any key."""
    transaction = AccountCreateTransaction()
    key = PrivateKey.generate_ed25519().public_key()

    transaction = (
        AccountCreateTransaction()
        .set_node_account_ids([AccountId.from_string("0.0.4")])
        .set_transaction_id(TransactionId.generate(AccountId.from_string("0.0.2")))
    ).freeze()

    assert transaction.is_signed_by(key) is False


def test_is_signed_by_returns_false_when_signed_by_different_key():
    """Test is signed_by return false when tx signed by diffrent key."""
    key1 = PrivateKey.generate_ed25519()
    key2 = PrivateKey.generate_ed25519()

    transaction = (
        AccountCreateTransaction()
        .set_node_account_ids([AccountId.from_string("0.0.4")])
        .set_transaction_id(TransactionId.generate(AccountId.from_string("0.0.2")))
    ).freeze()
    transaction.sign(key1)

    assert transaction.is_signed_by(key2.public_key()) is False


def test_is_signed_by_returns_true_when_signed_by_given_key():
    """Test signed by return true when signed by given key."""
    key = PrivateKey.generate_ed25519()

    transaction = (
        AccountCreateTransaction()
        .set_node_account_ids([AccountId.from_string("0.0.4")])
        .set_transaction_id(TransactionId.generate(AccountId.from_string("0.0.2")))
    ).freeze()

    transaction.sign(key)
    assert transaction.is_signed_by(key.public_key()) is True


# Test transaction vlidation


def test_validate_transaction_bodies_single_transaction():
    """Test validation of a single non-chunked transaction."""
    create_account_tx = (
        AccountCreateTransaction().set_account_memo("Test account").set_key_without_alias(PrivateKey.generate_ed25519())
    )
    transaction_id = TransactionId.generate(AccountId(0, 0, 2))

    body = transaction_pb2.TransactionBody()
    body.transactionID.CopyFrom(transaction_id._to_proto())
    body.transactionFee = 100
    body.cryptoCreateAccount.CopyFrom(create_account_tx._build_proto_body())

    Transaction._validate_transaction_bodies(
        transaction_type="cryptoCreateAccount",
        transaction_ids=[transaction_id],
        node_ids=[],
        bodies=[body],
    )


def test_validate_transaction_bodies_multiple_nodes():
    """Test validation of transaction bodies for multiple nodes."""
    create_account_tx = (
        AccountCreateTransaction().set_account_memo("Test account").set_key_without_alias(PrivateKey.generate_ed25519())
    )
    transaction_id = TransactionId.generate(AccountId(0, 0, 2))

    body1 = transaction_pb2.TransactionBody()
    body1.transactionID.CopyFrom(transaction_id._to_proto())
    body1.nodeAccountID.CopyFrom(AccountId(0, 0, 3)._to_proto())
    body1.transactionFee = 100
    body1.cryptoCreateAccount.CopyFrom(create_account_tx._build_proto_body())

    body2 = transaction_pb2.TransactionBody()
    body2.transactionID.CopyFrom(transaction_id._to_proto())
    body2.nodeAccountID.CopyFrom(AccountId(0, 0, 4)._to_proto())
    body2.transactionFee = 100
    body2.cryptoCreateAccount.CopyFrom(create_account_tx._build_proto_body())

    Transaction._validate_transaction_bodies(
        transaction_type="cryptoCreateAccount",
        transaction_ids=[transaction_id],
        node_ids=[
            AccountId(0, 0, 3),
            AccountId(0, 0, 4),
        ],
        bodies=[body1, body2],
    )


def test_validate_transaction_bodies_chunk_transaction(topic_id):
    """Test validation of a chunked transaction."""
    # Chunk transaction IDs share the payer and have increasing valid starts, as freeze() generates them
    transaction_id1 = TransactionId.from_string("0.0.2@1700000000.0")
    transaction_id2 = TransactionId.from_string("0.0.2@1700000000.1")

    chunk1 = (TopicMessageSubmitTransaction().set_topic_id(topic_id).set_message("Hello"))._build_proto_body()

    chunk1.chunkInfo.CopyFrom(
        consensus_submit_message_pb2.ConsensusMessageChunkInfo(
            initialTransactionID=transaction_id1._to_proto(),
            total=2,
            number=1,
        )
    )

    chunk2 = (TopicMessageSubmitTransaction().set_topic_id(topic_id).set_message("World"))._build_proto_body()
    chunk2.chunkInfo.CopyFrom(
        consensus_submit_message_pb2.ConsensusMessageChunkInfo(
            initialTransactionID=transaction_id1._to_proto(),
            total=2,
            number=2,
        )
    )

    body1 = transaction_pb2.TransactionBody()
    body1.transactionID.CopyFrom(transaction_id1._to_proto())
    body1.transactionFee = 100
    body1.consensusSubmitMessage.CopyFrom(chunk1)

    body2 = transaction_pb2.TransactionBody()
    body2.transactionID.CopyFrom(transaction_id2._to_proto())
    body2.transactionFee = 100
    body2.consensusSubmitMessage.CopyFrom(chunk2)

    Transaction._validate_transaction_bodies(
        transaction_type="consensusSubmitMessage",
        transaction_ids=[transaction_id1, transaction_id2],
        node_ids=[],
        bodies=[body1, body2],
    )


def test_validate_transaction_bodies_chunk_transaction_mutiple_node_ids(topic_id):
    """Test validation of a chunked transaction mutiple node."""
    node1 = AccountId.from_string("0.0.101")
    node2 = AccountId.from_string("0.0.102")

    # Chunk transaction IDs share the payer and have increasing valid starts, as freeze() generates them
    transaction_id1 = TransactionId.from_string("0.0.2@1700000000.0")
    transaction_id2 = TransactionId.from_string("0.0.2@1700000000.1")

    chunk1 = (TopicMessageSubmitTransaction().set_topic_id(topic_id).set_message("Hello"))._build_proto_body()

    chunk1.chunkInfo.CopyFrom(
        consensus_submit_message_pb2.ConsensusMessageChunkInfo(
            initialTransactionID=transaction_id1._to_proto(),
            total=2,
            number=1,
        )
    )

    chunk2 = (TopicMessageSubmitTransaction().set_topic_id(topic_id).set_message("World"))._build_proto_body()
    chunk2.chunkInfo.CopyFrom(
        consensus_submit_message_pb2.ConsensusMessageChunkInfo(
            initialTransactionID=transaction_id1._to_proto(),
            total=2,
            number=2,
        )
    )

    body1 = transaction_pb2.TransactionBody()
    body1.transactionID.CopyFrom(transaction_id1._to_proto())
    body1.nodeAccountID.CopyFrom(node1._to_proto())
    body1.transactionFee = 100
    body1.consensusSubmitMessage.CopyFrom(chunk1)

    body2 = transaction_pb2.TransactionBody()
    body2.transactionID.CopyFrom(transaction_id1._to_proto())
    body2.nodeAccountID.CopyFrom(node2._to_proto())
    body2.transactionFee = 100
    body2.consensusSubmitMessage.CopyFrom(chunk1)

    body3 = transaction_pb2.TransactionBody()
    body3.transactionID.CopyFrom(transaction_id2._to_proto())
    body3.nodeAccountID.CopyFrom(node1._to_proto())
    body3.transactionFee = 100
    body3.consensusSubmitMessage.CopyFrom(chunk2)

    body4 = transaction_pb2.TransactionBody()
    body4.transactionID.CopyFrom(transaction_id2._to_proto())
    body4.nodeAccountID.CopyFrom(node2._to_proto())
    body4.transactionFee = 100
    body4.consensusSubmitMessage.CopyFrom(chunk2)

    Transaction._validate_transaction_bodies(
        transaction_type="consensusSubmitMessage",
        transaction_ids=[transaction_id1, transaction_id2],
        node_ids=[node1, node2],
        bodies=[body1, body2, body3, body4],
    )


def test_validate_transaction_bodies_rejects_inconsistent_bodies():
    """Test inconsistent transaction bodies are rejected."""
    create_account_tx1 = (
        AccountCreateTransaction().set_account_memo("Test account").set_key_without_alias(PrivateKey.generate_ed25519())
    )
    create_account_tx2 = (
        AccountCreateTransaction().set_account_memo("Test account").set_key_without_alias(PrivateKey.generate_ed25519())
    )

    transaction_id = TransactionId.generate(AccountId(0, 0, 2))

    body1 = transaction_pb2.TransactionBody()
    body1.transactionID.CopyFrom(transaction_id._to_proto())
    body1.nodeAccountID.CopyFrom(AccountId(0, 0, 3)._to_proto())
    body1.transactionFee = 100
    body1.cryptoCreateAccount.CopyFrom(create_account_tx1._build_proto_body())

    body2 = transaction_pb2.TransactionBody()
    body2.transactionID.CopyFrom(transaction_id._to_proto())
    body2.nodeAccountID.CopyFrom(AccountId(0, 0, 4)._to_proto())
    body2.transactionFee = 100
    body2.cryptoCreateAccount.CopyFrom(create_account_tx2._build_proto_body())

    with pytest.raises(
        ValueError,
        match="Failed to validate transaction bodies",
    ):
        Transaction._validate_transaction_bodies(
            transaction_type="cryptoCreateAccount",
            transaction_ids=[transaction_id],
            node_ids=[
                AccountId(0, 0, 3),
                AccountId(0, 0, 4),
            ],
            bodies=[body1, body2],
        )


@pytest.mark.parametrize(
    "ignored_fields",
    [
        set(),
        {"transactionID"},
        {"nodeAccountID"},
        {"transactionID", "nodeAccountID"},
    ],
)
def test_compare_transaction_bodies_equal(
    ignored_fields: set[str],
):
    """Test transaction bodies are equal when all compared fields match."""
    create_account_tx = (
        AccountCreateTransaction().set_account_memo("Test account").set_key_without_alias(PrivateKey.generate_ed25519())
    )

    first = transaction_pb2.TransactionBody(
        transactionID=basic_types_pb2.TransactionID(
            accountID=basic_types_pb2.AccountID(accountNum=2),
        ),
        cryptoCreateAccount=create_account_tx._build_proto_body(),
    )
    second = transaction_pb2.TransactionBody(
        transactionID=basic_types_pb2.TransactionID(
            accountID=basic_types_pb2.AccountID(accountNum=2),
        ),
        cryptoCreateAccount=create_account_tx._build_proto_body(),
    )

    assert Transaction._compare_transaction_bodies(first, second, ignored_fields) is True


def test_compare_transaction_bodies_different_field():
    """Test transaction bodies differ when a non-ignored field differs."""
    create_account_tx1 = (
        AccountCreateTransaction().set_account_memo("Test account").set_key_without_alias(PrivateKey.generate_ed25519())
    )
    create_account_tx2 = (
        AccountCreateTransaction().set_account_memo("Test account").set_key_without_alias(PrivateKey.generate_ed25519())
    )

    first = transaction_pb2.TransactionBody(
        transactionID=basic_types_pb2.TransactionID(
            accountID=basic_types_pb2.AccountID(accountNum=2),
        ),
        cryptoCreateAccount=create_account_tx1._build_proto_body(),
    )
    second = transaction_pb2.TransactionBody(
        transactionID=basic_types_pb2.TransactionID(
            accountID=basic_types_pb2.AccountID(accountNum=2),
        ),
        cryptoCreateAccount=create_account_tx2._build_proto_body(),
    )

    assert Transaction._compare_transaction_bodies(first, second, set()) is False


def test_compare_transaction_bodies_ignores_selected_fields_only():
    """Test ignored fields do not hide differences in other fields."""
    first = transaction_pb2.TransactionBody(
        transactionID=basic_types_pb2.TransactionID(
            accountID=basic_types_pb2.AccountID(accountNum=2),
        ),
        nodeAccountID=basic_types_pb2.AccountID(accountNum=3),
        transactionFee=100,
    )
    second = transaction_pb2.TransactionBody(
        transactionID=basic_types_pb2.TransactionID(
            accountID=basic_types_pb2.AccountID(accountNum=2),
        ),
        nodeAccountID=basic_types_pb2.AccountID(accountNum=5),
        transactionFee=200,
    )

    # ignore transactionFee and nodeAccountId
    assert Transaction._compare_transaction_bodies(first, second, {"transactionFee", "nodeAccountID"}) is True
    # ignore nodeAccountId
    assert Transaction._compare_transaction_bodies(first, second, {"nodeAccountID"}) is False


def test_compare_transaction_bodies_ignores_selected_nested_fields_only():
    """Test ignored fields do not hide differences in other fields."""
    create_account_tx1 = (
        AccountCreateTransaction().set_account_memo("Test account").set_key_without_alias(PrivateKey.generate_ed25519())
    )
    create_account_tx2 = (
        AccountCreateTransaction().set_account_memo("Test account").set_key_without_alias(PrivateKey.generate_ed25519())
    )

    first = transaction_pb2.TransactionBody(
        transactionID=basic_types_pb2.TransactionID(
            accountID=basic_types_pb2.AccountID(accountNum=2),
        ),
        cryptoCreateAccount=create_account_tx1._build_proto_body(),
    )
    second = transaction_pb2.TransactionBody(
        transactionID=basic_types_pb2.TransactionID(
            accountID=basic_types_pb2.AccountID(accountNum=2),
        ),
        cryptoCreateAccount=create_account_tx2._build_proto_body(),
    )

    # ignore key
    assert Transaction._compare_transaction_bodies(first, second, {"key"}) is True
    # ignore nodeAccountId
    assert Transaction._compare_transaction_bodies(first, second, {"nodeAccountID"}) is False


def test_lock_restored_transaction_does_not_lock_unfrozen_transaction():
    """Test unfrozen transaction identifiers and node IDs remain unlocked."""
    transaction = (
        AccountCreateTransaction().set_account_memo("Test account").set_key_without_alias(PrivateKey.generate_ed25519())
    )

    Transaction._lock_restored_transaction(transaction)

    assert not transaction._transaction_ids._locked
    assert not transaction._node_account_ids._locked


def test_lock_restored_transaction_locks_frozen_transaction(mock_client):
    """Test frozen transaction identifiers and node IDs are locked."""
    transaction = (
        AccountCreateTransaction()
        .set_account_memo("Test account")
        .set_key_without_alias(PrivateKey.generate_ed25519())
        .freeze_with(mock_client)
    )

    Transaction._lock_restored_transaction(transaction)

    assert transaction._transaction_ids._locked
    assert transaction._node_account_ids._locked


def test_validate_transaction_pairs_valid_pairs():
    """Test that valid transaction pairs pass validation."""
    transaction_id = TransactionId.generate(AccountId.from_string("0.0.2"))
    node_a = AccountId.from_string("0.0.3")
    node_b = AccountId.from_string("0.0.4")

    bodies = [
        transaction_pb2.TransactionBody(transactionID=transaction_id._to_proto(), nodeAccountID=node_a._to_proto()),
        transaction_pb2.TransactionBody(transactionID=transaction_id._to_proto(), nodeAccountID=node_b._to_proto()),
    ]

    Transaction._validate_transaction_pairs(
        [transaction_id],
        [node_a, node_b],
        bodies,
    )


def test_validate_transaction_pairs_invalid_valid_pairs():
    """Test that invalid valid transaction pairs fails validation."""
    transaction_id = TransactionId.generate(AccountId.from_string("0.0.2"))
    node_a = AccountId.from_string("0.0.3")
    node_b = AccountId.from_string("0.0.4")

    bodies = [
        transaction_pb2.TransactionBody(transactionID=transaction_id._to_proto(), nodeAccountID=node_a._to_proto()),
        transaction_pb2.TransactionBody(
            transactionID=transaction_id._to_proto(),
            nodeAccountID=node_a._to_proto(),  # Duplicate; node_b is missing.
        ),
    ]

    with pytest.raises(ValueError, match="duplicate transaction ID and node account ID pair"):
        Transaction._validate_transaction_pairs(
            [transaction_id],
            [node_a, node_b],
            bodies,
        )


def test_validate_transaction_pairs_rejects_missing_pair():
    """Test that validation rejects a missing transaction pair."""
    transaction_id = TransactionId.generate(AccountId.from_string("0.0.2"))
    node_a = AccountId.from_string("0.0.3")
    node_b = AccountId.from_string("0.0.4")

    bodies = [
        transaction_pb2.TransactionBody(transactionID=transaction_id._to_proto(), nodeAccountID=node_a._to_proto()),
    ]

    with pytest.raises(ValueError, match="missing or incorrectly ordered"):
        Transaction._validate_transaction_pairs(
            [transaction_id],
            [node_a, node_b],
            bodies,
        )


def test_validate_transaction_pairs_rejects_incorrect_order():
    """Test that validation rejects transaction pairs in the wrong order."""
    transaction_id = TransactionId.generate(AccountId.from_string("0.0.2"))
    node_a = AccountId.from_string("0.0.3")
    node_b = AccountId.from_string("0.0.4")

    bodies = [
        transaction_pb2.TransactionBody(transactionID=transaction_id._to_proto(), nodeAccountID=node_b._to_proto()),
        transaction_pb2.TransactionBody(transactionID=transaction_id._to_proto(), nodeAccountID=node_a._to_proto()),
    ]

    with pytest.raises(ValueError, match="missing or incorrectly ordered"):
        Transaction._validate_transaction_pairs(
            [transaction_id],
            [node_a, node_b],
            bodies,
        )


def test_validate_transaction_pairs_rejects_unexpected_transaction_id():
    """Test that validation rejects a body with an unexpected transaction ID."""
    node_a = AccountId.from_string("0.0.3")
    transaction_id = TransactionId.generate(AccountId.from_string("0.0.2"))

    body = transaction_pb2.TransactionBody(
        transactionID=TransactionId.generate(AccountId.from_string("0.0.101"))._to_proto(),
        nodeAccountID=node_a._to_proto(),
    )

    with pytest.raises(ValueError, match="missing or incorrectly ordered transaction-node pairs"):
        Transaction._validate_transaction_pairs(
            [transaction_id],
            [node_a],
            [body],
        )


def test_validate_transaction_pairs_rejects_missing_node_account_id():
    """Test that validation rejects a body without a node account ID."""
    transaction_id = TransactionId.generate(AccountId.from_string("0.0.3"))

    body = transaction_pb2.TransactionBody(
        transactionID=transaction_id._to_proto(),
    )

    with pytest.raises(ValueError, match="transaction ID or node account ID is missing"):
        Transaction._validate_transaction_pairs(
            [transaction_id],
            [AccountId.from_string("0.0.3")],
            [body],
        )


def test_validate_transaction_pairs_valid_multiple_transactions():
    """Test that valid transaction pairs across multiple transactions pass validation."""
    tx1 = TransactionId.generate(AccountId.from_string("0.0.5"))
    tx2 = TransactionId.generate(AccountId.from_string("0.0.6"))

    node_a = AccountId.from_string("0.0.3")
    node_b = AccountId.from_string("0.0.4")

    bodies = [
        transaction_pb2.TransactionBody(transactionID=tx1._to_proto(), nodeAccountID=node_a._to_proto()),
        transaction_pb2.TransactionBody(transactionID=tx1._to_proto(), nodeAccountID=node_b._to_proto()),
        transaction_pb2.TransactionBody(transactionID=tx2._to_proto(), nodeAccountID=node_a._to_proto()),
        transaction_pb2.TransactionBody(transactionID=tx2._to_proto(), nodeAccountID=node_b._to_proto()),
    ]

    Transaction._validate_transaction_pairs(
        [tx1, tx2],
        [node_a, node_b],
        bodies,
    )


def test_validate_transaction_pairs_valid_multiple_duplicate_transactions():
    """Test that validation rejects duplicate transaction pairs across multiple transactions."""
    tx1 = TransactionId.generate(AccountId.from_string("0.0.5"))
    tx2 = TransactionId.generate(AccountId.from_string("0.0.6"))

    node_a = AccountId.from_string("0.0.3")
    node_b = AccountId.from_string("0.0.4")

    bodies = [
        transaction_pb2.TransactionBody(transactionID=tx1._to_proto(), nodeAccountID=node_a._to_proto()),
        transaction_pb2.TransactionBody(transactionID=tx1._to_proto(), nodeAccountID=node_a._to_proto()),
        transaction_pb2.TransactionBody(transactionID=tx2._to_proto(), nodeAccountID=node_b._to_proto()),
        transaction_pb2.TransactionBody(transactionID=tx2._to_proto(), nodeAccountID=node_b._to_proto()),
    ]

    with pytest.raises(ValueError, match="duplicate transaction ID and node account ID pair"):
        Transaction._validate_transaction_pairs(
            [tx1, tx2],
            [node_a, node_b],
            bodies,
        )


def test_validate_transaction_pairs_valid_multiple_transactions_unexpected_tx_id():
    """Test that validation rejects transaction pairs across multiple transactions for unexpected tx_id."""
    tx1 = TransactionId.generate(AccountId.from_string("0.0.5"))
    tx2 = TransactionId.generate(AccountId.from_string("0.0.6"))

    node_a = AccountId.from_string("0.0.3")
    node_b = AccountId.from_string("0.0.4")

    bodies = [
        transaction_pb2.TransactionBody(transactionID=tx1._to_proto(), nodeAccountID=node_a._to_proto()),
        transaction_pb2.TransactionBody(transactionID=tx1._to_proto(), nodeAccountID=node_b._to_proto()),
        transaction_pb2.TransactionBody(
            transactionID=TransactionId.generate(AccountId.from_string("0.0.100"))._to_proto(),
            nodeAccountID=node_a._to_proto(),
        ),
        transaction_pb2.TransactionBody(transactionID=tx2._to_proto(), nodeAccountID=node_b._to_proto()),
    ]

    with pytest.raises(ValueError, match="missing or incorrectly ordered transaction-node pairs"):
        Transaction._validate_transaction_pairs(
            [tx1, tx2],
            [node_a, node_b],
            bodies,
        )


def test_validate_transaction_pairs_valid_multiple_transactions_unorder():
    """Test that validation rejects unorder transaction pairs across multiple transactions."""
    tx1 = TransactionId.generate(AccountId.from_string("0.0.5"))
    tx2 = TransactionId.generate(AccountId.from_string("0.0.6"))

    node_a = AccountId.from_string("0.0.3")
    node_b = AccountId.from_string("0.0.4")

    bodies = [
        transaction_pb2.TransactionBody(transactionID=tx2._to_proto(), nodeAccountID=node_a._to_proto()),
        transaction_pb2.TransactionBody(transactionID=tx2._to_proto(), nodeAccountID=node_b._to_proto()),
        transaction_pb2.TransactionBody(transactionID=tx1._to_proto(), nodeAccountID=node_a._to_proto()),
        transaction_pb2.TransactionBody(transactionID=tx1._to_proto(), nodeAccountID=node_b._to_proto()),
    ]

    with pytest.raises(ValueError, match="missing or incorrectly ordered transaction-node pairs"):
        Transaction._validate_transaction_pairs(
            [tx1, tx2],
            [node_a, node_b],
            bodies,
        )


def test_validate_transaction_pairs_valid_multiple_transactions_missing_pair():
    """Test that validation rejects unorder transaction pairs across multiple transactions."""
    tx1 = TransactionId.generate(AccountId.from_string("0.0.5"))
    tx2 = TransactionId.generate(AccountId.from_string("0.0.6"))

    node_a = AccountId.from_string("0.0.3")
    node_b = AccountId.from_string("0.0.4")

    bodies = [
        transaction_pb2.TransactionBody(transactionID=tx1._to_proto(), nodeAccountID=node_a._to_proto()),
        transaction_pb2.TransactionBody(transactionID=tx2._to_proto(), nodeAccountID=node_b._to_proto()),
        transaction_pb2.TransactionBody(transactionID=tx2._to_proto(), nodeAccountID=node_a._to_proto()),
    ]

    with pytest.raises(ValueError, match="missing or incorrectly ordered transaction-node pairs"):
        Transaction._validate_transaction_pairs(
            [tx1, tx2],
            [node_a, node_b],
            bodies,
        )


def test_from_bytes_rejects_mixed_frozen_and_template_transaction_list(file_id, transaction_id, private_key):
    """Test that a TransactionList mixing frozen and non-frozen entries is rejected."""
    node_account_id = AccountId(0, 0, 3)

    # Frozen (prepared) entry.
    frozen = (
        FileAppendTransaction()
        .set_file_id(file_id)
        .set_contents(b"frozen-content")
        .set_transaction_id(transaction_id)
        .set_node_account_ids([node_account_id])
        .freeze()
    )
    frozen_entries = list(TransactionList.FromString(frozen.to_bytes()).transaction_list)

    # Non-frozen (template) entry of the same type.
    template = (
        FileAppendTransaction()
        .set_file_id(file_id)
        .set_contents(b"template-content")
        .set_transaction_id(transaction_id)
        .set_node_account_ids([node_account_id])
    )
    template_entries = list(TransactionList.FromString(template.to_bytes()).transaction_list)

    mixed_bytes = TransactionList(transaction_list=frozen_entries + template_entries).SerializeToString()

    with pytest.raises(ValueError, match="mix of frozen and non-frozen"):
        Transaction.from_bytes(mixed_bytes)


def test_from_bytes_restores_legacy_top_level_sig_map_as_frozen(topic_id, transaction_id, private_key):
    """Test that a legacy bodyBytes + top-level sigMap transaction restores as frozen with signatures."""
    node_account_id = AccountId(0, 0, 3)

    tx = (
        TopicMessageSubmitTransaction()
        .set_topic_id(topic_id)
        .set_message(b"legacy-sigmap-message")
        .set_transaction_id(transaction_id)
        .set_node_account_ids([node_account_id])
        .freeze()
    )
    tx.sign(private_key)

    body_bytes = tx._current_body_bytes()
    sig_map = tx._signature_map[body_bytes]

    # Legacy foreign format: bodyBytes + sigMap at the top-level Transaction,
    # instead of the modern signedTransactionBytes wrapper.
    legacy_transaction = transaction_pb2.Transaction(bodyBytes=body_bytes)
    legacy_transaction.sigMap.CopyFrom(sig_map)
    legacy_bytes = TransactionList(transaction_list=[legacy_transaction]).SerializeToString()

    restored = Transaction.from_bytes(legacy_bytes)

    assert type(restored) is type(tx)
    assert restored._is_frozen
    assert body_bytes in restored._signature_map
    assert restored.transaction_id == tx.transaction_id


def test_from_bytes_restores_legacy_unsigned_file_append_chunks(file_id, transaction_id):
    """Test that legacy unsigned file append chunks are restored correctly."""
    tx = (
        FileAppendTransaction()
        .set_file_id(file_id)
        .set_contents(b"AAAABBBBCCCC")
        .set_chunk_size(4)
        .set_transaction_id(transaction_id)
        .set_node_account_ids([AccountId(0, 0, 3)])
        .freeze()
    )
    entries = [
        transaction_pb2.Transaction(bodyBytes=body_bytes)
        for node_bodies in tx._transaction_body_bytes.values()
        for body_bytes in node_bodies.values()
    ]

    restored = Transaction.from_bytes(TransactionList(transaction_list=entries).SerializeToString())

    assert restored._is_frozen
    assert restored._transaction_body_bytes == tx._transaction_body_bytes
    assert len(restored._transaction_ids) == 3
