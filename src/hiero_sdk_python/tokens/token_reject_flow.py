from __future__ import annotations

from typing import TypeVar

from hiero_sdk_python.account.account_id import AccountId
from hiero_sdk_python.client.client import Client
from hiero_sdk_python.crypto.private_key import PrivateKey
from hiero_sdk_python.crypto.public_key import PublicKey
from hiero_sdk_python.crypto.signer import Signer
from hiero_sdk_python.tokens.nft_id import NftId
from hiero_sdk_python.tokens.token_dissociate_transaction import TokenDissociateTransaction
from hiero_sdk_python.tokens.token_id import TokenId
from hiero_sdk_python.tokens.token_reject_transaction import TokenRejectTransaction
from hiero_sdk_python.transaction.transaction import Transaction
from hiero_sdk_python.transaction.transaction_receipt import TransactionReceipt


T = TypeVar("T")


def _require_type(value: object, expected: type, name: str) -> None:
    """
    Validates a value is an instance of the expected type.

    Args:
        value (object): Value to validate.
        expected (type): Required type.
        name (str): Parameter name used in error message.

    Raises:
        TypeError: If value is not an instance of expected.
    """
    if not isinstance(value, expected):
        raise TypeError(f"{name} must be an instance of {expected.__name__}")


def _copy_list(values: list[T], expected: type[T], name: str) -> list[T]:
    """
    Validates a list and its elements and then returns a shallow copy.

    Args:
        values (list[T]): List to validate and copy.
        expected (type[T]): Required type of each element.
        name (str): Parameter name used in error message.

    Returns:
        list[T]: New list containing the validated elements in
        their original order.

    Raises:
        TypeError: If values is not a list or an element has an
        invalid type.
    """
    _require_type(values, list, name)
    for value in values:
        _require_type(value, expected, f"{name} item")
    return list(values)


def _validate_nft(nft: NftId) -> None:
    """
    Validates an NFT identifier and requires a positive serial number.

    Args:
        nft (NftId): The NFT identifier to validate.

    Raises:
        TypeError: If nft is not an NftId instance.
        ValueError: If the serial number is zero, negative or a boolean.
    """
    _require_type(nft, NftId, "nft_id")
    if isinstance(nft.serial_number, bool) or nft.serial_number <= 0:
        raise ValueError("NFT serial_number must be a positive integer")


def _validate_owner(owner_id: AccountId) -> None:
    """Require a numeric owner supported by both rejection and dissociation."""
    _require_type(owner_id, AccountId, "owner_id")
    if owner_id.alias_key is not None or owner_id.evm_address is not None:
        raise ValueError("owner_id must be a numeric AccountId without an alias or EVM address")


class TokenRejectFlow:
    """
    Reject tokens, then dissociate their relationships.

    Freezing and signing are deferred until execute(). The operations are not
    atomic: a dissociation failure does not undo successful rejection.

    For NFT collections, reject all serials held by the owner to empty the
    relationship before dissociation.

    The owner must be a numeric AccountId. Key aliases and EVM addresses are
    rejected before submission because dissociation requires a numeric ID.
    """

    def __init__(self) -> None:
        """
        Initialises a token rejection flow with empty token and NFT lists.

        The owner, node IDs, freezing client and signing credentials are
        initially unset. Each instance maintains its own lists.
        """
        self.owner_id: AccountId | None = None
        self.token_ids: list[TokenId] = []
        self.nft_ids: list[NftId] = []
        self.node_account_ids: list[AccountId] | None = None
        self._freeze_with_client: Client | None = None
        self._sign_private_key: PrivateKey | None = None
        self._sign_public_key: PublicKey | None = None
        self._transaction_signer: Signer | None = None

    def set_owner_id(self, owner_id: AccountId) -> TokenRejectFlow:
        """
        Sets the account that owns the tokens and NFTs to reject.

        The same account is used for the subsequent token dissociation.

        Args:
            owner_id (AccountId): The numeric owner account ID, without a key alias or EVM address.

        Returns:
            TokenRejectFlow: Flow instance for method chaining.

        Raises:
            TypeError: If owner_id is not an AccountId instance.
            ValueError: If owner_id contains a key alias or EVM address, even when its account number is populated.
        """
        _validate_owner(owner_id)
        self.owner_id = owner_id
        return self

    def set_token_ids(self, token_ids: list[TokenId]) -> TokenRejectFlow:
        """
        Replaces the list of fungible token IDs to reject.

        Stores a shallow copy so later changes to the supplied list
        do not affect the flow.

        Args:
            token_ids (list[TokenId]): Fungible token IDS to reject. May
            be empty when NFT IDs are supplied.

        Returns:
            TokenRejectFlow: Flow instance for method chaining.

        Raises:
            TypeError: If token_ids is not a list or contains an element that is
            not a TokenId instance.
        """
        self.token_ids = _copy_list(token_ids, TokenId, "token_ids")
        return self

    def add_token_id(self, token_id: TokenId) -> TokenRejectFlow:
        """
        Appends a fungible token ID to the list of tokens to reject

        Args:
            token_id (TokenId): Fungible token id to add.

        Returns:
            TokenRejectFlow: This flow instance for method chaining.

        Raises:
            TypeError: If token_id is not a TokenId instance.
        """
        _require_type(token_id, TokenId, "token_id")
        self.token_ids.append(token_id)
        return self

    def set_nft_ids(self, nft_ids: list[NftId]) -> TokenRejectFlow:
        """
        Replaces the list of NFT IDs to reject.

        Validates all entries before storing a shallow copy.
        Include every NFT held by the owner in each collection that
        be dissociated.

        Args:
            nft_ids (list[NftId]): The NFT IDs to reject. May be empty
            when fungible token IDs are supplied.

        Returns:
            TokenRejectFlow: Flow instance for method chaining.

        Raises:
            TypeError: If nft_ids is not a list or contains an
            element that is not an NftId instance.
            ValueError: If an NFT serial number is zero, negative or a boolean.
        """
        values = _copy_list(nft_ids, NftId, "nft_ids")
        for nft in values:
            _validate_nft(nft)
        self.nft_ids = values
        return self

    def add_nft_id(self, nft_id: NftId) -> TokenRejectFlow:
        """
        Appends an NFT ID to the list of NFTs to reject.

        Args:
            nft_id (NftId): The NFT identifier to add.

        Returns:
            TokenRejectFlow: Flow instance for method chaining.

        Raises:
            TypeError: If nft_id is not an NftIf instance.
            ValueError: If its serial number is zero, negative or boolean.
        """
        _validate_nft(nft_id)
        self.nft_ids.append(nft_id)
        return self

    def set_node_account_ids(self, node_account_ids: list[AccountId] | None) -> TokenRejectFlow:
        """
        Sets the node account IDs used by both inner transactions.

        Stores a shallow copy of the supplied list. Passing None clears
        the explicit node selection and uses the freezing client's defaults.

        Args:
            node_account_ids (list[AccountId] | None): The node account IDs,
            or None to use the client's defaults.

        Returns:
            TokenRejectFlow: Flow instance for method chaining.

        Raises:
            TypeError: If a non-None value is not a list or contains an
            element that is not an AccountId instance.
            ValueError: If the supplied list is empty.
        """
        if node_account_ids is None:
            self.node_account_ids = None
            return self

        values = _copy_list(node_account_ids, AccountId, "node_account_ids")
        if not values:
            raise ValueError("node_account_ids must not be empty")
        self.node_account_ids = values
        return self

    def freeze_with(self, client: Client) -> TokenRejectFlow:
        """
        Stores the client used to freeze both inner transactions.

        Freezing is deferred until execute(). This method does not make flow
        immutable.

        Args:
            client (Client): Client used to resolve transaction IDs and
            default node account IDs during freezing.

        Returns:
            TokenRejectFlow: Flow instance for method chaining.

        Raises:
            TypeError: If client is not a Client instance.
        """
        _require_type(client, Client, "client")
        self._freeze_with_client = client
        return self

    def sign(self, private_key: PrivateKey) -> TokenRejectFlow:
        """
        Stores a private key for signing both inner transactions.

        Replaces any previously configured signer. Signing is deferred until
        execute() after each transaction has been frozen.

        Args:
            private_key (PrivateKey): The private key used to sign both
                transactions.

        Returns:
            TokenRejectFlow: This flow instance for method chaining.

        Raises:
            TypeError: If private_key is not a PrivateKey instance.
        """
        _require_type(private_key, PrivateKey, "private_key")
        self._sign_private_key = private_key
        self._sign_public_key = None
        self._transaction_signer = None
        return self

    def sign_with(self, public_key: PublicKey, signer: Signer) -> TokenRejectFlow:
        """
        Stores a public key and signing callback for both inner transactions.

        Replaces any previously configured signer. The callback is invoked
        during execute() after freezing for each transaction body requiring
        a signature.

        Args:
            public_key (PublicKey): The public key matching the signing callback.
            signer (Signer): A callable that accepts transaction body bytes and
            returns the raw signature as bytes.

        Returns:
            TokenRejectFlow: Flow instance for method chaining.

        Raises:
            TypeError: If public_key is not a PublicKey instance or signer
            is not callable.
        """
        _require_type(public_key, PublicKey, "public_key")
        if not callable(signer):
            raise TypeError("signer must be callable")

        self._sign_private_key = None
        self._sign_public_key = public_key
        self._transaction_signer = signer
        return self

    def sign_with_operator(self, client: Client) -> TokenRejectFlow:
        """
        Stores the client's operator credentials for signing both transactions.

        Replaces any previously configured signer. Supports operators backed by an external signing callback.

        Args:
            client (Client): Client whose operator will sign the transactions.

        Returns:
            TokenRejectFlow: Flow instance is for method chaining.

        Raises:
            TypeError: If client is not a Client instance or its signing credentials
            are invalid.
            ValueError: If the client has no operator with signing credentials.
        """
        _require_type(client, Client, "client")
        operator = client.operator
        if operator is None or operator.public_key is None or operator.signer is None:
            raise ValueError("Client must have an operator")

        return self.sign_with(operator.public_key, operator.signer)

    def _prepare_transaction(self, transaction: Transaction, client: Client) -> Transaction:
        """
        Applies the configured node IDs, freezes the transaction and signs it.

        Uses the client stored by freeze_with(), falling back to the supplied
        client. Execptions propagate unchanged.

        Args:
            transaction (Transaction): The unfrozen transaction to configure.
            client (Client): Fallback client used for freezing.

        Returns:
            Transaction: Configured and frozen transaction, signed with signing
            credentials, when provided.

        Raises:
            TypeError: If node_account_ids is not a list of AccountId instances
            or the signing callback returns a value other than bytes.

            ValueError: If node_account_ids is empty or the transaction cannot
            resolve the information required for freezing.
        """
        if self.node_account_ids is not None:
            nodes = _copy_list(self.node_account_ids, AccountId, "node_account_ids")
            if not nodes:
                raise ValueError("node_account_ids must not be empty")
            transaction.set_node_account_ids(nodes)
        transaction.freeze_with(self._freeze_with_client or client)
        if self._sign_private_key is not None:
            transaction.sign(self._sign_private_key)
        elif self._sign_public_key is not None and self._transaction_signer is not None:
            transaction.sign_with(self._sign_public_key, self._transaction_signer)

        return transaction

    def execute(self, client: Client) -> TransactionReceipt:
        """
        Rejects the configured tokens and NFTs, then dissociates their token IDs.

        Waits for a successful rejection receipt before submitting the
        dissociation transaction. The dissociation list contains fungible
        token IDs followed by NFT collection IDs, with duplicates removed
        by shard, realm, and number while preserving their first occurrence.

        Returns only after both transactions succeed. The operations are
        not atomic: a dissociation failure does not undo successful rejection.
        Signing and execution exceptions propagate unchanged.

        Args:
            client (Client): Client used to execute both transactions.
            Also used for freezing when freeze_with() was not called.

        Returns:
            TransactionReceipt: The rejection receipt, returned after
            dissociation also succeeds.

        Raises:
            TypeError: If an input has an invalid type or a signing callback
            returns a value other than bytes.
            ValueError: If owner_id is missing or contains a key alias or EVM
            address, no token or NFT IDs are supplied, an NFT serial number
            is invalid, explicit node IDs are empty, or required freezing
            information is unavailable.
            PrecheckError: If a transaction or receipt query fails with a
            non-retryable precheck status.
            ReceiptStatusError: If either transaction's receipt has a status
            other than SUCCESS.
            MaxAttemptsError: If an operation exhausts its retry attempts
            or execution timeout.
        """
        _require_type(client, Client, "client")
        if self.owner_id is None:
            raise ValueError("owner_id is required")
        _validate_owner(self.owner_id)
        owner_id = self.owner_id

        # Revalidate and snapshot public, mutable inputs before submitting
        token_ids = _copy_list(self.token_ids, TokenId, "token_ids")
        nft_ids = _copy_list(self.nft_ids, NftId, "nft_ids")
        for nft in nft_ids:
            _validate_nft(nft)

        if not token_ids and not nft_ids:
            raise ValueError("At least one token ID or NFT ID is required")

        # Entity identity is independent of the optional checksum
        unique: dict[tuple[int, int, int], TokenId] = {}
        for token_id in [*token_ids, *(nft.token_id for nft in nft_ids)]:
            identity = (token_id.shard, token_id.realm, token_id.num)
            unique.setdefault(identity, token_id)

        reject = TokenRejectTransaction().set_owner_id(owner_id).set_token_ids(token_ids).set_nft_ids(nft_ids)
        reject_receipt = self._prepare_transaction(reject, client).execute(
            client, wait_for_receipt=True, validate_status=True
        )

        dissociate = TokenDissociateTransaction().set_account_id(owner_id).set_token_ids(list(unique.values()))
        self._prepare_transaction(dissociate, client).execute(client, wait_for_receipt=True, validate_status=True)

        return reject_receipt
