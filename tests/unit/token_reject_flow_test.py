from __future__ import annotations

from itertools import permutations
from unittest.mock import Mock, patch

import grpc
import pytest

from hiero_sdk_python import AccountId, Client, NftId, PrivateKey, ResponseCode, TokenId, TokenRejectFlow
from hiero_sdk_python.client.network import Network
from hiero_sdk_python.exceptions import PrecheckError, ReceiptStatusError
from hiero_sdk_python.hapi.services.response_header_pb2 import ResponseHeader
from hiero_sdk_python.hapi.services.response_pb2 import Response
from hiero_sdk_python.hapi.services.transaction_contents_pb2 import SignedTransaction
from hiero_sdk_python.hapi.services.transaction_get_receipt_pb2 import TransactionGetReceiptResponse
from hiero_sdk_python.hapi.services.transaction_pb2 import TransactionBody
from hiero_sdk_python.hapi.services.transaction_receipt_pb2 import TransactionReceipt as ReceiptProto
from hiero_sdk_python.hapi.services.transaction_response_pb2 import TransactionResponse as ResponseProto
from hiero_sdk_python.logger.log_level import LogLevel
from hiero_sdk_python.node import _Node
from hiero_sdk_python.transaction.transaction_receipt import TransactionReceipt


pytestmark = pytest.mark.unit


@pytest.fixture
def flow_client():
    """Use real SDK clients and nodes with transport supplied by flow_rpc."""
    nodes = [_Node(AccountId(0, 0, num), f"node{num}.example.com:50211", None) for num in (3, 4)]
    network = Network(nodes=nodes)
    network.set_transport_security(False)
    client = Client(network)
    client.set_operator(AccountId(0, 0, 1984), PrivateKey.generate_ed25519())
    client.set_grpc_deadline(3)
    client.max_attempts = 1
    client.logger.set_level(LogLevel.DISABLED)
    try:
        yield client
    finally:
        client.close()


@pytest.fixture
def receipt_responses():
    """Provide distinct successful network responses for both receipt queries."""
    return [
        Response(
            transactionGetReceipt=TransactionGetReceiptResponse(
                header=ResponseHeader(nodeTransactionPrecheckCode=ResponseCode.OK),
                receipt=ReceiptProto(status=ResponseCode.SUCCESS),
            )
        )
        for _ in range(2)
    ]


@pytest.fixture
def flow_rpc(receipt_responses):
    """Mock only gRPC transport; execute, freezing, signing and receipts stay real."""
    rpc = Mock()
    rpc.rejectToken.return_value = ResponseProto(nodeTransactionPrecheckCode=ResponseCode.OK)
    rpc.dissociateTokens.return_value = ResponseProto(nodeTransactionPrecheckCode=ResponseCode.OK)
    rpc.getTransactionReceipts.side_effect = receipt_responses

    channel = Mock(spec=grpc.Channel)

    def unary_unary(method, **kwargs):
        return getattr(rpc, method.rsplit("/", 1)[-1])

    channel.unary_unary.side_effect = unary_unary
    with (
        patch("grpc.insecure_channel", return_value=channel),
        patch("grpc.intercept_channel", return_value=channel),
    ):
        yield rpc


@pytest.fixture(params=["evm", "key"])
def alias_owner(request):
    """Cover EVM addresses and public-key aliases."""
    if request.param == "evm":
        return AccountId.from_string("0x" + "12" * 20)
    return AccountId(0, 0, 0, alias_key=PrivateKey.generate_ed25519().public_key())


def make_flow():
    """Create a rejection flow with an owner and one fungible token ID."""
    return TokenRejectFlow().set_owner_id(AccountId(0, 0, 100)).add_token_id(TokenId(0, 0, 200))


def test_builders_copy_lists_and_chain():
    """Test builders support chaining, copy input lists and keep instances independent."""
    tokens = [TokenId(0, 0, 200)]
    nfts = [NftId(TokenId(0, 0, 300), 1)]
    nodes = [AccountId(0, 0, 3)]
    flow = TokenRejectFlow()
    assert flow.set_owner_id(AccountId(0, 0, 100)) is flow
    assert flow.set_token_ids(tokens) is flow
    assert flow.set_nft_ids(nfts) is flow
    assert flow.set_node_account_ids(nodes) is flow
    tokens.clear()
    nfts.clear()
    nodes.clear()
    assert len(flow.token_ids) == len(flow.nft_ids) == len(flow.node_account_ids) == 1
    assert flow.add_token_id(TokenId(0, 0, 201)) is flow
    assert flow.add_nft_id(NftId(TokenId(0, 0, 300), 2)) is flow
    assert TokenRejectFlow().token_ids == []
    assert TokenRejectFlow().nft_ids == []
    assert flow.set_node_account_ids(None) is flow
    assert flow.node_account_ids is None


@pytest.mark.parametrize(
    "method, value, error",
    [
        ("set_owner_id", "0.0.1", TypeError),
        ("set_token_ids", "0.0.1", TypeError),
        ("set_token_ids", ["0.0.1"], TypeError),
        ("add_token_id", None, TypeError),
        ("set_nft_ids", ["0.0.1/1"], TypeError),
        ("add_nft_id", NftId(TokenId(0, 0, 1), 0), ValueError),
        ("set_node_account_ids", ["0.0.3"], TypeError),
        ("freeze_with", None, TypeError),
        ("sign", "private key", TypeError),
        ("sign_with_operator", None, TypeError),
    ],
)
def test_setter_validation(method, value, error):
    """Test setters reject invalid argument types and values."""
    with pytest.raises(error):
        getattr(TokenRejectFlow(), method)(value)


def test_execution_validation_before_submission(flow_client, flow_rpc):
    """Test missing or invalid inputs prevent transaction submission."""
    with pytest.raises(ValueError, match="owner_id"):
        TokenRejectFlow().execute(flow_client)
    with pytest.raises(TypeError, match="client"):
        make_flow().execute(None)
    flow = make_flow()
    flow.token_ids.append("invalid")
    with pytest.raises(TypeError, match="token_ids"):
        flow.execute(flow_client)
    assert flow_rpc.mock_calls == [], "Invalid inputs must not reach the network"


def test_empty_assets_raise_node_precheck_error(flow_client, flow_rpc):
    """Submit empty rejection inputs and propagate the node's precheck error."""
    flow_rpc.rejectToken.return_value = ResponseProto(
        nodeTransactionPrecheckCode=ResponseCode.EMPTY_TOKEN_REFERENCE_LIST,
    )
    flow = TokenRejectFlow().set_owner_id(AccountId(0, 0, 100))

    with pytest.raises(PrecheckError) as caught:
        flow.execute(flow_client)

    assert caught.value.status == ResponseCode.EMPTY_TOKEN_REFERENCE_LIST
    flow_rpc.rejectToken.assert_called_once()
    flow_rpc.getTransactionReceipts.assert_not_called()
    flow_rpc.dissociateTokens.assert_not_called()

    signed = SignedTransaction.FromString(flow_rpc.rejectToken.call_args.args[0].signedTransactionBytes)
    body = TransactionBody.FromString(signed.bodyBytes)
    assert body.HasField("tokenReject")
    assert len(body.tokenReject.rejections) == 0


@pytest.mark.parametrize("account_num", [0, 100])
def test_owner_setter_rejects_aliases(alias_owner, account_num):
    """Reject aliases even when the numeric account number has been populated."""
    alias_owner.num = account_num
    flow = make_flow()
    original_owner = flow.owner_id
    with pytest.raises(ValueError, match="numeric AccountId"):
        flow.set_owner_id(alias_owner)
    assert flow.owner_id is original_owner


@pytest.mark.parametrize("account_num", [0, 100])
def test_execution_rejects_aliases_before_submission(flow_client, flow_rpc, alias_owner, account_num):
    """Revalidate a public owner_id that was changed after the setter ran."""
    alias_owner.num = account_num
    flow = make_flow()
    flow.owner_id = alias_owner
    with pytest.raises(ValueError, match="numeric AccountId"):
        flow.execute(flow_client)
    assert flow_rpc.mock_calls == [], "Alias owners must fail before rejection is submitted"


@pytest.mark.parametrize("first,last", list(permutations(["private", "callback", "operator"], 2)))
def test_signer_options_replace_each_other(mock_client, first, last):
    """Test each signing option replaces the previous signer without changing the freezing client."""
    key = PrivateKey.generate()
    callback = key.sign

    # Operators backed by callbacks don't have an in process pvt key.
    mock_client.set_operator_with(mock_client.operator_account_id, key.public_key(), callback)
    assert mock_client.operator_private_key is None
    flow = make_flow()
    assert flow.freeze_with(mock_client) is flow
    options = {
        "private": lambda: flow.sign(key),
        "callback": lambda: flow.sign_with(key.public_key(), callback),
        "operator": lambda: flow.sign_with_operator(mock_client),
    }
    assert options[first]() is flow
    assert options[last]() is flow
    assert flow._freeze_with_client is mock_client
    if last == "private":
        assert flow._sign_private_key is key
        assert flow._sign_public_key is None
        assert flow._transaction_signer is None
    else:
        assert flow._sign_private_key is None
        assert flow._sign_public_key.to_bytes_raw() == key.public_key().to_bytes_raw()
        assert flow._transaction_signer is callback


def test_invalid_signer_and_missing_operator(mock_client):
    """Test invalid signing credentials and a missing client operator are rejected."""
    flow = make_flow()
    key = PrivateKey.generate()
    with pytest.raises(TypeError, match="public_key"):
        flow.sign_with(None, key.sign)
    with pytest.raises(TypeError, match="callable"):
        flow.sign_with(key.public_key(), None)
    mock_client.operator_account_id = None
    with pytest.raises(ValueError, match="operator"):
        flow.sign_with_operator(mock_client)


@pytest.mark.parametrize("signing", ["private", "callback", "operator", "none"])
@pytest.mark.parametrize("explicit_freeze", [True, False])
@pytest.mark.parametrize("explicit_nodes", [None, [], [AccountId(0, 0, 4)]], ids=["unset", "empty", "explicit"])
def test_execution_configuration_and_receipt(flow_client, flow_rpc, signing, explicit_freeze, explicit_nodes):
    """
    Test rejection precedes dissociation and both transactions receive the configured nodes, freezing client and signer.
    Verify receipt validation, de-duplication of NFT collection IDs and return of the rejection receipt after both transactions succeed.
    """
    key = PrivateKey.generate_ed25519()
    collection = TokenId(0, 0, 300)
    flow = make_flow().set_nft_ids([NftId(collection, 1), NftId(collection, 2)])

    # Override the first default node to detect ignored node selection.
    expected_nodes = explicit_nodes or [AccountId(0, 0, 3), AccountId(0, 0, 4)]
    if explicit_nodes is not None:
        flow.set_node_account_ids(explicit_nodes)
    execution_client = flow_client
    if explicit_freeze:
        flow.freeze_with(flow_client)
        # No operator: transaction IDs must come from the stored freezing client.
        execution_client = Client(flow_client.network)
        execution_client.set_grpc_deadline(7)
        execution_client.logger.set_level(LogLevel.DISABLED)
    callback = Mock(wraps=key.sign)
    if signing == "private":
        flow.sign(key)
    elif signing == "callback":
        flow.sign_with(key.public_key(), callback)
    elif signing == "operator":
        flow_client.set_operator_with(flow_client.operator_account_id, key.public_key(), callback)
        flow.sign_with_operator(flow_client)

    receipt = flow.execute(execution_client)
    assert isinstance(receipt, TransactionReceipt)
    assert receipt.status == ResponseCode.SUCCESS
    assert [call[0] for call in flow_rpc.mock_calls] == [
        "rejectToken",
        "getTransactionReceipts",
        "dissociateTokens",
        "getTransactionReceipts",
    ], "Rejection must reach consensus before dissociation is submitted"
    expected_timeout = 7 if explicit_freeze else 3
    assert all(call.kwargs["timeout"] == expected_timeout for call in flow_rpc.mock_calls)

    signed_transactions = [
        SignedTransaction.FromString(rpc.call_args.args[0].signedTransactionBytes)
        for rpc in (flow_rpc.rejectToken, flow_rpc.dissociateTokens)
    ]
    bodies = [TransactionBody.FromString(tx.bodyBytes) for tx in signed_transactions]
    for signed, body in zip(signed_transactions, bodies, strict=True):
        assert body.nodeAccountID == expected_nodes[0]._to_proto()
        assert body.transactionID.accountID == flow_client.operator_account_id._to_proto()
        if signing != "none":
            signatures = [
                pair for pair in signed.sigMap.sigPair if pair.pubKeyPrefix == key.public_key().to_bytes_raw()
            ]
            assert len(signatures) == 1, "Both transactions must carry the configured signature"
            key.public_key().verify(signatures[0].ed25519, signed.bodyBytes)
    if signing in ("callback", "operator"):
        signed_bodies = [TransactionBody.FromString(call.args[0]) for call in callback.call_args_list]
        assert len(signed_bodies) == 2 * len(expected_nodes)
        for operation in ("tokenReject", "tokenDissociate"):
            assert [
                AccountId._from_proto(body.nodeAccountID) for body in signed_bodies if body.HasField(operation)
            ] == expected_nodes

    reject_body, dissociate_body = bodies
    assert reject_body.tokenReject.owner == flow.owner_id._to_proto()
    references = reject_body.tokenReject.rejections
    assert references[0].fungible_token == flow.token_ids[0]._to_proto()
    assert [reference.nft for reference in references[1:]] == [nft._to_proto() for nft in flow.nft_ids]
    assert dissociate_body.tokenDissociate.account == flow.owner_id._to_proto()
    assert list(dissociate_body.tokenDissociate.tokens) == [TokenId(0, 0, 200)._to_proto(), collection._to_proto()]
    assert receipt.transaction_id._to_proto() == reject_body.transactionID, "Return the rejection receipt"
    for query_call, body in zip(flow_rpc.getTransactionReceipts.call_args_list, bodies, strict=True):
        assert query_call.args[0].transactionGetReceipt.transactionID == body.transactionID


@pytest.mark.parametrize("asset_kind", ["fungible", "nft"])
def test_single_asset_kind(flow_client, flow_rpc, asset_kind):
    """Test fungible-only and NFT-only flows produce the expected dissociation token list."""
    token = TokenId(0, 0, 200)
    flow = TokenRejectFlow().set_owner_id(AccountId(0, 0, 100))
    if asset_kind == "fungible":
        flow.add_token_id(token)
    else:
        flow.add_nft_id(NftId(token, 1)).add_nft_id(NftId(token, 2))
    flow.execute(flow_client)
    signed = SignedTransaction.FromString(flow_rpc.dissociateTokens.call_args.args[0].signedTransactionBytes)
    body = TransactionBody.FromString(signed.bodyBytes)
    assert list(body.tokenDissociate.tokens) == [token._to_proto()]


def test_cross_list_deduplication_ignores_checksum(flow_client, flow_rpc):
    """
    Test that checked and unchecked representations of the same token are de-duplicated across fungible and NFT inputs.
    Uses synthetic overlapping inputs with network responses mocked.
    """
    plain = TokenId(0, 0, 200)
    checked = TokenId.from_string(plain.to_string_with_checksum(flow_client))
    flow = make_flow().set_nft_ids([NftId(checked, 1), NftId(checked, 2)])

    # Synthetically overlap tests only. A real token can't be both types.
    flow.execute(flow_client)
    signed = SignedTransaction.FromString(flow_rpc.dissociateTokens.call_args.args[0].signedTransactionBytes)
    body = TransactionBody.FromString(signed.bodyBytes)
    assert list(body.tokenDissociate.tokens) == [plain._to_proto()]


@pytest.mark.parametrize("failed_step", ["reject", "dissociate"])
def test_receipt_errors_propagate(flow_client, flow_rpc, receipt_responses, failed_step):
    """Convert failed receipt responses to errors and stop after rejection fails."""
    failed_index = 0 if failed_step == "reject" else 1
    receipt_responses[failed_index].transactionGetReceipt.receipt.status = ResponseCode.INVALID_SIGNATURE
    with pytest.raises(ReceiptStatusError) as caught:
        make_flow().execute(flow_client)
    assert caught.value.status == ResponseCode.INVALID_SIGNATURE
    assert caught.value.transaction_receipt.status == ResponseCode.INVALID_SIGNATURE
    assert flow_rpc.rejectToken.call_count == 1
    assert flow_rpc.getTransactionReceipts.call_count == failed_index + 1
    assert flow_rpc.dissociateTokens.call_count == failed_index
    failed_rpc = flow_rpc.rejectToken if failed_step == "reject" else flow_rpc.dissociateTokens
    signed = SignedTransaction.FromString(failed_rpc.call_args.args[0].signedTransactionBytes)
    body = TransactionBody.FromString(signed.bodyBytes)
    assert caught.value.transaction_id._to_proto() == body.transactionID
