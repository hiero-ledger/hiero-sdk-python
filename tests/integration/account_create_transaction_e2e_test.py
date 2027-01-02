from __future__ import annotations

import pytest

from hiero_sdk_python.account.account_create_transaction import AccountCreateTransaction
from hiero_sdk_python.crypto.private_key import PrivateKey
from hiero_sdk_python.exceptions import PrecheckError
from hiero_sdk_python.hbar import Hbar
from hiero_sdk_python.query.account_info_query import AccountInfoQuery
from hiero_sdk_python.query.transaction_record_query import TransactionRecordQuery
from hiero_sdk_python.response_code import ResponseCode
from hiero_sdk_python.transaction.transaction import Transaction


@pytest.mark.integration
def test_integration_account_create_transaction_can_execute(env):
    """Test account_create_transaction can be executed."""
    new_account_private_key = PrivateKey.generate()
    new_account_public_key = new_account_private_key.public_key()
    initial_balance = Hbar(2)

    assert initial_balance.to_tinybars() == 200000000

    transaction = AccountCreateTransaction(
        key=new_account_public_key, initial_balance=initial_balance, memo="Recipient Account"
    )

    transaction.freeze_with(env.client)
    receipt = transaction.execute(env.client)

    assert receipt.status == ResponseCode.SUCCESS
    assert receipt.account_id is not None, "AccountID not found in receipt. Account may not have been created."


def test_create_account_without_alias(env):
    """Test account_create_transaction without alias."""
    public_key = PrivateKey.generate().public_key()
    initial_balance = Hbar(2)

    tx = (
        AccountCreateTransaction(initial_balance=initial_balance, memo="Recipient Account Without alias")
        .set_key_without_alias(public_key)
        .freeze_with(env.client)
    )

    receipt = tx.execute(env.client)
    account_id = receipt.account_id

    assert receipt.status == ResponseCode.SUCCESS
    assert receipt.account_id is not None, "AccountID not found in receipt. Account may not have been created."

    info = AccountInfoQuery(account_id=account_id).execute(env.client)

    assert info.account_id == account_id
    assert info.contract_account_id.startswith("00000000000000000000")


def test_create_account_with_alias_derived_from_ecdsa_key(env):
    """Test account_create_transaction with alias derived form key."""
    public_key = PrivateKey.generate_ecdsa().public_key()
    initial_balance = Hbar(2)

    tx = (
        AccountCreateTransaction(initial_balance=initial_balance, memo="Recipient Account With alias")
        .set_key_with_alias(public_key)
        .freeze_with(env.client)
    )

    receipt = tx.execute(env.client)
    account_id = receipt.account_id

    assert receipt.status == ResponseCode.SUCCESS
    assert receipt.account_id is not None, "AccountID not found in receipt. Account may not have been created."

    info = AccountInfoQuery(account_id=account_id).execute(env.client)

    assert info.account_id == account_id
    assert info.contract_account_id == public_key.to_evm_address().__str__()


def test_create_account_with_alias_derived_from_non_ecdsa_key():
    """Test create_account_transaction raise error for non_ecdsa key when deriving alias from key"""
    public_key = PrivateKey.generate_ed25519().public_key()
    tx = AccountCreateTransaction()

    with pytest.raises(ValueError):
        tx.set_key_with_alias(public_key)


def test_create_account_with_alias_from_seperate_ecdsa_key(env):
    """Test create_account_transaction from seperate ecdsa key."""
    public_key = PrivateKey.generate().public_key()
    alias_key = PrivateKey.generate_ecdsa()
    initial_balance = Hbar(2)

    tx = (
        AccountCreateTransaction(initial_balance=initial_balance, memo="Recipient Account With alias")
        .set_key_with_alias(public_key, alias_key.public_key())
        .freeze_with(env.client)
    ).sign(alias_key)  # Need to sign the tx with alias_key

    receipt = tx.execute(env.client)
    account_id = receipt.account_id

    assert receipt.status == ResponseCode.SUCCESS
    assert receipt.account_id is not None, "AccountID not found in receipt. Account may not have been created."

    info = AccountInfoQuery(account_id=account_id).execute(env.client)

    assert info.account_id == account_id
    assert info.contract_account_id == alias_key.public_key().to_evm_address().to_string()


def test_create_account_with_alias_from_seperate_non_ecdsa_key():
    """Test create_account_transaction raise error when seperate non_ecdsa key is used for alias."""
    public_key = PrivateKey.generate()
    alias_key = PrivateKey.generate_ed25519().public_key()

    tx = AccountCreateTransaction()
    with pytest.raises(ValueError):
        tx.set_key_with_alias(public_key, alias_key)


def test_create_account_with_alias_from_seperate_ecdsa_key_when_not_sign(env):
    """Test create_account_transaction from seperate ecdsa key fails if not sign by alias key."""
    public_key = PrivateKey.generate().public_key()
    alias_key = PrivateKey.generate_ecdsa()
    initial_balance = Hbar(2)

    tx = (
        AccountCreateTransaction(initial_balance=initial_balance, memo="Recipient Account With alias")
        .set_key_with_alias(public_key, alias_key.public_key())
        .freeze_with(env.client)
    )

    receipt = tx.execute(env.client)
    assert receipt.status == ResponseCode.INVALID_SIGNATURE


def test_create_account_with_same_alias(env):
    """Test create_account_transaction fails when creating an account with same alias."""
    private_key = PrivateKey.generate_ecdsa()
    alias_evm_address = private_key.public_key().to_evm_address()
    initial_balance = Hbar(2)

    # Create an account with the alisa_evm_address
    tx1 = (
        AccountCreateTransaction(
            key=private_key.public_key(), initial_balance=initial_balance, memo="Recipient Account With alias"
        )
        .set_alias(alias_evm_address)
        .freeze_with(env.client)
    )

    receipt1 = tx1.execute(env.client)
    account_id = receipt1.account_id

    assert receipt1.status == ResponseCode.SUCCESS
    assert receipt1.account_id is not None, "AccountID not found in receipt. Account may not have been created."

    info = AccountInfoQuery(account_id=account_id).execute(env.client)

    assert info.account_id == account_id
    assert info.contract_account_id == alias_evm_address.__str__()

    # Verify that no account with same alias can be created again
    tx2 = (
        AccountCreateTransaction(
            initial_balance=initial_balance, memo="Recipient Account With alias", key=PrivateKey.generate().public_key()
        )
        .set_alias(alias_evm_address)
        .freeze_with(env.client)
    ).sign(private_key)

    receipt2 = tx2.execute(env.client)
    assert receipt2.status == ResponseCode.ALIAS_ALREADY_ASSIGNED


def test_create_account_with_staked_account_id(env):
    """Test create_account_transaction with staked_account_id set."""
    public_key = PrivateKey.generate().public_key()
    initial_balance = Hbar(2)

    tx = (
        AccountCreateTransaction(
            key=public_key, initial_balance=initial_balance, memo="Recipient Account With staked_account_id"
        )
        .set_staked_account_id(env.operator_id)
        .freeze_with(env.client)
    )

    receipt = tx.execute(env.client)
    account_id = receipt.account_id

    assert receipt.status == ResponseCode.SUCCESS
    assert receipt.account_id is not None, "AccountID not found in receipt. Account may not have been created."

    info = AccountInfoQuery(account_id=account_id).execute(env.client)

    assert info.account_id == account_id
    assert info.staking_info.staked_account_id == env.operator_id


def test_create_account_with_staked_node_id(env):
    """Test create_account_transaction with staked_node_id set."""
    public_key = PrivateKey.generate().public_key()
    initial_balance = Hbar(2)

    tx = (
        AccountCreateTransaction(
            key=public_key, initial_balance=initial_balance, memo="Recipient Account With Staked node_id"
        )
        .set_staked_node_id(1)
        .freeze_with(env.client)
    )

    receipt = tx.execute(env.client)
    # This might succeed or fail depending on network state, but should not crash
    assert receipt.status in [
        ResponseCode.SUCCESS,
        ResponseCode.INVALID_STAKING_ID,
    ], f"Unexpected status: {ResponseCode(receipt.status).name}"


def test_create_account_with_decline_reward(env):
    """Test create_account_transaction with staked_account_id set."""
    public_key = PrivateKey.generate().public_key()
    initial_balance = Hbar(2)

    tx = (
        AccountCreateTransaction(
            key=public_key, initial_balance=initial_balance, memo="Recipient Account decline_reward"
        )
        .set_staked_account_id(env.operator_id)
        .set_decline_staking_reward(True)
        .freeze_with(env.client)
    )

    receipt = tx.execute(env.client)
    account_id = receipt.account_id

    assert receipt.status == ResponseCode.SUCCESS
    assert receipt.account_id is not None, "AccountID not found in receipt. Account may not have been created."

    info = AccountInfoQuery(account_id=account_id).execute(env.client)

    assert info.account_id == account_id
    assert info.staking_info is not None, "Staking info should be set"
    assert info.staking_info.staked_account_id == env.operator_id
    assert info.staking_info.decline_reward is True


def test_integration_account_create_transaction_can_execute_with_private_key(env):
    """Test AccountCreateTransaction can be executed when key is a PrivateKey."""
    new_account_private_key = PrivateKey.generate()
    initial_balance = Hbar(2)

    assert initial_balance.to_tinybars() == 200000000

    tx = AccountCreateTransaction(
        key=new_account_private_key,
        initial_balance=initial_balance,
        memo="Recipient Account With PrivateKey",
    )

    tx.freeze_with(env.client)
    receipt = tx.execute(env.client)

    assert receipt.status == ResponseCode.SUCCESS
    assert receipt.account_id is not None, "AccountID not found in receipt. Account may not have been created."


def test_proto_includes_alias_from_ecdsa_key(env):
    """Proto alias should come from the separate ECDSA key when provided."""
    # Main account key (can be any key type)
    account_private_key = PrivateKey.generate()
    account_public_key = account_private_key.public_key()

    # Separate ECDSA key used only for alias
    alias_private_key = PrivateKey.generate_ecdsa()
    alias_public_key = alias_private_key.public_key()
    expected_evm_address = alias_public_key.to_evm_address()

    tx = (
        AccountCreateTransaction(
            key=account_public_key,
            initial_balance=Hbar(2),
            memo="Account with alias from ECDSA key",
        )
        .set_key_with_alias(account_public_key, alias_public_key)
        .freeze_with(env.client)
        .sign(alias_private_key)
    )

    receipt = tx.execute(env.client)
    tx_body = tx.build_transaction_body()

    assert receipt.account_id is not None, "AccountID not found in receipt. Account may not have been created."
    # Alias in the proto must come from the ECDSA alias key
    assert tx_body.cryptoCreateAccount.alias == expected_evm_address.address_bytes
    # Key in the proto must still be the main account key
    assert tx_body.cryptoCreateAccount.key == account_public_key._to_proto()


def test_proto_includes_alias_from_main_key(env):
    """Proto alias should be derived from the main ECDSA key when no separate alias key is provided."""
    account_private_key = PrivateKey.generate_ecdsa()
    account_public_key = account_private_key.public_key()
    expected_evm_address = account_public_key.to_evm_address()

    tx = (
        AccountCreateTransaction(
            initial_balance=Hbar(2),
            memo="Account with alias from main key",
        ).set_key_with_alias(account_private_key)  # no ecdsa_key param
    )

    tx.freeze_with(env.client)
    receipt = tx.execute(env.client)
    tx_body = tx.build_transaction_body()

    assert receipt.account_id is not None, "AccountID not found in receipt. Account may not have been created."
    # Alias must be derived from the main ECDSA key
    assert tx_body.cryptoCreateAccount.alias == expected_evm_address.address_bytes
    # Key in proto is still the public key of the account
    assert tx_body.cryptoCreateAccount.key == account_public_key._to_proto()


def test_proto_excludes_alias_when_not_set(env):
    """Proto should not include alias when we use the 'without alias' path."""
    account_private_key = PrivateKey.generate()
    account_public_key = account_private_key.public_key()

    tx = AccountCreateTransaction(
        key=account_public_key,
        initial_balance=Hbar(2),
        memo="Account without alias",
    ).set_key_without_alias(account_public_key)

    tx.freeze_with(env.client)
    receipt = tx.execute(env.client)
    tx_body = tx.build_transaction_body()

    assert receipt.account_id is not None, "AccountID not found in receipt. Account may not have been created."
    # No alias should be set in the proto
    assert not tx_body.cryptoCreateAccount.alias
    # Key must still be present
    assert tx_body.cryptoCreateAccount.key == account_public_key._to_proto()


def test_create_account_with_negative_initial_balance(env):
    """Test create_account_transaction raise precheck-error for negative initial balance"""
    public_key = PrivateKey.generate_ed25519().public_key()
    tx = AccountCreateTransaction().set_key_without_alias(public_key).set_initial_balance(-1)

    with pytest.raises(PrecheckError) as e:
        tx.execute(env.client)

    assert e.value.status == ResponseCode.INVALID_INITIAL_BALANCE


def test_can_create_account_with_high_volume(env):
    """
    Test creation of an account with high-volume pricing enabled and verify
    the resulting pricing multiplier and account properties.
    """
    key = PrivateKey.generate_ed25519()

    tx = AccountCreateTransaction().set_key_without_alias(key).set_initial_balance(Hbar(1)).set_high_volume(True)

    tx.transaction_fee = Hbar(10)
    tx.freeze_with(env.client)

    receipt = tx.execute(env.client)

    assert receipt.status == ResponseCode.SUCCESS, f"Unexpected status: {ResponseCode(receipt.status).name}"

    account_id = receipt.account_id
    assert account_id is not None

    record = TransactionRecordQuery(tx.transaction_id).execute(env.client)

    assert record.high_volume_pricing_multiplier >= 1000

    info = AccountInfoQuery().set_account_id(account_id).execute(env.client)

    assert info.account_id == account_id
    assert info.is_deleted is False
    assert str(info.key) == str(key.public_key())
    assert info.balance == Hbar(1)


def test_can_create_account_with_high_volume_and_valid_max_fee(env):
    """
    Verify that a high-volume account can be created when the transaction
    maximum fee is set high enough to cover the increased cost.
    """
    key = PrivateKey.generate_ed25519()

    tx = AccountCreateTransaction().set_key_without_alias(key).set_initial_balance(Hbar(1)).set_high_volume(True)

    tx.transaction_fee = Hbar(10)

    receipt = tx.execute(env.client)
    account_id = receipt.account_id

    assert receipt.status == ResponseCode.SUCCESS
    assert account_id is not None

    info = AccountInfoQuery().set_account_id(account_id).execute(env.client)

    assert info.account_id == account_id


def test_create_account_with_high_volume_fails_with_insufficient_tx_fee(env):
    """
    Verify that an account creation transaction with high-volume pricing
    fails with INSUFFICIENT_TX_FEE when the transaction fee is too low.
    """
    key = PrivateKey.generate_ed25519()

    tx = AccountCreateTransaction().set_key_without_alias(key).set_initial_balance(Hbar(1)).set_high_volume(True)

    tx.transaction_fee = Hbar(1)
    receipt = tx.execute(env.client)

    assert receipt.status == ResponseCode.INSUFFICIENT_TX_FEE


@pytest.mark.integration
def test_account_create_from_bytes_can_execute(env):
    """
    Verify that an AccountCreateTransaction restored via from_bytes
    creates a valid account on the network with the expected properties.
    """
    # Arrange
    new_account_key = PrivateKey.generate_ed25519().public_key()
    initial_balance = Hbar(1)
    memo = "Account created from bytes"

    original = (
        AccountCreateTransaction(
            key=new_account_key,
            initial_balance=initial_balance,
            memo=memo,
        )
        .freeze_with(env.client)
        .sign(env.operator_key)
    )

    # Round-trip
    restored = Transaction.from_bytes(original.to_bytes())

    # Assert restoration
    assert isinstance(restored, AccountCreateTransaction)
    assert restored.initial_balance == initial_balance.to_tinybars()
    assert restored.account_memo == memo
    assert str(restored.key) == str(new_account_key)

    # Act
    receipt = restored.execute(env.client)
    assert receipt.status == ResponseCode.SUCCESS, (
        f"Account creation failed with status: {ResponseCode(receipt.status).name}"
    )
    assert receipt.account_id is not None, "AccountID not found in receipt. Account may not have been created."

    # Verify observable network behavior
    info = AccountInfoQuery(account_id=receipt.account_id).execute(env.client)
    assert info.account_id == receipt.account_id
    assert info.account_memo == memo
    assert info.balance == initial_balance
    assert str(info.key) == str(new_account_key)
