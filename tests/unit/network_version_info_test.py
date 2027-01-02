"""Unit tests for SemanticVersion and NetworkVersionInfo."""

from __future__ import annotations

import pytest
from google.protobuf.message import DecodeError

import hiero_sdk_python
from hiero_sdk_python import NetworkVersionInfo as RootNetworkVersionInfo, SemanticVersion as RootSemanticVersion
from hiero_sdk_python.hapi.services.basic_types_pb2 import SemanticVersion as SemanticVersionProto
from hiero_sdk_python.hapi.services.network_get_version_info_pb2 import NetworkGetVersionInfoResponse
from hiero_sdk_python.hapi.services.response_header_pb2 import ResponseHeader
from hiero_sdk_python.network.network_version_info import NetworkVersionInfo
from hiero_sdk_python.network.semantic_version import SemanticVersion


pytestmark = pytest.mark.unit


def test_root_and_package_exports():
    """Both types are exported from the SDK root and hiero_sdk_python.network."""
    assert RootSemanticVersion is SemanticVersion
    assert RootNetworkVersionInfo is NetworkVersionInfo
    assert "SemanticVersion" in hiero_sdk_python.__all__
    assert "NetworkVersionInfo" in hiero_sdk_python.__all__


def test_semantic_version_defaults():
    """SemanticVersion defaults to 0.0.0 with empty pre and build strings."""
    version = SemanticVersion()

    assert version.major == 0
    assert version.minor == 0
    assert version.patch == 0
    assert version.pre == ""
    assert version.build == ""
    assert str(version) == "0.0.0"


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        (SemanticVersion(1, 2, 3), "1.2.3"),
        (SemanticVersion(1, 2, 3, pre="alpha.1"), "1.2.3-alpha.1"),
        (SemanticVersion(1, 2, 3, build="20261215"), "1.2.3+20261215"),
        (SemanticVersion(1, 2, 3, pre="rc.2", build="sha.abc123"), "1.2.3-rc.2+sha.abc123"),
    ],
    ids=["plain", "pre_only", "build_only", "pre_and_build"],
)
def test_semantic_version_str_formatting(version, expected):
    """Test all four pre/build formatting combinations."""
    assert str(version) == expected


def test_semantic_version_proto_and_bytes_round_trip():
    """SemanticVersion interoperates with protobuf and round-trips through bytes."""
    version = SemanticVersion(major=0, minor=54, patch=2, pre="beta.1", build="build.9")
    proto = version._to_proto()

    assert isinstance(proto, SemanticVersionProto)
    assert proto.major == 0
    assert proto.minor == 54
    assert proto.patch == 2
    assert proto.pre == "beta.1"
    assert proto.build == "build.9"
    assert SemanticVersion._from_proto(proto) == version

    raw = version.to_bytes()
    assert raw == proto.SerializeToString()
    assert SemanticVersion.from_bytes(raw) == version


def test_semantic_version_empty_and_malformed_bytes():
    """Empty bytes decode to default SemanticVersion; malformed bytes raise DecodeError."""
    assert SemanticVersion.from_bytes(b"") == SemanticVersion()

    with pytest.raises(DecodeError):
        SemanticVersion.from_bytes(b"\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff")


def test_network_version_info_defaults():
    """NetworkVersionInfo defaults both fields to None."""
    info = NetworkVersionInfo()

    assert info.protobuf_version is None
    assert info.services_version is None


def test_network_version_info_proto_and_bytes_round_trip():
    """NetworkVersionInfo round-trips through protobuf and bytes without a response header."""
    proto_ver = SemanticVersion(0, 52, 0)
    services_ver = SemanticVersion(0, 52, 3, pre="rc.1", build="42")
    info = NetworkVersionInfo(protobuf_version=proto_ver, services_version=services_ver)

    proto = info._to_proto()
    assert isinstance(proto, NetworkGetVersionInfoResponse)
    assert not proto.HasField("header")
    assert proto.HasField("hapiProtoVersion")
    assert proto.HasField("hederaServicesVersion")
    assert NetworkVersionInfo._from_proto(proto) == info

    raw = info.to_bytes()
    assert raw == proto.SerializeToString()
    assert NetworkVersionInfo.from_bytes(raw) == info


def test_network_version_info_from_proto_ignores_response_header():
    """NetworkVersionInfo._from_proto decodes responses that include a ResponseHeader."""
    proto = NetworkGetVersionInfoResponse(
        header=ResponseHeader(nodeTransactionPrecheckCode=0),
        hapiProtoVersion=SemanticVersionProto(major=1, minor=2, patch=3),
        hederaServicesVersion=SemanticVersionProto(major=4, minor=5, patch=6),
    )

    info = NetworkVersionInfo._from_proto(proto)
    assert info == NetworkVersionInfo(
        protobuf_version=SemanticVersion(1, 2, 3),
        services_version=SemanticVersion(4, 5, 6),
    )
    assert not info._to_proto().HasField("header")


def test_network_version_info_independently_absent_fields():
    """Absent nested fields are preserved as None independently."""
    only_proto = NetworkVersionInfo(protobuf_version=SemanticVersion(1, 0, 0), services_version=None)
    only_proto_pb = only_proto._to_proto()
    assert only_proto_pb.HasField("hapiProtoVersion")
    assert not only_proto_pb.HasField("hederaServicesVersion")
    assert NetworkVersionInfo.from_bytes(only_proto.to_bytes()) == only_proto

    only_services = NetworkVersionInfo(protobuf_version=None, services_version=SemanticVersion(2, 0, 0))
    only_services_pb = only_services._to_proto()
    assert not only_services_pb.HasField("hapiProtoVersion")
    assert only_services_pb.HasField("hederaServicesVersion")
    assert NetworkVersionInfo.from_bytes(only_services.to_bytes()) == only_services


def test_network_version_info_preserves_present_zero_versions():
    """Present zero SemanticVersion messages are preserved as SemanticVersion(0, 0, 0), not None."""
    proto = NetworkGetVersionInfoResponse(
        hapiProtoVersion=SemanticVersionProto(),
        hederaServicesVersion=SemanticVersionProto(),
    )
    assert proto.HasField("hapiProtoVersion")
    assert proto.HasField("hederaServicesVersion")

    info = NetworkVersionInfo._from_proto(proto)
    assert info.protobuf_version == SemanticVersion()
    assert info.services_version == SemanticVersion()

    restored = NetworkVersionInfo.from_bytes(info.to_bytes())
    assert restored == info
    assert restored.protobuf_version == SemanticVersion()
    assert restored.services_version == SemanticVersion()

    rebuilt_proto = restored._to_proto()
    assert rebuilt_proto.HasField("hapiProtoVersion")
    assert rebuilt_proto.HasField("hederaServicesVersion")


def test_network_version_info_empty_and_malformed_bytes():
    """Empty bytes decode to NetworkVersionInfo(None, None); malformed bytes raise DecodeError."""
    assert NetworkVersionInfo.from_bytes(b"") == NetworkVersionInfo(None, None)

    with pytest.raises(DecodeError):
        NetworkVersionInfo.from_bytes(b"\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff")
