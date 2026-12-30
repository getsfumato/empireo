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


def test_non_string_provider_collapses_to_unknown():
    metrics.reset()
    metrics.record("promotion", "success", object())
    assert metrics.snapshot() == {"promotion.success.unknown": 1}


def test_metrics_emit_under_arq_logging_without_raising_other_loggers(capsys):
    import logging
    import logging.config

    from arq.logs import default_log_config

    metrics_logger = logging.getLogger("empireo.metrics")
    previous = (metrics_logger.level, metrics_logger.propagate, list(metrics_logger.handlers))
    metrics_logger.handlers.clear()
    metrics._logging_ready = False
    try:
        logging.config.dictConfig(default_log_config(False))
        metrics.configure_logging()
        metrics.reset()
        metrics.record("poll", "failure", "oci")
        captured = capsys.readouterr()
        text = captured.err + captured.out
        assert text.count("metric operation=poll outcome=failure provider=oci") == 1
        assert logging.getLogger("empireo.metrics").getEffectiveLevel() == logging.INFO
        assert logging.getLogger().getEffectiveLevel() == logging.WARNING
        assert logging.getLogger("httpx").level == logging.NOTSET
    finally:
        metrics_logger.handlers[:] = previous[2]
        metrics_logger.setLevel(previous[0])
        metrics_logger.propagate = previous[1]
        metrics._logging_ready = False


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
