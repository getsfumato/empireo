"""Operational metrics stay bounded, secret-free, and unable to break a request."""

from __future__ import annotations

from empireo_api import metrics


def test_unknown_labels_collapse_and_secrets_are_not_stored():
    metrics.reset()
    metrics.record("query", "success", "oci")
    metrics.record("query", "failure", "harbor.acme.test")
    metrics.record("check", "success", "ghcr")
    metrics.record("not-an-operation", "success", "oci")
    metrics.record("poll", "token=super-secret", "ecr")
    counts = metrics.snapshot()
    assert counts["query.success.oci"] == 1
    assert counts["query.failure.unknown"] == 1
    assert counts["check.success.ghcr"] == 1
    assert counts["poll.failure.ecr"] == 1
    dumped = str(counts)
    assert "super-secret" not in dumped
    assert "harbor.acme.test" not in dumped
    assert "not-an-operation" not in dumped


def test_record_never_raises(monkeypatch):
    metrics.reset()

    class Boom:
        def __getitem__(self, _key):
            raise RuntimeError("metrics down")

        def clear(self):
            raise RuntimeError("metrics down")

    monkeypatch.setattr(metrics, "_counts", Boom())
    metrics.record("promotion", "raced", "oci")
    assert metrics.snapshot() == {}
    metrics.reset()


async def test_metrics_are_not_a_public_endpoint(client):
    assert (await client.get("/metrics")).status_code == 404
    assert (await client.get("/health/live")).json() == {"status": "ok"}
    ready = await client.get("/health/ready")
    assert ready.status_code == 200
    assert "query.success" not in ready.text
