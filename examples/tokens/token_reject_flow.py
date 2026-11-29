"""
Example demonstrating token rejection and dissociation with TokenRejectFlow.

uv run examples/tokens/token_reject_flow.py
"""

from __future__ import annotations

import sys

from hiero_sdk_python import (
    AccountCreateTransaction,
    AccountId,
    AccountInfoQuery,
    Client,
    Hbar,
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


INITIAL_SUPPLY = 100
TRANSFER_AMOUNT = 10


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


def get_token_balances(client: Client, account_id: AccountId) -> dict[TokenId, int]:
    """Read balances and association membership from the account's relationships."""
    info = AccountInfoQuery().set_account_id(account_id).execute(client)
    return {relationship.token_id: relationship.balance for relationship in info.token_relationships}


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

        treasury_before = get_token_balances(client, treasury_id)
        expected_balances = {fungible_id: INITIAL_SUPPLY, collection_id: len(nft_ids)}
        if treasury_before != expected_balances:
            raise RuntimeError(f"Unexpected initial treasury balances: {treasury_before}")

        transfer = (
            TransferTransaction()
            .add_token_transfer(fungible_id, treasury_id, -TRANSFER_AMOUNT)
            .add_token_transfer(fungible_id, owner_id, TRANSFER_AMOUNT)
        )
        for nft_id in nft_ids:
            transfer.add_nft_transfer(nft_id, treasury_id, owner_id)
        transfer.freeze_with(client).sign(treasury_key).execute(client, validate_status=True)

        owner_before = get_token_balances(client, owner_id)
        if owner_before != {fungible_id: TRANSFER_AMOUNT, collection_id: len(nft_ids)}:
            raise RuntimeError(f"Unexpected owner balances before rejection: {owner_before}")
        print(f"\nBefore rejection, the owner holds {TRANSFER_AMOUNT} fungible tokens and {len(nft_ids)} NFTs.")

        # Reject every NFT held by the owner so the collection can be dissociated.
        # Flow derives the collection's token ID from these NFTs and includes it only once in the dissociation transaction.
        flow = TokenRejectFlow().set_owner_id(owner_id).add_token_id(fungible_id)
        for nft_id in nft_ids:
            flow.add_nft_id(nft_id)

        # Owner's signature authorizes both rejection and dissociation.
        # execute() waits for both transactions and returns the rejection receipt.
        receipt = flow.freeze_with(client).sign(owner_key).execute(client)
        print(f"Reject flow completed with status: {ResponseCode(receipt.status).name}")

        treasury_after = get_token_balances(client, treasury_id)
        if treasury_after != treasury_before:
            raise RuntimeError(f"Treasury balances were not restored: {treasury_after}")

        for nft_id in nft_ids:
            nft_info = TokenNftInfoQuery().set_nft_id(nft_id).execute(client)
            if nft_info.account_id != treasury_id:
                raise RuntimeError(f"NFT {nft_id} did not return to the treasury")

        # Absent relationship confirms dissociation, a zero balance alone does not.
        owner_after = get_token_balances(client, owner_id)
        for token_id in (fungible_id, collection_id):
            if token_id in owner_after:
                raise RuntimeError(f"Owner is still associated with token {token_id}")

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
