from __future__ import annotations

import pytest
from empireo_api.registries.ssrf import (
    SsrfRejected,
    assert_safe_host,
    assert_safe_url,
    parse_https_url,
    parse_registry_host,
)
from empireo_api.settings import settings


async def _answers(mapping: dict[str, list[str]]):
    async def resolve(host: str, port: int) -> list[str]:
        if host not in mapping:
            raise SsrfRejected("unreachable", f"{host} did not resolve")
        return mapping[host]

    return resolve


def test_registry_host_rejects_literals_userinfo_query_and_http_shapes():
    for host in (
        "127.0.0.1",
        "10.0.0.1",
        "[::1]",
        "https://ghcr.io",
        "ghcr.io/path",
        "user@ghcr.io",
        "ghcr.io?x=1",
        "ghcr.io#frag",
    ):
        with pytest.raises(SsrfRejected):
            parse_registry_host(host)


def test_trailing_dot_does_not_bypass_the_hosted_registry(monkeypatch):
    monkeypatch.setattr(settings, "registry_host", "ghcr.io")
    with pytest.raises(SsrfRejected) as caught:
        parse_https_url("https://ghcr.io/v2/", allow_query=True)
    assert caught.value.code == "hosted_host"
    with pytest.raises(SsrfRejected) as dotted:
        parse_https_url("https://ghcr.io./v2/", allow_query=True)
    assert dotted.value.code == "hosted_host"
    with pytest.raises(SsrfRejected) as mixed:
        parse_https_url("https://GHCR.IO./v2/", allow_query=True)
    assert mixed.value.code == "hosted_host"


def test_empireo_registry_host_is_rejected(monkeypatch):
    monkeypatch.setattr(settings, "registry_host", "localhost:5050")
    with pytest.raises(SsrfRejected) as caught:
        parse_registry_host("localhost")
    assert caught.value.code == "hosted_host"
    with pytest.raises(SsrfRejected):
        parse_registry_host("localhost:5050")


@pytest.mark.parametrize(
    "ip",
    [
        "127.0.0.1",
        "10.1.2.3",
        "192.168.0.9",
        "172.16.5.5",
        "169.254.169.254",
        "100.64.0.1",
        "0.0.0.0",
        "224.0.0.1",
        "::1",
        "fe80::1",
        "fc00::1",
        "fec0::1",
    ],
)
async def test_dns_answers_in_blocked_ranges_are_rejected(ip):
    resolver = await _answers({"registry.example": [ip]})
    with pytest.raises(SsrfRejected) as caught:
        await assert_safe_host("registry.example", resolver=resolver)
    assert caught.value.code == "ssrf_rejected"


async def test_public_dns_answer_is_accepted():
    resolver = await _answers({"harbor.acme.test": ["1.1.1.1"]})
    host, port, addresses = await assert_safe_host("harbor.acme.test", resolver=resolver)
    assert host == "harbor.acme.test" and port == 443 and addresses == ["1.1.1.1"]


async def test_realm_url_must_be_https_and_public():
    resolver = await _answers({"auth.example": ["8.8.8.8"], "evil.example": ["127.0.0.1"]})
    await assert_safe_url("https://auth.example/token?service=x", resolver=resolver)
    with pytest.raises(SsrfRejected):
        await assert_safe_url("http://auth.example/token", resolver=resolver)
    with pytest.raises(SsrfRejected):
        await assert_safe_url("https://evil.example/token", resolver=resolver)
    with pytest.raises(SsrfRejected):
        await assert_safe_url("https://127.0.0.1/token", resolver=resolver)
    with pytest.raises(SsrfRejected):
        await assert_safe_url("https://user:pass@auth.example/token", resolver=resolver)


async def test_rebinding_second_answer_private_is_rejected():
    resolver = await _answers({"flaky.example": ["1.1.1.1", "10.0.0.8"]})
    with pytest.raises(SsrfRejected):
        await assert_safe_host("flaky.example", resolver=resolver)
