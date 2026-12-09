"""Unit tests for AccountInfoFlow."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

import hiero_sdk_python
from hiero_sdk_python import AccountInfoFlow as RootAccountInfoFlow
from hiero_sdk_python.account.account_id import AccountId
from hiero_sdk_python.account.account_info import AccountInfo
from hiero_sdk_python.account.account_info_flow import AccountInfoFlow
from hiero_sdk_python.contract.contract_id import ContractId
from hiero_sdk_python.contract.delegate_contract_id import DelegateContractId
from hiero_sdk_python.crypto.evm_address import EvmAddress
from hiero_sdk_python.crypto.key_list import KeyList
from hiero_sdk_python.crypto.private_key import PrivateKey
from hiero_sdk_python.exceptions import PrecheckError
from hiero_sdk_python.response_code import ResponseCode
from hiero_sdk_python.transaction.transaction_id import TransactionId
from hiero_sdk_python.transaction.transfer_transaction import TransferTransaction


pytestmark = pytest.mark.unit

ACCOUNT_ID = AccountId(0, 0, 1234)
NODE_IDS = [AccountId(0, 0, 3), AccountId(0, 0, 4)]
KEY_FACTORIES = [PrivateKey.generate_ed25519, PrivateKey.generate_ecdsa]
KEY_IDS = ["ed25519", "ecdsa"]


def _transfer() -> TransferTransaction:
    return (
        TransferTransaction()
        .add_hbar_transfer(ACCOUNT_ID, -1)
        .add_hbar_transfer(AccountId(0, 0, 2), 1)
        .set_transaction_id(TransactionId.generate(ACCOUNT_ID))
        .set_node_account_ids(NODE_IDS)
    )


def _mock_query_with_info(account_info: AccountInfo):
    mock_query_cls = MagicMock()
    mock_query = mock_query_cls.return_value
    mock_query.set_account_id.return_value = mock_query
    mock_query.execute.return_value = account_info
    return mock_query_cls, mock_query


def test_account_info_flow_root_export():
    """Test AccountInfoFlow is exported from the package root and listed in __all__."""
    assert RootAccountInfoFlow is AccountInfoFlow
    assert "AccountInfoFlow" in hiero_sdk_python.__all__


@pytest.mark.parametrize("key_factory", KEY_FACTORIES, ids=KEY_IDS)
def test_verify_signature_valid(key_factory):
    """Test verify_signature returns True for a valid signature and passes query arguments."""
    key = key_factory()
    message = b"hello hiero"
    signature = key.sign(message)
    client = MagicMock()
    mock_query_cls, mock_query = _mock_query_with_info(AccountInfo(account_id=ACCOUNT_ID, key=key.public_key()))

    with patch("hiero_sdk_python.account.account_info_flow.AccountInfoQuery", mock_query_cls):
        result = AccountInfoFlow.verify_signature(client, ACCOUNT_ID, message, signature)

    assert result is True
    mock_query_cls.assert_called_once_with()
    mock_query.set_account_id.assert_called_once_with(ACCOUNT_ID)
    mock_query.execute.assert_called_once_with(client)


@pytest.mark.parametrize("key_factory", KEY_FACTORIES, ids=KEY_IDS)
def test_verify_signature_invalid_returns_false(key_factory):
    """Test verify_signature returns False on InvalidSignature."""
    key = key_factory()
    other_key = key_factory()
    message = b"hello hiero"
    wrong_signature = other_key.sign(message)
    client = MagicMock()
    mock_query_cls, _ = _mock_query_with_info(AccountInfo(account_id=ACCOUNT_ID, key=key.public_key()))

    with patch("hiero_sdk_python.account.account_info_flow.AccountInfoQuery", mock_query_cls):
        assert AccountInfoFlow.verify_signature(client, ACCOUNT_ID, message, wrong_signature) is False


@pytest.mark.parametrize("key_factory", KEY_FACTORIES, ids=KEY_IDS)
def test_verify_signature_propagates_non_invalid_signature_error(key_factory):
    """Test verify_signature only catches InvalidSignature and lets other errors propagate."""
    key = key_factory()
    pub = key.public_key()
    client = MagicMock()
    mock_query_cls, _ = _mock_query_with_info(AccountInfo(account_id=ACCOUNT_ID, key=pub))

    with (
        patch("hiero_sdk_python.account.account_info_flow.AccountInfoQuery", mock_query_cls),
        patch.object(pub, "verify", side_effect=RuntimeError("boom")),
        pytest.raises(RuntimeError, match="boom"),
    ):
        AccountInfoFlow.verify_signature(client, ACCOUNT_ID, b"msg", b"sig")


@pytest.mark.parametrize("key_factory", KEY_FACTORIES, ids=KEY_IDS)
def test_verify_transaction_signature_valid(key_factory):
    """Test verify_transaction_signature returns True for a validly signed frozen transaction."""
    key = key_factory()
    tx = _transfer().freeze().sign(key)
    client = MagicMock()
    mock_query_cls, mock_query = _mock_query_with_info(AccountInfo(account_id=ACCOUNT_ID, key=key.public_key()))

    with patch("hiero_sdk_python.account.account_info_flow.AccountInfoQuery", mock_query_cls):
        result = AccountInfoFlow.verify_transaction_signature(client, ACCOUNT_ID, tx)

    assert result is True
    mock_query_cls.assert_called_once_with()
    mock_query.set_account_id.assert_called_once_with(ACCOUNT_ID)
    mock_query.execute.assert_called_once_with(client)


@pytest.mark.parametrize("key_factory", KEY_FACTORIES, ids=KEY_IDS)
def test_verify_transaction_signature_invalid_or_unsigned_returns_false(key_factory):
    """Test verify_transaction_signature returns False when unsigned or signed by another key."""
    key = key_factory()
    other_key = key_factory()
    client = MagicMock()
    mock_query_cls, _ = _mock_query_with_info(AccountInfo(account_id=ACCOUNT_ID, key=key.public_key()))

    unsigned_tx = _transfer().freeze()
    wrong_key_tx = _transfer().freeze().sign(other_key)

    with patch("hiero_sdk_python.account.account_info_flow.AccountInfoQuery", mock_query_cls):
        assert AccountInfoFlow.verify_transaction_signature(client, ACCOUNT_ID, unsigned_tx) is False
        assert AccountInfoFlow.verify_transaction_signature(client, ACCOUNT_ID, wrong_key_tx) is False


@pytest.mark.parametrize("key_factory", KEY_FACTORIES, ids=KEY_IDS)
def test_verify_transaction_signature_unfrozen_propagates(key_factory):
    """Test verify_transaction_signature propagates the unfrozen transaction error."""
    key = key_factory()
    tx = _transfer()
    client = MagicMock()
    mock_query_cls, _ = _mock_query_with_info(AccountInfo(account_id=ACCOUNT_ID, key=key.public_key()))

    with (
        patch("hiero_sdk_python.account.account_info_flow.AccountInfoQuery", mock_query_cls),
        pytest.raises(Exception, match="Transaction is not frozen"),
    ):
        AccountInfoFlow.verify_transaction_signature(client, ACCOUNT_ID, tx)


def test_missing_account_key_raises_value_error():
    """Test missing account key raises ValueError naming the account ID."""
    client = MagicMock()
    mock_query_cls, _ = _mock_query_with_info(AccountInfo(account_id=ACCOUNT_ID, key=None))
    tx = _transfer().freeze()

    with patch("hiero_sdk_python.account.account_info_flow.AccountInfoQuery", mock_query_cls):
        with pytest.raises(ValueError, match=str(ACCOUNT_ID)):
            AccountInfoFlow.verify_signature(client, ACCOUNT_ID, b"msg", b"sig")

        with pytest.raises(ValueError, match=str(ACCOUNT_ID)):
            AccountInfoFlow.verify_transaction_signature(client, ACCOUNT_ID, tx)


@pytest.mark.parametrize(
    ("unsupported_key", "expected_type_name"),
    [
        (KeyList([PrivateKey.generate_ed25519().public_key()]), "KeyList"),
        (KeyList([PrivateKey.generate_ed25519().public_key()], threshold=1), "threshold key"),
        (ContractId(0, 0, 500), "ContractId"),
        (DelegateContractId(0, 0, 501), "DelegateContractId"),
        (EvmAddress.from_bytes(b"\x11" * 20), "EvmAddress"),
    ],
    ids=["key_list", "threshold_key", "contract_id", "delegate_contract_id", "evm_address"],
)
def test_unsupported_account_key_raises_value_error(unsupported_key, expected_type_name):
    """Test non-PublicKey account keys raise ValueError naming account, key type, and PublicKey-only support."""
    client = MagicMock()
    mock_query_cls, _ = _mock_query_with_info(AccountInfo(account_id=ACCOUNT_ID, key=unsupported_key))
    tx = _transfer().freeze()

    with patch("hiero_sdk_python.account.account_info_flow.AccountInfoQuery", mock_query_cls):
        for call in (
            lambda: AccountInfoFlow.verify_signature(client, ACCOUNT_ID, b"msg", b"sig"),
            lambda: AccountInfoFlow.verify_transaction_signature(client, ACCOUNT_ID, tx),
        ):
            with pytest.raises(ValueError) as exc_info:
                call()
            message = str(exc_info.value)
            assert str(ACCOUNT_ID) in message
            assert expected_type_name in message
            assert "single PublicKey" in message


def test_query_errors_propagate():
    """Test errors raised by AccountInfoQuery.execute(client) propagate unchanged."""
    client = MagicMock()
    mock_query_cls = MagicMock()
    mock_query = mock_query_cls.return_value
    mock_query.set_account_id.return_value = mock_query
    mock_query.execute.side_effect = PrecheckError(ResponseCode.INVALID_ACCOUNT_ID)
    tx = _transfer().freeze()

    with patch("hiero_sdk_python.account.account_info_flow.AccountInfoQuery", mock_query_cls):
        with pytest.raises(PrecheckError):
            AccountInfoFlow.verify_signature(client, ACCOUNT_ID, b"msg", b"sig")

        with pytest.raises(PrecheckError):
            AccountInfoFlow.verify_transaction_signature(client, ACCOUNT_ID, tx)
