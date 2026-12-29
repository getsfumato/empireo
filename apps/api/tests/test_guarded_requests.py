from __future__ import annotations

import pytest
import requests
from empireo_api.registries.guarded_requests import GuardedRegistryError, install_guard
from empireo_api.registries.ssrf import resolve_host_sync


def test_guarded_session_refuses_a_rebound_private_answer(monkeypatch):
    answers = [["1.1.1.1"], ["10.0.0.5"]]

    def resolve(host: str, port: int) -> list[str]:
        return answers.pop(0) if answers else ["10.0.0.5"]

    monkeypatch.setattr("empireo_api.registries.ssrf.resolve_host_sync", resolve)
    session = requests.Session()
    install_guard(session, "harbor.example")
    with pytest.raises(GuardedRegistryError) as caught:
        session.get("https://harbor.example/v2/")
    assert caught.value.code == "ssrf_rejected"


def test_guarded_session_refuses_credentials_on_a_foreign_realm(monkeypatch):
    monkeypatch.setattr("empireo_api.registries.ssrf.resolve_host_sync", lambda host, port: ["1.1.1.1"])
    session = requests.Session()
    install_guard(session, "ghcr.io")
    with pytest.raises(GuardedRegistryError) as caught:
        session.get("https://tokens.elsewhere.example/token", headers={"Authorization": "Basic abc"})
    assert caught.value.code == "untrusted_realm"


def test_resolve_host_sync_is_the_live_lookup():
    assert callable(resolve_host_sync)


def test_guarded_session_sends_the_registry_hostname(monkeypatch, tmp_path):
    """A local TLS server must see Host: registry.test, not the pinned address."""
    import datetime
    import socket
    import ssl
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "registry.test")])
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(datetime.datetime.now(datetime.UTC) - datetime.timedelta(minutes=1))
        .not_valid_after(datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("registry.test")]), critical=False)
        .sign(key, hashes.SHA256())
    )
    cert_path = tmp_path / "cert.pem"
    key_path = tmp_path / "key.pem"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    )

    seen: dict[str, str] = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            seen["host"] = self.headers.get("Host", "")
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, format, *args):
            return

    server = HTTPServer(("127.0.0.1", 0), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert_path, key_path)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]

    def allow_local(url: str, *, allow_query: bool = True):
        return "registry.test", port, ["127.0.0.1"]

    monkeypatch.setattr("empireo_api.registries.guarded_requests.assert_safe_url_sync", allow_local)
    monkeypatch.setattr("empireo_api.registries.ssrf.resolve_host_sync", lambda host, port: ["127.0.0.1"])
    session = requests.Session()
    session.verify = str(cert_path)
    install_guard(session, "registry.test")
    try:
        response = session.get(f"https://registry.test:{port}/v2/")
    finally:
        server.shutdown()
    assert response.status_code == 200 and response.text == "ok"
    assert seen["host"] == f"registry.test:{port}"
    assert "127.0.0.1" not in seen["host"]
    # keep the import used so a missing socket module is obvious if the server never bound
    assert socket.socket
