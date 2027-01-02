"""SemanticVersion value class for Hiero network and HAPI version numbers."""

from __future__ import annotations

from dataclasses import dataclass

from hiero_sdk_python.hapi.services.basic_types_pb2 import SemanticVersion as SemanticVersionProto


@dataclass(frozen=True)
class SemanticVersion:
    """
    Represents a semantic version number (MAJOR.MINOR.PATCH[-PRE][+BUILD]).

    Attributes:
        major (int): Major version number. Defaults to 0.
        minor (int): Minor version number. Defaults to 0.
        patch (int): Patch version number. Defaults to 0.
        pre (str): Optional pre-release identifier (without leading '-'). Defaults to "".
        build (str): Optional build metadata (without leading '+'). Defaults to "".
    """

    major: int = 0
    minor: int = 0
    patch: int = 0
    pre: str = ""
    build: str = ""

    @classmethod
    def _from_proto(cls, proto: SemanticVersionProto) -> SemanticVersion:
        """Create a SemanticVersion instance from its protobuf representation."""
        return cls(
            major=proto.major,
            minor=proto.minor,
            patch=proto.patch,
            pre=proto.pre,
            build=proto.build,
        )

    def _to_proto(self) -> SemanticVersionProto:
        """Convert this SemanticVersion instance to its protobuf representation."""
        return SemanticVersionProto(
            major=self.major,
            minor=self.minor,
            patch=self.patch,
            pre=self.pre,
            build=self.build,
        )

    @classmethod
    def from_bytes(cls, data: bytes) -> SemanticVersion:
        """Deserialize a SemanticVersion from raw protobuf bytes."""
        proto = SemanticVersionProto()
        proto.ParseFromString(data)
        return cls._from_proto(proto)

    def to_bytes(self) -> bytes:
        """Serialize this SemanticVersion to raw protobuf bytes."""
        return self._to_proto().SerializeToString()

    def __str__(self) -> str:
        """Format as MAJOR.MINOR.PATCH with optional -pre and +build suffixes."""
        version = f"{self.major}.{self.minor}.{self.patch}"
        if self.pre:
            version += f"-{self.pre}"
        if self.build:
            version += f"+{self.build}"
        return version
