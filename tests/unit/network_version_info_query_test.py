"""Unit tests for NetworkVersionInfoQuery."""

from __future__ import annotations

from contextlib import contextmanager
from unittest.mock import Mock

import pytest

import hiero_sdk_python
from hiero_sdk_python import NetworkVersionInfo, NetworkVersionInfoQuery, SemanticVersion
from hiero_sdk_python.account.account_id import AccountId
from hiero_sdk_python.client.client import Client
from hiero_sdk_python.client.network import Network, _Node
from hiero_sdk_python.crypto.private_key import PrivateKey
from hiero_sdk_python.exceptions import PrecheckError
from hiero_sdk_python.hapi.services import (
    basic_types_pb2,
    network_get_version_info_pb2,
    response_header_pb2,
    response_pb2,
)
from hiero_sdk_python.hapi.services.query_header_pb2 import ResponseType
from hiero_sdk_python.hbar import Hbar
from hiero_sdk_python.logger.log_level import LogLevel
from hiero_sdk_python.query.network_version_info_query import (
    NetworkVersionInfoQuery as ModuleNetworkVersionInfoQuery,
)
from hiero_sdk_python.response_code import ResponseCode
from tests.unit.mock_server import MockServer


pytestmark = pytest.mark.unit


@contextmanager
def _mock_network_server(responses):
    """Start a single MockServer and yield (client, server) so tests can inspect RPC calls."""
    server = MockServer(list(responses))
    try:
        node = _Node(AccountId(0, 0, 3), server.address, None)
        network = Network(nodes=[node])
        network.set_transport_security(False)
        network.set_verify_certificates(False)
        client = Client(network)

        for n in client.network.nodes:
            n._address._is_transport_security = lambda: False
            n._set_verify_certificates(False)
            n._close()

        client = Client(network)
        client.logger.set_level(LogLevel.DISABLED)
        client.set_operator(AccountId(0, 0, 1800), PrivateKey.generate())
        client.max_attempts = 4

        yield client, server
    finally:
        server.close()


def _cost_response(cost: int, status: ResponseCode = ResponseCode.OK) -> response_pb2.Response:
    return response_pb2.Response(
        networkGetVersionInfo=network_get_version_info_pb2.NetworkGetVersionInfoResponse(
            header=response_header_pb2.ResponseHeader(
                nodeTransactionPrecheckCode=status,
                responseType=ResponseType.COST_ANSWER,
                cost=cost,
            )
        )
    )


def _answer_response(
    protobuf_version: basic_types_pb2.SemanticVersion | None = None,
    services_version: basic_types_pb2.SemanticVersion | None = None,
    status: ResponseCode = ResponseCode.OK,
    cost: int = 0,
) -> response_pb2.Response:
    body = network_get_version_info_pb2.NetworkGetVersionInfoResponse(
        header=response_header_pb2.ResponseHeader(
            nodeTransactionPrecheckCode=status,
            responseType=ResponseType.ANSWER_ONLY,
            cost=cost,
        )
    )
    if protobuf_version is not None:
        body.hapiProtoVersion.CopyFrom(protobuf_version)
    if services_version is not None:
        body.hederaServicesVersion.CopyFrom(services_version)
    return response_pb2.Response(networkGetVersionInfo=body)


def test_root_export():
    """NetworkVersionInfoQuery is exported from the SDK root and listed in __all__."""
    assert NetworkVersionInfoQuery is ModuleNetworkVersionInfoQuery
    assert "NetworkVersionInfoQuery" in hiero_sdk_python.__all__


def test_get_method_selects_network_get_version_info():
    """_get_method routes to channel.network.getVersionInfo."""
    query = NetworkVersionInfoQuery()
    mock_channel = Mock()
    mock_network_stub = Mock()
    mock_channel.network = mock_network_stub

    method = query._get_method(mock_channel)

    assert method.transaction is None
    assert method.query == mock_network_stub.getVersionInfo


def test_get_cost_sends_cost_answer_request():
    """get_cost sends a COST_ANSWER request to getVersionInfo without payment."""
    with _mock_network_server([_cost_response(cost=250)]) as (client, server):
        cost = NetworkVersionInfoQuery().get_cost(client)

    assert cost == Hbar.from_tinybars(250)
    assert len(server.calls) == 1
    rpc_name, request = server.calls[0]
    assert rpc_name == "getVersionInfo"
    assert request.HasField("networkGetVersionInfo")
    header = request.networkGetVersionInfo.header
    assert header.responseType == ResponseType.COST_ANSWER
    assert not header.HasField("payment")


def test_execute_fetches_cost_then_sends_paid_answer_only_and_returns_versions():
    """execute() fetches COST_ANSWER, sends paid ANSWER_ONLY, and returns NetworkVersionInfo."""
    responses = [
        _cost_response(cost=500),
        _answer_response(
            protobuf_version=basic_types_pb2.SemanticVersion(major=0, minor=54, patch=0),
            services_version=basic_types_pb2.SemanticVersion(major=0, minor=54, patch=2, pre="rc.1", build="99"),
            cost=500,
        ),
    ]

    with _mock_network_server(responses) as (client, server):
        info = NetworkVersionInfoQuery().execute(client)

    assert info == NetworkVersionInfo(
        protobuf_version=SemanticVersion(0, 54, 0),
        services_version=SemanticVersion(0, 54, 2, pre="rc.1", build="99"),
    )
    assert len(server.calls) == 2

    cost_rpc, cost_req = server.calls[0]
    assert cost_rpc == "getVersionInfo"
    assert cost_req.networkGetVersionInfo.header.responseType == ResponseType.COST_ANSWER
    assert not cost_req.networkGetVersionInfo.header.HasField("payment")

    answer_rpc, answer_req = server.calls[1]
    assert answer_rpc == "getVersionInfo"
    assert answer_req.networkGetVersionInfo.header.responseType == ResponseType.ANSWER_ONLY
    assert answer_req.networkGetVersionInfo.header.HasField("payment")


def test_execute_with_explicit_payment_skips_cost_query():
    """Setting explicit query payment skips COST_ANSWER and sends paid ANSWER_ONLY directly."""
    responses = [
        _answer_response(
            protobuf_version=basic_types_pb2.SemanticVersion(major=1, minor=0, patch=0),
            services_version=None,
        )
    ]

    with _mock_network_server(responses) as (client, server):
        info = NetworkVersionInfoQuery().set_query_payment(Hbar.from_tinybars(1000)).execute(client)

    assert info == NetworkVersionInfo(
        protobuf_version=SemanticVersion(1, 0, 0),
        services_version=None,
    )
    assert len(server.calls) == 1
    rpc_name, request = server.calls[0]
    assert rpc_name == "getVersionInfo"
    assert request.networkGetVersionInfo.header.responseType == ResponseType.ANSWER_ONLY
    assert request.networkGetVersionInfo.header.HasField("payment")


def test_execute_rejects_cost_exceeding_max_query_payment():
    """execute() raises ValueError without sending ANSWER_ONLY when cost exceeds max_query_payment."""
    responses = [_cost_response(cost=500_000_000)]

    with _mock_network_server(responses) as (client, server):
        query = NetworkVersionInfoQuery().set_max_query_payment(Hbar.from_tinybars(100))
        with pytest.raises(ValueError, match="exceeds max set query payment"):
            query.execute(client)

    assert len(server.calls) == 1
    assert server.calls[0][1].networkGetVersionInfo.header.responseType == ResponseType.COST_ANSWER


def test_execute_raises_precheck_error_on_cost_or_answer_failure():
    """Precheck failures on COST_ANSWER or ANSWER_ONLY raise PrecheckError."""
    with _mock_network_server([_cost_response(cost=0, status=ResponseCode.INSUFFICIENT_TX_FEE)]) as (client, _):
        with pytest.raises(PrecheckError) as exc_info:
            NetworkVersionInfoQuery().execute(client)
        assert exc_info.value.status == ResponseCode.INSUFFICIENT_TX_FEE

    answer_err_responses = [
        _cost_response(cost=100),
        _answer_response(status=ResponseCode.INSUFFICIENT_PAYER_BALANCE),
    ]
    with _mock_network_server(answer_err_responses) as (client, _):
        with pytest.raises(PrecheckError) as exc_info:
            NetworkVersionInfoQuery().execute(client)
        assert exc_info.value.status == ResponseCode.INSUFFICIENT_PAYER_BALANCE
