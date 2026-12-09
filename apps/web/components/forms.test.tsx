/** @vitest-environment jsdom */
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("next-intl", () => ({
  useTranslations: () => (key: string, values?: Record<string, string>) => (values?.handle ? `${key} ${values.handle}` : key),
}));

vi.mock("@/i18n/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }),
}));

vi.mock("@/lib/client-api", () => {
  class ClientApiError extends Error {
    status: number;
    code: string;
    constructor(status: number, code: string, message: string) {
      super(message);
      this.name = "ClientApiError";
      this.status = status;
      this.code = code;
    }
  }
  return { clientApi: vi.fn(), ClientApiError };
});

import { ClientApiError, clientApi } from "@/lib/client-api";

import { Members } from "./Members";
import { OnboardingForm } from "./OnboardingForm";

const api = vi.mocked(clientApi);

afterEach(() => {
  cleanup();
  api.mockReset();
});

describe("onboarding", () => {
  beforeEach(() => {
    render(<OnboardingForm suggested="" />);
  });

  it("does not confirm or post an invalid handle", () => {
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "A_B" } });
    fireEvent.click(screen.getByRole("button", { name: "submit" }));
    fireEvent.submit(input.closest("form")!);
    fireEvent.change(input, { target: { value: "a" } });
    fireEvent.submit(input.closest("form")!);
    fireEvent.change(input, { target: { value: "a".repeat(40) } });
    fireEvent.submit(input.closest("form")!);
    expect(api).not.toHaveBeenCalled();
    expect(screen.queryByRole("button", { name: "confirm" })).toBeNull();
    expect(screen.queryByText("namespace")).toBeNull();
  });

  it("shows the namespace and posts only after confirming", async () => {
    let rejectRequest: (reason: unknown) => void = () => {};
    api.mockImplementation(
      () =>
        new Promise((_, reject) => {
          rejectRequest = reject;
        }),
    );
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "ada" } });
    fireEvent.click(screen.getByRole("button", { name: "submit" }));
    expect(api).not.toHaveBeenCalled();
    expect(screen.getByText("empireo.sh/ada")).toBeTruthy();
    expect(screen.getByText("namespace")).toBeTruthy();
    expect(document.activeElement).toBe(screen.getByRole("heading", { name: "confirmTitle" }));

    fireEvent.click(screen.getByRole("button", { name: "confirm" }));
    expect(screen.getByRole("button", { name: "confirm" }).getAttribute("aria-busy")).toBe("true");
    expect(api).toHaveBeenCalledTimes(1);
    expect(api).toHaveBeenCalledWith("/me/onboarding", { method: "POST", body: JSON.stringify({ handle: "ada" }) });

    rejectRequest(new ClientApiError(409, "duplicate", "That handle is taken"));
    expect((await screen.findByRole("alert")).textContent).toContain("That handle is taken");

    fireEvent.click(screen.getByRole("button", { name: "back" }));
    const input = screen.getByRole("textbox");
    const alert = screen.getByRole("alert");
    expect(document.activeElement).toBe(input);
    expect(alert.textContent).toContain("That handle is taken");
    expect(input.getAttribute("aria-invalid")).toBe("true");
    expect(input.getAttribute("aria-describedby")).toBe(alert.id);
  });
});

describe("members", () => {
  const member = { handle: "bea", role: "maintainer", display_name: null, avatar_url: null };

  function renderMembers() {
    render(<Members owner="ada" project="p" initial={[member]} isOwner />);
  }

  it("deletes only on the second click, and cancel restores the row", async () => {
    api.mockResolvedValue([]);
    renderMembers();
    fireEvent.click(screen.getByRole("button", { name: "removeNamed bea" }));
    expect(api).not.toHaveBeenCalled();
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "confirmNamed bea" }));
    fireEvent.click(screen.getByRole("button", { name: "cancelNamed bea" }));
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "removeNamed bea" }));
    expect(screen.queryByRole("button", { name: "confirmNamed bea" })).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "removeNamed bea" }));
    fireEvent.click(screen.getByRole("button", { name: "confirmNamed bea" }));
    expect(api).toHaveBeenCalledWith("/projects/ada/p/members/bea", { method: "DELETE" });
  });

  it("does not mark the add field when a removal fails", async () => {
    api.mockRejectedValue(new ClientApiError(409, "member", "Still a member"));
    renderMembers();
    fireEvent.click(screen.getByRole("button", { name: "removeNamed bea" }));
    fireEvent.click(screen.getByRole("button", { name: "confirmNamed bea" }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("Still a member");
    expect(screen.getByRole("textbox").hasAttribute("aria-invalid")).toBe(false);
  });

  it("announces an unknown handle", async () => {
    api.mockRejectedValue(new ClientApiError(404, "unknown", "No such handle"));
    renderMembers();
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "nope" } });
    fireEvent.click(screen.getByRole("button", { name: "add" }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("No such handle");
    expect(alert.getAttribute("role")).toBe("alert");
    const input = screen.getByRole("textbox");
    expect(input.getAttribute("aria-invalid")).toBe("true");
    expect(input.getAttribute("aria-describedby")).toBe(alert.id);
  });
});
