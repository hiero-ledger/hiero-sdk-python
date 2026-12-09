"""End-to-end integration tests for AccountInfoFlow."""

from __future__ import annotations

import pytest

from hiero_sdk_python import AccountInfoFlow, PrivateKey, TransactionId, TransferTransaction


@pytest.mark.integration
def test_integration_account_info_flow_verify_signatures(env):
    """Verify message and transaction signatures against an account's on-ledger key."""
    account = env.create_account()
    other_key = PrivateKey.generate_ed25519()

    message = b"verify me with AccountInfoFlow"
    valid_message_signature = account.key.sign(message)
    invalid_message_signature = other_key.sign(message)

    assert AccountInfoFlow.verify_signature(env.client, account.id, message, valid_message_signature) is True
    assert AccountInfoFlow.verify_signature(env.client, account.id, message, invalid_message_signature) is False

    valid_tx = (
        TransferTransaction()
        .add_hbar_transfer(account.id, -1)
        .add_hbar_transfer(env.operator_id, 1)
        .set_transaction_id(TransactionId.generate(account.id))
        .freeze_with(env.client)
        .sign(account.key)
    )
    assert AccountInfoFlow.verify_transaction_signature(env.client, account.id, valid_tx) is True

    invalid_tx = (
        TransferTransaction()
        .add_hbar_transfer(account.id, -1)
        .add_hbar_transfer(env.operator_id, 1)
        .set_transaction_id(TransactionId.generate(account.id))
        .freeze_with(env.client)
        .sign(other_key)
    )
    assert AccountInfoFlow.verify_transaction_signature(env.client, account.id, invalid_tx) is False
