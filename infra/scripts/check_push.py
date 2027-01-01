"""Push and pull against a deployed registry, from inside the API's container (check_deploy.sh): a layer of several parts
in two pieces, the manifest, and a download that goes to the bucket."""

import hashlib
import json

import httpx
from empireo_api.registry_token.keys import SigningKey, mint
from empireo_api.settings import settings

KEY = SigningKey.load(settings.token_key_path, settings.token_kid)
HOST = f"https://{settings.registry_host}"
REPOSITORY = f"{HOST}/v2/check/brain"
http = httpx.Client(verify=False, timeout=60)  # noqa: S501 - Caddy's own authority


def auth(*actions: str) -> dict[str, str]:
    access = [{"type": "repository", "name": "check/brain", "actions": list(actions)}]
    to = {"issuer": settings.token_issuer, "audience": settings.token_service, "subject": "check"}
    return {"Authorization": "Bearer " + mint(KEY, **to, access=access, ttl_seconds=60).token}


def push(data: bytes) -> str:
    digest = "sha256:" + hashlib.sha256(data).hexdigest()
    sent = http.post(f"{REPOSITORY}/blobs/uploads/", headers=auth("pull", "push"))
    assert sent.status_code == 202, sent.text
    half = len(data) // 2
    for start, piece in ((0, data[:half]), (half, data[half:])):
        where = sent.headers["location"]
        assert where.startswith(HOST), where
        about = {"Content-Range": f"{start}-{start + len(piece) - 1}", "Content-Type": "application/octet-stream"}
        sent = http.patch(where, content=piece, headers={**auth("pull", "push"), **about})
        assert sent.status_code == 202, sent.text
    # httpx would put `params` in the place of the state that the address carries
    where = httpx.URL(sent.headers["location"]).copy_add_param("digest", digest)
    done = http.put(where, headers=auth("pull", "push"))
    assert done.status_code == 201, done.text
    return digest


layer, config = bytes(range(256)) * 4096 * 40, b"{}"
about = {"schemaVersion": 2, "mediaType": "application/vnd.oci.image.manifest.v1+json"}
about["config"] = {"mediaType": "application/vnd.oci.empty.v1+json", "digest": push(config), "size": len(config)}
about["layers"] = [{"mediaType": "application/octet-stream", "digest": push(layer), "size": len(layer)}]
kind = {"Content-Type": about["mediaType"]}
put = http.put(f"{REPOSITORY}/manifests/latest", content=json.dumps(about), headers={**auth("pull", "push"), **kind})
assert put.status_code == 201, put.text

digest = about["layers"][0]["digest"]
sent = http.get(f"{REPOSITORY}/blobs/{digest}", headers=auth("pull"))
assert sent.status_code == 307 and sent.headers["location"].startswith("http://172.30.0.1:59000/registry/"), sent.headers
assert "sha256:" + hashlib.sha256(httpx.get(sent.headers["location"], timeout=60).content).hexdigest() == digest
assert http.get(f"{REPOSITORY}/manifests/latest").status_code == 401
print(f"pushed and pulled {len(layer) >> 20} MiB")
