from __future__ import annotations

import pytest

from hiero_sdk_python import (
    MirrorNodeTokenBalanceQuery,
    NftId,
    ResponseCode,
    TokenAssociateTransaction,
    TokenMintTransaction,
    TokenNftInfoQuery,
    TokenRejectFlow,
    TransferTransaction,
)
from tests.integration.utils import create_fungible_token, create_nft_token, wait_for_mirror_node


def _wait_for_token_balance(env, account_id, token_id, expected_balance, *, associated=True):
    """Wait until mirror node reports expected balance and association."""
    query = MirrorNodeTokenBalanceQuery(account_id, token_id)

    result = wait_for_mirror_node(
        fn=lambda: query.execute(env.client, timeout=5),
        predicate=lambda balance: balance.balance == expected_balance and balance.associated is associated,
        timeout=30,
    )
    return result.balance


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
    treasury_before = {
        fungible: _wait_for_token_balance(env, env.operator_id, fungible, 1000),
        collection: _wait_for_token_balance(env, env.operator_id, collection, len(nfts)),
    }
    transfer = (
        TransferTransaction()
        .add_token_transfer(fungible, env.operator_id, -10)
        .add_token_transfer(fungible, owner.id, 10)
    )

    for nft in nfts:
        transfer.add_nft_transfer(nft, env.operator_id, owner.id)
    transfer.execute(env.client, validate_status=True)

    _wait_for_token_balance(env, owner.id, fungible, 10)
    _wait_for_token_balance(env, owner.id, collection, len(nfts))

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

    for token_id, expected_balance in treasury_before.items():
        _wait_for_token_balance(env, env.operator_id, token_id, expected_balance)

    for nft in nfts:
        assert TokenNftInfoQuery(nft).execute(env.client).account_id == env.operator_id

    for token_id in (fungible, collection):
        _wait_for_token_balance(env, owner.id, token_id, 0, associated=False)
