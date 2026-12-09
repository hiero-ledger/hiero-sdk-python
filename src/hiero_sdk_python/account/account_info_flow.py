"""Static utility flow for verifying signatures against an account's on-ledger key."""

from __future__ import annotations

from typing import TYPE_CHECKING

from cryptography.exceptions import InvalidSignature

from hiero_sdk_python.crypto.key_list import KeyList
from hiero_sdk_python.crypto.public_key import PublicKey
from hiero_sdk_python.query.account_info_query import AccountInfoQuery


if TYPE_CHECKING:
    from hiero_sdk_python.account.account_id import AccountId
    from hiero_sdk_python.client.client import Client
    from hiero_sdk_python.transaction.transaction import Transaction


class AccountInfoFlow:
    """
    Static-only helper flow that fetches an account's key via ``AccountInfoQuery``
    and delegates signature verification to ``PublicKey``.

    This SDK is synchronous, so only synchronous static methods are provided
    (no async variants exist).
    """

    @staticmethod
    def _get_account_public_key(client: Client, account_id: AccountId) -> PublicKey:
        """
        Fetch the account's key and validate that it is a single ``PublicKey``.

        Args:
            client (Client): The client used to execute ``AccountInfoQuery``.
            account_id (AccountId): The account whose key should be fetched.

        Returns:
            PublicKey: The account's single public key.

        Raises:
            ValueError: If the account has no key or its key is not a single
                ``PublicKey`` (e.g., a ``KeyList``, threshold key, or contract key).
            Exception: Any error raised by ``AccountInfoQuery.execute(client)``
                propagates directly.
        """
        account_info = AccountInfoQuery().set_account_id(account_id).execute(client)
        key = account_info.key

        if key is None:
            raise ValueError(f"Account {account_id} does not have a key.")

        if isinstance(key, PublicKey):
            return key

        if isinstance(key, KeyList) and key.threshold is not None:
            key_type = "threshold key"
        else:
            key_type = type(key).__name__

        raise ValueError(
            f"Account {account_id} has unsupported key type {key_type}; only a single PublicKey is supported."
        )

    @staticmethod
    def verify_signature(
        client: Client,
        account_id: AccountId,
        message: bytes,
        signature: bytes,
    ) -> bool:
        """
        Verify a raw message signature against the account's on-ledger public key.

        Fetches the account's key with ``AccountInfoQuery`` and calls
        ``public_key.verify(signature, message)``. Only synchronous execution is
        supported; no async variant is provided.

        Args:
            client (Client): The client used to query the account info.
            account_id (AccountId): The account whose key is verified against.
            message (bytes): The original signed message bytes.
            signature (bytes): The signature bytes to verify.

        Returns:
            bool: ``True`` if ``public_key.verify(signature, message)`` succeeds;
            ``False`` if ``InvalidSignature`` is raised.

        Raises:
            ValueError: If the account has no key or uses a key type other than a
                single ``PublicKey``.
            Exception: Query errors from ``AccountInfoQuery.execute(client)`` and
                any non-``InvalidSignature`` errors from ``PublicKey.verify()``
                propagate directly.
        """
        public_key = AccountInfoFlow._get_account_public_key(client, account_id)
        try:
            public_key.verify(signature, message)
        except InvalidSignature:
            return False
        return True

    @staticmethod
    def verify_transaction_signature(
        client: Client,
        account_id: AccountId,
        transaction: Transaction,
    ) -> bool:
        """
        Verify a frozen transaction's signatures against the account's on-ledger public key.

        Fetches the account's key with ``AccountInfoQuery`` and delegates to
        ``public_key.verify_transaction(transaction)``. Only synchronous execution is
        supported; no async variant is provided.

        Args:
            client (Client): The client used to query the account info.
            account_id (AccountId): The account whose key is verified against.
            transaction (Transaction): The frozen transaction to verify.

        Returns:
            bool: The boolean result of ``public_key.verify_transaction(transaction)``.

        Raises:
            ValueError: If the account has no key or uses a key type other than a
                single ``PublicKey``.
            Exception: Query errors from ``AccountInfoQuery.execute(client)``,
                unfrozen transaction errors, and any non-``InvalidSignature`` errors
                from ``PublicKey.verify_transaction()`` propagate directly.
        """
        public_key = AccountInfoFlow._get_account_public_key(client, account_id)
        return public_key.verify_transaction(transaction)
