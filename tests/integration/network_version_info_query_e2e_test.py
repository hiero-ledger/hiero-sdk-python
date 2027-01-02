"""End-to-end integration tests for NetworkVersionInfoQuery."""

from __future__ import annotations

import pytest

from hiero_sdk_python import Hbar, NetworkVersionInfo, NetworkVersionInfoQuery, SemanticVersion


def _assert_valid_semantic_version(version: SemanticVersion | None) -> None:
    assert isinstance(version, SemanticVersion)
    assert version.major >= 0
    assert version.minor >= 0
    assert version.patch >= 0
    assert (version.major, version.minor, version.patch) > (0, 0, 0)
    assert isinstance(version.pre, str)
    assert isinstance(version.build, str)
    assert str(version)


@pytest.mark.integration
def test_integration_network_version_info_query_can_execute(env):
    """Get query cost, execute NetworkVersionInfoQuery, and verify both returned versions."""
    cost = NetworkVersionInfoQuery().get_cost(env.client)
    assert isinstance(cost, Hbar)
    assert cost.to_tinybars() >= 0

    info = NetworkVersionInfoQuery().execute(env.client)
    assert isinstance(info, NetworkVersionInfo)
    _assert_valid_semantic_version(info.protobuf_version)
    _assert_valid_semantic_version(info.services_version)
