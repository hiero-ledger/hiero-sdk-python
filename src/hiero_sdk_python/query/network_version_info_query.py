"""NetworkVersionInfoQuery for querying HAPI protobuf and Hiero services versions."""

from __future__ import annotations

import logging

from hiero_sdk_python.channels import _Channel
from hiero_sdk_python.client.client import Client
from hiero_sdk_python.executable import _Method
from hiero_sdk_python.hapi.services import network_get_version_info_pb2, query_pb2, response_pb2
from hiero_sdk_python.network.network_version_info import NetworkVersionInfo
from hiero_sdk_python.query.query import Query


logger = logging.getLogger(__name__)


class NetworkVersionInfoQuery(Query):
    """
    A paid query to retrieve the network's HAPI protobuf and Hiero services versions.

    Routes to ``NetworkService.getVersionInfo`` and returns a ``NetworkVersionInfo``
    instance containing ``protobuf_version`` and ``services_version``.
    """

    def __init__(self) -> None:
        """Initialize a new parameterless NetworkVersionInfoQuery instance."""
        super().__init__()

    def _make_request(self) -> query_pb2.Query:
        """
        Construct the protobuf request for ``networkGetVersionInfo``.

        Returns:
            query_pb2.Query: The protobuf query message with the inherited request header.
        """
        try:
            query_header = self._make_request_header()

            version_query = network_get_version_info_pb2.NetworkGetVersionInfoQuery()
            version_query.header.CopyFrom(query_header)

            query = query_pb2.Query()
            query.networkGetVersionInfo.CopyFrom(version_query)
            return query
        except Exception as e:
            logger.error("Exception in _make_request: %s", e, exc_info=True)
            raise

    def _get_method(self, channel: _Channel) -> _Method:
        """
        Return the gRPC method wrapper for ``NetworkService.getVersionInfo``.

        Args:
            channel (_Channel): The channel containing service stubs.

        Returns:
            _Method: The method wrapper containing ``channel.network.getVersionInfo``.
        """
        return _Method(transaction_func=None, query_func=channel.network.getVersionInfo)

    def _get_query_response(
        self, response: response_pb2.Response
    ) -> network_get_version_info_pb2.NetworkGetVersionInfoResponse:
        """
        Extract the ``networkGetVersionInfo`` response for cost and precheck handling.

        Args:
            response (response_pb2.Response): The full response from the network.

        Returns:
            NetworkGetVersionInfoResponse: The extracted version info response.
        """
        return response.networkGetVersionInfo

    def execute(self, client: Client, timeout: int | float | None = None) -> NetworkVersionInfo:
        """
        Execute the query and return the network's version information.

        Args:
            client (Client): The client instance to use for execution.
            timeout (int | float, optional): Total execution timeout in seconds.

        Returns:
            NetworkVersionInfo: The HAPI protobuf and services versions from the network.

        Raises:
            ValueError: If the query cost exceeds the maximum allowed query payment.
            PrecheckError: If the query fails with a non-retryable precheck error.
            MaxAttemptsError: If the query fails after the maximum number of attempts.
        """
        self._before_execute(client)
        response = self._execute(client, timeout)
        return NetworkVersionInfo._from_proto(response.networkGetVersionInfo)
