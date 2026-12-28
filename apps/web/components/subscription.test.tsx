/** @vitest-environment jsdom */
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const t = Object.assign((key: string) => key, { has: () => true });
const router = { refresh: vi.fn(), replace: vi.fn() };
const api = vi.hoisted(() => vi.fn());
vi.mock("next-intl", () => ({ useTranslations: () => t, useLocale: () => "es", useFormatter: () => ({ dateTime: () => "26 de enero" }) }));
vi.mock("@/i18n/navigation", () => ({ useRouter: () => router, Link: ({ children }: { children: React.ReactNode }) => <a>{children}</a> }));
vi.mock("@/lib/client-api", async (original) => ({ ...(await original<object>()), clientApi: api }));

import type { SubscriptionOut } from "@/lib/api";
import { ClientApiError } from "@/lib/client-api";

import { Subscription } from "./Subscription";

const active: SubscriptionOut = { plan: "registry", status: "active", charging: true, cancel_at_period_end: false, period_end: "2027-01-26T00:00:00Z", over: false };
const settle = () => act(async () => {});
const press = async (name: string) => {
  fireEvent.click(screen.getByRole("button", { name }));
  await settle();
};

beforeEach(() => {
  api.mockReset();
  router.refresh.mockReset();
  router.replace.mockReset();
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

it("asks for a checkout of the chosen plan, and says so when it cannot open", async () => {
  api.mockRejectedValue(new ClientApiError(502, "billing_unavailable", "no"));
  render(<Subscription subscription={null} offers={["registry"]} given={false} paid={false} />);
  await press("subscribe");
  expect(api).toHaveBeenCalledWith("/me/billing/checkout", { method: "POST", body: JSON.stringify({ plan: "registry", locale: "es" }) });
  expect(screen.getByRole("alert").textContent).toContain("billing_unavailable");
  expect(screen.getByRole<HTMLButtonElement>("button", { name: "subscribe" }).disabled).toBe(false);
});

it("sells the year apart from the month", async () => {
  api.mockRejectedValue(new ClientApiError(502, "billing_unavailable", "no"));
  render(<Subscription subscription={null} offers={["registry"]} yearly={["registry"]} given={false} paid={false} />);
  expect(screen.getAllByRole("button").map((b) => b.textContent)).toEqual(["byMonth", "byYear"]);
  await press("byYear");
  expect(api).toHaveBeenLastCalledWith("/me/billing/checkout", { method: "POST", body: JSON.stringify({ plan: "registry", every: "year", locale: "es" }) });
  await press("byMonth");
  expect(api).toHaveBeenLastCalledWith("/me/billing/checkout", { method: "POST", body: JSON.stringify({ plan: "registry", every: "month", locale: "es" }) });
});

it("cancels only after the question, and keeps the subscription on show when Polar fails", async () => {
  render(<Subscription subscription={active} offers={["registry"]} given={false} paid={false} />);
  await press("cancel");
  expect(api).not.toHaveBeenCalled();
  api.mockRejectedValueOnce(new ClientApiError(502, "billing_unavailable", "no"));
  await press("cancelConfirm");
  expect(screen.getByRole("alert")).toBeTruthy();
  expect(router.refresh).not.toHaveBeenCalled();
  api.mockResolvedValueOnce({ ...active, cancel_at_period_end: true });
  await press("cancel");
  await press("cancelConfirm");
  expect(api).toHaveBeenLastCalledWith("/me/billing/cancel", { method: "POST" });
  expect(router.refresh).toHaveBeenCalledOnce();
});

it("offers to resume what will not renew, to cancel what failed to pay, and only the portal for the rest", () => {
  const { rerender } = render(<Subscription subscription={{ ...active, cancel_at_period_end: true }} offers={[]} given={false} paid={false} />);
  expect(screen.getByRole("button", { name: "resume" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "cancel" })).toBeNull();
  // back from paying or not, what Polar has is on show
  rerender(<Subscription subscription={{ ...active, status: "past_due" }} offers={["registry"]} given={false} paid />);
  expect(screen.getAllByRole("button").map((b) => b.textContent)).toEqual(["manage", "cancel"]);
  expect(screen.getByText("pastDue")).toBeTruthy();
  rerender(<Subscription subscription={{ ...active, status: "paused", charging: false }} offers={["registry"]} given={false} paid={false} />);
  expect(screen.getAllByRole("button").map((b) => b.textContent)).toEqual(["manage"]);
});

it("waits for a payment just made, and stops asking with a way to ask again", async () => {
  vi.useFakeTimers();
  api.mockResolvedValue(null);
  render(<Subscription subscription={null} offers={["registry"]} given={false} paid />);
  expect(screen.getByRole("status").textContent).toContain("confirming");
  expect(screen.queryByRole("button", { name: "subscribe" })).toBeNull();
  await act(async () => vi.advanceTimersByTimeAsync(60_000));
  const asked = api.mock.calls.length;
  expect(screen.getByRole("status").textContent).toBe("late");
  await act(async () => vi.advanceTimersByTimeAsync(60_000));
  expect(api.mock.calls.length).toBe(asked);
  api.mockResolvedValue(active);
  const again = screen.getByRole("button", { name: "askAgain" });
  again.focus();
  fireEvent.click(again);
  expect(document.activeElement).toBe(again);
  await act(async () => vi.advanceTimersByTimeAsync(10));
  expect(router.replace).toHaveBeenCalledWith("/settings/billing");
});

it("says that Polar could not be asked, and never that it did not confirm", async () => {
  vi.useFakeTimers();
  api.mockRejectedValue(new ClientApiError(502, "billing_unavailable", "no"));
  render(<Subscription subscription={null} offers={["registry"]} given={false} paid />);
  await act(async () => vi.advanceTimersByTimeAsync(60_000));
  expect(screen.getByRole("status").textContent).toBe("lateFailed");
});

it("does not say there are no plans to whoever was given one", () => {
  render(<Subscription subscription={null} offers={[]} given paid={false} />);
  expect(screen.getByText("given")).toBeTruthy();
});
