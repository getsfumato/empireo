from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from empireo_api.db.models import Entitlement
from empireo_api.usage import record

from tests.test_projects import onboard


async def test_billing_reads_the_month_of_one_account(client, auth, session_factory):
    alice, bob = await onboard(client, auth, "alice"), await onboard(client, auth, "bob")
    assert (await client.get("/api/me/billing")).status_code == 401
    await client.post("/api/projects", json={"slug": "sample"}, headers=alice)
    brain = (await client.post("/api/projects/alice/sample/brains", json={"slug": "notes"}, headers=alice)).json()
    me = UUID((await client.get("/api/me", headers=alice)).json()["id"])
    december, november = datetime(2026, 12, 31, 23, 59, tzinfo=UTC), datetime(2026, 11, 30, 23, 59, tzinfo=UTC)
    rows = [
        ("registry.egress", 100, brain["id"], True, december),
        ("registry.egress", 40, brain["id"], False, december),
        ("registry.egress", 7, str(uuid4()), True, december),
        ("query.search", 1, brain["id"], False, december),
        ("query.explain", 1, brain["id"], False, december),
        ("registry.egress", 5000, brain["id"], True, november),
        # the first instant belongs to the month, the first of the next one does not
        ("query.search", 10, brain["id"], False, datetime(2026, 12, 1, tzinfo=UTC)),
        ("query.search", 100, brain["id"], False, datetime(2027, 1, 1, tzinfo=UTC)),
    ]
    async with session_factory() as session:
        for name, quantity, of, billable, at in rows:
            await record(session, me, name, quantity, str(uuid4()), {"brain_id": of, "billable": billable}, at=at)
        await session.commit()

    december_url = "/api/me/billing?month=2026-12"
    body = (await client.get(december_url, headers=alice)).json()
    assert body["enabled"] is False and body["plan"] is None and body["month"] == "2026-12"
    meters = {m["name"]: m for m in body["meters"]}
    assert meters["registry.egress"]["quantity"] == 147 and meters["registry.egress"]["billable"] == 107
    assert meters["query.search"]["quantity"] == 11 and meters["query.search"]["limit"] is None
    assert body["brains"] == [
        {"project": "sample", "brain": "notes", "egress": 140, "queries": 12},
        {"project": None, "brain": None, "egress": 7, "queries": 0},
    ]
    assert body["since"].startswith("2026-11-30")

    other = (await client.get(december_url, headers=bob)).json()
    assert other["since"] is None and other["brains"] == [] and all(m["quantity"] == 0 for m in other["meters"])

    async with session_factory() as session:
        session.add(Entitlement(user_id=me, plan="team", source="manual", capabilities={"registry.egress": 500}))
        await session.commit()
    body = (await client.get(december_url, headers=alice)).json()
    assert (body["plan"], body["source"], body["meters"][0]["limit"]) == ("team", "manual", 500)
    for wrong in ("2026-13", "december", "0000-01"):
        assert (await client.get(f"/api/me/billing?month={wrong}", headers=alice)).status_code == 422
