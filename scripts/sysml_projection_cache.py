"""Local, authenticated memoization of non-authoritative SysML projections."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
from functools import lru_cache
from pathlib import Path
import secrets
import sys
from tempfile import NamedTemporaryFile


def _encoded(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


@lru_cache(maxsize=1)
def _implementation() -> str:
    digest = hashlib.sha256(sys.version.encode())
    for path in sorted(Path(__file__).parent.glob("*.py")):
        digest.update(_encoded((path.name, hashlib.sha256(path.read_bytes()).hexdigest())))
    return digest.hexdigest()


def _cache_root() -> Path:
    base = os.environ.get("LOCALAPPDATA" if os.name == "nt" else "XDG_CACHE_HOME")
    return (Path(base) if base and Path(base).is_absolute() else Path.home() / ".cache") / "deterministic-reqs" / "sysml"


def _write_atomic(path: Path, data: bytes) -> None:
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


class SysMLProjectionCache:
    def __init__(self, repo_root: Path, block: str, domain: str, evidence: dict, template: str, *, kind: str):
        root = _cache_root()
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        secret = root / "key"
        # A concurrent initializer can only win before the first key is written.
        try:
            fd = os.open(secret, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, "wb") as stream:
                stream.write(secrets.token_bytes(32))
        self._secret = secret.read_bytes()
        if len(self._secret) != 32:
            raise ValueError("Invalid local SysML cache key")
        slot = hashlib.sha256(_encoded((str(repo_root.resolve()), block, domain, kind))).hexdigest()
        self._path = root / (slot + ".json")
        self._binding = hashlib.sha256(_encoded((slot, _implementation(), template, evidence))).hexdigest()

    def _signature(self, data: bytes) -> bytes:
        return hmac.digest(self._secret, data, "sha256").hex().encode("ascii")

    def read(self) -> dict | None:
        try:
            raw = self._path.read_bytes()
        except FileNotFoundError:
            return None
        signature, _, data = raw.partition(b"\n")
        if not hmac.compare_digest(signature, self._signature(data)):
            logging.getLogger(__name__).warning("Ignoring unauthenticated SysML projection cache: %s", self._path)
            return None
        entry = json.loads(data)
        return entry["projection"] if entry["binding"] == self._binding else None

    def write(self, projection: dict) -> None:
        data = json.dumps({"binding": self._binding, "projection": projection}, separators=(",", ":")).encode("utf-8")
        _write_atomic(self._path, self._signature(data) + b"\n" + data)
