"""Child process for the disposable signed upload acceptance test."""

import hashlib
import os
import sys
import time
from pathlib import Path
from unittest.mock import patch

import oras.provider
import requests
from vitruvio.kernel import resolve
from vitruvio.runtime import BrainService
from vitruvio.runtime.registry import transfer_reporter

root, owner, mode = sys.argv[1:]
service = BrainService(resolve(brain=Path(root) / "brain", actor_id="test@example.org", assisted_by=[]))
original = oras.provider.Registry.do_request
chunk = 4 << 20
offsets = []
notes = []
attempts = []
send = requests.Session.send


def observe_wire(session, request, **kwargs):
    response = send(session, request, **kwargs)
    if request.method == "PATCH":
        auth = request.headers.get("Authorization", "")
        if auth.lower().startswith("bearer "):
            attempts.append((response.status_code, hashlib.sha256(auth.encode()).digest()))
    return response


transfer_reporter.set(notes.append)


def observe(registry, url, method="GET", *args, **kwargs):
    if method == "PATCH" and mode == "resume" and len(offsets) == 1:
        time.sleep(125)  # expire the 60 second bearer on the new process
    response = original(registry, url, method, *args, **kwargs)
    if method == "PATCH":
        assert response.status_code == 202
        start = int(kwargs["headers"]["Content-Range"].split("-")[0])
        offsets.append(start)
        if mode == "interrupt" and len(offsets) == 2:
            assert offsets == [0, chunk]
            response.close()
            os._exit(75)  # lose the acknowledgement before the SDK updates the journal
    return response


with patch.object(oras.provider.Registry, "do_request", observe), patch.object(requests.Session, "send", observe_wire):
    service.push(
        f"127.0.0.1:15552/{owner}/test-book", tag="latest", insecure=True, username=owner, token=sys.stdin.read()
    )

assert mode == "resume"
assert len(offsets) >= 73
assert offsets == list(range(2 * chunk, (2 + len(offsets)) * chunk, chunk))
assert any(line.startswith("Push plan:") for line in notes)
assert sum(line.startswith("Blob progress:") for line in notes) == len(offsets)
assert any(
    first == 202 and rejected == 401 and accepted == 202 and old == denied and fresh != old
    for (first, old), (rejected, denied), (accepted, fresh) in zip(attempts, attempts[1:], attempts[2:], strict=False)
), "expected an expired upload bearer and successful renewal"
