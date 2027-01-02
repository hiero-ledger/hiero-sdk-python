"""
Unit tests for the AccountAllowanceApproveTransaction class.
"""

from __future__ import annotations

import pytest

from hiero_sdk_python.account.account_allowance_approve_transaction import (
    AccountAllowanceApproveTransaction,
)
from hiero_sdk_python.account.account_id import AccountId
from hiero_sdk_python.hapi.services.crypto_approve_allowance_pb2 import (
    CryptoApproveAllowanceTransactionBody,
)
from hiero_sdk_python.hbar import Hbar
from hiero_sdk_python.tokens.nft_id import NftId
from hiero_sdk_python.tokens.token_id import TokenId
from hiero_sdk_python.tokens.token_nft_allowance import TokenNftAllowance
from hiero_sdk_python.transaction.transaction import Transaction


pytestmark = pytest.mark.unit


@pytest.fixture
def account_allowance_transaction():
    """Fixture for an AccountAllowanceApproveTransaction object"""
    return AccountAllowanceApproveTransaction()


@pytest.fixture
def sample_accounts():
    """Fixture for sample account IDs"""
    return {
        "owner": AccountId(0, 0, 200),
        "spender": AccountId(0, 0, 300),
        "spender2": AccountId(0, 0, 400),
    }


@pytest.fixture
def sample_tokens():
    """Fixture for sample token IDs"""
    return {
        "token1": TokenId(0, 0, 100),
        "token2": TokenId(0, 0, 101),
    }


def test_account_allowance_transaction_initialization(account_allowance_transaction):
    """Test the initialization of the AccountAllowanceApproveTransaction class"""
    assert account_allowance_transaction.hbar_allowances == []
    assert account_allowance_transaction.token_allowances == []
    assert account_allowance_transaction.nft_allowances == []
    assert account_allowance_transaction._default_transaction_fee == Hbar(1).to_tinybars()


def test_approve_hbar_allowance(account_allowance_transaction, sample_accounts):
    """Test approving HBAR allowance"""
    owner = sample_accounts["owner"]
    spender = sample_accounts["spender"]
    amount = Hbar(100)

    result = account_allowance_transaction.approve_hbar_allowance(owner, spender, amount)

    assert result is account_allowance_transaction
    assert len(account_allowance_transaction.hbar_allowances) == 1

    allowance = account_allowance_transaction.hbar_allowances[0]
    assert allowance.owner_account_id == owner
    assert allowance.spender_account_id == spender
    assert allowance.amount == amount.to_tinybars()


def test_approve_hbar_allowance_multiple(account_allowance_transaction, sample_accounts):
    """Test approving multiple HBAR allowances"""
    owner = sample_accounts["owner"]
    spender1 = sample_accounts["spender"]
    spender2 = sample_accounts["spender2"]

    account_allowance_transaction.approve_hbar_allowance(owner, spender1, Hbar(100))
    account_allowance_transaction.approve_hbar_allowance(owner, spender2, Hbar(200))

    assert len(account_allowance_transaction.hbar_allowances) == 2
    assert account_allowance_transaction.hbar_allowances[0].amount == Hbar(100).to_tinybars()
    assert account_allowance_transaction.hbar_allowances[1].amount == Hbar(200).to_tinybars()


def test_approve_token_allowance(account_allowance_transaction, sample_accounts, sample_tokens):
    """Test approving token allowance"""
    token_id = sample_tokens["token1"]
    owner = sample_accounts["owner"]
    spender = sample_accounts["spender"]
    amount = 1000

    result = account_allowance_transaction.approve_token_allowance(token_id, owner, spender, amount)

    assert result is account_allowance_transaction
    assert len(account_allowance_transaction.token_allowances) == 1

    allowance = account_allowance_transaction.token_allowances[0]
    assert allowance.token_id == token_id
    assert allowance.owner_account_id == owner
    assert allowance.spender_account_id == spender
    assert allowance.amount == amount


def test_approve_token_allowance_multiple(account_allowance_transaction, sample_accounts, sample_tokens):
    """Test approving multiple token allowances"""
    token1 = sample_tokens["token1"]
    token2 = sample_tokens["token2"]
    owner = sample_accounts["owner"]
    spender = sample_accounts["spender"]

    account_allowance_transaction.approve_token_allowance(token1, owner, spender, 1000)
    account_allowance_transaction.approve_token_allowance(token2, owner, spender, 2000)

    assert len(account_allowance_transaction.token_allowances) == 2
    assert account_allowance_transaction.token_allowances[0].amount == 1000
    assert account_allowance_transaction.token_allowances[1].amount == 2000


def test_approve_token_nft_allowance(account_allowance_transaction, sample_accounts, sample_tokens):
    """Test approving NFT allowance"""
    token_id = sample_tokens["token1"]
    nft_id = NftId(token_id, 1)
    owner = sample_accounts["owner"]
    spender = sample_accounts["spender"]

    result = account_allowance_transaction.approve_token_nft_allowance(nft_id, owner, spender)

    assert result is account_allowance_transaction
    assert len(account_allowance_transaction.nft_allowances) == 1

    allowance = account_allowance_transaction.nft_allowances[0]
    assert allowance.token_id == token_id
    assert allowance.owner_account_id == owner
    assert allowance.spender_account_id == spender
    assert allowance.serial_numbers == [1]
    assert allowance.approved_for_all is False


def test_approve_token_nft_allowance_multiple_serials(account_allowance_transaction, sample_accounts, sample_tokens):
    """Test approving NFT allowance with multiple serials"""
    token_id = sample_tokens["token1"]
    owner = sample_accounts["owner"]
    spender = sample_accounts["spender"]

    # Add first NFT
    nft_id1 = NftId(token_id, 1)
    account_allowance_transaction.approve_token_nft_allowance(nft_id1, owner, spender)

    # Add second NFT with same token and spender
    nft_id2 = NftId(token_id, 2)
    account_allowance_transaction.approve_token_nft_allowance(nft_id2, owner, spender)

    assert len(account_allowance_transaction.nft_allowances) == 1
    allowance = account_allowance_transaction.nft_allowances[0]
    assert allowance.serial_numbers == [1, 2]


def test_approve_token_nft_allowance_all_serials(account_allowance_transaction, sample_accounts, sample_tokens):
    """Test approving NFT allowance for all serials"""
    token_id = sample_tokens["token1"]
    owner = sample_accounts["owner"]
    spender = sample_accounts["spender"]

    result = account_allowance_transaction.approve_token_nft_allowance_all_serials(token_id, owner, spender)

    assert result is account_allowance_transaction
    assert len(account_allowance_transaction.nft_allowances) == 1

    allowance = account_allowance_transaction.nft_allowances[0]
    assert allowance.token_id == token_id
    assert allowance.owner_account_id == owner
    assert allowance.spender_account_id == spender
    assert allowance.serial_numbers == []
    assert allowance.approved_for_all is True


def test_approve_token_nft_allowance_all_serials_existing(
    account_allowance_transaction, sample_accounts, sample_tokens
):
    """Test approving NFT allowance for all serials when allowance already exists"""
    token_id = sample_tokens["token1"]
    owner = sample_accounts["owner"]
    spender = sample_accounts["spender"]

    # First add a specific NFT
    nft_id = NftId(token_id, 1)
    account_allowance_transaction.approve_token_nft_allowance(nft_id, owner, spender)

    # Then approve all serials
    account_allowance_transaction.approve_token_nft_allowance_all_serials(token_id, owner, spender)

    assert len(account_allowance_transaction.nft_allowances) == 1
    allowance = account_allowance_transaction.nft_allowances[0]
    assert allowance.serial_numbers == []
    assert allowance.approved_for_all is True


def test_delete_token_nft_allowance_all_serials(account_allowance_transaction, sample_accounts, sample_tokens):
    """Test deleting NFT allowance for all serials"""
    token_id = sample_tokens["token1"]
    owner = sample_accounts["owner"]
    spender = sample_accounts["spender"]

    result = account_allowance_transaction.delete_token_nft_allowance_all_serials(token_id, owner, spender)

    assert result is account_allowance_transaction
    assert len(account_allowance_transaction.nft_allowances) == 1

    allowance = account_allowance_transaction.nft_allowances[0]
    assert allowance.token_id == token_id
    assert allowance.owner_account_id == owner
    assert allowance.spender_account_id == spender
    assert allowance.serial_numbers == []
    assert allowance.approved_for_all is False


def test_delete_token_nft_allowance_all_serials_preserves_prior_serial_approval(
    account_allowance_transaction, sample_accounts, sample_tokens
):
    """Test that delete-all-serials does not fold into a prior per-serial approval."""
    token_id = sample_tokens["token1"]
    owner = sample_accounts["owner"]
    spender = sample_accounts["spender"]
    nft_id = NftId(token_id, 1)

    account_allowance_transaction.approve_token_nft_allowance(nft_id, owner, spender)
    account_allowance_transaction.delete_token_nft_allowance_all_serials(token_id, owner, spender)

    assert len(account_allowance_transaction.nft_allowances) == 2, (
        "Expected delete-all after per-serial approval to append a second NFT allowance entry"
    )

    first = account_allowance_transaction.nft_allowances[0]
    assert first.token_id == token_id, "Expected first entry token_id to match the approved NFT's token"
    assert first.owner_account_id == owner, "Expected first entry owner to match"
    assert first.spender_account_id == spender, "Expected first entry spender to match"
    assert first.serial_numbers == [1], "Expected first entry to preserve approved serial [1]"
    assert first.approved_for_all is False, (
        "Expected first entry approved_for_all to remain False (per-serial approval)"
    )

    second = account_allowance_transaction.nft_allowances[1]
    assert second.token_id == token_id, "Expected second entry token_id to match the delete-all token"
    assert second.owner_account_id == owner, "Expected second entry owner to match"
    assert second.spender_account_id == spender, "Expected second entry spender to match"
    assert second.serial_numbers == [], "Expected second entry to represent delete-all with empty serials"
    assert second.approved_for_all is False, "Expected second entry approved_for_all to be False (revoke semantics)"


def test_delete_token_nft_allowance_all_serials_appends_per_call(
    account_allowance_transaction, sample_accounts, sample_tokens
):
    """Test that repeated delete-all-serials calls append one entry per call."""
    token_id = sample_tokens["token1"]
    owner = sample_accounts["owner"]
    spender = sample_accounts["spender"]

    account_allowance_transaction.delete_token_nft_allowance_all_serials(token_id, owner, spender)
    account_allowance_transaction.delete_token_nft_allowance_all_serials(token_id, owner, spender)

    assert len(account_allowance_transaction.nft_allowances) == 2, (
        "Expected each delete-all call to append a separate NFT allowance entry"
    )
    for index, allowance in enumerate(account_allowance_transaction.nft_allowances):
        assert allowance.token_id == token_id, f"Entry {index}: token_id mismatch"
        assert allowance.owner_account_id == owner, f"Entry {index}: owner mismatch"
        assert allowance.spender_account_id == spender, f"Entry {index}: spender mismatch"
        assert allowance.serial_numbers == [], f"Entry {index}: expected empty serial_numbers for delete-all"
        assert allowance.approved_for_all is False, f"Entry {index}: expected approved_for_all=False (revoke semantics)"


def test_add_all_token_nft_approval(account_allowance_transaction, sample_accounts, sample_tokens):
    """Test adding all token NFT approval"""
    token_id = sample_tokens["token1"]
    spender = sample_accounts["spender"]

    result = account_allowance_transaction.add_all_token_nft_approval(token_id, spender)

    assert result is account_allowance_transaction
    assert len(account_allowance_transaction.nft_allowances) == 1

    allowance = account_allowance_transaction.nft_allowances[0]
    assert allowance.token_id == token_id
    assert allowance.owner_account_id is None
    assert allowance.spender_account_id == spender
    assert allowance.serial_numbers == []
    assert allowance.approved_for_all is True


def test_build_proto_body_empty(account_allowance_transaction):
    """Test building protobuf body with no allowances"""
    proto_body = account_allowance_transaction._build_proto_body()

    assert isinstance(proto_body, CryptoApproveAllowanceTransactionBody)
    assert len(proto_body.cryptoAllowances) == 0
    assert len(proto_body.tokenAllowances) == 0
    assert len(proto_body.nftAllowances) == 0


def test_build_proto_body_with_allowances(account_allowance_transaction, sample_accounts, sample_tokens):
    """Test building protobuf body with allowances"""
    owner = sample_accounts["owner"]
    spender = sample_accounts["spender"]
    token_id = sample_tokens["token1"]
    nft_id = NftId(token_id, 1)

    # Add all types of allowances
    account_allowance_transaction.approve_hbar_allowance(owner, spender, Hbar(100))
    account_allowance_transaction.approve_token_allowance(token_id, owner, spender, 1000)
    account_allowance_transaction.approve_token_nft_allowance(nft_id, owner, spender)

    proto_body = account_allowance_transaction._build_proto_body()

    assert len(proto_body.cryptoAllowances) == 1
    assert len(proto_body.tokenAllowances) == 1
    assert len(proto_body.nftAllowances) == 1


def test_build_transaction_body(account_allowance_transaction, sample_accounts):
    """Test building transaction body"""
    owner = sample_accounts["owner"]
    spender = sample_accounts["spender"]

    # Set up required transaction fields
    account_allowance_transaction.operator_account_id = owner
    account_allowance_transaction.approve_hbar_allowance(owner, spender, Hbar(100))

    # Test the proto body building instead of full transaction body
    proto_body = account_allowance_transaction._build_proto_body()
    assert hasattr(proto_body, "cryptoAllowances")
    assert len(proto_body.cryptoAllowances) == 1


def test_build_scheduled_body(account_allowance_transaction, sample_accounts):
    """Test building scheduled transaction body"""
    owner = sample_accounts["owner"]
    spender = sample_accounts["spender"]

    account_allowance_transaction.approve_hbar_allowance(owner, spender, Hbar(100))
    scheduled_body = account_allowance_transaction.build_scheduled_body()

    assert hasattr(scheduled_body, "cryptoApproveAllowance")
    assert scheduled_body.cryptoApproveAllowance is not None


def test_require_not_frozen(account_allowance_transaction, sample_accounts):
    """Test that methods require transaction not to be frozen"""
    owner = sample_accounts["owner"]
    spender = sample_accounts["spender"]

    # Freeze the transaction by setting _transaction_body_bytes
    account_allowance_transaction._transaction_body_bytes = {"test": b"frozen"}

    # These should raise an error
    with pytest.raises(Exception, match="Transaction is immutable"):
        account_allowance_transaction.approve_hbar_allowance(owner, spender, Hbar(100))

    with pytest.raises(Exception, match="Transaction is immutable"):
        account_allowance_transaction.approve_token_allowance(TokenId(0, 0, 100), owner, spender, 1000)

    with pytest.raises(Exception, match="Transaction is immutable"):
        account_allowance_transaction.approve_token_nft_allowance(NftId(TokenId(0, 0, 100), 1), owner, spender)


def test_mixed_allowance_types(account_allowance_transaction, sample_accounts, sample_tokens):
    """Test transaction with mixed allowance types"""
    owner = sample_accounts["owner"]
    spender = sample_accounts["spender"]
    token_id = sample_tokens["token1"]
    nft_id = NftId(token_id, 1)

    # Add all types of allowances
    account_allowance_transaction.approve_hbar_allowance(owner, spender, Hbar(100))
    account_allowance_transaction.approve_token_allowance(token_id, owner, spender, 1000)
    account_allowance_transaction.approve_token_nft_allowance(nft_id, owner, spender)
    account_allowance_transaction.approve_token_nft_allowance_all_serials(sample_tokens["token2"], owner, spender)

    # Verify all allowances are present
    assert len(account_allowance_transaction.hbar_allowances) == 1
    assert len(account_allowance_transaction.token_allowances) == 1
    assert len(account_allowance_transaction.nft_allowances) == 2

    # Verify protobuf body includes all allowances
    proto_body = account_allowance_transaction._build_proto_body()
    assert len(proto_body.cryptoAllowances) == 1
    assert len(proto_body.tokenAllowances) == 1
    assert len(proto_body.nftAllowances) == 2


def test_zero_amount_allowances(account_allowance_transaction, sample_accounts, sample_tokens):
    """Test allowances with zero amounts (for removal)"""
    owner = sample_accounts["owner"]
    spender = sample_accounts["spender"]
    token_id = sample_tokens["token1"]

    # Add zero amount allowances (for removal)
    account_allowance_transaction.approve_hbar_allowance(owner, spender, Hbar(0))
    account_allowance_transaction.approve_token_allowance(token_id, owner, spender, 0)

    assert len(account_allowance_transaction.hbar_allowances) == 1
    assert len(account_allowance_transaction.token_allowances) == 1
    assert account_allowance_transaction.hbar_allowances[0].amount == 0
    assert account_allowance_transaction.token_allowances[0].amount == 0


def test_from_bytes_round_trip(mock_client, sample_accounts, sample_tokens):
    """
    Verify that Transaction.from_bytes restores a fully populated
    AccountAllowanceApproveTransaction and that re-serialization is byte-identical.

    Checks:
    - Restored object is an AccountAllowanceApproveTransaction
    - hbar_allowances, token_allowances and nft_allowances match the original
    - restored.to_bytes() equals the original bytes (no body re-serialization)
    """
    # Arrange
    owner = sample_accounts["owner"]
    spender = sample_accounts["spender"]
    token = sample_tokens["token1"]
    nft = NftId(token, 1)

    original = (
        AccountAllowanceApproveTransaction()
        .approve_hbar_allowance(owner, spender, Hbar(10))
        .approve_token_allowance(token, owner, spender, 100)
        .approve_token_nft_allowance(nft, owner, spender)
        .freeze_with(mock_client)
    )
    original_bytes = original.to_bytes()

    # Act
    restored = Transaction.from_bytes(original_bytes)

    # Assert
    assert isinstance(restored, AccountAllowanceApproveTransaction)

    # HBAR allowance
    assert len(restored.hbar_allowances) == 1
    hbar = restored.hbar_allowances[0]
    assert hbar.owner_account_id == owner
    assert hbar.spender_account_id == spender
    assert hbar.amount == Hbar(10).to_tinybars()

    # Token allowance
    assert len(restored.token_allowances) == 1
    tok = restored.token_allowances[0]
    assert tok.token_id == token
    assert tok.owner_account_id == owner
    assert tok.spender_account_id == spender
    assert tok.amount == 100

    # NFT allowance
    assert len(restored.nft_allowances) == 1
    nft_allow = restored.nft_allowances[0]
    assert nft_allow.token_id == token
    assert nft_allow.owner_account_id == owner
    assert nft_allow.spender_account_id == spender
    assert nft_allow.serial_numbers == [1]
    assert nft_allow.approved_for_all is False

    assert restored.to_bytes() == original_bytes


def test_from_bytes_round_trip_unset_fields(mock_client):
    """
    Verify that empty allowance lists are restored as empty lists rather than
    protobuf defaults, and that re-serialization remains byte-identical.

    Checks:
    - Restored object is an AccountAllowanceApproveTransaction
    - hbar_allowances, token_allowances and nft_allowances are empty lists
    - restored.to_bytes() equals the original bytes
    """
    # Arrange
    original = AccountAllowanceApproveTransaction().freeze_with(mock_client)
    original_bytes = original.to_bytes()

    # Act
    restored = Transaction.from_bytes(original_bytes)

    # Assert
    assert isinstance(restored, AccountAllowanceApproveTransaction)
    assert restored.hbar_allowances == []
    assert restored.token_allowances == []
    assert restored.nft_allowances == []
    assert restored.to_bytes() == original_bytes


def test_from_bytes_preserves_unset_approved_for_all(mock_client, sample_accounts, sample_tokens):
    """
    Verify that approved_for_all stays None when the wrapper field is absent
    in the protobuf, and that re-serialization remains byte-identical.
    """
    # Arrange
    owner = sample_accounts["owner"]
    spender = sample_accounts["spender"]
    token = sample_tokens["token1"]

    original = AccountAllowanceApproveTransaction(
        nft_allowances=[
            TokenNftAllowance(
                token_id=token,
                owner_account_id=owner,
                spender_account_id=spender,
                serial_numbers=[1],
                approved_for_all=None,
            )
        ]
    ).freeze_with(mock_client)
    original_bytes = original.to_bytes()

    # Act
    restored = Transaction.from_bytes(original_bytes)

    # Assert
    assert isinstance(restored, AccountAllowanceApproveTransaction)
    assert len(restored.nft_allowances) == 1
    assert restored.nft_allowances[0].approved_for_all is None
    assert restored.to_bytes() == original_bytes
