from __future__ import annotations

import pytest

from hiero_sdk_python import (
    AccountInfoQuery,
    CryptoGetAccountBalanceQuery,
    NftId,
    ResponseCode,
    TokenAssociateTransaction,
    TokenMintTransaction,
    TokenNftInfoQuery,
    TokenRejectFlow,
    TransferTransaction,
)
from tests.integration.utils import create_fungible_token, create_nft_token


@pytest.mark.integration
def test_reject_flow_returns_assets_and_removes_relationships(env):
    """
    Test one flow rejects fungible tokens and multipls NFTs, then removes both token relationships from the owner account.
    Verify treasury balances are restored, NFT ownership returns to the treasury and neither relationship remains on the owner.
    """
    owner = env.create_account()
    fungible = create_fungible_token(env)
    collection = create_nft_token(env)
    mint = (
        TokenMintTransaction()
        .set_token_id(collection)
        .set_metadata([b"first", b"second"])
        .execute(env.client, validate_status=True)
    )

    nfts = [NftId(collection, serial) for serial in mint.serial_numbers]

    assert len(nfts) == 2
    (
        TokenAssociateTransaction()
        .set_account_id(owner.id)
        .set_token_ids([fungible, collection])
        .freeze_with(env.client)
        .sign(owner.key)
        .execute(env.client, validate_status=True)
    )
    treasury_before = CryptoGetAccountBalanceQuery(env.operator_id).execute(env.client)
    transfer = (
        TransferTransaction()
        .add_token_transfer(fungible, env.operator_id, -10)
        .add_token_transfer(fungible, owner.id, 10)
    )

    for nft in nfts:
        transfer.add_nft_transfer(nft, env.operator_id, owner.id)
    transfer.execute(env.client, validate_status=True)

    before = AccountInfoQuery(owner.id).execute(env.client)
    balances = {relationship.token_id: relationship.balance for relationship in before.token_relationships}
    assert balances[fungible] == 10
    assert balances[collection] == 2

    receipt = (
        TokenRejectFlow()
        .set_owner_id(owner.id)
        .add_token_id(fungible)
        .set_nft_ids(nfts)
        .freeze_with(env.client)
        .sign(owner.key)
        .execute(env.client)
    )
    assert receipt.status == ResponseCode.SUCCESS

    treasury_after = CryptoGetAccountBalanceQuery(env.operator_id).execute(env.client)
    assert treasury_before.token_balances is not None
    assert treasury_after.token_balances is not None
    for token_id in (fungible, collection):
        assert treasury_after.token_balances[token_id] == treasury_before.token_balances[token_id]
    for nft in nfts:
        assert TokenNftInfoQuery(nft).execute(env.client).account_id == env.operator_id

    after = AccountInfoQuery(owner.id).execute(env.client)
    remaining = {relationship.token_id for relationship in after.token_relationships}
    assert fungible not in remaining
    assert collection not in remaining
