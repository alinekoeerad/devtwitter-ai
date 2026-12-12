"""Security guards: SSRF redirect-hop validation and safe archive extraction."""

import io
import ipaddress
import socket
import tarfile
import zipfile
from pathlib import PurePosixPath
from urllib.parse import urljoin, urlparse

import httpx

MAX_ARCHIVE_FILES = 200
MAX_ARCHIVE_UNCOMPRESSED_BYTES = 10 * 1024 * 1024  # 10 MB

_CGNAT_NETWORK = ipaddress.ip_network("100.64.0.0/10")
_BLOCKED_HOSTNAMES = {"localhost", "metadata.google.internal", "metadata.goog"}


class UnsafeURLError(ValueError):
    """Raised when a URL or redirect target violates SSRF policy."""


class PathTraversalError(ValueError):
    """Raised when an archive member contains path traversal segments."""


class ArchiveSafetyError(ValueError):
    """Raised when an archive exceeds file count or uncompressed size limits."""


def _is_ip_blocked(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    ):
        return True
    if isinstance(ip_obj, ipaddress.IPv4Address) and ip_obj in _CGNAT_NETWORK:
        return True
    return False


def validate_url_safe(url: str) -> str:
    """Validate that url uses http/https and does not resolve to private/loopback/metadata IPs."""
    parsed = urlparse(url)
    scheme = (parsed.scheme or "").lower()
    if scheme not in {"http", "https"}:
        raise UnsafeURLError(f"Disallowed URL scheme: {scheme!r}")

    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        raise UnsafeURLError("URL missing hostname")
    if hostname in _BLOCKED_HOSTNAMES or hostname.endswith(".local") or hostname.endswith(".internal"):
        raise UnsafeURLError(f"Blocked internal hostname: {hostname}")

    # Direct IP literal check
    try:
        ip_literal = ipaddress.ip_address(hostname)
    except ValueError:
        ip_literal = None

    if ip_literal is not None:
        if _is_ip_blocked(ip_literal):
            raise UnsafeURLError(f"Blocked IP address: {ip_literal}")
        return url

    # DNS resolution check
    try:
        addr_infos = socket.getaddrinfo(hostname, parsed.port or (443 if scheme == "https" else 80))
    except socket.gaierror as exc:
        raise UnsafeURLError(f"DNS resolution failed for {hostname}: {exc}") from exc

    if not addr_infos:
        raise UnsafeURLError(f"No DNS records for {hostname}")

    for info in addr_infos:
        ip_str = info[4][0].split("%")[0]
        ip_obj = ipaddress.ip_address(ip_str)
        if _is_ip_blocked(ip_obj):
            raise UnsafeURLError(f"Hostname {hostname} resolved to blocked IP {ip_obj}")

    return url


async def safe_async_get(
    client: httpx.AsyncClient,
    url: str,
    *,
    max_redirects: int = 5,
    timeout: float = 15.0,
    headers: dict[str, str] | None = None,
    max_bytes: int | None = None,
) -> httpx.Response:
    """Perform an HTTP GET with follow_redirects=False and per-hop SSRF validation."""
    current_url = validate_url_safe(url)
    for _ in range(max_redirects + 1):
        resp = await client.get(
            current_url,
            follow_redirects=False,
            timeout=timeout,
            headers=headers,
        )
        if resp.status_code in {301, 302, 303, 307, 308}:
            location = resp.headers.get("location")
            if not location:
                raise UnsafeURLError("Redirect response missing Location header")
            next_url = urljoin(current_url, location)
            current_url = validate_url_safe(next_url)
            continue

        if max_bytes is not None and len(resp.content) > max_bytes:
            raise ValueError(f"Response exceeded max_bytes ({len(resp.content)} > {max_bytes})")
        return resp

    raise UnsafeURLError(f"Too many redirects (>{max_redirects}) for {url}")


def _validate_member_path(member_name: str) -> None:
    norm = member_name.replace("\\", "/")
    if norm.startswith("/") or (len(norm) >= 2 and norm[1] == ":"):
        raise PathTraversalError(f"Absolute path in archive: {member_name}")
    parts = PurePosixPath(norm).parts
    if ".." in parts:
        raise PathTraversalError(f"Path traversal in archive: {member_name}")


def _is_interesting_text_file(name: str) -> bool:
    lower = name.lower()
    base = PurePosixPath(lower).name
    if base.startswith("readme"):
        return True
    return lower.endswith(
        (".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".py", ".ts", ".js", "dockerfile")
    )


def safe_extract_archive_summary(data: bytes, filename: str) -> str:
    """Safely inspect a .zip or .tar.gz archive without path traversal or zip bombs."""
    lower = filename.lower()
    tree: list[str] = []
    excerpts: list[str] = []
    total_uncompressed = 0

    if lower.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            infos = zf.infolist()
            if len(infos) > MAX_ARCHIVE_FILES:
                raise ArchiveSafetyError(f"Archive has too many files ({len(infos)} > {MAX_ARCHIVE_FILES})")
            for info in infos:
                _validate_member_path(info.filename)
                if info.is_dir():
                    continue
                total_uncompressed += info.file_size
                if total_uncompressed > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
                    raise ArchiveSafetyError("Archive exceeds 10MB uncompressed limit (zip bomb guard)")
                tree.append(info.filename)
                if _is_interesting_text_file(info.filename) and info.file_size <= 200_000 and len(excerpts) < 5:
                    raw = zf.read(info.filename)
                    if len(raw) > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
                        raise ArchiveSafetyError("Archive member exceeded uncompressed limit")
                    text = raw.decode("utf-8", errors="replace")[:3000]
                    excerpts.append(f"### {info.filename}\n{text}")
    elif lower.endswith((".tar.gz", ".tgz")):
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tf:
            members = tf.getmembers()
            if len(members) > MAX_ARCHIVE_FILES:
                raise ArchiveSafetyError(f"Archive has too many files ({len(members)} > {MAX_ARCHIVE_FILES})")
            for member in members:
                _validate_member_path(member.name)
                if not member.isfile():
                    continue
                total_uncompressed += member.size
                if total_uncompressed > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
                    raise ArchiveSafetyError("Archive exceeds 10MB uncompressed limit")
                tree.append(member.name)
                if _is_interesting_text_file(member.name) and member.size <= 200_000 and len(excerpts) < 5:
                    fobj = tf.extractfile(member)
                    if fobj is not None:
                        text = fobj.read(3000).decode("utf-8", errors="replace")
                        excerpts.append(f"### {member.name}\n{text}")
    else:
        return f"Unsupported archive format: {filename}"

    tree_block = "\n".join(f"- {path}" for path in tree[:60])
    excerpts_block = "\n\n".join(excerpts)
    return f"Archive `{filename}` ({len(tree)} files):\n{tree_block}\n\n{excerpts_block}".strip()
