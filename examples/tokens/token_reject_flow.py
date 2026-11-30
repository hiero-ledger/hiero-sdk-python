"""
Example demonstrating token rejection and dissociation with TokenRejectFlow.

uv run examples/tokens/token_reject_flow.py
"""

from __future__ import annotations

import sys
import time

from hiero_sdk_python import (
    AccountCreateTransaction,
    AccountId,
    Client,
    Hbar,
    MirrorNodeTokenBalanceQuery,
    NftId,
    PrivateKey,
    ResponseCode,
    SupplyType,
    TokenAssociateTransaction,
    TokenCreateTransaction,
    TokenId,
    TokenMintTransaction,
    TokenNftInfoQuery,
    TokenRejectFlow,
    TokenType,
    TransferTransaction,
)
from hiero_sdk_python.exceptions import PrecheckError


INITIAL_SUPPLY = 100
TRANSFER_AMOUNT = 10


def wait_for_token_balance(
    client: Client,
    account_id: AccountId,
    token_id: TokenId,
    expected_balance: int,
    *,
    associated: bool = True,
    timeout: float = 30.0,
) -> int:
    """Wait for mirror node to report expected token state."""
    query = MirrorNodeTokenBalanceQuery(account_id, token_id)
    deadline = time.monotonic() + timeout
    last_balance = None
    last_error = None

    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        try:
            last_balance = query.execute(client, timeout=min(5.0, remaining))
        except PrecheckError as error:
            # Newly created account may not yet appear on mirror node.
            if error.status != ResponseCode.INVALID_ACCOUNT_ID:
                raise
            last_error = error
        else:
            last_error = None
            if last_balance.balance == expected_balance and last_balance.associated is associated:
                return last_balance.balance

        remaining = deadline - time.monotonic()
        if remaining > 0:
            time.sleep(min(1.0, remaining))

    raise TimeoutError(
        f"Mirror node did not report balance={expected_balance}, "
        f"associated={associated} for account {account_id}, "
        f"token {token_id}. Last result: {last_balance}"
    ) from last_error


def create_account(client: Client) -> tuple[AccountId, PrivateKey]:
    """Create an account and return its ID and signing key."""
    key = PrivateKey.generate_ed25519()
    receipt = (
        AccountCreateTransaction()
        .set_key_without_alias(key.public_key())
        .set_initial_balance(Hbar(1))
        .execute(client, validate_status=True)
    )
    if receipt.account_id is None:
        raise RuntimeError("Account creation receipt did not contain an account ID")
    return receipt.account_id, key


def create_fungible_token(client: Client, treasury_id: AccountId, treasury_key: PrivateKey) -> TokenId:
    """Create a token whose initial supply belongs to the treasury."""
    receipt = (
        TokenCreateTransaction()
        .set_token_name("Reject Flow Fungible")
        .set_token_symbol("RFFT")
        .set_token_type(TokenType.FUNGIBLE_COMMON)
        .set_decimals(0)
        .set_initial_supply(INITIAL_SUPPLY)
        .set_supply_type(SupplyType.FINITE)
        .set_max_supply(INITIAL_SUPPLY)
        .set_treasury_account_id(treasury_id)
        .freeze_with(client)
        .sign(treasury_key)
        .execute(client, validate_status=True)
    )
    if receipt.token_id is None:
        raise RuntimeError("Token creation receipt did not contain a token ID")
    print(f"Created fungible token: {receipt.token_id}")
    return receipt.token_id


def create_nfts(client: Client, treasury_id: AccountId, treasury_key: PrivateKey) -> tuple[TokenId, list[NftId]]:
    """Create an NFT collection and mint two serials to the treasury."""
    metadata = [b"Reject flow NFT 1", b"Reject flow NFT 2"]
    receipt = (
        TokenCreateTransaction()
        .set_token_name("Reject Flow NFT")
        .set_token_symbol("RFNFT")
        .set_token_type(TokenType.NON_FUNGIBLE_UNIQUE)
        .set_decimals(0)
        .set_initial_supply(0)
        .set_supply_type(SupplyType.FINITE)
        .set_max_supply(len(metadata))
        .set_treasury_account_id(treasury_id)
        .set_supply_key(treasury_key.public_key())
        .freeze_with(client)
        .sign(treasury_key)
        .execute(client, validate_status=True)
    )
    collection_id = receipt.token_id
    if collection_id is None:
        raise RuntimeError("NFT creation receipt did not contain a token ID")

    mint_receipt = (
        TokenMintTransaction()
        .set_token_id(collection_id)
        .set_metadata(metadata)
        .freeze_with(client)
        .sign(treasury_key)
        .execute(client, validate_status=True)
    )
    if len(mint_receipt.serial_numbers) != len(metadata):
        raise RuntimeError("NFT mint receipt did not contain both serial numbers")
    nft_ids = [NftId(collection_id, serial) for serial in mint_receipt.serial_numbers]
    print(f"Created NFT collection: {collection_id}")
    print(f"Minted NFTs: {', '.join(str(nft) for nft in nft_ids)}")
    return collection_id, nft_ids


def main() -> None:
    """Set up both token types, reject them in one flow and verify the result."""
    client = Client.from_env()
    try:
        print(f"Network: {client.network.network}")
        print(f"Operator: {client.operator_account_id}")

        treasury_id, treasury_key = create_account(client)
        owner_id, owner_key = create_account(client)
        print(f"Treasury account: {treasury_id}")
        print(f"Owner account: {owner_id}")

        fungible_id = create_fungible_token(client, treasury_id, treasury_key)
        collection_id, nft_ids = create_nfts(client, treasury_id, treasury_key)

        # Owner signs to associate with both token types.
        (
            TokenAssociateTransaction()
            .set_account_id(owner_id)
            .set_token_ids([fungible_id, collection_id])
            .freeze_with(client)
            .sign(owner_key)
            .execute(client, validate_status=True)
        )

        expected_balances = {fungible_id: INITIAL_SUPPLY, collection_id: len(nft_ids)}
        treasury_before = {
            token_id: wait_for_token_balance(client, treasury_id, token_id, expected_balance)
            for token_id, expected_balance in expected_balances.items()
        }

        transfer = (
            TransferTransaction()
            .add_token_transfer(fungible_id, treasury_id, -TRANSFER_AMOUNT)
            .add_token_transfer(fungible_id, owner_id, TRANSFER_AMOUNT)
        )
        for nft_id in nft_ids:
            transfer.add_nft_transfer(nft_id, treasury_id, owner_id)
        transfer.freeze_with(client).sign(treasury_key).execute(client, validate_status=True)

        for token_id, expected_balance in ((fungible_id, TRANSFER_AMOUNT), (collection_id, len(nft_ids))):
            wait_for_token_balance(client, owner_id, token_id, expected_balance)
        print(f"\nBefore rejection, the owner holds {TRANSFER_AMOUNT} fungible tokens and {len(nft_ids)} NFTs.")

        # Reject every NFT held by the owner so the collection can be dissociated. Flow derives the collection's token ID from these NFTs and includes it only once in the dissociation transaction.
        flow = TokenRejectFlow().set_owner_id(owner_id).add_token_id(fungible_id)
        for nft_id in nft_ids:
            flow.add_nft_id(nft_id)

        # Owner's signature authorizes both rejection and dissociation. execute() waits for both transactions and returns the rejection receipt.
        receipt = flow.freeze_with(client).sign(owner_key).execute(client)
        print(f"Reject flow completed with status: {ResponseCode(receipt.status).name}")

        for token_id, expected_balance in treasury_before.items():
            wait_for_token_balance(client, treasury_id, token_id, expected_balance)

        for nft_id in nft_ids:
            nft_info = TokenNftInfoQuery().set_nft_id(nft_id).execute(client)
            if nft_info.account_id != treasury_id:
                raise RuntimeError(f"NFT {nft_id} did not return to the treasury")

        # Confirm both relationships are removed, including any zero-balance relationships.
        for token_id in (fungible_id, collection_id):
            wait_for_token_balance(client, owner_id, token_id, 0, associated=False)

        print(f"Verified: treasury balances restored to {INITIAL_SUPPLY} fungible tokens and {len(nft_ids)} NFTs.")
        print("Verified: each NFT belongs to the treasury and both owner token relationships are removed.")
    finally:
        client.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"Token reject flow example failed: {error}", file=sys.stderr)
        sys.exit(1)
