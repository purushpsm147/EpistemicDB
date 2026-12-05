"""Canonical serialization and the pinned budget counter (S0 §0 convention):
bytes_v1 = UTF-8 length of canonical JSON (sorted keys, no insignificant whitespace)."""
import hashlib
import json


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def bytes_v1(obj):
    return len(canonical(obj).encode("utf-8"))


def sha256(obj):
    return hashlib.sha256(canonical(obj).encode("utf-8")).hexdigest()
