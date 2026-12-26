/** @vitest-environment jsdom */
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
const router = { refresh };
const t = Object.assign((key: string) => key, { rich: (key: string) => key, has: () => true });
vi.mock("next-intl", () => ({ useTranslations: () => t, useLocale: () => "en" }));
vi.mock("next/navigation", () => ({ usePathname: () => "/en/a/b/c", useSearchParams: () => new URLSearchParams() }));
vi.mock("@/i18n/navigation", () => ({ useRouter: () => router }));
const api = vi.hoisted(() => vi.fn());
vi.mock("@/lib/client-api", async (original) => ({ ...(await original<object>()), clientApi: api }));

import type { InstallOut } from "@/lib/api";
import { ClientApiError } from "@/lib/client-api";

import { InstallStatus } from "./InstallStatus";
import { ProposalActions } from "./ProposalActions";
import { QueryInput } from "./QueryInput";

const install = (state: string) => ({ state, error: null, fetch_bytes: null }) as unknown as InstallOut;
const refusal = () => new ClientApiError(401, "unauthenticated", "no session");
const wait = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

beforeEach(() => {
  vi.useFakeTimers();
  api.mockReset();
  refresh.mockReset();
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("waiting on the API", () => {
  it("keeps Retry when the retry is refused too", async () => {
    api.mockRejectedValue(refusal());
    render(<InstallStatus path="/b" initial={install("installing")} canStart />);
    await wait(2500);
    fireEvent.click(screen.getByRole("button", { name: "retry" }));
    await wait(0);
    expect(screen.getByRole("status").textContent).toContain("unauthenticated");
    expect(screen.getByRole("button", { name: "retry" })).toBeTruthy();
  });

  it("offers Retry when the install never began", async () => {
    api.mockRejectedValueOnce(new ClientApiError(500, "error", "boom")).mockResolvedValue(install("absent"));
    render(<InstallStatus path="/b" initial={install("absent")} canStart />);
    await wait(2500);
    expect(screen.getByRole("button", { name: "retry" })).toBeTruthy();
  });

  it("says a refused wait for a plan and asks again on request", async () => {
    api.mockRejectedValueOnce(refusal()).mockResolvedValue({ state: "ready" });
    render(<ProposalActions apiPath="/b" number={1} state="planning" canAct />);
    await wait(2500);
    expect(screen.getByRole("alert").textContent).toContain("unauthenticated");
    fireEvent.click(screen.getByRole("button", { name: "checkAgain" }));
    await wait(0);
    expect(refresh).toHaveBeenCalledOnce();
  });

  it("asks again after an expired token, which the browser renews", async () => {
    api.mockRejectedValueOnce(new ClientApiError(401, "expired", "session expired")).mockResolvedValue({ state: "ready" });
    render(<ProposalActions apiPath="/b" number={1} state="planning" canAct={false} />);
    await wait(2500);
    await wait(3500);
    expect(refresh).toHaveBeenCalledOnce();
  });
});

describe("QueryInput", () => {
  it("takes the address's value without losing the focus or what is being typed", () => {
    const field = (value: string) => (
      <form>
        <QueryInput value={value} aria-label="q" />
      </form>
    );
    const { rerender } = render(field(""));
    const input = screen.getByLabelText<HTMLInputElement>("q");
    input.focus();
    fireEvent.input(input, { target: { value: "one" } });
    fireEvent.submit(input.form!);
    rerender(field("one"));
    expect(document.activeElement).toBe(input);
    rerender(field("two"));
    expect(input.value).toBe("two");
    fireEvent.input(input, { target: { value: "three" } });
    rerender(field("four"));
    expect(input.value).toBe("three");
  });
});
