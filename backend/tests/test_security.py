"""Unit tests for SSRF redirect-hop guard and safe archive extraction."""

import io
import socket
import zipfile

import httpx
import pytest

from app.utils.security import (
    ArchiveSafetyError,
    PathTraversalError,
    UnsafeURLError,
    safe_async_get,
    safe_extract_archive_summary,
    validate_url_safe,
)


@pytest.mark.parametrize(
    "bad_url",
    [
        "file:///etc/passwd",
        "ftp://example.com/file",
        "gopher://127.0.0.1:6379",
        "http://127.0.0.1:8000/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/secret",
        "http://192.168.1.10/router",
        "http://metadata.google.internal/computeMetadata/v1/",
    ],
)
def test_validate_url_safe_blocks_private_and_non_http(bad_url: str) -> None:
    with pytest.raises(UnsafeURLError):
        validate_url_safe(bad_url)


def test_validate_url_safe_allows_public_ip(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    assert validate_url_safe("https://example.com/article") == "https://example.com/article"


@pytest.mark.asyncio
async def test_safe_async_get_blocks_ssrf_redirect_hop(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_getaddrinfo(host, port, *args, **kwargs):
        if host == "public.example":
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
        raise AssertionError(f"Unexpected DNS lookup for {host}")

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)

    requested_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested_urls.append(str(request.url))
        return httpx.Response(
            status_code=302,
            headers={"location": "http://169.254.169.254/latest/meta-data/"},
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        with pytest.raises(UnsafeURLError):
            await safe_async_get(client, "https://public.example/start")

    assert requested_urls == ["https://public.example/start"]


def test_archive_rejects_path_traversal() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("../../evil.txt", "pwned")
    with pytest.raises(PathTraversalError):
        safe_extract_archive_summary(buf.getvalue(), "evil.zip")


def test_archive_rejects_too_many_files() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for i in range(205):
            zf.writestr(f"file_{i}.txt", "ok")
    with pytest.raises(ArchiveSafetyError):
        safe_extract_archive_summary(buf.getvalue(), "many.zip")


def test_archive_extracts_valid_readme() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("project/README.md", "# Demo Project\nFastAPI + Qdrant")
        zf.writestr("project/app.py", "print('hello')")
    summary = safe_extract_archive_summary(buf.getvalue(), "demo.zip")
    assert "project/README.md" in summary
    assert "Demo Project" in summary
