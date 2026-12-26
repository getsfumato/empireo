/** @vitest-environment jsdom */
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const t = Object.assign((key: string) => key, { rich: (key: string) => key, has: () => true });
const router = { refresh: vi.fn() };
const mocks = vi.hoisted(() => ({ api: vi.fn(), signOut: vi.fn(async () => {}), user: {} as Record<string, unknown>, asked: false }));
vi.mock("next-intl", () => ({ useTranslations: () => t, useLocale: () => "en", useFormatter: () => ({ relativeTime: () => "" }), useNow: () => new Date() }));
vi.mock("@/i18n/navigation", () => ({ useRouter: () => router }));
vi.mock("next/image", () => ({ default: () => <i data-testid="photo" /> }));
vi.mock("@clerk/nextjs", () => ({
  useClerk: () => ({ signOut: mocks.signOut, session: { id: "here" } }),
  useUser: () => ({ isLoaded: true, user: mocks.user }),
  // Clerk's hook asks the reader who they are when the call answers this, and hands it back when it is refused again
  useReverification: (call: (...args: unknown[]) => Promise<unknown>) => async (...args: unknown[]) => {
    const out = (await call(...args)) as { clerk_error?: unknown } | undefined;
    mocks.asked = Boolean(out?.clerk_error);
    return out;
  },
}));
vi.mock("@/lib/client-api", async (original) => ({ ...(await original<object>()), clientApi: mocks.api }));

import { ClientApiError } from "@/lib/client-api";

import { CloseAccount } from "./CloseAccount";
import { ProfileForm } from "./ProfileForm";
import { Sessions } from "./SignInMethods";

const settle = () => act(async () => {});

beforeEach(() => {
  mocks.api.mockReset();
  mocks.user = { id: "u", firstName: "Ana", lastName: "", hasImage: false, setProfileImage: vi.fn(async () => ({})), update: vi.fn(async () => ({})) };
});
afterEach(cleanup);

describe("closing the account", () => {
  const open = () => {
    render(<CloseAccount handle="ana" projects={1} brains={2} />);
    fireEvent.click(screen.getByRole("button", { name: "open" }));
  };

  it("needs the exact handle", () => {
    open();
    const confirm = screen.getByRole<HTMLButtonElement>("button", { name: "confirm" });
    expect(confirm.disabled).toBe(true);
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "an" } });
    fireEvent.submit(confirm.form!);
    expect(mocks.api).not.toHaveBeenCalled();
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "ana" } });
    expect(confirm.disabled).toBe(false);
  });

  it("asks for a recent sign-in when the API wants one, and closes nothing meanwhile", async () => {
    mocks.api.mockRejectedValue(new ClientApiError(403, "reverification_required", "sign in again"));
    open();
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "ana" } });
    fireEvent.submit(screen.getByRole<HTMLInputElement>("textbox").form!);
    await settle();
    expect(mocks.asked).toBe(true);
    expect(mocks.signOut).not.toHaveBeenCalled();
    expect(screen.getByRole("alert").textContent).toContain("reverification_required");
    expect(screen.getByRole("button", { name: "confirm" })).toBeTruthy();
  });
});

describe("the profile", () => {
  it("refuses a file that is not a photo before sending it", async () => {
    render(<ProfileForm handle="ana" />);
    const input = document.querySelector<HTMLInputElement>("input[type=file]")!;
    fireEvent.change(input, { target: { files: [new File(["x"], "x.txt", { type: "text/plain" })] } });
    expect(screen.getByRole("alert").textContent).toContain("photoType");
    expect(mocks.user.setProfileImage).not.toHaveBeenCalled();
  });

  it("changes the photo at Clerk and then brings the API's copy up to date", async () => {
    mocks.api.mockResolvedValue({});
    render(<ProfileForm handle="ana" />);
    const input = document.querySelector<HTMLInputElement>("input[type=file]")!;
    fireEvent.change(input, { target: { files: [new File(["x"], "x.png", { type: "image/png" })] } });
    await settle();
    expect(mocks.user.setProfileImage).toHaveBeenCalledOnce();
    expect(mocks.api).toHaveBeenCalledWith("/me/refresh", { method: "POST" });
  });

  it("does not say saved when the connection is lost while Clerk answers", async () => {
    const line = vi.spyOn(navigator, "onLine", "get").mockReturnValue(true);
    mocks.user.update = vi.fn(async () => {
      line.mockReturnValue(false);
      return {};
    });
    render(<ProfileForm handle="ana" />);
    const name = document.querySelector<HTMLInputElement>("input[name=given-name]")!;
    fireEvent.change(name, { target: { value: "Anita" } });
    fireEvent.submit(name.form!);
    await settle();
    expect(screen.getByRole("alert")).toBeTruthy();
    expect(name.value).toBe("Anita");
    expect(mocks.api).not.toHaveBeenCalled();
    line.mockRestore();
  });
});

describe("the open sessions", () => {
  const session = (id: string, revoke = vi.fn()) => ({ id, status: "active", lastActiveAt: new Date(), latestActivity: { browserName: id }, revoke });
  const show = async (all: unknown[]) => {
    mocks.user.getSessions = vi.fn(async () => all);
    render(<Sessions />);
    await settle();
  };
  const end = async () => {
    fireEvent.click(screen.getByRole("button", { name: "signOutNamed" }));
    fireEvent.click(screen.getByRole("button", { name: "signOutDevice" }));
    await settle();
  };

  it("says a read failed when the one being used is not in it", async () => {
    await show([]);
    expect(screen.getByText("sessionsFailed")).toBeTruthy();
  });

  it("drops a session that ended", async () => {
    await show([session("here"), session("other", vi.fn(async () => ({ status: "revoked" })))]);
    await end();
    expect(screen.getAllByRole("listitem")).toHaveLength(1);
  });

  it("keeps a session Clerk refused to end, and asks nothing of Clerk offline", async () => {
    const revoke = vi.fn(async () => ({ clerk_error: {} }));
    await show([session("here"), session("other", revoke)]);
    await end();
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    expect(screen.getByRole("alert")).toBeTruthy();
    const line = vi.spyOn(navigator, "onLine", "get").mockReturnValue(false);
    await end();
    expect(revoke).toHaveBeenCalledOnce();
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    line.mockRestore();
  });
});
