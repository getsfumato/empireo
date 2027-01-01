"""Run from repo root with the API venv. Pass the local API image as the only argument.

Creates disposable loopback containers, no DB, developer keys or webhooks.
This tests strict expiry and rotation at the proxy, independently of PAT issuance.
"""

import hashlib
import json
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

import requests
from cryptography.hazmat.primitives import serialization
from empireo_api.registry_token.keys import SigningKey, mint


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


def check(root, key):
    def headers(actions=("push", "pull")):
        token = mint(
            key,
            issuer="empireo",
            audience="empireo-registry",
            subject="test",
            ttl_seconds=60,
            access=[dict(type="repository", name="a/b", actions=list(actions))],
        ).token
        return {"Authorization": f"Bearer {token}"}

    url = root + "uploads/"
    for _ in range(60):
        try:
            if requests.post(url, timeout=3).status_code == 401:
                break
        except requests.ConnectionError:
            pass
        time.sleep(1)
    else:
        raise RuntimeError("OCI challenge unavailable")
    assert requests.post(url, headers=headers(["pull"]), timeout=5).status_code == 401
    start = time.monotonic()
    old = headers()
    response = requests.post(url, headers=old, timeout=5)
    assert response.status_code == 202
    digest = hashlib.sha256()
    data = b"x" * (4 << 20)
    for i in range(7):
        url = response.headers["Location"]
        assert url.startswith(root)
        if i in (2, 4, 6):
            assert requests.patch(url, headers=old, data=data, timeout=10).status_code == 401
        response = requests.patch(url, headers=headers(), data=data, timeout=10)
        assert response.status_code == 202
        print(i, response.status_code, time.monotonic() - start, flush=True)
        digest.update(data)
        if i < 6:
            time.sleep(30)
    expected = "sha256:" + digest.hexdigest()
    url = response.headers["Location"]
    assert url.startswith(root)
    assert requests.put(url, params={"digest": expected}, headers=headers(), timeout=10).status_code == 201
    assert requests.get(root + expected, headers=old, timeout=5).status_code == 401
    result = requests.get(root + expected, headers={**headers(["pull"]), "Range": "bytes=0-3"}, timeout=5)
    assert result.status_code == 206 and result.content == b"xxxx"


def main(image):
    with ExitStack() as stack:

        def run(*args):
            container = docker("run", "-d", "--rm", *args)
            stack.callback(subprocess.run, ["docker", "rm", "-f", container], check=False)
            return container

        tmp = Path(stack.enter_context(TemporaryDirectory())).resolve()
        key = SigningKey.generate("empireo-dev")
        (tmp / "token.key").write_bytes(
            key.private.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
            )
        )
        (tmp / "jwks.json").write_text(json.dumps(key.jwks()))
        config = Path("infra/registry/config.yml").read_text().split("notifications:")[0]
        (tmp / "config.yml").write_text(config)
        registry = run(
            "-p",
            "127.0.0.1::5050",
            "-e",
            "REGISTRY_HTTP_ADDR=127.0.0.1:5000",
            "-v",
            f"{tmp}/jwks.json:/etc/registry/jwks.json:ro",
            "-v",
            f"{tmp}/config.yml:/etc/distribution/config.yml:ro",
            "registry:3",
            "serve",
            "/etc/distribution/config.yml",
        )
        network = f"container:{registry}"
        run(
            "--network",
            network,
            "-v",
            f"{tmp}/token.key:/token.key:ro",
            "-v",
            f"{Path.cwd()}/apps/api/src:/code:ro",
            "-e",
            "PYTHONPATH=/code",
            image,
            "python",
            "-c",
            """
from fastapi import FastAPI
from empireo_api.registry_token.router import router, SigningKey
import uvicorn, pathlib
app = FastAPI()
app.state.token_signing_key = SigningKey.load(pathlib.Path("/token.key"), "empireo-dev")
app.include_router(router)
uvicorn.run(app, host="127.0.0.1", port=8000)
""",
        )
        run(
            "--network",
            network,
            "-v",
            f"{Path.cwd()}/infra/registry/proxy.conf.template:/etc/nginx/templates/default.conf.template:ro",
            "-e",
            "EMPIREO_AUTH_ORIGIN=http://127.0.0.1:8000",
            "-e",
            "EMPIREO_REGISTRY_ORIGIN=http://127.0.0.1:5000",
            "nginx:alpine",
        )
        endpoint = docker("port", registry, "5050/tcp")
        check(f"http://{endpoint}/v2/a/b/blobs/", key)


if __name__ == "__main__":
    main(sys.argv[1])
