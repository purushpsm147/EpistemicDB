"""Seed derivation and salt-commitment verification (protocol §10.1).

seed = uint64_be(SHA-256(UTF-8("E001a|" + stream + "|" + key + "|" + split + "|"
                                + zero-pad(index,4) + "|" + salt_str))[0:8])

The held-out salt is NEVER generated or stored by this harness. The owner may
pass it locally (file or env var) at held-out execution time; the harness
verifies it against the published commitment before use.
"""
import hashlib
import re

STREAMS = ("base", "items", "events", "requests", "gaps")
CANONICAL_PARENT = {"P10c": "P10", "P11c": "P11"}
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


def canonical_parent(cell_id: str) -> str:
    return CANONICAL_PARENT.get(cell_id, cell_id)


def stream_key(stream: str, cell_id: str) -> str:
    if stream == "base":
        return "BASE"
    if stream in ("items", "events", "requests"):
        return canonical_parent(cell_id)
    if stream == "gaps":
        return cell_id
    raise ValueError(f"unknown stream {stream!r}")


def stream_seed(stream: str, cell_id: str, split: str, index: int, salt_str: str) -> int:
    if stream not in STREAMS:
        raise ValueError(f"unknown stream {stream!r}")
    msg = "E001a|%s|%s|%s|%04d|%s" % (stream, stream_key(stream, cell_id), split, index, salt_str)
    return int.from_bytes(hashlib.sha256(msg.encode("utf-8")).digest()[:8], "big")


def public_salt(split: str) -> str:
    if split == "dev":
        return "dev-public"
    if split == "sweep":
        return "sweep-public"
    raise PermissionError("held-out salt is owner-held; it must be supplied explicitly and verified")


def is_valid_commitment(commitment: str) -> bool:
    return bool(_HEX64.match(commitment or ""))


def verify_heldout_salt(salt_bytes: bytes, commitment: str) -> str:
    """Return salt_str (64 lowercase hex) iff sha256(raw 32 bytes) == commitment."""
    if not is_valid_commitment(commitment):
        raise ValueError("commitment is not 64 lowercase hex characters")
    if len(salt_bytes) != 32:
        raise ValueError("held-out salt must be exactly 32 raw bytes")
    if hashlib.sha256(salt_bytes).hexdigest() != commitment:
        raise ValueError("salt does not match the published commitment")
    return salt_bytes.hex()
