#!/usr/bin/env python3
"""
Protobuf Generation Script
Features:
- Downloads Hedera protobufs for a given HAPI version from GitHub.
- Compiles the same proto sets as the original bash script, plus auxiliary dirs:
  * services/*.proto
  * services/auxiliary/tss/*.proto
  * services/auxiliary/hints/*.proto
  * services/auxiliary/history/*.proto
  * platform/event/*.proto
  * mirror/*.proto
- Regenerates the member list of src/hiero_sdk_python/response_code.py from
  response_code.proto (only the region between the BEGIN/END GENERATED MEMBERS markers).
- Preserves the directory structure in generated Python packages.
- Optionally emits type stubs (.pyi) and applies the same import adjustments.
- Normalizes mixed import styles into canonical, package-safe relative imports.
- Ensures generated packages are importable on all OSes (__init__.py injection).
- Cleans output directories safely (deduplicated) before regeneration.
- Logging:
  * INFO for stage summaries and rewrite totals.
  * DEBUG for useful counts.
  * TRACE (custom) for verbose details such as per-file rewrites and protoc args.
Run: python generate_proto.py -vv or with trace logs: python generate_proto.py -vvv
"""

from __future__ import annotations

import logging
import re
import shutil
import tarfile
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse


VERSION = "v0.76.1"
SOURCES = [
    {
        "name": "hedera-protobufs",
        "url": "https://github.com/hashgraph/hedera-protobufs",
        "version": VERSION,
        "strip_count": 1,
        "modules": ("mirror",),
    },
    {
        "name": "hiero-consensus-node",
        "url": "https://github.com/hiero-ledger/hiero-consensus-node",
        "version": VERSION,
        "strip_count": 6,
        "modules": ("services", "platform", "fee", "sdk", "block", "streams", "blocks"),
    },
]

OUTPUT_DIR = "src/hiero_sdk_python/hapi"
CACHE_DIR = ".protos"

# ResponseCode is a hand-written IntEnum shell whose member list is generated
# from response_code.proto. Only the region between the markers is rewritten.
RESPONSE_CODE_PROTO = "services/response_code.proto"
RESPONSE_CODE_PATH = "src/hiero_sdk_python/response_code.py"
RESPONSE_CODE_BEGIN = "    # BEGIN GENERATED MEMBERS (do not edit; run `uv run python generate_proto.py`)"
RESPONSE_CODE_END = "    # END GENERATED MEMBERS"

# Deprecated aliases kept for backwards compatibility: alias -> (canonical name, reason).
# They are emitted right after their canonical member. Remove an entry (a breaking
# change for users) only in a major release; generation fails if the canonical
# member ever disappears from the proto.
RESPONSE_CODE_ALIASES = {
    "INVALID_GOSSIP_CAE_CERTIFICATE": ("INVALID_GOSSIP_CA_CERTIFICATE", "misspelled"),
    "MAX_PENDING_AIRDROP_ID_EXCEEDED": ("PENDING_AIRDROP_ID_LIST_TOO_LONG", None),
    "INVALID_TOKEN_ID_PENDING_AIRDROP": ("INVALID_TOKEN_IN_PENDING_AIRDROP", None),
}

# Protos that must be skipped during compilation as they are
# not used by the SDK and have broken imports that cannot be resolved

EXCLUDED_PROTOS = {
    "blocks/publish_stream_request_bytes.proto",
}

# Map common broken imports in mirror/platform proto
REPLACEMENTS = {
    'import "basic_types.proto";': 'import "services/basic_types.proto";',
    'import "timestamp.proto";': 'import "services/timestamp.proto";',
    'import "consensus_submit_message.proto";': 'import "services/consensus_submit_message.proto";',
    'import "response_code.proto";': 'import "services/response_code.proto";',
    'import "query.proto";': 'import "services/query.proto";',
    'import "transaction.proto";': 'import "services/transaction.proto";',
    'import "transaction_response.proto";': 'import "services/transaction_response.proto";',
    # platform/event specific err
    'import "event/state_signature_transaction.proto";': 'import "platform/event/state_signature_transaction.proto";',
}


@dataclass
class Config:
    name: str
    url: str
    version: str
    strip_count: int
    modules: tuple = field(default_factory=tuple)


def setup_logging(verbosity: int) -> None:
    level = logging.WARNING
    if verbosity == 1:
        level = logging.INFO
    elif verbosity == 2:
        level = logging.DEBUG
    elif verbosity >= 3:
        level = logging.TRACE_LEVEL

    logging.basicConfig(level=level, format="%(levelname)s: %(message)s")


def download_protos(config: Config, cache_path: Path) -> None:
    logging.info(f"Downloading {config.name} {config.version}...")
    url = f"{config.url}/archive/refs/tags/{config.version}.tar.gz"

    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.netloc != "github.com":
        raise RuntimeError(f"Refusing to download from non-https or unexpected host: {url}")

    try:
        # URL scheme and host validated above
        with urllib.request.urlopen(url, timeout=30) as resp:  # nosec B310
            safe_extract_tar_stream(resp, config, cache_path)
    except Exception as e:
        raise RuntimeError(f"Download failed for {config.name}: {e}") from e


def is_safe_tar_member(member: tarfile.TarInfo, base: Path) -> bool:
    name = member.name
    if not name or name.startswith("/"):
        return False
    # Prevent traversal like ../../etc/passwd
    if ".." in Path(name).parts:
        return False
    dest = (base / name).resolve()
    try:
        dest.relative_to(base.resolve())
    except ValueError:
        return False

    return member.isdir() or member.isreg()


def safe_extract_tar_stream(resp, config: Config, cache_path: Path):
    with tarfile.open(fileobj=resp, mode="r|gz") as tar:
        for member in tar:
            parts = Path(member.name).parts

            if len(parts) <= config.strip_count:
                continue
            member.name = "/".join(parts[config.strip_count :])

            if not any(member.name.startswith(p) for p in config.modules):
                continue

            if not is_safe_tar_member(member, cache_path):
                continue

            if member.isdir():
                (cache_path / member.name).mkdir(parents=True, exist_ok=True)
                continue

            target = cache_path / member.name
            target.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(member) as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)


def patch_proto_imports(proto_root: Path):
    logging.info("Patching proto files for consistent import paths...")

    for proto_file in proto_root.rglob("*.proto"):
        content = proto_file.read_text(encoding="utf-8")
        new_content = content

        for broken, fixed in REPLACEMENTS.items():
            new_content = new_content.replace(broken, fixed)

        if "platform" in proto_file.parts:
            new_content = re.sub(r'import "event/', 'import "platform/event/', new_content)

        if new_content != content:
            proto_file.write_text(new_content, encoding="utf-8")


def run_protoc(proto_root: Path, output_root: Path) -> None:
    import grpc_tools
    from grpc_tools import protoc

    google_include = str(Path(grpc_tools.__file__).parent / "_proto")
    all_protos = [
        p.as_posix() for p in proto_root.rglob("*.proto") if p.relative_to(proto_root).as_posix() not in EXCLUDED_PROTOS
    ]

    args = [
        "protoc",
        f"-I{proto_root.as_posix()}",
        f"-I{google_include}",
        f"--python_out={output_root.as_posix()}",
        f"--grpc_python_out={output_root.as_posix()}",
        f"--pyi_out={output_root.as_posix()}",
    ]
    args.extend(all_protos)
    if protoc.main(args) != 0:
        raise RuntimeError("protoc failed to generate proto files")


def fix_imports(output_root: Path):
    local_packages = {p.name for p in output_root.iterdir() if p.is_dir()}
    pattern = re.compile(r"^(?P<type>from|import)\s+(?P<path>" + "|".join(local_packages) + r")(?P<suffix>[\w\.]*)")

    for py_file in output_root.rglob("*.py*"):
        if py_file.name == "__init__.py":
            continue

        py_file.write_text(
            "\n".join(
                process_file_lines(
                    py_file.read_text(encoding="utf-8").splitlines(), pattern, py_file.relative_to(output_root).parents
                )
            )
            + "\n",
            encoding="utf-8",
        )


def process_file_lines(lines, pattern, parents):
    """Process each line in a file and fix imports if needed."""
    depth = len(parents) - 1
    dots = "." * (depth + 1)

    return [fix_line_import(line, pattern, dots) for line in lines]


def fix_line_import(line, pattern, dots):
    """Fix a single import line if it matches local packages."""
    match = pattern.match(line)
    if not match:
        return line

    ptype, ppath, psuffix = match.group("type"), match.group("path"), match.group("suffix")
    full_module = ppath + psuffix

    if ptype == "from":
        remainder = line.split("import", 1)[1].strip()
        return f"from {dots}{full_module} import {remainder}"

    # handle "import X" lines
    module_parts = full_module.rsplit(".", 1)
    if " as " in line:
        alias = line.split(" as ", 1)[1].strip()
        return (
            f"from {dots}{module_parts[0]} import {module_parts[1]} as {alias}"
            if len(module_parts) > 1
            else f"from {dots} import {module_parts[0]} as {alias}"
        )
    return (
        f"from {dots}{module_parts[0]} import {module_parts[1]}"
        if len(module_parts) > 1
        else f"from {dots} import {module_parts[0]}"
    )


def parse_response_code_proto(text: str) -> list[tuple[str, int, bool]]:
    """Return (name, value, deprecated) for every member of ResponseCodeEnum, in proto order."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r"//[^\n]*", "", text)
    body = re.search(r"enum\s+ResponseCodeEnum\s*\{([^{}]*)\}", text)
    if body is None:
        raise RuntimeError("enum ResponseCodeEnum not found in response_code.proto")

    member = re.compile(r"([A-Z][A-Z0-9_]*)\s*=\s*(\d+)\s*(?:\[([^\]]*)\])?")
    members = []
    for statement in filter(None, (part.strip() for part in body.group(1).split(";"))):
        if statement.startswith(("option ", "reserved ")):
            continue
        match = member.fullmatch(statement)
        if match is None:
            # Fail loudly: a skipped member would surface as UNKNOWN_CODE_n at runtime.
            raise RuntimeError(f"cannot parse ResponseCodeEnum member: {statement!r}")
        name, value, options = match.groups()
        members.append((name, int(value), bool(options and re.search(r"deprecated\s*=\s*true", options))))
    if not members:
        raise RuntimeError("no members parsed from ResponseCodeEnum")
    return members


def render_response_code_members(members: list[tuple[str, int, bool]]) -> str:
    """Render the enum member lines (including the BEGIN/END markers) as static Python."""
    names = {name for name, _, _ in members}
    aliases_by_target: dict[str, list[str]] = {}
    for alias, (target, _) in RESPONSE_CODE_ALIASES.items():
        if target not in names:
            raise RuntimeError(f"alias {alias} points to {target}, which is not in response_code.proto")
        if alias in names:
            raise RuntimeError(
                f"alias {alias} is now a real member of response_code.proto; drop it from RESPONSE_CODE_ALIASES"
            )
        aliases_by_target.setdefault(target, []).append(alias)

    values = {name: value for name, value, _ in members}
    lines = [RESPONSE_CODE_BEGIN]
    for name, value, deprecated in members:
        if deprecated:
            lines.append("    # Deprecated in the protobuf definition.")
        lines.append(f"    {name} = {value}")
        for alias in aliases_by_target.get(name, []):
            reason = RESPONSE_CODE_ALIASES[alias][1]
            qualifier = f", {reason}" if reason else ""
            lines.append(f"    # Deprecated alias{qualifier}: use {name} instead.")
            lines.append(f"    {alias} = {values[name]}")
    lines.append(RESPONSE_CODE_END)
    return "\n".join(lines)


def replace_response_code_region(source: str, rendered: str) -> str:
    """Swap the generated region of response_code.py, leaving the hand-written shell untouched."""
    lines = source.split("\n")
    begin_marker = RESPONSE_CODE_BEGIN.split(" (")[0]
    begins = [i for i, line in enumerate(lines) if line.startswith(begin_marker)]
    ends = [i for i, line in enumerate(lines) if line == RESPONSE_CODE_END]
    if len(begins) != 1 or len(ends) != 1 or ends[0] < begins[0]:
        raise RuntimeError("expected exactly one GENERATED MEMBERS marker pair in response_code.py")
    lines[begins[0] : ends[0] + 1] = rendered.split("\n")
    return "\n".join(lines)


def generate_response_code(proto_root: Path, target: Path) -> bool:
    """Regenerate the ResponseCode member list; return True if the file changed."""
    proto_text = (proto_root / RESPONSE_CODE_PROTO).read_text(encoding="utf-8")
    members = parse_response_code_proto(proto_text)
    source = target.read_text(encoding="utf-8")
    updated = replace_response_code_region(source, render_response_code_members(members))
    if updated == source:
        return False
    target.write_text(updated, encoding="utf-8", newline="\n")
    return True


def main():
    setup_logging(1)
    cache_path = Path(CACHE_DIR)
    out_path = Path(OUTPUT_DIR)

    if cache_path.exists():
        shutil.rmtree(cache_path)

    if out_path.exists():
        shutil.rmtree(out_path)

    cache_path.mkdir(parents=True)
    out_path.mkdir(parents=True)

    for src_data in SOURCES:
        src = Config(**src_data)
        download_protos(src, cache_path)

    patch_proto_imports(cache_path)

    logging.info("Running protoc...")
    run_protoc(cache_path, out_path)

    logging.info("Fixing imports...")
    fix_imports(out_path)

    for d in [out_path, *out_path.rglob("*")]:
        if d.is_dir():
            (d / "__init__.py").touch()

    logging.info("Generating ResponseCode members...")
    generate_response_code(cache_path, Path(RESPONSE_CODE_PATH))

    print(f"✅ Successfully merged and generated HAPI at {out_path}")


if __name__ == "__main__":
    main()
