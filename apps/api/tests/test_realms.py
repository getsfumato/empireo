from __future__ import annotations

from empireo_api.registries.realms import (
    normalize_hostport,
    realm_may_receive_credentials,
    same_registry_endpoint,
)


def test_public_suffix_siblings_are_not_trusted():
    assert not realm_may_receive_credentials("harbor.attacker.co.uk", "https://collector.co.uk/token")
    assert not realm_may_receive_credentials("team.github.io", "https://other.github.io/token")
    assert not realm_may_receive_credentials("app.herokuapp.com", "https://evil.herokuapp.com/token")
    assert not realm_may_receive_credentials("site.pages.dev", "https://other.pages.dev/token")
    assert realm_may_receive_credentials("harbor.attacker.co.uk", "https://harbor.attacker.co.uk/token")


def test_documented_auth_hosts_and_explicit_ports():
    assert realm_may_receive_credentials("docker.io", "https://auth.docker.io/token")
    assert realm_may_receive_credentials("ghcr.io", "https://ghcr.io/token")
    assert realm_may_receive_credentials("harbor.example:5000", "https://harbor.example:5000/service/token")
    assert not realm_may_receive_credentials("harbor.example:5000", "https://harbor.example/service/token")
    assert normalize_hostport("harbor.example", 443) == "harbor.example"
    assert same_registry_endpoint("harbor.example:5000", "https://harbor.example:5000/v2/acme/brain/blobs/uploads/1")
    assert not same_registry_endpoint("harbor.example:5000", "https://collector.example/steal")
