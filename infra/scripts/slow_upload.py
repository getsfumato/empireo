"""Synthetic Vitruvio subprocess for test_registry_transfer. Read the disposable PAT from stdin."""

import hashlib
import sys
import tempfile
import time

from vitruvio.runtime.registry import build_client, credential_for

endpoint = sys.argv[1]
ref = endpoint + "/alice/proj-priv"
secret = sys.stdin.readline().strip()
cred = credential_for(ref, username="alice", token=secret)
client, _ = build_client(ref, cred, insecure=True)
registry = client.registry
client._authorize_write(ref)
original = registry.do_request
n = 0


def paced(url, method, *args, **kwargs):
    global n
    if method == "PATCH":
        if n:
            time.sleep(int(sys.argv[2]))
        n += 1
    r = original(url, method, *args, **kwargs)
    print(method, r.status_code, round(time.monotonic() - start, 2), flush=True)
    return r


registry.do_request = paced
start = time.monotonic()
with tempfile.NamedTemporaryFile() as f:
    data = b"x" * (15 << 20)
    f.write(data)
    f.flush()
    digest = "sha256:" + hashlib.sha256(data).hexdigest()
    r = registry.upload_blob(
        f.name, ref, {"digest": digest, "size": len(data)}, do_chunked=True, chunk_size=client.upload_chunk_size
    )
    assert r.status_code == 201 and n == 4
    assert (
        registry.do_request(
            "http://" + ref.split("/")[0] + "/v2/alice/proj-priv/blobs/" + digest, "GET", headers={"Range": "bytes=0-3"}
        ).content
        == b"xxxx"
    )
