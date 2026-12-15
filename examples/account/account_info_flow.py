"""
Account Info Flow Example.

This module demonstrates how to verify raw message signatures and frozen transaction
signatures against an account's on-ledger public key using ``AccountInfoFlow``.

Usage:
    Run this script directly:
        python examples/account/account_info_flow.py

    Or using uv:
        uv run examples/account/account_info_flow.py

Requirements:
    - Environment variables OPERATOR_ID and OPERATOR_KEY must be set
    - A .env file with the operator credentials (recommended)
    - Sufficient HBAR balance in the operator account to pay for account creation and queries

Environment Variables:
    OPERATOR_ID (str): The account ID of the operator (format: "0.0.xxxxx")
    OPERATOR_KEY (str): The private key of the operator account
    NETWORK (str, optional): Network to use (default: "testnet")
"""

from __future__ import annotations

import sys

from hiero_sdk_python import (
    AccountCreateTransaction,
    AccountInfoFlow,
    Client,
    Hbar,
    PrivateKey,
    ResponseCode,
    TransactionId,
    TransferTransaction,
)


def main() -> None:
    """Create a new account and verify message and transaction signatures with AccountInfoFlow."""
    client = Client.from_env()
    try:
        print(f"Operator: {client.operator_account_id}")

        account_key = PrivateKey.generate_ed25519()
        other_key = PrivateKey.generate_ed25519()

        receipt = (
            AccountCreateTransaction()
            .set_key_without_alias(account_key.public_key())
            .set_initial_balance(Hbar(1))
            .set_account_memo("AccountInfoFlow example")
            .freeze_with(client)
            .sign(client.operator_private_key)
            .execute(client)
        )

        if receipt.status != ResponseCode.SUCCESS:
            status_message = ResponseCode(receipt.status).name
            raise RuntimeError(f"Account creation failed with status: {status_message}")

        account_id = receipt.account_id
        if account_id is None:
            raise RuntimeError("AccountID not found in receipt. Account may not have been created.")

        print(f"Created account: {account_id}")

        # 1. Verify a signed message with the account's key
        message = b"Hello from AccountInfoFlow"
        valid_signature = account_key.sign(message)
        message_verified = AccountInfoFlow.verify_signature(client, account_id, message, valid_signature)
        print(f"Account key message signature valid: {message_verified}")

        # 2. Verify a frozen transaction signed by the account's key
        signed_tx = (
            TransferTransaction()
            .add_hbar_transfer(account_id, -1)
            .add_hbar_transfer(client.operator_account_id, 1)
            .set_transaction_id(TransactionId.generate(account_id))
            .freeze_with(client)
            .sign(account_key)
        )
        tx_verified = AccountInfoFlow.verify_transaction_signature(client, account_id, signed_tx)
        print(f"Account key transaction signature valid: {tx_verified}")

        # 3. Verify that a different key's signature returns False
        other_signature = other_key.sign(message)
        other_message_verified = AccountInfoFlow.verify_signature(client, account_id, message, other_signature)
        print(f"Different key message signature valid: {other_message_verified}")

        if not message_verified or not tx_verified or other_message_verified:
            raise RuntimeError("Unexpected signature verification result.")

    except Exception as exc:
        print(f"AccountInfoFlow example failed: {exc}")
        sys.exit(1)
    finally:
        client.close()


if __name__ == "__main__":
    main()
