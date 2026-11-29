from __future__ import annotations

from itertools import permutations
from unittest.mock import patch

import pytest

from hiero_sdk_python import AccountId, Client, NftId, PrivateKey, ResponseCode, TokenId, TokenRejectFlow
from hiero_sdk_python.exceptions import ReceiptStatusError
from hiero_sdk_python.hapi.services.transaction_receipt_pb2 import TransactionReceipt as ReceiptProto
from hiero_sdk_python.transaction.transaction import Transaction
from hiero_sdk_python.transaction.transaction_receipt import TransactionReceipt


pytestmark = pytest.mark.unit
FLOW_MODULE = TokenRejectFlow.__module__


def make_receipt(status=ResponseCode.SUCCESS):
    """Create a transaction receipt with the specified status."""
    return TransactionReceipt(ReceiptProto(status=status))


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
        ("set_node_account_ids", [], ValueError),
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


def test_execution_validation_before_submission(mock_client):
    """Test missing or invalid inputs prevent transaction submission."""
    with patch(f"{FLOW_MODULE}.TokenRejectTransaction.execute") as execute:
        with pytest.raises(ValueError, match="owner_id"):
            TokenRejectFlow().execute(mock_client)
        with pytest.raises(ValueError, match="At least one"):
            TokenRejectFlow().set_owner_id(AccountId(0, 0, 100)).execute(mock_client)
        with pytest.raises(TypeError, match="client"):
            make_flow().execute(None)
        flow = make_flow()
        flow.token_ids.append("invalid")
        with pytest.raises(TypeError, match="token_ids"):
            flow.execute(mock_client)
        execute.assert_not_called()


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
@pytest.mark.parametrize("explicit_nodes", [True, False])
def test_execution_configuration_and_receipt(mock_client, signing, explicit_freeze, explicit_nodes):
    """
    Test rejection precedes dissociation and both transactions receive the configured nodes, freezing client and signer.
    Verify receipt validation, de-duplication of NFT collection IDs and return of the rejection receipt after both transactions succeed.
    """
    key = PrivateKey.generate()
    collection = TokenId(0, 0, 300)
    flow = make_flow().set_nft_ids([NftId(collection, 1), NftId(collection, 2)])

    # Using a node different from fixture's default to detect ignored overrids.
    expected_nodes = [AccountId(0, 0, 4 if explicit_nodes else 3)]
    if explicit_nodes:
        flow.set_node_account_ids(expected_nodes)
    execution_client = mock_client
    if explicit_freeze:
        flow.freeze_with(mock_client)
        execution_client = Client(mock_client.network)
    if signing == "private":
        flow.sign(key)
    elif signing == "callback":
        flow.sign_with(key.public_key(), key.sign)
    elif signing == "operator":
        mock_client.set_operator_with(mock_client.operator_account_id, key.public_key(), key.sign)
        flow.sign_with_operator(mock_client)

    reject_receipt = make_receipt()
    dissociate_receipt = make_receipt()
    calls = []
    original_freeze = Transaction.freeze_with

    def freeze(tx, client):
        assert client is mock_client
        if explicit_nodes:
            assert tx.node_account_ids == expected_nodes
        return original_freeze(tx, client)

    def execute(tx, client, *, wait_for_receipt, validate_status):
        assert client is execution_client
        assert wait_for_receipt is True and validate_status is True
        assert tx.node_account_ids == expected_nodes
        assert tx._transaction_body_bytes
        if signing != "none":
            assert tx.is_signed_by(key.public_key())
        calls.append(tx)
        return reject_receipt if len(calls) == 1 else dissociate_receipt

    with (
        patch.object(Transaction, "freeze_with", autospec=True, side_effect=freeze) as freeze_mock,
        patch(f"{FLOW_MODULE}.TokenRejectTransaction.execute", autospec=True, side_effect=execute),
        patch(f"{FLOW_MODULE}.TokenDissociateTransaction.execute", autospec=True, side_effect=execute),
    ):
        assert flow.execute(execution_client) is reject_receipt
        assert freeze_mock.call_count == 2
    assert [type(tx).__name__ for tx in calls] == ["TokenRejectTransaction", "TokenDissociateTransaction"]
    assert calls[0].owner_id == flow.owner_id
    assert calls[0].token_ids == flow.token_ids
    assert calls[0].nft_ids == flow.nft_ids
    assert calls[1].account_id == flow.owner_id
    assert calls[1].token_ids == [TokenId(0, 0, 200), collection]


@pytest.mark.parametrize("asset_kind", ["fungible", "nft"])
def test_single_asset_kind(mock_client, asset_kind):
    """Test fungible-only and NFT-only flows produce the expected dissociation token list."""
    token = TokenId(0, 0, 200)
    flow = TokenRejectFlow().set_owner_id(AccountId(0, 0, 100))
    if asset_kind == "fungible":
        flow.add_token_id(token)
    else:
        flow.add_nft_id(NftId(token, 1)).add_nft_id(NftId(token, 2))
    with (
        patch(f"{FLOW_MODULE}.TokenRejectTransaction.execute", return_value=make_receipt()),
        patch(f"{FLOW_MODULE}.TokenDissociateTransaction.execute", autospec=True) as dissociate,
    ):
        flow.execute(mock_client)
    assert dissociate.call_args.args[0].token_ids == [token]


def test_cross_list_deduplication_ignores_checksum(mock_client):
    """
    Test that checked and unchecked representations of the same token are de-duplicated across fungible and NFT inputs.
    Uses synthetic overlapping inputs with transaction execution mocked.
    """
    plain = TokenId(0, 0, 200)
    checked = TokenId.from_string(plain.to_string_with_checksum(mock_client))
    flow = make_flow().set_nft_ids([NftId(checked, 1), NftId(checked, 2)])

    # Synthetically overlap tests only, a real token can't be both types.
    with (
        patch(f"{FLOW_MODULE}.TokenRejectTransaction.execute", return_value=make_receipt()),
        patch(f"{FLOW_MODULE}.TokenDissociateTransaction.execute", autospec=True) as dissociate,
    ):
        flow.execute(mock_client)
    assert dissociate.call_args.args[0].token_ids == [plain]


@pytest.mark.parametrize("failed_step", ["reject", "dissociate"])
def test_receipt_errors_propagate(mock_client, failed_step):
    """Test receipt errors from either transaction propagate unchanged and a rejection failure prevents dissociation."""
    receipt = make_receipt(ResponseCode.INVALID_SIGNATURE)
    error = ReceiptStatusError(receipt.status, None, receipt)
    with (
        patch(f"{FLOW_MODULE}.TokenRejectTransaction.execute") as reject,
        patch(f"{FLOW_MODULE}.TokenDissociateTransaction.execute") as dissociate,
    ):
        reject.return_value = make_receipt()
        (reject if failed_step == "reject" else dissociate).side_effect = error
        with pytest.raises(ReceiptStatusError) as caught:
            make_flow().execute(mock_client)
        assert caught.value is error
        assert dissociate.call_count == (0 if failed_step == "reject" else 1)
