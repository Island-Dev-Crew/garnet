#!/usr/bin/env python3
"""Zero-dependency GitHub Action engine for ``garnet diff-caps`` PR review.

Compares declared capability surfaces of changed ``.garnet`` files between two
git commits using ``garnet diff-caps --machine``.  Designed to fail closed on
invalid refs, malformed checker output, path traversal, or unsafe HTTP URLs.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import fnmatch
import gzip
import hashlib
import hmac
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
from typing import Any
import urllib.error
import urllib.parse
import urllib.request
import zipfile

REPORT_SCHEMA = "garnet.diff-caps.action/1"
MACHINE_SCHEMA = "garnet.diff-caps.machine/1"
COMMENT_MARKER = "<!-- garnet-diff-caps-action -->"
DEFAULT_SCOPE = (
    "declared-surface-only; does not prove absence of undeclared authority; "
    "bound annotations are not part of this surface"
)

GIT_TIMEOUT_SECONDS = 30
DIFF_CAPS_TIMEOUT_SECONDS = 60
HTTP_TIMEOUT_SECONDS = 30
MAX_API_RESPONSE_BYTES = 10 * 1024 * 1024
MAX_RELEASE_ARCHIVE_BYTES = 200 * 1024 * 1024
MAX_ARCHIVE_HEADER_OVERHEAD_BYTES = 16 * 1024
MAX_ARCHIVE_MEMBERS = 64
MAX_COMMENT_PAGES = 10
DEFAULT_COMMENT_AUTHORS = frozenset({"github-actions[bot]"})
MAX_REDIRECT_HOPS = 5

GITHUB_API_ORIGIN = "https://api.github.com"
GITHUB_API_HOST = "api.github.com"
GARNET_RELEASE_REPO = "Island-Dev-Crew/garnet"
ALLOWED_RELEASE_HOSTS = frozenset(
    {
        "github.com",
        "objects.githubusercontent.com",
        "release-assets.githubusercontent.com",
    }
)

GIT_OID_RE = re.compile(r"^[0-9a-f]{40}$")
GIT_REF_RE = re.compile(r"^[A-Za-z0-9_@/.][A-Za-z0-9_./^~+-]{0,255}$")
OUTPUT_KEY_RE = re.compile(r"^[A-Za-z0-9_-]+$")
GITHUB_REPOSITORY_RE = re.compile(
    r"^[A-Za-z0-9](?:[A-Za-z0-9._-]{0,99})/[A-Za-z0-9](?:[A-Za-z0-9._-]{0,99})$"
)
VERSION_RE = re.compile(r"^v?([0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?)$")
SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
PR_REF_RE = re.compile(r"^refs/pull/([1-9][0-9]*)/(?:merge|head)$")
RAW_HEADER_RE = re.compile(
    r"^:(?P<old_mode>[0-7]{6}) (?P<new_mode>[0-7]{6}) "
    r"(?P<old_oid>[0-9a-f]{40}) (?P<new_oid>[0-9a-f]{40}) "
    r"(?P<status>[A-Z][0-9]*)$"
)
ZERO_OID = "0" * 40


class ActionError(RuntimeError):
    """Fail-closed operational or validation error."""


@dataclass(frozen=True)
class ChangedGarnetFile:
    """One changed ``.garnet`` file discovered between ``base_oid`` and ``head_oid``."""

    change_type: str  # added, modified, removed, renamed, typechange
    path: str
    old_path: str | None = None
    old_mode: str = "000000"
    new_mode: str = "000000"
    old_oid: str = ZERO_OID
    new_oid: str = ZERO_OID


@dataclass
class FileVerdict:
    """Structured per-file verdict returned by ``garnet diff-caps --machine``."""

    path: str
    change_type: str
    verdict: str  # unchanged, narrowed, widened, added, removed, error
    authority_expanded: bool = False
    capability_band: str | None = None
    aggregate_gained: list[str] = field(default_factory=list)
    aggregate_removed: list[str] = field(default_factory=list)
    wildcard_introduced: bool = False
    functions_added: list[str] = field(default_factory=list)
    functions_removed: list[str] = field(default_factory=list)
    functions_caps_expanded: list[dict[str, Any]] = field(default_factory=list)
    old_path: str | None = None
    error: str | None = None


@dataclass(frozen=True)
class ActionConfig:
    """Validated runtime inputs for one action invocation."""

    repo_root: Path
    base_ref: str
    head_ref: str
    path_filters: tuple[str, ...]
    fail_on_widen: bool
    comment_pr: bool
    garnet_bin: str
    garnet_version: str
    github_token: str
    github_output: Path | None
    github_step_summary: Path | None
    report_path: Path
    github_repository: str
    pr_number: int | None
    github_api_base: str = GITHUB_API_ORIGIN


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Fail closed on any HTTP redirect for authenticated API requests."""

    def redirect_request(  # type: ignore[override]
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> None:
        raise ActionError(f"Refusing HTTP {code} redirect on GitHub API request")


class _CaptureRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Capture redirects so release downloads validate each hop manually."""

    def redirect_request(  # type: ignore[override]
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> None:
        return None


def parse_bool_input(raw: str | None, *, name: str, default: bool) -> bool:
    """Strictly parse a boolean action input, failing closed on invalid values."""
    if raw is None or not raw.strip():
        return default
    lowered = raw.strip().lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    raise ActionError(f"Invalid boolean for {name}: expected 'true' or 'false'")


def validate_git_ref(ref: str, *, label: str) -> str:
    """Validate a git ref name against option injection and range injection."""
    if not isinstance(ref, str):
        raise ActionError(f"{label} must be a string")
    cleaned = ref.strip()
    if not cleaned:
        raise ActionError(f"{label} must not be empty")
    if cleaned.startswith("-"):
        raise ActionError(f"Refusing {label} starting with '-': {cleaned!r}")
    if ".." in cleaned or "@{" in cleaned or "//" in cleaned:
        raise ActionError(f"Refusing unsafe {label}: {cleaned!r}")
    if not GIT_REF_RE.fullmatch(cleaned):
        raise ActionError(f"Refusing invalid characters in {label}: {cleaned!r}")
    return cleaned


def validate_rel_posix_path(path: str) -> str:
    """Validate a repository-relative POSIX path with no traversal or NUL bytes."""
    if not path or "\x00" in path or "\\" in path or "\n" in path or "\r" in path:
        raise ActionError(f"Refusing unsafe repository path: {path!r}")
    candidate = PurePosixPath(path)
    if candidate.is_absolute():
        raise ActionError(f"Refusing absolute repository path: {path!r}")
    if any(part in ("", ".", "..") for part in candidate.parts):
        raise ActionError(f"Refusing path traversal in repository path: {path!r}")
    if candidate.as_posix() != path:
        raise ActionError(f"Refusing non-canonical repository path: {path!r}")
    return path


def parse_path_filters(raw: str | None) -> tuple[str, ...]:
    """Parse and validate optional whitespace/newline-separated path filters."""
    if raw is None or not raw.strip():
        return ()
    filters: list[str] = []
    for token in raw.split():
        cleaned = token.strip()
        if not cleaned:
            continue
        if "\x00" in cleaned or "\\" in cleaned:
            raise ActionError(f"Refusing unsafe path filter: {cleaned!r}")
        if cleaned.startswith("/"):
            raise ActionError(f"Refusing absolute path filter: {cleaned!r}")
        while cleaned.startswith("./"):
            cleaned = cleaned[2:]
        cleaned = cleaned.rstrip("/")
        if not cleaned:
            continue
        parts = PurePosixPath(cleaned).parts
        if any(part == ".." for part in parts):
            raise ActionError(f"Refusing traversal in path filter: {cleaned!r}")
        filters.append(cleaned)
    return tuple(filters)


def matches_path_filters(path: str, filters: tuple[str, ...]) -> bool:
    """Return True if ``path`` matches at least one configured filter (or none set)."""
    if not filters:
        return True
    for pattern in filters:
        has_glob = any(ch in pattern for ch in ("*", "?", "["))
        if not has_glob:
            if path == pattern or path.startswith(pattern + "/"):
                return True
        else:
            if fnmatch.fnmatchcase(path, pattern):
                return True
            if "**/" in pattern and fnmatch.fnmatchcase(path, pattern.replace("**/", "")):
                return True
            if PurePosixPath(path).match(pattern):
                return True
    return False


def validate_github_api_url(url: str, *, require_origin: bool = False) -> str:
    """Validate that a GitHub API URL strictly targets ``https://api.github.com``."""
    if not isinstance(url, str) or not url or any(ch.isspace() for ch in url):
        raise ActionError("Refusing empty or whitespace-bearing GitHub API URL")
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https":
        raise ActionError(f"Refusing non-HTTPS GitHub API scheme: {parsed.scheme!r}")
    if parsed.username is not None or parsed.password is not None:
        raise ActionError("Refusing credentials embedded in GitHub API URL")
    host = (parsed.hostname or "").lower()
    if host != GITHUB_API_HOST:
        raise ActionError(f"Refusing untrusted GitHub API host: {host!r}")
    if parsed.port is not None and parsed.port != 443:
        raise ActionError(f"Refusing non-standard GitHub API port: {parsed.port!r}")
    if parsed.fragment:
        raise ActionError("Refusing fragment in GitHub API URL")
    if require_origin:
        if parsed.query:
            raise ActionError("Refusing query string in GitHub API base URL")
        if parsed.path not in ("", "/"):
            raise ActionError(f"Refusing non-root path in GitHub API base URL: {parsed.path!r}")
    return url


def validate_release_url(url: str) -> str:
    """Validate an HTTPS release download URL against allowlisted GitHub hosts."""
    if not isinstance(url, str) or not url or any(ch.isspace() for ch in url):
        raise ActionError("Refusing empty or whitespace-bearing release URL")
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https":
        raise ActionError(f"Refusing non-HTTPS release download scheme: {parsed.scheme!r}")
    if parsed.username is not None or parsed.password is not None:
        raise ActionError("Refusing credentials embedded in release URL")
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_RELEASE_HOSTS:
        raise ActionError(f"Refusing untrusted release download host: {host!r}")
    if parsed.port is not None and parsed.port != 443:
        raise ActionError(f"Refusing non-standard release port: {parsed.port!r}")
    return url


def _run_git(
    repo_root: Path,
    args: list[str],
    *,
    timeout: int = GIT_TIMEOUT_SECONDS,
) -> subprocess.CompletedProcess[bytes]:
    env = os.environ.copy()
    env["GIT_NO_REPLACE_OBJECTS"] = "1"
    env["GIT_TERMINAL_PROMPT"] = "0"
    try:
        return subprocess.run(
            ["git", *args],
            cwd=repo_root,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ActionError(f"git command timed out after {timeout}s") from exc
    except OSError as exc:
        raise ActionError(f"Failed to execute git: {exc}") from exc


def resolve_commit(repo_root: Path, ref: str, *, label: str) -> str:
    """Resolve a validated git ref to an exact 40-char lowercase commit OID."""
    validated = validate_git_ref(ref, label=label)
    proc = _run_git(
        repo_root,
        ["rev-parse", "--verify", "--end-of-options", f"{validated}^{{commit}}"],
    )
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise ActionError(f"Could not resolve {label} {validated!r} to a commit: {err}")
    oid = proc.stdout.decode("ascii", errors="replace").strip()
    if not GIT_OID_RE.fullmatch(oid):
        raise ActionError(f"Unexpected commit OID resolved for {label}: {oid!r}")
    return oid


def _parse_raw_diff_z(payload: bytes) -> list[ChangedGarnetFile]:
    """Parse ``git diff --raw --no-abbrev -z -M`` bytes into changed ``.garnet`` entries."""
    if not payload:
        return []
    if not payload.endswith(b"\x00"):
        raise ActionError("Malformed git diff output: missing trailing NUL byte")
    tokens = payload[:-1].split(b"\x00")
    entries: list[ChangedGarnetFile] = []
    idx = 0
    while idx < len(tokens):
        header_raw = tokens[idx].decode("utf-8", errors="strict")
        idx += 1
        match = RAW_HEADER_RE.fullmatch(header_raw)
        if match is None:
            raise ActionError(f"Malformed git diff --raw header: {header_raw!r}")
        old_mode = match.group("old_mode")
        new_mode = match.group("new_mode")
        old_oid = match.group("old_oid")
        new_oid = match.group("new_oid")
        status = match.group("status")
        kind = status[0]

        if kind in ("R", "C"):
            if idx + 1 >= len(tokens):
                raise ActionError("Truncated git diff --raw rename entry")
            old_path = validate_rel_posix_path(tokens[idx].decode("utf-8", errors="strict"))
            new_path = validate_rel_posix_path(tokens[idx + 1].decode("utf-8", errors="strict"))
            idx += 2
            old_is_garnet = old_path.endswith(".garnet")
            new_is_garnet = new_path.endswith(".garnet")
            if old_is_garnet and new_is_garnet:
                entries.append(
                    ChangedGarnetFile(
                        change_type="renamed",
                        path=new_path,
                        old_path=old_path,
                        old_mode=old_mode,
                        new_mode=new_mode,
                        old_oid=old_oid,
                        new_oid=new_oid,
                    )
                )
            elif new_is_garnet:
                entries.append(
                    ChangedGarnetFile(
                        change_type="added",
                        path=new_path,
                        old_path=old_path,
                        old_mode="000000",
                        new_mode=new_mode,
                        old_oid=ZERO_OID,
                        new_oid=new_oid,
                    )
                )
            elif old_is_garnet:
                entries.append(
                    ChangedGarnetFile(
                        change_type="removed",
                        path=old_path,
                        old_path=old_path,
                        old_mode=old_mode,
                        new_mode="000000",
                        old_oid=old_oid,
                        new_oid=ZERO_OID,
                    )
                )
        else:
            if idx >= len(tokens):
                raise ActionError("Truncated git diff --raw path entry")
            rel_path = validate_rel_posix_path(tokens[idx].decode("utf-8", errors="strict"))
            idx += 1
            if not rel_path.endswith(".garnet"):
                continue
            if kind == "A":
                change_type = "added"
            elif kind == "D":
                change_type = "removed"
            elif kind == "M":
                change_type = "modified"
            elif kind == "T":
                change_type = "typechange"
            else:
                raise ActionError(f"Unsupported git diff status {status!r} for {rel_path}")
            entries.append(
                ChangedGarnetFile(
                    change_type=change_type,
                    path=rel_path,
                    old_path=rel_path if change_type != "added" else None,
                    old_mode=old_mode,
                    new_mode=new_mode,
                    old_oid=old_oid,
                    new_oid=new_oid,
                )
            )
    entries.sort(key=lambda item: (item.path, item.old_path or "", item.change_type))
    return entries


def list_changed_garnet_files(
    repo_root: Path,
    base_oid: str,
    head_oid: str,
    path_filters: tuple[str, ...] = (),
) -> list[ChangedGarnetFile]:
    """Enumerate changed ``.garnet`` files between two resolved commit OIDs."""
    if not GIT_OID_RE.fullmatch(base_oid) or not GIT_OID_RE.fullmatch(head_oid):
        raise ActionError("Commit OIDs must be validated 40-char hex hashes")
    proc = _run_git(
        repo_root,
        ["diff", "--raw", "--no-abbrev", "-z", "-M", base_oid, head_oid, "--"],
    )
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise ActionError(f"git diff failed: {err}")
    entries = _parse_raw_diff_z(proc.stdout)
    if not path_filters:
        return entries
    filtered: list[ChangedGarnetFile] = []
    for item in entries:
        if matches_path_filters(item.path, path_filters) or (
            item.old_path is not None and matches_path_filters(item.old_path, path_filters)
        ):
            filtered.append(item)
    return filtered


def _read_git_blob(repo_root: Path, oid: str) -> bytes:
    if not GIT_OID_RE.fullmatch(oid) or oid == ZERO_OID:
        raise ActionError(f"Invalid git blob OID: {oid!r}")
    proc = _run_git(repo_root, ["cat-file", "blob", oid])
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise ActionError(f"git cat-file failed for {oid}: {err}")
    return proc.stdout


def _maybe_materialize_edition_manifests(
    repo_root: Path,
    commit_oid: str,
    rel_path: str,
    dest_root: Path,
    cache: dict[tuple[str, str], bytes | None],
) -> None:
    """Copy any enclosing ``Garnet.toml`` from ``commit_oid`` into ``dest_root``."""
    parent = PurePosixPath(rel_path).parent
    ancestors: list[PurePosixPath] = []
    cur = parent
    while True:
        ancestors.append(cur)
        if cur == PurePosixPath("."):
            break
        cur = cur.parent
    for anc in ancestors:
        manifest_rel = "Garnet.toml" if anc == PurePosixPath(".") else f"{anc.as_posix()}/Garnet.toml"
        key = (commit_oid, manifest_rel)
        if key not in cache:
            proc = _run_git(
                repo_root,
                ["cat-file", "blob", f"{commit_oid}:{manifest_rel}"],
            )
            cache[key] = proc.stdout if proc.returncode == 0 else None
        payload = cache[key]
        if payload is not None:
            target = dest_root / manifest_rel
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                target.write_bytes(payload)


def _materialize_blob(
    repo_root: Path,
    commit_oid: str,
    blob_oid: str,
    rel_path: str,
    dest_root: Path,
    manifest_cache: dict[tuple[str, str], bytes | None],
) -> Path:
    safe_rel = validate_rel_posix_path(rel_path)
    _maybe_materialize_edition_manifests(
        repo_root, commit_oid, safe_rel, dest_root, manifest_cache
    )
    target = (dest_root / safe_rel).resolve()
    resolved_root = dest_root.resolve()
    try:
        target.relative_to(resolved_root)
    except ValueError as exc:
        raise ActionError(f"Refusing write outside temporary directory: {safe_rel}") from exc
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(_read_git_blob(repo_root, blob_oid))
    return target


def _detect_release_asset(version: str) -> tuple[str, str]:
    """Return ``(asset_filename, binary_name)`` for the current OS/architecture."""
    sys_name = platform.system()
    machine = platform.machine().lower()
    if sys_name == "Linux":
        if machine in ("x86_64", "amd64"):
            triple = "x86_64-unknown-linux-gnu"
        elif machine in ("aarch64", "arm64"):
            triple = "aarch64-unknown-linux-gnu"
        else:
            raise ActionError(f"Unsupported Linux architecture for garnet release: {machine}")
        return f"garnet-{version}-{triple}.tar.gz", "garnet"
    if sys_name == "Darwin":
        if machine in ("arm64", "aarch64"):
            triple = "aarch64-apple-darwin"
        elif machine == "x86_64":
            triple = "x86_64-apple-darwin"
        else:
            raise ActionError(f"Unsupported macOS architecture for garnet release: {machine}")
        return f"garnet-{version}-{triple}.tar.gz", "garnet"
    if sys_name == "Windows":
        if machine in ("amd64", "x86_64", "arm64"):
            triple = "x86_64-pc-windows-msvc"
        else:
            raise ActionError(f"Unsupported Windows architecture for garnet release: {machine}")
        return f"garnet-{version}-{triple}.zip", "garnet.exe"
    raise ActionError(f"Unsupported operating system for garnet release: {sys_name}")


def _download_verified_https_bytes(url: str, *, max_bytes: int) -> bytes:
    """Download bytes over HTTPS with per-hop allowlisted host validation."""
    current_url = validate_release_url(url)
    opener = urllib.request.build_opener(_CaptureRedirectHandler())
    for _ in range(MAX_REDIRECT_HOPS + 1):
        req = urllib.request.Request(
            current_url,
            headers={"User-Agent": "garnet-diff-caps-action"},
            method="GET",
        )
        try:
            with opener.open(req, timeout=HTTP_TIMEOUT_SECONDS) as resp:
                data = resp.read(max_bytes + 1)
                if len(data) > max_bytes:
                    raise ActionError(f"Downloaded asset exceeded {max_bytes} byte limit")
                return data
        except urllib.error.HTTPError as exc:
            code = exc.code
            location = exc.headers.get("Location") if exc.headers else None
            exc.close()
            if code in (301, 302, 303, 307, 308):
                if not location:
                    raise ActionError(f"HTTP {code} redirect without Location header") from None
                next_url = urllib.parse.urljoin(current_url, location)
                current_url = validate_release_url(next_url)
                continue
            raise ActionError(f"Release download failed with HTTP {code}") from None
        except urllib.error.URLError as exc:
            raise ActionError(f"Release download failed: {exc.reason}") from exc
    raise ActionError(f"Exceeded {MAX_REDIRECT_HOPS} redirects while downloading release asset")


def _parse_sha256sums(text: str, asset_name: str) -> str:
    """Extract the expected lowercase SHA-256 hex digest for ``asset_name``."""
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            continue
        digest, name_part = parts
        candidate = name_part.lstrip("*").strip()
        basename = candidate.rsplit("/", 1)[-1]
        if (candidate == asset_name or basename == asset_name) and SHA256_RE.fullmatch(digest):
            return digest.lower()
    raise ActionError(f"Asset {asset_name!r} not found in SHA256SUMS")


def _write_bytes_no_follow(path: Path, data: bytes, *, mode: int) -> None:
    """Atomically create a new regular file via O_CREAT|O_EXCL|O_NOFOLLOW."""
    if path.is_symlink():
        raise ActionError(f"Refusing to write through symlink: {path}")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(str(path), flags, mode)
    except OSError as exc:
        raise ActionError(f"Refusing or unable to create file {path}: {exc}") from exc
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
    except Exception:
        try:
            path.unlink()
        except OSError:
            pass
        raise
    if os.name != "nt":
        os.chmod(path, mode)


class _BoundedReader:
    """File-like wrapper that fails closed once total bytes read exceed ``limit``."""

    def __init__(self, inner: Any, limit: int) -> None:
        self._inner = inner
        self._limit = limit
        self._read = 0

    def read(self, size: int = -1) -> bytes:
        remaining = self._limit - self._read
        if remaining < 0:
            raise ActionError("Decompressed archive exceeded size limit")
        to_read = remaining + 1 if size < 0 else min(size, remaining + 1)
        chunk = self._inner.read(to_read)
        self._read += len(chunk)
        if self._read > self._limit:
            raise ActionError("Decompressed archive exceeded size limit")
        return chunk


def _extract_garnet_binary(
    archive_bytes: bytes,
    asset_name: str,
    bin_name: str,
    dest_dir: Path,
    *,
    max_bytes: int = MAX_RELEASE_ARCHIVE_BYTES,
) -> Path:
    """Safely extract only the ``garnet`` binary from a verified archive."""
    if dest_dir.is_symlink():
        raise ActionError(f"Refusing symlinked extraction directory: {dest_dir}")
    dest_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    st = os.lstat(dest_dir)
    if not stat.S_ISDIR(st.st_mode):
        raise ActionError(f"Extraction destination is not a directory: {dest_dir}")
    if os.name != "nt" and st.st_uid != os.geteuid():
        raise ActionError(f"Refusing extraction directory not owned by current user: {dest_dir}")
    if os.name != "nt":
        os.chmod(dest_dir, 0o700)

    out_path = dest_dir / bin_name
    tmp_archive = dest_dir / f".download-{secrets.token_hex(8)}"
    stream_limit = max_bytes + MAX_ARCHIVE_HEADER_OVERHEAD_BYTES
    try:
        _write_bytes_no_follow(tmp_archive, archive_bytes, mode=0o600)
        if asset_name.endswith(".tar.gz"):
            try:
                with gzip.open(tmp_archive, mode="rb") as gz_stream:
                    bounded = _BoundedReader(gz_stream, stream_limit)
                    with tarfile.open(fileobj=bounded, mode="r|") as tf:  # type: ignore[arg-type]
                        seen = 0
                        for member in tf:
                            seen += 1
                            if seen > MAX_ARCHIVE_MEMBERS:
                                raise ActionError("Tar archive exceeded member count limit")
                            if not member.isfile():
                                continue
                            member_posix = PurePosixPath(member.name)
                            if member_posix.is_absolute() or ".." in member_posix.parts:
                                raise ActionError(
                                    f"Refusing unsafe tar member path: {member.name!r}"
                                )
                            if member.size > max_bytes:
                                raise ActionError("Extracted garnet binary exceeded size limit")
                            if member_posix.name == bin_name:
                                extracted = tf.extractfile(member)
                                if extracted is None:
                                    raise ActionError(f"Could not read {bin_name} from tarball")
                                with extracted:
                                    binary_bytes = extracted.read(max_bytes + 1)
                                if len(binary_bytes) > max_bytes:
                                    raise ActionError(
                                        "Extracted garnet binary exceeded size limit"
                                    )
                                _write_bytes_no_follow(out_path, binary_bytes, mode=0o700)
                                return out_path
            except (EOFError, OSError, tarfile.TarError) as exc:
                raise ActionError(f"Invalid or oversized tar.gz archive: {exc}") from None
        elif asset_name.endswith(".zip"):
            with zipfile.ZipFile(tmp_archive, mode="r") as zf:
                infos = zf.infolist()
                if len(infos) > MAX_ARCHIVE_MEMBERS:
                    raise ActionError("Zip archive exceeded member count limit")
                for info in infos:
                    if info.is_dir():
                        continue
                    # Reject symlinks stored inside zip archives.
                    unix_mode = (info.external_attr >> 16) & 0o170000
                    if unix_mode == stat.S_IFLNK:
                        raise ActionError(f"Refusing symlink inside zip archive: {info.filename!r}")
                    member_posix = PurePosixPath(info.filename)
                    if member_posix.is_absolute() or ".." in member_posix.parts:
                        raise ActionError(f"Refusing unsafe zip member path: {info.filename!r}")
                    if member_posix.name == bin_name:
                        with zf.open(info, "r") as stream:
                            binary_bytes = stream.read(max_bytes + 1)
                        if len(binary_bytes) > max_bytes:
                            raise ActionError("Extracted garnet binary exceeded size limit")
                        _write_bytes_no_follow(out_path, binary_bytes, mode=0o700)
                        return out_path
        else:
            raise ActionError(f"Unsupported archive format: {asset_name!r}")
    finally:
        if tmp_archive.exists() or tmp_archive.is_symlink():
            tmp_archive.unlink()
    raise ActionError(f"Executable {bin_name!r} not found inside {asset_name!r}")


def _garnet_version_matches(bin_path: str, version: str) -> bool:
    try:
        proc = subprocess.run(
            [bin_path, "--version"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    if proc.returncode != 0:
        return False
    out = proc.stdout.decode("utf-8", errors="replace")
    pattern = rf"(?<![A-Za-z0-9._-])garnet\s+{re.escape(version)}(?![A-Za-z0-9._-])"
    return re.search(pattern, out) is not None


def resolve_garnet_binary(
    garnet_bin: str,
    garnet_version: str,
    *,
    extract_root: Path | None = None,
) -> str:
    """Resolve an executable ``garnet`` binary from explicit path, PATH, or release."""
    explicit = garnet_bin.strip()
    if explicit:
        if "\x00" in explicit:
            raise ActionError("Refusing NUL byte in garnet-bin")
        candidate = Path(explicit)
        if not candidate.is_file():
            raise ActionError(f"Configured garnet-bin does not exist or is not a file: {explicit}")
        if os.name != "nt" and not os.access(candidate, os.X_OK):
            raise ActionError(f"Configured garnet-bin is not executable: {explicit}")
        return str(candidate)

    raw_ver = garnet_version.strip()
    if raw_ver:
        match = VERSION_RE.fullmatch(raw_ver)
        if match is None:
            raise ActionError(f"Invalid garnet-version format: {raw_ver!r}")
        version = match.group(1)
        on_path = shutil.which("garnet")
        if on_path and _garnet_version_matches(on_path, version):
            return on_path

        asset_name, bin_name = _detect_release_asset(version)
        base_url = f"https://github.com/{GARNET_RELEASE_REPO}/releases/download/v{version}"
        sums_bytes = _download_verified_https_bytes(
            f"{base_url}/SHA256SUMS", max_bytes=MAX_API_RESPONSE_BYTES
        )
        expected_hash = _parse_sha256sums(sums_bytes.decode("utf-8", errors="strict"), asset_name)
        archive_bytes = _download_verified_https_bytes(
            f"{base_url}/{asset_name}", max_bytes=MAX_RELEASE_ARCHIVE_BYTES
        )
        actual_hash = hashlib.sha256(archive_bytes).hexdigest().lower()
        if not hmac.compare_digest(actual_hash, expected_hash):
            raise ActionError(
                f"SHA-256 verification failed for {asset_name}: "
                f"expected {expected_hash}, got {actual_hash}"
            )
        parent_root = extract_root or Path(os.environ.get("RUNNER_TEMP") or tempfile.gettempdir())
        private_dir = Path(
            tempfile.mkdtemp(prefix=f"garnet-diff-caps-bin-{version}-", dir=str(parent_root))
        )
        extracted = _extract_garnet_binary(archive_bytes, asset_name, bin_name, private_dir)
        return str(extracted)

    on_path = shutil.which("garnet")
    if on_path:
        return on_path
    raise ActionError(
        "No garnet executable found on PATH. Pass garnet-bin, set garnet-version, "
        "or install garnet in an earlier step."
    )


def _str_list(payload: dict[str, Any], key: str) -> list[str]:
    val = payload.get(key)
    if not isinstance(val, list) or not all(isinstance(item, str) for item in val):
        raise ActionError(f"Malformed garnet diff-caps JSON field {key!r}")
    return list(val)


def _functions_expanded_list(payload: dict[str, Any]) -> list[dict[str, Any]]:
    val = payload.get("functions_caps_expanded")
    if not isinstance(val, list):
        raise ActionError("Malformed garnet diff-caps JSON field 'functions_caps_expanded'")
    out: list[dict[str, Any]] = []
    for entry in val:
        if (
            not isinstance(entry, dict)
            or not isinstance(entry.get("name"), str)
            or not isinstance(entry.get("gained"), list)
            or not all(isinstance(c, str) for c in entry["gained"])
        ):
            raise ActionError("Malformed entry in 'functions_caps_expanded'")
        out.append({"name": entry["name"], "gained": list(entry["gained"])})
    return out


def run_diff_caps_on_file(
    garnet_bin: str,
    item: ChangedGarnetFile,
    old_file: Path,
    new_file: Path,
) -> FileVerdict:
    """Run ``garnet diff-caps --machine`` on one base/head file pair and classify it."""
    if item.old_mode == "120000" or item.new_mode == "120000":
        return FileVerdict(
            path=item.path,
            old_path=item.old_path,
            change_type=item.change_type,
            verdict="error",
            error="Symlinked .garnet file is not supported (fail closed)",
        )
    if item.old_mode == "160000" or item.new_mode == "160000":
        return FileVerdict(
            path=item.path,
            old_path=item.old_path,
            change_type=item.change_type,
            verdict="error",
            error="Gitlink entry ending in .garnet is not supported (fail closed)",
        )

    try:
        proc = subprocess.run(
            [garnet_bin, "diff-caps", "--machine", str(old_file), str(new_file)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=DIFF_CAPS_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return FileVerdict(
            path=item.path,
            old_path=item.old_path,
            change_type=item.change_type,
            verdict="error",
            error=f"garnet diff-caps timed out after {DIFF_CAPS_TIMEOUT_SECONDS}s",
        )
    except OSError as exc:
        return FileVerdict(
            path=item.path,
            old_path=item.old_path,
            change_type=item.change_type,
            verdict="error",
            error=f"Failed to launch garnet diff-caps: {exc}",
        )

    stdout_text = proc.stdout.decode("utf-8", errors="replace").strip()
    stderr_text = proc.stderr.decode("utf-8", errors="replace").strip()
    if proc.returncode not in (0, 1):
        detail = stderr_text or f"garnet diff-caps exited with status {proc.returncode}"
        return FileVerdict(
            path=item.path,
            old_path=item.old_path,
            change_type=item.change_type,
            verdict="error",
            error=detail[:500],
        )

    try:
        payload = json.loads(stdout_text)
    except json.JSONDecodeError as exc:
        return FileVerdict(
            path=item.path,
            old_path=item.old_path,
            change_type=item.change_type,
            verdict="error",
            error=f"garnet diff-caps returned invalid JSON: {exc}",
        )

    if not isinstance(payload, dict) or payload.get("schema") != MACHINE_SCHEMA:
        return FileVerdict(
            path=item.path,
            old_path=item.old_path,
            change_type=item.change_type,
            verdict="error",
            error="Unexpected garnet diff-caps JSON schema",
        )

    authority_expanded = payload.get("authority_expanded")
    wildcard_introduced = payload.get("wildcard_introduced")
    exit_code = payload.get("exit_code")
    capability_band = payload.get("capability_band")
    skipped_count = payload.get("skipped_path_count")

    if (
        not isinstance(authority_expanded, bool)
        or not isinstance(wildcard_introduced, bool)
        or type(exit_code) is not int
        or not isinstance(capability_band, str)
    ):
        return FileVerdict(
            path=item.path,
            old_path=item.old_path,
            change_type=item.change_type,
            verdict="error",
            error="Malformed garnet diff-caps verdict fields",
        )
    if exit_code != proc.returncode or (proc.returncode == 1) != authority_expanded:
        return FileVerdict(
            path=item.path,
            old_path=item.old_path,
            change_type=item.change_type,
            verdict="error",
            error="Inconsistent garnet diff-caps exit code and authority_expanded flag",
        )
    if skipped_count is not None and (type(skipped_count) is not int or skipped_count != 0):
        return FileVerdict(
            path=item.path,
            old_path=item.old_path,
            change_type=item.change_type,
            verdict="error",
            error=f"garnet diff-caps walk was not total (skipped_path_count={skipped_count})",
        )

    try:
        aggregate_gained = _str_list(payload, "aggregate_gained")
        aggregate_removed = _str_list(payload, "aggregate_removed")
        functions_added = _str_list(payload, "functions_added")
        functions_removed = _str_list(payload, "functions_removed")
        functions_caps_expanded = _functions_expanded_list(payload)
    except ActionError as exc:
        return FileVerdict(
            path=item.path,
            old_path=item.old_path,
            change_type=item.change_type,
            verdict="error",
            error=str(exc),
        )

    if item.change_type == "removed":
        if authority_expanded:
            return FileVerdict(
                path=item.path,
                old_path=item.old_path,
                change_type=item.change_type,
                verdict="error",
                error="Removed file unexpectedly reported authority expansion",
            )
        verdict = "removed"
    elif authority_expanded:
        verdict = "widened"
    elif item.change_type == "added":
        verdict = "added"
    elif aggregate_removed:
        verdict = "narrowed"
    else:
        verdict = "unchanged"

    return FileVerdict(
        path=item.path,
        old_path=item.old_path,
        change_type=item.change_type,
        verdict=verdict,
        authority_expanded=authority_expanded,
        capability_band=capability_band,
        aggregate_gained=aggregate_gained,
        aggregate_removed=aggregate_removed,
        wildcard_introduced=wildcard_introduced,
        functions_added=functions_added,
        functions_removed=functions_removed,
        functions_caps_expanded=functions_caps_expanded,
    )


def aggregate_verdict(files: list[FileVerdict]) -> str:
    """Compute overall verdict from per-file verdicts using fail-closed precedence."""
    verdicts = {entry.verdict for entry in files}
    if "error" in verdicts:
        return "error"
    if "widened" in verdicts:
        return "widened"
    if not files:
        return "unchanged"
    if "narrowed" in verdicts:
        return "narrowed"
    if "added" in verdicts:
        return "added"
    if "removed" in verdicts:
        return "removed"
    return "unchanged"


def _md_escape(text: str) -> str:
    """Escape text for safe rendering inside a Markdown table cell."""
    cleaned = text.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    cleaned = cleaned.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    cleaned = cleaned.replace("|", "\\|")
    return cleaned


def _md_code_span(text: str) -> str:
    """Wrap text in a CommonMark-safe inline code span that cannot be broken by backticks."""
    cleaned = text.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    cleaned = cleaned.replace("|", "\\|")
    max_run = 0
    cur_run = 0
    for ch in cleaned:
        if ch == "`":
            cur_run += 1
            if cur_run > max_run:
                max_run = cur_run
        else:
            cur_run = 0
    fence = "`" * (max_run + 1)
    if cleaned.startswith("`") or cleaned.endswith("`") or cleaned.startswith(" ") or cleaned.endswith(" "):
        return f"{fence} {cleaned} {fence}"
    return f"{fence}{cleaned}{fence}"


def _format_caps_cell(caps: list[str]) -> str:
    if not caps:
        return "—"
    return ", ".join(_md_code_span(cap) for cap in caps)


def render_markdown_summary(report: dict[str, Any]) -> str:
    """Render a crisp, injection-safe Markdown summary for step summary and PR comments."""
    verdict = str(report["verdict"])
    files_checked = int(report["files_checked"])
    widened_count = int(report["widened_count"])
    error_count = int(report["error_count"])
    base_short = str(report["base_commit"])[:12]
    head_short = str(report["head_commit"])[:12]

    badges = {
        "unchanged": "PASS (unchanged)",
        "narrowed": "PASS (narrowed)",
        "added": "PASS (added, no new capabilities)",
        "removed": "PASS (removed)",
        "widened": "REVIEW REQUIRED (capabilities widened)",
        "error": "ERROR (fail closed)",
    }
    status_label = badges.get(verdict, _md_escape(verdict))

    lines: list[str] = [
        COMMENT_MARKER,
        f"## Garnet Capability Diff — {status_label}",
        "",
        f"- **Range:** {_md_code_span(f'{base_short}..{head_short}')}",
        f"- **Verdict:** {_md_code_span(verdict)}",
        f"- **Files checked:** `{files_checked}` | **Widened:** `{widened_count}` | **Errors:** `{error_count}`",
        "",
    ]

    files: list[dict[str, Any]] = report["files"]
    if not files:
        lines.append("No changed `.garnet` files in this range.")
    else:
        lines.extend(
            [
                "| File | Change | Verdict | Gained | Removed | Wildcard | Notes |",
                "| --- | --- | --- | --- | --- | --- | --- |",
            ]
        )
        for item in files:
            raw_path = str(item["path"])
            old_path = item.get("old_path")
            if item.get("change_type") == "renamed" and old_path and old_path != raw_path:
                path_cell = f"{_md_code_span(str(old_path))} → {_md_code_span(raw_path)}"
            else:
                path_cell = _md_code_span(raw_path)
            change_cell = _md_code_span(str(item["change_type"]))
            verdict_cell = _md_code_span(str(item["verdict"]))
            gained_cell = _format_caps_cell(item.get("aggregate_gained", []))
            removed_cell = _format_caps_cell(item.get("aggregate_removed", []))
            wildcard_cell = "`@caps(*)`" if item.get("wildcard_introduced") else "no"
            notes_parts: list[str] = []
            if item.get("error"):
                notes_parts.append(_md_escape(str(item["error"])))
            for fn_entry in item.get("functions_caps_expanded", []):
                fn_name = _md_code_span(str(fn_entry["name"]))
                fn_caps = _md_code_span(", ".join(str(c) for c in fn_entry["gained"]))
                notes_parts.append(f"{fn_name} gained {fn_caps}")
            notes_cell = "; ".join(notes_parts) if notes_parts else "—"
            lines.append(
                f"| {path_cell} | {change_cell} | {verdict_cell} | "
                f"{gained_cell} | {removed_cell} | {wildcard_cell} | {notes_cell} |"
            )

    lines.extend(
        [
            "",
            f"> Scope: {DEFAULT_SCOPE}.",
            "",
        ]
    )
    return "\n".join(lines)


def _open_no_follow(path: Path, *, append: bool) -> Any:
    """Open a file for writing/appending while refusing symlinks via O_NOFOLLOW."""
    if path.is_symlink():
        raise ActionError(f"Refusing to write through symlink: {path}")
    flags = os.O_WRONLY | os.O_CREAT | (os.O_APPEND if append else os.O_TRUNC)
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(str(path), flags | nofollow, 0o644)
    except OSError as exc:
        raise ActionError(f"Refusing or unable to open output file {path}: {exc}") from exc
    return os.fdopen(fd, "a" if append else "w", encoding="utf-8", newline="\n")


def write_github_output(output_path: Path, values: dict[str, str]) -> None:
    """Append key/value outputs to ``$GITHUB_OUTPUT`` with random heredoc delimiters."""
    chunks: list[str] = []
    for key, raw_val in values.items():
        if not OUTPUT_KEY_RE.fullmatch(key):
            raise ActionError(f"Invalid GITHUB_OUTPUT key: {key!r}")
        value = str(raw_val)
        while True:
            delimiter = f"GARNET_EOF_{secrets.token_hex(16)}"
            if delimiter not in value:
                break
        chunks.append(f"{key}<<{delimiter}\n{value}\n{delimiter}\n")
    with _open_no_follow(output_path, append=True) as handle:
        handle.write("".join(chunks))


def write_github_step_summary(summary_path: Path, markdown: str) -> None:
    """Append Markdown summary to ``$GITHUB_STEP_SUMMARY``."""
    with _open_no_follow(summary_path, append=True) as handle:
        handle.write(markdown)
        if not markdown.endswith("\n"):
            handle.write("\n")


def _github_api_json(
    url: str,
    *,
    method: str,
    token: str,
    payload: dict[str, Any] | None = None,
    opener: urllib.request.OpenerDirector | None = None,
) -> Any:
    """Perform an authenticated GitHub REST API call with strict host/scheme checks."""
    validated_url = validate_github_api_url(url)
    if not token or any(ch in token for ch in ("\r", "\n", "\x00")):
        raise ActionError("Invalid GitHub token format")
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "garnet-diff-caps-action",
    }
    body_bytes: bytes | None = None
    if payload is not None:
        headers["Content-Type"] = "application/json; charset=utf-8"
        body_bytes = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

    req = urllib.request.Request(validated_url, data=body_bytes, headers=headers, method=method)
    active_opener = opener or urllib.request.build_opener(_NoRedirectHandler())
    try:
        with active_opener.open(req, timeout=HTTP_TIMEOUT_SECONDS) as resp:
            raw = resp.read(MAX_API_RESPONSE_BYTES + 1)
            if len(raw) > MAX_API_RESPONSE_BYTES:
                raise ActionError("GitHub API response exceeded size limit")
            return json.loads(raw.decode("utf-8", errors="strict"))
    except urllib.error.HTTPError as exc:
        code = exc.code
        exc.close()
        raise ActionError(f"GitHub API {method} failed with HTTP {code}") from None
    except urllib.error.URLError as exc:
        raise ActionError(f"GitHub API {method} network error: {exc.reason}") from None
    except json.JSONDecodeError as exc:
        raise ActionError(f"GitHub API {method} returned malformed JSON: {exc}") from None


def upsert_pr_comment(
    *,
    api_base: str,
    repository: str,
    pr_number: int,
    token: str,
    body: str,
    allowed_authors: frozenset[str] = DEFAULT_COMMENT_AUTHORS,
    opener: urllib.request.OpenerDirector | None = None,
) -> dict[str, Any]:
    """Create or update one idempotent PR comment identified by ``COMMENT_MARKER``."""
    base = validate_github_api_url(api_base, require_origin=True).rstrip("/")
    if not GITHUB_REPOSITORY_RE.fullmatch(repository):
        raise ActionError(f"Invalid GitHub repository slug: {repository!r}")
    if type(pr_number) is not int or pr_number <= 0:
        raise ActionError(f"Invalid pull request number: {pr_number!r}")

    existing_id: int | None = None
    for page in range(1, MAX_COMMENT_PAGES + 1):
        list_url = (
            f"{base}/repos/{repository}/issues/{pr_number}/comments"
            f"?per_page=100&page={page}"
        )
        comments = _github_api_json(list_url, method="GET", token=token, opener=opener)
        if not isinstance(comments, list):
            raise ActionError("Unexpected GitHub API comments list response")
        for comment in comments:
            if not isinstance(comment, dict):
                continue
            comment_body = comment.get("body")
            comment_id = comment.get("id")
            comment_user = comment.get("user")
            author_login = comment_user.get("login") if isinstance(comment_user, dict) else None
            if (
                isinstance(comment_body, str)
                and comment_body.lstrip().startswith(COMMENT_MARKER)
                and isinstance(author_login, str)
                and author_login in allowed_authors
                and type(comment_id) is int
                and comment_id > 0
            ):
                existing_id = comment_id
                break
        if existing_id is not None or len(comments) < 100:
            break

    if existing_id is not None:
        patch_url = f"{base}/repos/{repository}/issues/comments/{existing_id}"
        result = _github_api_json(
            patch_url,
            method="PATCH",
            token=token,
            payload={"body": body},
            opener=opener,
        )
        if not isinstance(result, dict):
            raise ActionError("Unexpected GitHub API PATCH comment response")
        return {"action": "updated", "comment_id": existing_id, "url": result.get("html_url")}

    post_url = f"{base}/repos/{repository}/issues/{pr_number}/comments"
    result = _github_api_json(
        post_url,
        method="POST",
        token=token,
        payload={"body": body},
        opener=opener,
    )
    if not isinstance(result, dict):
        raise ActionError("Unexpected GitHub API POST comment response")
    created_id = result.get("id")
    return {"action": "created", "comment_id": created_id, "url": result.get("html_url")}


def _read_event_payload(env: dict[str, str]) -> dict[str, Any]:
    event_path = env.get("GITHUB_EVENT_PATH", "").strip()
    if not event_path:
        return {}
    path = Path(event_path)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _detect_pr_number(env: dict[str, str], event: dict[str, Any]) -> int | None:
    pr = event.get("pull_request")
    if isinstance(pr, dict) and type(pr.get("number")) is int and pr["number"] > 0:
        return pr["number"]
    issue = event.get("issue")
    if (
        isinstance(issue, dict)
        and isinstance(issue.get("pull_request"), dict)
        and type(issue.get("number")) is int
        and issue["number"] > 0
    ):
        return issue["number"]
    ref = env.get("GITHUB_REF", "").strip()
    match = PR_REF_RE.fullmatch(ref)
    if match:
        return int(match.group(1))
    return None


def _default_base_ref(env: dict[str, str], event: dict[str, Any]) -> str:
    pr = event.get("pull_request")
    if isinstance(pr, dict):
        base = pr.get("base")
        if isinstance(base, dict) and isinstance(base.get("sha"), str) and base["sha"].strip():
            return base["sha"].strip()
    base_branch = env.get("GITHUB_BASE_REF", "").strip()
    if base_branch:
        return f"origin/{base_branch}"
    return "HEAD~1"


def load_config_from_env(
    env: dict[str, str] | None = None,
    *,
    repo_root: Path | None = None,
    report_path: Path | None = None,
) -> ActionConfig:
    """Build validated :class:`ActionConfig` from GitHub Actions ``INPUT_*`` env vars."""
    source = dict(os.environ if env is None else env)
    event = _read_event_payload(source)
    root = repo_root or Path(source.get("GITHUB_WORKSPACE") or os.getcwd()).resolve()

    raw_base = source.get("INPUT_BASE_REF", "").strip()
    base_ref = validate_git_ref(
        raw_base if raw_base else _default_base_ref(source, event),
        label="base-ref",
    )
    raw_head = source.get("INPUT_HEAD_REF", "").strip()
    head_ref = validate_git_ref(raw_head if raw_head else "HEAD", label="head-ref")

    path_filters = parse_path_filters(source.get("INPUT_PATHS", ""))
    fail_on_widen = parse_bool_input(
        source.get("INPUT_FAIL_ON_WIDEN"), name="fail-on-widen", default=True
    )
    comment_pr = parse_bool_input(
        source.get("INPUT_COMMENT_PR"), name="comment-pr", default=False
    )

    garnet_bin = source.get("INPUT_GARNET_BIN", "").strip()
    garnet_version = source.get("INPUT_GARNET_VERSION", "").strip()
    # Read token ONLY from explicit INPUT_GITHUB_TOKEN, never ambient tokens.
    github_token = source.get("INPUT_GITHUB_TOKEN", "").strip()

    raw_output = source.get("GITHUB_OUTPUT", "").strip()
    github_output = Path(raw_output) if raw_output else None
    raw_summary = source.get("GITHUB_STEP_SUMMARY", "").strip()
    github_step_summary = Path(raw_summary) if raw_summary else None

    if report_path is not None:
        resolved_report = report_path
    else:
        raw_temp = source.get("RUNNER_TEMP", "").strip()
        base_temp = Path(raw_temp) if raw_temp and Path(raw_temp).is_dir() else Path(tempfile.gettempdir())
        resolved_report = base_temp / "garnet-diff-caps-report.json"

    api_base = source.get("GITHUB_API_URL", "").strip() or GITHUB_API_ORIGIN
    return ActionConfig(
        repo_root=root,
        base_ref=base_ref,
        head_ref=head_ref,
        path_filters=path_filters,
        fail_on_widen=fail_on_widen,
        comment_pr=comment_pr,
        garnet_bin=garnet_bin,
        garnet_version=garnet_version,
        github_token=github_token,
        github_output=github_output,
        github_step_summary=github_step_summary,
        report_path=resolved_report,
        github_repository=source.get("GITHUB_REPOSITORY", "").strip(),
        pr_number=_detect_pr_number(source, event),
        github_api_base=api_base,
    )


def execute_action(
    config: ActionConfig,
    *,
    http_opener: urllib.request.OpenerDirector | None = None,
) -> tuple[int, dict[str, Any]]:
    """Run the full diff-caps action workflow and return ``(exit_code, report)``."""
    base_oid = resolve_commit(config.repo_root, config.base_ref, label="base-ref")
    head_oid = resolve_commit(config.repo_root, config.head_ref, label="head-ref")
    changed = list_changed_garnet_files(
        config.repo_root, base_oid, head_oid, config.path_filters
    )

    verdicts: list[FileVerdict] = []
    manifest_cache: dict[tuple[str, str], bytes | None] = {}
    with tempfile.TemporaryDirectory(prefix="garnet-diff-caps-") as tmp_dir:
        tmp_root = Path(tmp_dir)
        garnet_bin: str | None = None
        if changed:
            garnet_bin = resolve_garnet_binary(
                config.garnet_bin,
                config.garnet_version,
                extract_root=tmp_root,
            )
        base_dir = tmp_root / "base"
        head_dir = tmp_root / "head"
        base_dir.mkdir()
        head_dir.mkdir()
        empty_file = tmp_root / "empty.garnet"
        empty_file.write_bytes(b"")

        for item in changed:
            if garnet_bin is None:
                raise ActionError("garnet executable was not resolved")
            if item.old_mode in ("120000", "160000") or item.new_mode in ("120000", "160000"):
                verdicts.append(
                    run_diff_caps_on_file(garnet_bin, item, empty_file, empty_file)
                )
                continue

            if item.change_type == "added":
                old_file = empty_file
                new_file = _materialize_blob(
                    config.repo_root, head_oid, item.new_oid, item.path, head_dir, manifest_cache
                )
            elif item.change_type == "removed":
                old_file = _materialize_blob(
                    config.repo_root, base_oid, item.old_oid, item.path, base_dir, manifest_cache
                )
                new_file = empty_file
            else:
                old_rel = item.old_path or item.path
                old_file = _materialize_blob(
                    config.repo_root, base_oid, item.old_oid, old_rel, base_dir, manifest_cache
                )
                new_file = _materialize_blob(
                    config.repo_root, head_oid, item.new_oid, item.path, head_dir, manifest_cache
                )

            verdicts.append(run_diff_caps_on_file(garnet_bin, item, old_file, new_file))

    overall = aggregate_verdict(verdicts)
    widened_count = sum(1 for item in verdicts if item.verdict == "widened")
    error_count = sum(1 for item in verdicts if item.verdict == "error")

    report: dict[str, Any] = {
        "schema": REPORT_SCHEMA,
        "base_ref": config.base_ref,
        "head_ref": config.head_ref,
        "base_commit": base_oid,
        "head_commit": head_oid,
        "verdict": overall,
        "files_checked": len(verdicts),
        "widened_count": widened_count,
        "error_count": error_count,
        "fail_on_widen": config.fail_on_widen,
        "scope": DEFAULT_SCOPE,
        "files": [asdict(item) for item in verdicts],
        "pr_comment": None,
    }

    summary_md = render_markdown_summary(report)

    comment_error: str | None = None
    if config.comment_pr:
        if config.github_token and config.github_repository and config.pr_number is not None:
            try:
                report["pr_comment"] = upsert_pr_comment(
                    api_base=config.github_api_base,
                    repository=config.github_repository,
                    pr_number=config.pr_number,
                    token=config.github_token,
                    body=summary_md,
                    opener=http_opener,
                )
            except ActionError as exc:
                comment_error = str(exc)
                report["pr_comment"] = {"action": "error", "error": comment_error}
        else:
            report["pr_comment"] = {
                "action": "skipped",
                "reason": "missing pull request context or explicit github-token input",
            }
            print(
                "garnet-diff-caps-action: skipping PR comment "
                "(requires pull request context and explicit github-token input)",
                file=sys.stderr,
            )

    config.report_path.parent.mkdir(parents=True, exist_ok=True)
    with _open_no_follow(config.report_path, append=False) as handle:
        handle.write(json.dumps(report, indent=2, sort_keys=False, ensure_ascii=False) + "\n")

    if config.github_step_summary is not None:
        write_github_step_summary(config.github_step_summary, summary_md)

    if config.github_output is not None:
        write_github_output(
            config.github_output,
            {
                "verdict": overall,
                "widened-count": str(widened_count),
                "files-checked": str(len(verdicts)),
                "report-json": str(config.report_path.resolve()),
            },
        )

    if comment_error is not None:
        print(f"garnet-diff-caps-action: error: {comment_error}", file=sys.stderr)
        return 2, report
    if overall == "error":
        return 2, report
    if overall == "widened" and config.fail_on_widen:
        return 1, report
    return 0, report


def main() -> int:
    """CLI entry point invoked by ``actions/diff-caps/action.yml``."""
    try:
        config = load_config_from_env()
        exit_code, report = execute_action(config)
    except ActionError as exc:
        print(f"garnet-diff-caps-action: error: {exc}", file=sys.stderr)
        return 2
    print(
        f"garnet-diff-caps-action: verdict={report['verdict']} "
        f"files_checked={report['files_checked']} "
        f"widened_count={report['widened_count']}"
    )
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
