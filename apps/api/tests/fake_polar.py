"""A Polar that lives in this process and speaks HTTP, so that the tests go through the real SDK: the requests it
builds and the answers it accepts. It knows one product and forgets everything when it stops."""

from __future__ import annotations

import base64
import dataclasses
import hashlib
import hmac
import json
import threading
import types
import typing
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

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
        self.subscriptions: dict[str, dict] = {}  # external customer id -> subscription
        self.down = False
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def answer(self) -> None:
                body = self.rfile.read(int(self.headers.get("content-length") or 0))
                sent = json.loads(body) if body else {}
                fake.asked.append((self.command, self.path, sent))
                code, out = (500, {}) if fake.down else fake.route(self.command, self.path.split("?")[0], sent)
                data = json.dumps(out).encode()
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
            "current_period_start": now.isoformat(),
            "current_period_end": (now + timedelta(days=30)).isoformat(),
            "cancel_at_period_end": False,
            "ends_at": None,
            **given,
        }
        return self.subscriptions[customer]

    def state(self, customer: str) -> dict:
        found = self.subscriptions.get(customer)
        active = [found] if found and found["status"] in ("active", "trialing") else []
        return sample(
            outputs.CustomerStateIndividual,
            external_id=customer,
            active_subscriptions=[sample(outputs.CustomerStateSubscription, **s) for s in active],
        )

    def route(self, method: str, path: str, sent: dict) -> tuple[int, dict]:
        match [method, *path.strip("/").split("/")]:
            case ["POST", "v1", "checkouts"]:
                url = f"{self.url}/pay?customer={sent['external_customer_id']}&back={sent['success_url']}"
                return 201, sample(outputs.Checkout, url=url)
            case ["POST", "v1", "customer-sessions"]:
                customer = sample(outputs.CustomerIndividual)
                return 201, sample(outputs.CustomerSession, customer_portal_url=f"{self.url}/portal", customer=customer)
            case ["GET", "v1", "customers", "external", customer, "state"]:
                if customer not in self.subscriptions:
                    return 404, {"error": "ResourceNotFound", "detail": "Not found"}
                return 200, self.state(customer)
            case [("GET" | "PATCH") as how, "v1", "subscriptions", wanted]:
                found = next((s for s in self.subscriptions.values() if s["id"] == wanted), None)
                if found is None:
                    return 404, {"error": "ResourceNotFound", "detail": "Not found"}
                if how == "PATCH":
                    found.update(sent, ends_at=found["current_period_end"] if sent["cancel_at_period_end"] else None)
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
