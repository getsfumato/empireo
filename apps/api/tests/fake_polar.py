"""A Polar that lives in this process and speaks HTTP, so that the tests go through the real SDK: the requests it
builds and the answers it accepts. It knows one product and forgets everything when it stops."""

from __future__ import annotations

import base64
import dataclasses
import hashlib
import hmac
import itertools
import json
import threading
import types
import typing
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from polar.v2026_10 import outputs

SECRET = "whsec_" + base64.b64encode(b"empireo-test-polar-webhook").decode()
PRODUCT = "11111111-1111-4111-8111-111111111111"


def sample(kind: typing.Any, **given: typing.Any) -> typing.Any:
    """The least JSON the SDK accepts for one of its types: what is not given and has no default is filled in."""
    origin = typing.get_origin(kind)
    if origin is typing.Annotated:
        return sample(typing.get_args(kind)[0], **given)
    if origin is typing.Literal:
        return typing.get_args(kind)[0]
    if origin in (typing.Union, types.UnionType):
        options = typing.get_args(kind)
        return None if type(None) in options else sample(options[0], **given)
    if dataclasses.is_dataclass(kind):
        hints = typing.get_type_hints(kind, include_extras=True)
        fields = dataclasses.fields(kind)
        needed = [f for f in fields if f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING]
        return {**{f.name: sample(hints[f.name]) for f in needed if f.name not in given}, **given}
    return {str: "", int: 0, float: 0.0, bool: False, list: [], dict: {}}[origin or kind]


class FakePolar:
    def __init__(self) -> None:
        self.asked: list[tuple[str, str, dict]] = []
        self.customers: dict[str, str] = {}  # external customer id -> email, unique as at Polar
        self.subscriptions: dict[str, dict] = {}  # external customer id -> subscription
        self.down = False
        self.events: dict[str, dict] = {}  # external id -> event
        self.ids = itertools.count(1)
        self.invalid: set[str] = set()  # external ids that are refused
        self.made: dict[str, dict[str, dict]] = {"meters": {}, "products": {}}
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def answer(self) -> None:
                body = self.rfile.read(int(self.headers.get("content-length") or 0))
                sent = json.loads(body) if body else {}
                fake.asked.append((self.command, self.path, sent))
                code, out = (500, {}) if fake.down else fake.route(self.command, self.path.split("?")[0], sent)
                data = b"" if code == 204 else json.dumps(out).encode()
                self.send_response(code)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PATCH = do_DELETE = answer

            def log_message(self, *args: object) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def pay(self, customer: str, **given: typing.Any) -> dict:
        now = datetime.now(UTC)
        self.subscriptions[customer] = {
            "id": f"sub-{customer[:8]}",
            "product_id": PRODUCT,
            "status": "active",
            "recurring_interval": "month",
            "created_at": now.isoformat(),
            "modified_at": now.isoformat(),
            "current_period_start": now.isoformat(),
            "current_period_end": (now + timedelta(days=30)).isoformat(),
            "cancel_at_period_end": False,
            "ends_at": None,
            **given,
        }
        return self.subscriptions[customer]

    def checkout(self, external_id: str, email: str) -> str:
        """Pay as Polar's checkout does: on the customer with that external id, or else on whoever has the address.
        Returns whose it was."""
        if external_id not in self.customers:
            external_id = next((c for c, theirs in self.customers.items() if theirs == email), external_id)
            self.customers.setdefault(external_id, email)
        self.pay(external_id)
        return external_id

    def state(self, customer: str) -> dict:
        found = self.subscriptions.get(customer)
        active = [found] if found and found["status"] in ("active", "trialing") else []
        return sample(
            outputs.CustomerStateIndividual,
            external_id=customer,
            active_subscriptions=[sample(outputs.CustomerStateSubscription, **s) for s in active],
        )

    def price(self, sent: dict) -> dict:
        kind = {"fixed": outputs.ProductPriceFixed, "metered_unit": outputs.ProductPriceMeteredUnit}[
            sent["amount_type"]
        ]
        return sample(kind, id=f"price-{next(self.ids)}", **sent)

    def make(self, what: str, sent: dict) -> dict:
        ident = f"{what}-{len(self.made[what]) + 1}"
        if what == "products":
            sent = {**sent, "prices": [self.price(p) for p in sent["prices"]]}
        kind = outputs.Meter if what == "meters" else outputs.Product
        self.made[what][ident] = sample(kind, id=ident, **sent)
        return self.made[what][ident]

    def route(self, method: str, path: str, sent: dict) -> tuple[int, dict]:
        match [method, *path.strip("/").split("/")]:
            case ["POST", "v1", "checkouts"]:
                url = f"{self.url}/pay?customer={sent['external_customer_id']}&back={sent['success_url']}"
                return 201, sample(outputs.Checkout, url=url)
            case ["POST", "v1", "customer-sessions"]:
                customer = sample(outputs.CustomerIndividual)
                return 201, sample(outputs.CustomerSession, customer_portal_url=f"{self.url}/portal", customer=customer)
            case ["POST", "v1", "customers"]:
                if sent["email"] in self.customers.values() or sent["external_id"] in self.customers:
                    return 422, {"detail": []}
                self.customers[sent["external_id"]] = sent["email"]
                return 201, sample(outputs.CustomerIndividual, external_id=sent["external_id"])
            case ["GET", "v1", "customers", "external", customer] if customer in self.customers:
                return 200, sample(outputs.CustomerIndividual, external_id=customer)
            case ["POST", "v1", "events", "ingest"]:
                ids = [event["external_id"] for event in sent["events"]]
                if self.invalid.intersection(ids):
                    return 422, {"detail": []}
                new = {
                    event["external_id"]: event for event in sent["events"] if event["external_id"] not in self.events
                }
                self.events |= new
                return 200, {"inserted": len(new), "duplicates": len(ids) - len(new)}
            case ["GET", "v1", "meters", _, "quantities"]:
                asked = parse_qs(urlsplit(self.asked[-1][1]).query)
                start, end = (datetime.fromisoformat(asked[f"{edge}_timestamp"][0]) for edge in ("start", "end"))
                within = [e for e in self.events.values() if start <= datetime.fromisoformat(e["timestamp"]) <= end]
                total = sum(event["metadata"]["mib_months"] for event in within)
                return 200, {"quantities": [], "total": total}
            case ["GET", "v1", "meters" | "products" as what]:
                items = list(self.made[what].values())
                return 200, {"items": items, "pagination": {"total_count": len(items), "max_page": 1}}
            case ["POST", "v1", "meters" | "products" as what]:
                return 201, self.make(what, sent)
            case ["GET", "v1", "products", product] if product in self.made["products"]:
                return 200, self.made["products"][product]
            case ["PATCH", "v1", "products", product] if product in self.made["products"]:
                was = self.made["products"][product]
                kept = {price["id"]: price for price in was["prices"]}
                was["prices"] = [kept[p["id"]] if "id" in p else self.price(p) for p in sent["prices"]]
                return 200, was
            case ["DELETE", "v1", "customers", "external", customer] if customer in self.customers:
                del self.customers[customer]
                self.subscriptions.pop(customer, None)
                return 204, {}
            case ["GET", "v1", "customers", "external", customer, "state"]:
                if customer not in self.customers and customer not in self.subscriptions:
                    return 404, {"error": "ResourceNotFound", "detail": "Not found"}
                return 200, self.state(customer)
            case [("GET" | "PATCH") as how, "v1", "subscriptions", wanted]:
                found = next((s for s in self.subscriptions.values() if s["id"] == wanted), None)
                if found is None:
                    return 404, {"error": "ResourceNotFound", "detail": "Not found"}
                if how == "PATCH":
                    if found["status"] == "canceled":
                        return 410, {"error": "ResourceUnavailable", "detail": ""}
                    if sent["cancel_at_period_end"] == found["cancel_at_period_end"]:
                        refused = (
                            "AlreadyCanceledSubscription"
                            if sent["cancel_at_period_end"]
                            else "SubscriptionNotScheduledToCancel"
                        )
                        return 403 if sent["cancel_at_period_end"] else 409, {"error": refused, "detail": ""}
                    ends = found["current_period_end"] if sent["cancel_at_period_end"] else None
                    found.update(sent, ends_at=ends, modified_at=datetime.now(UTC).isoformat())
                return 200, sample(outputs.Subscription, **found)
        return 404, {"error": "ResourceNotFound", "detail": "Not found"}

    def event(
        self, customer: str, *, id: str, at: datetime | None = None, secret: str = SECRET
    ) -> tuple[bytes, dict[str, str]]:
        """A signed `customer.state_changed`: its body and headers."""
        now = datetime.now(UTC)
        body = json.dumps(
            {
                "type": "customer.state_changed",
                "timestamp": (at or now).isoformat(),
                "api_version": "2026-10",
                "data": self.state(customer),
            }
        ).encode()
        sent = str(int(now.timestamp()))
        key = base64.b64decode(secret.removeprefix("whsec_"))
        mac = hmac.new(key, f"{id}.{sent}.".encode() + body, hashlib.sha256).digest()
        signature = "v1," + base64.b64encode(mac).decode()
        return body, {"webhook-id": id, "webhook-timestamp": sent, "webhook-signature": signature}
