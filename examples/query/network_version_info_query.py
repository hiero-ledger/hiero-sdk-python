"""
Network Version Info Query Example.

This script demonstrates how to query the HAPI protobuf version and Hiero services
version from a consensus node using ``NetworkVersionInfoQuery``.

Run with:
    uv run python examples/query/network_version_info_query.py
    python examples/query/network_version_info_query.py
"""

from __future__ import annotations

import sys

from hiero_sdk_python import Client, NetworkVersionInfoQuery


def main() -> None:
    """Query and display the network's HAPI protobuf and services versions."""
    client = None
    try:
        client = Client.from_env()
        info = NetworkVersionInfoQuery().execute(client)

        print(f"HAPI protobuf version: {info.protobuf_version}")
        print(f"Hiero services version: {info.services_version}")
    except Exception as exc:
        print(f"Error querying network version info: {exc}", file=sys.stderr)
        sys.exit(1)
    finally:
        if client is not None:
            client.close()


if __name__ == "__main__":
    main()
