/** @vitest-environment jsdom */
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// a key renders as itself followed by its values, so a test can see both what was said and what it was said about;
// `has` knows only the error codes a test names, as the Errors catalogue would
const KNOWN_ERRORS = new Set(["handle_taken", "roles.maintainer", "roles.reader", "roles.owner"]);
vi.mock("next-intl", () => ({
  useTranslations: () =>
    Object.assign((key: string, values?: Record<string, unknown>) => (values ? [key, ...Object.values(values)].join(" ") : key), {
      has: (key: string) => KNOWN_ERRORS.has(key),
    }),
  useFormatter: () => ({ dateTime: () => "", relativeTime: () => "" }),
}));

vi.mock("@/i18n/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }),
  Link: ({ href, children, className }: { href: string; children: ReactNode; className?: string }) => (
    <a href={href} className={className}>
      {children}
    </a>
  ),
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

import { BrainSettings } from "./BrainSettings";
import { Credentials } from "./Credentials";
import { LinkBrainForm } from "./LinkBrainForm";
import { Members } from "./Members";
import { NewBrainForm } from "./NewBrainForm";
import { NewProjectForm } from "./NewProjectForm";
import { NewProposalForm } from "./NewProposalForm";
import { OnboardingForm } from "./OnboardingForm";
import { ProposalActions } from "./ProposalActions";
import { SshKeys } from "./SshKeys";
import { Tokens } from "./Tokens";

const api = vi.mocked(clientApi);

// the plate of an empty list watches whether it is on screen; jsdom has no IntersectionObserver
vi.stubGlobal(
  "IntersectionObserver",
  class {
    observe() {}
    unobserve() {}
    disconnect() {}
  },
);

afterEach(() => {
  cleanup();
  api.mockReset();
});

describe("onboarding", () => {
  beforeEach(() => {
    render(<OnboardingForm suggested="" registryHost="localhost:5050" />);
  });

  it("lowercases capitals and refuses a handle outside the grammar", () => {
    const input = screen.getByRole("textbox") as HTMLInputElement;
    expect(input.getAttribute("autocapitalize")).toBe("none");
    fireEvent.change(input, { target: { value: "A_B" } });
    expect(input.value).toBe("a_b");
    fireEvent.click(screen.getByRole("button", { name: "submit" }));
    expect(api).not.toHaveBeenCalled();
    expect(within(screen.getByRole("dialog")).getByText("empireo.studio/a_b")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "back" }));
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "a..b" } });
    fireEvent.submit(screen.getByRole("textbox").closest("form")!);
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "a" } });
    fireEvent.submit(screen.getByRole("textbox").closest("form")!);
    expect(api).not.toHaveBeenCalled();
    expect(screen.queryByRole("button", { name: "confirm" })).toBeNull();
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
    // the confirmation is a dialog over the form: it names what the handle becomes and takes the focus
    const dialog = screen.getByRole("dialog", { name: "confirmTitle" });
    expect(within(dialog).getByText("empireo.studio/ada")).toBeTruthy();
    expect(within(dialog).getByText("localhost:5050/ada")).toBeTruthy();
    expect(within(dialog).getByText("namespace")).toBeTruthy();
    expect(within(dialog).getByText("subject")).toBeTruthy();
    await waitFor(() => expect(dialog.contains(document.activeElement)).toBe(true));
    expect(screen.queryByRole("textbox")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "confirm" }));
    // while the request is out the same button says so
    expect(screen.getByRole("button", { name: /saving$/ }).getAttribute("aria-busy")).toBe("true");
    expect(api).toHaveBeenCalledTimes(1);
    expect(api).toHaveBeenCalledWith("/me/onboarding", { method: "POST", body: JSON.stringify({ handle: "ada" }) });

    rejectRequest(new ClientApiError(409, "handle_taken", "That handle is taken"));
    const input = await screen.findByRole("textbox");
    const alert = screen.getByRole("alert");
    // a code the catalogue knows is said in the reader's language, not in the API's
    expect(alert.textContent?.startsWith("handle_taken")).toBe(true);
    expect(alert.textContent).not.toContain("unmapped");
    await waitFor(() => expect(document.activeElement).toBe(input));
    expect(input.getAttribute("aria-invalid")).toBe("true");
    expect(input.getAttribute("aria-describedby")).toBe(alert.id);
    expect(screen.queryByRole("button", { name: "confirm" })).toBeNull();
  });

  it("keeps a non-handle failure on the confirmation", async () => {
    api.mockRejectedValue(new ClientApiError(500, "error", "The registry is down"));
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "ada" } });
    fireEvent.click(screen.getByRole("button", { name: "submit" }));
    fireEvent.click(screen.getByRole("button", { name: "confirm" }));
    // a failure on the API's side says so in the reader's language
    expect((await screen.findByRole("alert")).textContent).toContain("server");
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(screen.getByRole("heading", { name: "confirmTitle" })).toBeTruthy();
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
    expect(screen.getByRole("group", { name: "confirmNamed bea" }).textContent).toContain("removeWhy bea");
    fireEvent.click(screen.getByRole("button", { name: "cancelNamed removeNamed bea" }));
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "removeNamed bea" }));
    expect(screen.queryByRole("button", { name: "confirmNamed bea" })).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "removeNamed bea" }));
    fireEvent.click(screen.getByRole("button", { name: "confirmNamed bea" }));
    expect(api).toHaveBeenCalledWith("/projects/ada/p/members/bea", { method: "DELETE" });
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole("heading", { name: "title" })));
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

  it("names a member's role in the reader's language, keeps an unknown one as is, and explains the chosen role", () => {
    render(<Members owner="ada" project="p" initial={[member, { ...member, handle: "cy", role: "auditor" }]} isOwner />);
    const rows = screen.getAllByRole("listitem");
    expect(rows[0].textContent).toContain("roles.maintainer");
    expect(rows[1].textContent).toContain("auditor");
    const select = screen.getByRole("combobox");
    const help = document.getElementById(select.getAttribute("aria-describedby") ?? "");
    expect(help?.textContent).toBe("rolesHelp.reader");
    fireEvent.change(select, { target: { value: "maintainer" } });
    expect(help?.textContent).toBe("rolesHelp.maintainer");
  });

  it("announces an unknown handle", async () => {
    api.mockRejectedValue(new ClientApiError(404, "unknown", "No such handle"));
    renderMembers();
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "nope" } });
    fireEvent.click(screen.getByRole("button", { name: "add" }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("No such handle");
    const input = screen.getByRole("textbox");
    expect(input.getAttribute("aria-invalid")).toBe("true");
    expect(input.getAttribute("aria-describedby")).toBe(alert.id);
  });

  it("confirms one row at a time and drops it after delete", async () => {
    const bea = { handle: "bea", role: "maintainer", display_name: null, avatar_url: null };
    const cio = { handle: "cio", role: "reader", display_name: null, avatar_url: null };
    api.mockImplementation(async (path) => (String(path).endsWith("/bea") ? undefined : [cio]));
    render(<Members owner="ada" project="p" initial={[bea, cio]} isOwner />);
    fireEvent.click(screen.getByRole("button", { name: "removeNamed bea" }));
    fireEvent.click(screen.getByRole("button", { name: "removeNamed cio" }));
    expect(screen.getByRole("button", { name: "confirmNamed cio" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "confirmNamed bea" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "cancelNamed removeNamed cio" }));
    expect(screen.getByRole("button", { name: "removeNamed bea" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "removeNamed cio" })).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "removeNamed bea" }));
    fireEvent.click(screen.getByRole("button", { name: "confirmNamed bea" }));
    await waitFor(() => expect(screen.queryByText("bea")).toBeNull());
    expect(screen.getByText("cio")).toBeTruthy();
    expect(screen.getByRole("button", { name: "removeNamed cio" })).toBeTruthy();
    expect(api).toHaveBeenCalledWith("/projects/ada/p/members/bea", { method: "DELETE" });
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole("heading", { name: "title" })));
  });

  it("does not drop another row's confirm when a delete finishes", async () => {
    const bea = { handle: "bea", role: "maintainer", display_name: null, avatar_url: null };
    const cio = { handle: "cio", role: "reader", display_name: null, avatar_url: null };
    let finish: () => void = () => {};
    const deleting = new Promise<void>((resolve) => {
      finish = resolve;
    });
    api.mockImplementation((path) => (String(path).endsWith("/bea") ? deleting.then(() => undefined) : Promise.resolve([cio])));
    render(<Members owner="ada" project="p" initial={[bea, cio]} isOwner />);
    fireEvent.click(screen.getByRole("button", { name: "removeNamed bea" }));
    fireEvent.click(screen.getByRole("button", { name: "confirmNamed bea" }));
    fireEvent.click(screen.getByRole("button", { name: "removeNamed cio" }));
    expect(screen.getByRole("button", { name: "confirmNamed cio" })).toBeTruthy();
    finish();
    await waitFor(() => expect(screen.queryByText("bea")).toBeNull());
    expect(screen.getByRole("button", { name: "confirmNamed cio" })).toBeTruthy();
  });
});

const brain = {
  id: "1",
  slug: "lab",
  description: "A lab",
  visibility: "private" as const,
  provider: "empireo",
  repository: "ada/p-lab",
  default_tag: "latest",
  created_at: "2026-01-01T00:00:00Z",
  head: null,
};

describe("form alerts", () => {
  const forms: { name: string; show: () => void }[] = [
    { name: "project", show: () => render(<NewProjectForm handle="ada" registryHost="localhost:5050" />) },
    { name: "brain", show: () => render(<NewBrainForm owner="ada" project="p" registryHost="localhost:5050" />) },
    { name: "link", show: () => render(<LinkBrainForm owner="ada" project="p" credentials={[]} />) },
    { name: "settings", show: () => render(<BrainSettings owner="ada" project="p" brain={brain} />) },
    { name: "proposal", show: () => render(<NewProposalForm base="/ada/p/lab" apiPath="/b/ada/p/lab" defaultBranch="main" />) },
    { name: "keys", show: () => render(<SshKeys initial={[]} githubLogin={null} />) },
    { name: "tokens", show: () => render(<Tokens initial={[]} handle="ada" registryHost="localhost:5050" />) },
    { name: "credentials", show: () => render(<Credentials initial={[]} />) },
  ];

  it.each(forms)("points $name at the alert", async ({ show }) => {
    api.mockRejectedValue(new ClientApiError(422, "no", "no"));
    show();
    fireEvent.submit(document.querySelector("form")!);
    const alert = await screen.findByRole("alert");
    expect(document.querySelector("[aria-describedby]")?.getAttribute("aria-describedby")).toBe(alert.id);
  });

  it("announces a proposal action without marking a field", async () => {
    api.mockRejectedValue(new ClientApiError(422, "no", "no"));
    render(<ProposalActions apiPath="/b/ada/p/lab" number={1} state="planned" canAct />);
    fireEvent.click(screen.getByRole("button", { name: "close" }));
    expect(api).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "closeConfirm" }));
    expect((await screen.findByRole("alert")).textContent).toContain("unmapped no");
    expect(document.querySelector("[aria-invalid]")).toBeNull();
  });

  it("keeps a failed revoke on its row", async () => {
    api.mockRejectedValue(new ClientApiError(422, "no", "no"));
    render(
      <Tokens
        initial={[{ id: "t1", name: "laptop", prefix: "emp", scopes: ["registry:read"], created_at: "2026-01-01T00:00:00Z", expires_at: null, last_used_at: null, revoked_at: null, live: true }]}
        handle="ada"
        registryHost="localhost:5050"
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "revokeNamed laptop" }));
    expect(api).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "revokeConfirm" }));
    const alert = await screen.findByRole("alert");
    expect(document.querySelector(".items")?.contains(alert)).toBe(true);
    expect(screen.getByRole("textbox").hasAttribute("aria-invalid")).toBe(false);
  });

  it("does not mark the description when a sync fails", async () => {
    api.mockRejectedValue(new ClientApiError(422, "no", "no"));
    render(<BrainSettings owner="ada" project="p" brain={brain} />);
    fireEvent.click(screen.getByRole("button", { name: "sync" }));
    expect((await screen.findByRole("alert")).textContent).toContain("no");
    for (const input of screen.getAllByRole("textbox")) expect(input.hasAttribute("aria-invalid")).toBe(false);
  });
});

describe("irreversible actions ask first", () => {
  const token = { id: "t1", name: "laptop", prefix: "emp", scopes: ["registry:read"], created_at: "2026-01-01T00:00:00Z", expires_at: null, last_used_at: null, revoked_at: null, live: true };

  it("says what revoking does, and cancel or Escape put the focus back", () => {
    render(<Tokens initial={[token]} handle="ada" registryHost="localhost:5050" />);
    fireEvent.click(screen.getByRole("button", { name: "revokeNamed laptop" }));
    expect(screen.getByRole("group", { name: "revokeConfirm" }).textContent).toContain("revokeWhy emp");
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "revokeConfirm" }));
    fireEvent.click(screen.getByRole("button", { name: "cancelNamed revokeNamed laptop" }));
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "revokeNamed laptop" }));

    fireEvent.click(screen.getByRole("button", { name: "revokeNamed laptop" }));
    fireEvent.keyDown(screen.getByRole("button", { name: "revokeConfirm" }), { key: "Escape" });
    expect(screen.queryByRole("group", { name: "revokeConfirm" })).toBeNull();
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "revokeNamed laptop" }));
    expect(api).not.toHaveBeenCalled();
  });

  it("sends one request however often the confirm is pressed", async () => {
    let finish: () => void = () => {};
    api.mockImplementation((_path, init) => (init?.method === "DELETE" ? new Promise<void>((resolve) => (finish = resolve)) : Promise.resolve([])));
    render(<Tokens initial={[token]} handle="ada" registryHost="localhost:5050" />);
    fireEvent.click(screen.getByRole("button", { name: "revokeNamed laptop" }));
    fireEvent.click(screen.getByRole("button", { name: "revokeConfirm" }));
    expect(screen.getByRole("button", { name: /revoking/ }).getAttribute("aria-busy")).toBe("true");
    fireEvent.click(screen.getByRole("button", { name: /revoking/ }));
    expect(api).toHaveBeenCalledTimes(1);
    finish();
    await waitFor(() => expect(api).toHaveBeenCalledTimes(2));
  });

  it("names how many linked brains lose a credential", () => {
    const credential = { id: "c1", host: "docker.io", username: "ada", label: null, created_at: "2026-01-01T00:00:00Z", last_used_at: null, brains: 2 };
    render(<Credentials initial={[credential]} />);
    fireEvent.click(screen.getByRole("button", { name: "removeNamed docker.io" }));
    expect(screen.getByRole("group", { name: "removeConfirm" }).textContent).toContain("removeWhy 2 docker.io");
  });

  it("asks before a private brain goes public, and saves only on confirm", async () => {
    api.mockResolvedValue({});
    render(<BrainSettings canPublish owner="ada" project="p" brain={brain} />);
    fireEvent.click(screen.getByRole("radio", { name: /public/ }));
    fireEvent.submit(document.querySelector("form")!);
    expect(api).not.toHaveBeenCalled();
    expect(screen.getByRole("group", { name: "publicConfirm" }).textContent).toContain("publicWhy ada/p-lab");
    fireEvent.click(screen.getByRole("button", { name: "publicConfirm" }));
    await waitFor(() => expect(api).toHaveBeenCalledWith("/b/ada/p/lab", expect.objectContaining({ method: "PATCH" })));
  });

  it("describes the confirm with its consequence", () => {
    render(<Tokens initial={[token]} handle="ada" registryHost="localhost:5050" />);
    fireEvent.click(screen.getByRole("button", { name: "revokeNamed laptop" }));
    const confirm = screen.getByRole("button", { name: "revokeConfirm" });
    expect(document.getElementById(confirm.getAttribute("aria-describedby")!)?.textContent).toBe("revokeWhy emp");
  });

  it("keeps the focus while busy and hands it to the list once the row is gone", async () => {
    let finish: () => void = () => {};
    api.mockImplementation((_path, init) => (init?.method === "DELETE" ? new Promise<void>((resolve) => (finish = resolve)) : Promise.resolve([])));
    render(<Tokens initial={[token]} handle="ada" registryHost="localhost:5050" />);
    fireEvent.click(screen.getByRole("button", { name: "revokeNamed laptop" }));
    fireEvent.click(screen.getByRole("button", { name: "revokeConfirm" }));
    const busy = screen.getByRole("button", { name: /revoking/ });
    expect(busy.hasAttribute("disabled")).toBe(false);
    expect(document.activeElement).toBe(busy);
    finish();
    await waitFor(() => expect(document.activeElement?.getAttribute("aria-live")).toBe("polite"));
  });

  it("says the change went through when only the refreshed list failed", async () => {
    api.mockImplementation((_path, init) => (init?.method === "DELETE" ? Promise.resolve() : Promise.reject(new ClientApiError(502, "error", "down"))));
    render(<Tokens initial={[token]} handle="ada" registryHost="localhost:5050" />);
    fireEvent.click(screen.getByRole("button", { name: "revokeNamed laptop" }));
    fireEvent.click(screen.getByRole("button", { name: "revokeConfirm" }));
    expect((await screen.findByRole("alert")).textContent).toBe("reloadFailed");
  });

  it("gives the focus back to Close when closing fails, and holds Re-plan while it asks", async () => {
    api.mockRejectedValue(new ClientApiError(409, "finished", "already closed"));
    render(<ProposalActions apiPath="/b/ada/p/lab" number={1} state="planned" canAct />);
    fireEvent.click(screen.getByRole("button", { name: "close" }));
    expect((screen.getByRole("button", { name: "replan" }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "closeConfirm" }));
    await screen.findByRole("alert");
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole("button", { name: "close" })));
  });

  it("withdraws the public question when the choice goes back to private, and returns to Save", () => {
    render(<BrainSettings canPublish owner="ada" project="p" brain={brain} />);
    fireEvent.click(screen.getByRole("radio", { name: /public/ }));
    fireEvent.submit(document.querySelector("form")!);
    fireEvent.keyDown(screen.getByRole("button", { name: "publicConfirm" }), { key: "Escape" });
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "save" }));
    fireEvent.submit(document.querySelector("form")!);
    fireEvent.click(screen.getByRole("radio", { name: /private/ }));
    expect(screen.queryByRole("group", { name: "publicConfirm" })).toBeNull();
    expect(api).not.toHaveBeenCalled();
  });

  it("names who receives scanned pages, and sends that name with the yes", async () => {
    api.mockResolvedValue({});
    render(<BrainSettings canPublish owner="ada" project="p" brain={brain} ocr={{ recipient: "openrouter", enabled: false }} />);
    fireEvent.submit(document.querySelector("form")!);
    await waitFor(() => expect(api).toHaveBeenCalledTimes(1));
    expect(JSON.parse(String(api.mock.calls[0][1]?.body))).toHaveProperty("ocr_recipient", "");
    await waitFor(() => expect(screen.getByRole("button", { name: "save" })).toBeTruthy());
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.submit(document.querySelector("form")!);
    await waitFor(() => expect(api).toHaveBeenCalledTimes(2));
    expect(JSON.parse(String(api.mock.calls[1][1]?.body)).ocr_recipient).toBe("openrouter");
  });

  it("does not carry a yes over to another recipient", async () => {
    api.mockResolvedValue({});
    const { rerender } = render(<BrainSettings canPublish owner="ada" project="p" brain={brain} ocr={{ recipient: "openrouter", enabled: true }} />);
    rerender(<BrainSettings canPublish owner="ada" project="p" brain={brain} ocr={{ recipient: "other.example", enabled: false }} />);
    expect((screen.getByRole("checkbox") as HTMLInputElement).checked).toBe(false);
    fireEvent.submit(document.querySelector("form")!);
    await waitFor(() => expect(api).toHaveBeenCalledTimes(1));
    expect(JSON.parse(String(api.mock.calls[0][1]?.body)).ocr_recipient).toBe("");
  });

  it("follows a yes withdrawn elsewhere", () => {
    const { rerender } = render(<BrainSettings canPublish owner="ada" project="p" brain={brain} ocr={{ recipient: "openrouter", enabled: true }} />);
    rerender(<BrainSettings canPublish owner="ada" project="p" brain={brain} ocr={{ recipient: "openrouter", enabled: false }} />);
    expect((screen.getByRole("checkbox") as HTMLInputElement).checked).toBe(false);
  });

  it("leaves scanned pages to the owner, and says nothing without a model", () => {
    const { rerender } = render(<BrainSettings owner="ada" project="p" brain={brain} ocr={{ recipient: "openrouter", enabled: true }} />);
    expect((screen.getByRole("checkbox") as HTMLInputElement).disabled).toBe(true);
    rerender(<BrainSettings owner="ada" project="p" brain={brain} ocr={null} />);
    expect(screen.queryByRole("checkbox")).toBeNull();
  });

  it("saves a private brain's description without asking", async () => {
    api.mockResolvedValue({});
    render(<BrainSettings canPublish owner="ada" project="p" brain={brain} />);
    fireEvent.submit(document.querySelector("form")!);
    await waitFor(() => expect(api).toHaveBeenCalledTimes(1));
    expect(screen.queryByRole("group", { name: "publicConfirm" })).toBeNull();
  });
});

describe("link a brain", () => {
  it("sends no credential once the repository moves to a host it was not saved for", async () => {
    api.mockResolvedValue({ slug: "lab", index_errors: {} });
    const docker = { id: "c1", host: "docker.io", username: "ada", label: null, created_at: "2026-01-01T00:00:00Z", last_used_at: null, brains: 0 };
    render(<LinkBrainForm owner="ada" project="p" credentials={[docker]} />);
    const repository = screen.getAllByRole("textbox")[0];
    fireEvent.change(repository, { target: { value: "docker.io/ada/lab" } });
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "c1" } });
    fireEvent.change(repository, { target: { value: "ghcr.io/ada/lab" } });
    expect((screen.getByRole("combobox") as HTMLSelectElement).value).toBe("");
    fireEvent.submit(document.querySelector("form")!);
    await waitFor(() => expect(api).toHaveBeenCalled());
    expect(JSON.parse(api.mock.calls[0][1]!.body as string).credential_id).toBeNull();
  });
});

describe("proving a key", () => {
  const key = { id: "k1", fingerprint: "SHA256:abc", key_type: "ssh-ed25519", public_key: "", title: null, source: "manual", created_at: "2026-12-27T10:00:00Z", verified_at: null, proof_command: "printf x | ssh-keygen" };

  it("opens under the key, sends the signature and shows it verified", async () => {
    render(<SshKeys initial={[key]} githubLogin={null} />);
    expect(screen.getByText("unverified")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "verifyNamed SHA256:abc" }));
    api.mockResolvedValue({ ...key, verified_at: "2026-12-27T10:05:00Z", proof_command: null });
    fireEvent.change(screen.getByLabelText("proofPaste"), { target: { value: "SIG" } });
    fireEvent.submit(screen.getByRole("form", { name: "verifyNamed SHA256:abc" }));
    await screen.findByText("verified");
    expect(api).toHaveBeenCalledWith("/me/ssh-keys/k1/verify", { method: "POST", body: JSON.stringify({ signature: "SIG" }) });
    expect(screen.queryByRole("button", { name: "verifyNamed SHA256:abc" })).toBeNull();
    expect(screen.getByRole("status").textContent).toBe("proved SHA256:abc");
  });

  it("keeps the signature when it is refused, and gives the focus back on cancel", async () => {
    render(<SshKeys initial={[key]} githubLogin={null} />);
    const open = screen.getByRole("button", { name: "verifyNamed SHA256:abc" });
    fireEvent.click(open);
    api.mockRejectedValue(new ClientApiError(422, "no", "no"));
    const box = screen.getByLabelText<HTMLTextAreaElement>("proofPaste");
    fireEvent.change(box, { target: { value: "SIG" } });
    fireEvent.submit(screen.getByRole("form", { name: "verifyNamed SHA256:abc" }));
    await screen.findByRole("alert");
    expect(box.value).toBe("SIG");
    fireEvent.click(screen.getByRole("button", { name: "cancel" }));
    expect(document.activeElement).toBe(open);
  });

  it("does not close another key's form when a slow answer arrives", async () => {
    render(<SshKeys initial={[key, { ...key, id: "k2", fingerprint: "SHA256:def" }]} githubLogin={null} />);
    fireEvent.click(screen.getByRole("button", { name: "verifyNamed SHA256:abc" }));
    let answer: (value: unknown) => void = () => {};
    api.mockReturnValue(new Promise((resolve) => (answer = resolve)));
    fireEvent.change(screen.getByLabelText("proofPaste"), { target: { value: "SIG" } });
    fireEvent.submit(screen.getByRole("form", { name: "verifyNamed SHA256:abc" }));
    fireEvent.click(screen.getByRole("button", { name: "verifyNamed SHA256:def" }));
    fireEvent.change(screen.getByLabelText("proofPaste"), { target: { value: "OTHER" } });
    answer({ ...key, verified_at: "2026-12-27T10:05:00Z", proof_command: null });
    await screen.findByText("verified");
    expect(screen.getByLabelText<HTMLTextAreaElement>("proofPaste").value).toBe("OTHER");
  });

  it("says why a key of another type stays unverified", () => {
    render(<SshKeys initial={[{ ...key, key_type: "ssh-rsa", proof_command: null }]} githubLogin={null} />);
    expect(screen.getByText(/unverifiable/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /verifyNamed/ })).toBeNull();
  });
});
