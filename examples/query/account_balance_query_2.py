# uv run examples/query/account_balance_query_2.py
# python examples/query/account_balance_query_2.py

"""

Example: Use MirrorNodeAccountTokenBalanceQuery to retrieve an account's.

HBAR and token balances, including minting NFTs to the account.
"""

import os
import sys
import time

from hiero_sdk_python import (
    AccountCreateTransaction,
    AccountId,
    Client,
    Hbar,
    PrivateKey,
    ResponseCode,
    TokenCreateTransaction,
    TokenInfoQuery,
    TokenMintTransaction,
    TokenType,
)
from hiero_sdk_python.query.mirror_node_token_balance_query import MirrorNodeTokenBalanceQuery
from hiero_sdk_python.tokens.token_id import TokenId


key_type = os.getenv("KEY_TYPE", "ecdsa")


def wait_for_token_balance(
    client: Client,
    account_id: AccountId,
    token_id: TokenId,
    expected_balance: int,
    timeout: int = 30,
    interval: int = 2,
):
    """Wait until the Mirror Node reports the expected token balance."""
    start_time = time.monotonic()

    while time.monotonic() - start_time < timeout:
        token_balance = MirrorNodeTokenBalanceQuery(account_id, token_id).execute(client)

        if token_balance.balance == expected_balance:
            return token_balance

        time.sleep(interval)

    raise TimeoutError(
        f"Token balance for account {account_id} did not reach {expected_balance} within {timeout} seconds."
    )


def setup_client():
    """Setup Client."""
    try:
        client = Client.from_env()
        print(f"Client set up with operator id {client.operator_account_id}")
        return client
    except ValueError as e:
        print(f"Error setting up client: {e}")
        sys.exit(1)


def create_account(client, name, initial_balance=Hbar(10)):
    """Create a test account with initial balance."""
    account_private_key = PrivateKey.generate(key_type)
    account_public_key = account_private_key.public_key()

    receipt = (
        AccountCreateTransaction()
        .set_key_without_alias(account_public_key)
        .set_initial_balance(initial_balance)
        .execute(client)
    )

    if receipt.status != ResponseCode.SUCCESS:
        print(f"Account creation failed with status: {ResponseCode(receipt.status).name}")
        sys.exit(1)

    account_id = receipt.account_id
    print(f"{name} account created with id: {account_id}")
    return account_id, account_private_key


def create_and_mint_token(treasury_account_id, treasury_account_key, client):
    """Create an NFT collection and mint metadata_list (default 3 items)."""
    metadata_list = [b"METADATA_A", b"METADATA_B", b"METADATA_C"]

    try:
        supply_key = PrivateKey.generate(key_type)

        token_id = (
            TokenCreateTransaction()
            .set_token_name("My Awesome NFT")
            .set_token_symbol("MANFT")
            .set_token_type(TokenType.NON_FUNGIBLE_UNIQUE)
            .set_treasury_account_id(treasury_account_id)
            .set_initial_supply(0)
            .set_supply_key(supply_key)
            .freeze_with(client)
            .sign(treasury_account_key)
            .sign(supply_key)
            .execute(client)
        ).token_id

        TokenMintTransaction().set_token_id(token_id).set_metadata(metadata_list).freeze_with(client).sign(
            supply_key
        ).execute(client)

        total_supply = TokenInfoQuery().set_token_id(token_id).execute(client).total_supply
        print(f"✅ Created NFT {token_id} — total supply: {total_supply}")
        return token_id
    except (ValueError, TypeError, RuntimeError, ConnectionError) as error:
        print(f"❌ Error creating token: {error}")
        sys.exit(1)


def get_account_balance(client: Client, account_id: AccountId):
    """Get account balance using MirrorNodeTokenBalanceQuery."""
    print(f"Retrieving token balance for account id: {account_id}  ...")
    try:
        # Use MirrorNodeTokenBalanceQuery to get the token balance
        account_balance = MirrorNodeTokenBalanceQuery(account_id).execute(client)
        print("✅ Token balance retrieved successfully!")
        # Print token balance with account_id context
        print(f"💰 Token Balance for {account_id}: {account_balance.token_balances}")
        # Alternatively, you can use: print(account_balance)
        return account_balance
    except (ValueError, TypeError, RuntimeError, ConnectionError) as error:
        print(f"Error retrieving account balance: {error}")
        sys.exit(1)


# OPTIONAL comparison function
def compare_token_balances(client, treasury_id: AccountId, receiver_id: AccountId, token_id: TokenId):
    """Compare token balances between two accounts."""
    print(f"\n🔎 Comparing token balances for Token ID {token_id} between accounts {treasury_id} and {receiver_id}...")
    # retrieve balances for both accounts
    treasury_balance = MirrorNodeTokenBalanceQuery(treasury_id, token_id).execute(client)

    receiver_balance = MirrorNodeTokenBalanceQuery(receiver_id, token_id).execute(client)

    treasury_token_balance = treasury_balance.balance
    receiver_token_balance = receiver_balance.balance
    # print results
    print(f"🏷️ Token balance for Treasury ({treasury_id}): {treasury_token_balance}")
    print(f"🏷️ Token balance for Receiver ({receiver_id}): {receiver_token_balance}")


def main():
    """

    Main function to run the account balance query example.

    1-Create test account with intial balance
    2- Create NFT collection with test account as treasury
    3- Mint NFTs to the test account
    4- Retrieve and display account balances including token balances.

    """
    client = setup_client()
    test_account_id, test_account_key = create_account(client, "Test Account")
    # Create the tokens with the test account as the treasury so minted tokens
    # will be owned by the test account and show up in its token balances.
    token_id = create_and_mint_token(test_account_id, test_account_key, client)
    # Retrieve and display account balance for the test account
    get_account_balance(client, test_account_id)
    # OPTIONAL comparison of token balances between test account and operator account
    compare_token_balances(client, test_account_id, client.operator_account_id, token_id)


if __name__ == "__main__":
    main()
