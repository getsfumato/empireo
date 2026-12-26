/** @vitest-environment jsdom */
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ client: { sessions: [{ id: "here" }] as object[], removeSessions: vi.fn() }, toast: vi.fn(), assign: vi.fn(), told: vi.fn() }));
vi.mock("next-intl", () => ({ useTranslations: () => (key: string) => key, useLocale: () => "en" }));
vi.mock("@/i18n/navigation", () => ({ Link: ({ children }: { children: React.ReactNode }) => <a>{children}</a> }));
vi.mock("@clerk/nextjs", () => ({ useClerk: () => ({ client: mocks.client }), useUser: () => ({ isLoaded: true, user: null }) }));
vi.mock("./ui/toast", () => ({ toast: mocks.toast }));
vi.mock("./ui/menu", () => ({
  Menu: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  MenuTrigger: ({ children }: { children: React.ReactNode }) => <>{children}</>,
  MenuContent: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  MenuItem: ({ children, onSelect }: { children: React.ReactNode; onSelect?: () => void }) => <div onClick={onSelect}>{children}</div>,
  MenuSeparator: () => null,
}));

import { AccountMenu } from "./AccountMenu";

const leave = async () => {
  render(<AccountMenu handle="ana" />);
  fireEvent.click(screen.getByText("signOut"));
  await act(async () => {});
};

beforeEach(() => {
  mocks.client.sessions = [{ id: "here" }];
  mocks.client.removeSessions.mockReset();
  mocks.toast.mockReset();
  mocks.assign.mockReset();
  mocks.told.mockReset();
  vi.stubGlobal("location", { assign: mocks.assign });
  vi.stubGlobal("BroadcastChannel", class { postMessage = mocks.told; close() {} });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it.each([
  ["the call worked", false],
  ["the call failed after ending them", true],
])("leaves, and tells the other tabs, once no session is left: %s", async (_, fails) => {
  mocks.client.removeSessions.mockImplementation(async () => {
    mocks.client.sessions = [];
    if (fails) throw new Error("401");
  });
  await leave();
  expect(mocks.assign).toHaveBeenCalledWith("/en");
  expect(mocks.told).toHaveBeenCalledOnce();
  expect(mocks.toast).not.toHaveBeenCalled();
});

it.each([
  ["a lost call, which resolves all the same", async () => {}],
  ["a refusal", async () => Promise.reject(new Error("503"))],
])("stays, and says so, after %s", async (_, answer) => {
  mocks.client.removeSessions.mockImplementation(answer);
  await leave();
  expect(mocks.assign).not.toHaveBeenCalled();
  expect(mocks.told).not.toHaveBeenCalled();
  expect(mocks.toast).toHaveBeenCalledWith({ bad: true, title: "stillIn", body: "stillInWhy" });
  expect(screen.getByRole("button").getAttribute("aria-busy")).toBeNull();
});
