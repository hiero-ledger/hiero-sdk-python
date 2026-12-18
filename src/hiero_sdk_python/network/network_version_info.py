"""NetworkVersionInfo value class for Hiero network protobuf and services versions."""

from __future__ import annotations

from dataclasses import dataclass

from hiero_sdk_python.hapi.services.network_get_version_info_pb2 import (
    NetworkGetVersionInfoResponse,
)
from hiero_sdk_python.network.semantic_version import SemanticVersion


@dataclass(frozen=True)
class NetworkVersionInfo:
    """
    Contains the HAPI protobuf version and Hiero services version for a network.

    Attributes:
        protobuf_version (SemanticVersion | None): The HAPI protobuf semantic version,
            or ``None`` if absent.
        services_version (SemanticVersion | None): The Hiero services semantic version,
            or ``None`` if absent.
    """

    protobuf_version: SemanticVersion | None = None
    services_version: SemanticVersion | None = None

    @classmethod
    def _from_proto(cls, proto: NetworkGetVersionInfoResponse) -> NetworkVersionInfo:
        """Create a NetworkVersionInfo instance from a NetworkGetVersionInfoResponse protobuf."""
        protobuf_version = (
            SemanticVersion._from_proto(proto.hapiProtoVersion) if proto.HasField("hapiProtoVersion") else None
        )
        services_version = (
            SemanticVersion._from_proto(proto.hederaServicesVersion)
            if proto.HasField("hederaServicesVersion")
            else None
        )
        return cls(
            protobuf_version=protobuf_version,
            services_version=services_version,
        )

    def _to_proto(self) -> NetworkGetVersionInfoResponse:
        """Convert this NetworkVersionInfo to a NetworkGetVersionInfoResponse without a header."""
        proto = NetworkGetVersionInfoResponse()
        if self.protobuf_version is not None:
            proto.hapiProtoVersion.CopyFrom(self.protobuf_version._to_proto())
        if self.services_version is not None:
            proto.hederaServicesVersion.CopyFrom(self.services_version._to_proto())
        return proto

    @classmethod
    def from_bytes(cls, data: bytes) -> NetworkVersionInfo:
        """Deserialize a NetworkVersionInfo from raw NetworkGetVersionInfoResponse protobuf bytes."""
        proto = NetworkGetVersionInfoResponse()
        proto.ParseFromString(data)
        return cls._from_proto(proto)

    def to_bytes(self) -> bytes:
        """Serialize this NetworkVersionInfo to raw NetworkGetVersionInfoResponse protobuf bytes."""
        return self._to_proto().SerializeToString()
