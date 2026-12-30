/** @vitest-environment jsdom */
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next-intl", () => ({
  useTranslations: () =>
    Object.assign((key: string, values?: Record<string, unknown>) => (values ? [key, ...Object.values(values)].join(" ") : key), {
      has: (key: string) => key.startsWith("syncErrors."),
    }),
  useFormatter: () => ({ dateTime: () => "", relativeTime: () => "" }),
}));

vi.mock("@/i18n/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }),
  Link: ({ href, children }: { href: string; children: ReactNode }) => <a href={href}>{children}</a>,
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

import { clientApi } from "@/lib/client-api";

import { BrainRegistry } from "./BrainRegistry";
import { Credentials, type Credential, type RegistryOptions } from "./Credentials";

const api = vi.mocked(clientApi);

const options: RegistryOptions = {
  providers: ["dockerhub", "ghcr", "ecr", "harbor", "oci"],
  allowed_hosts: ["docker.io", "ghcr.io"],
  allow_custom_hosts: true,
  external_runtime_enabled: true,
};

const credential = (over: Partial<Credential> = {}): Credential => ({
  id: "c1",
  host: "docker.io",
  username: "ada",
  label: null,
  created_at: "2026-01-01T00:00:00Z",
  last_used_at: null,
  brains: 0,
  provider: "dockerhub",
  status: "active",
  can_pull: true,
  can_push: false,
  ...over,
});

afterEach(() => {
  cleanup();
  api.mockReset();
});

describe("registry connections", () => {
  it.each([
    ["dockerhub", "docker.io", false],
    ["ghcr", "ghcr.io", false],
    ["ecr", "", true],
    ["harbor", "", true],
    ["oci", "", true],
  ] as const)("shows the %s form", (provider, host, custom) => {
    render(<Credentials initial={[]} options={options} />);
    fireEvent.change(screen.getByRole("combobox"), { target: { value: provider } });
    expect(screen.getByText(`hints.${provider}`)).toBeTruthy();
    const hostField = document.querySelector('input[name="host"]') as HTMLInputElement;
    expect(hostField.value).toBe(host);
    expect(hostField.readOnly).toBe(!custom);
    if (provider === "ecr") expect(screen.getByText("accessKey")).toBeTruthy();
    if (provider === "harbor") expect(screen.getByText("robot")).toBeTruthy();
    if (provider === "oci") expect(screen.getByText("realmHosts")).toBeTruthy();
  });

  it("hides custom-host providers when the operator flag is off", () => {
    render(<Credentials initial={[]} options={{ ...options, allow_custom_hosts: false }} />);
    const values = [...screen.getByRole("combobox").querySelectorAll("option")].map((o) => o.value);
    expect(values).toEqual(["dockerhub", "ghcr", "ecr"]);
    expect(screen.getByText("customOff")).toBeTruthy();
  });

  it("offers Harbor and generic OCI for operator-allowed hosts when custom hosts are off", () => {
    render(
      <Credentials
        initial={[]}
        options={{ ...options, allow_custom_hosts: false, allowed_hosts: ["docker.io", "ghcr.io", "harbor.example.com"] }}
      />,
    );
    const values = [...screen.getByRole("combobox").querySelectorAll("option")].map((o) => o.value);
    expect(values).toEqual(["dockerhub", "ghcr", "ecr", "harbor", "oci"]);
    expect(screen.getByText("allowedHostsOnly")).toBeTruthy();
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "harbor" } });
    expect((document.querySelector('input[name="host"]') as HTMLInputElement).value).toBe("harbor.example.com");
  });

  it("labels unverified and failed credentials without calling them read-only", () => {
    render(
      <Credentials
        initial={[
          credential({ id: "u1", status: "unverified", can_pull: false, can_push: false }),
          credential({ id: "f1", host: "ghcr.io", provider: "oci", status: "auth_failed", can_pull: false, can_push: false }),
        ]}
        options={options}
      />,
    );
    expect(screen.getByText("notVerified")).toBeTruthy();
    expect(screen.getByText("noAccess")).toBeTruthy();
    expect(screen.queryByText("readOnly")).toBeNull();
    expect(screen.getByText("ghcr · ghcr.io · ada")).toBeTruthy();
  });

  it("uses the credential provider for rotate labels", () => {
    render(
      <Credentials
        initial={[credential({ host: "ghcr.io", provider: "ghcr" })]}
        options={options}
      />,
    );
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "ecr" } });
    fireEvent.click(screen.getByRole("button", { name: "rotate" }));
    expect(screen.getByRole("heading", { name: "rotateTitle" }).closest("form")?.textContent).toContain("username");
    expect(screen.getByRole("heading", { name: "rotateTitle" }).closest("form")?.textContent).not.toContain("accessKey");
  });

  it("saves a provider-aware credential and never echoes the token", async () => {
    api.mockResolvedValueOnce({}).mockResolvedValueOnce([]);
    render(<Credentials initial={[]} options={options} />);
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "ghcr" } });
    fireEvent.change(document.querySelector('input[name="username"]')!, { target: { value: "ada" } });
    fireEvent.change(document.querySelector('input[name="token"]')!, { target: { value: "ghp_secret" } });
    fireEvent.change(document.querySelector('input[name="repository"]')!, { target: { value: "acme/brain" } });
    fireEvent.submit(document.querySelector("form")!);
    await waitFor(() => expect(api).toHaveBeenCalled());
    const body = JSON.parse(String(api.mock.calls[0][1]?.body));
    expect(body).toMatchObject({ host: "ghcr.io", provider: "ghcr", repository: "acme/brain", token: "ghp_secret" });
    expect(screen.queryByDisplayValue("ghp_secret")).toBeNull();
  });

  it("tests a connection and rotates a token", async () => {
    api.mockImplementation(async (path) => (String(path).endsWith("/check") ? credential({ can_push: true }) : [credential({ can_push: true })]));
    render(<Credentials initial={[credential()]} options={options} />);
    expect(screen.getByText("readOnly")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "test" }));
    await waitFor(() => expect(api).toHaveBeenCalledWith("/me/registry-credentials/c1/check", expect.objectContaining({ method: "POST" })));
    expect(await screen.findByText("readWrite")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "rotate" }));
    fireEvent.change(document.querySelector('input[type="password"]')!, { target: { value: "new-secret" } });
    fireEvent.submit(screen.getByRole("heading", { name: "rotateTitle" }).closest("form")!);
    await waitFor(() =>
      expect(api).toHaveBeenCalledWith("/me/registry-credentials/c1", expect.objectContaining({ method: "PATCH" })),
    );
    expect(JSON.parse(String(api.mock.calls.find((call) => call[1]?.method === "PATCH")?.[1]?.body)).token).toBe("new-secret");
  });

  it("asks before deleting an in-use credential and then forces the delete", async () => {
    api.mockResolvedValue([]);
    render(<Credentials initial={[credential({ brains: 2, can_push: true })]} options={options} />);
    expect(screen.getByText("readWrite")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "removeNamed docker.io" }));
    expect(api).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "removeConfirm" }));
    await waitFor(() => expect(api).toHaveBeenCalledWith("/me/registry-credentials/c1?force=true", { method: "DELETE" }));
  });

  it("shows a missing ECR repository and an immutable tag", () => {
    render(
      <Credentials
        initial={[
          credential({ id: "e1", host: "123.dkr.ecr.us-east-1.amazonaws.com", provider: "ecr", last_error_code: "EXTERNAL_REPO_NOT_FOUND" }),
          credential({ id: "e2", host: "123.dkr.ecr.us-east-1.amazonaws.com", provider: "ecr", last_error_code: "EXTERNAL_TAG_IMMUTABLE" }),
        ]}
        options={options}
      />,
    );
    expect(screen.getByText("missingRepo")).toBeTruthy();
    expect(screen.getByText("immutableTag")).toBeTruthy();
  });
});

describe("linked brain registry settings", () => {
  const brain = {
    id: "1",
    slug: "lab",
    description: null,
    visibility: "private" as const,
    provider: "external",
    repository: "ghcr.io/ada/lab",
    default_tag: "latest",
    created_at: "2026-01-01T00:00:00Z",
    head: null,
    external_can_push: false,
    last_synced_at: null,
    sync_error_code: "auth_failed",
  };

  it("shows a read-only badge, sync error and webhook settings, and hides write controls", async () => {
    api.mockResolvedValue({ configured: false, url: "https://api.example/webhooks/registry/1", last_synced_at: null, sync_error_code: "auth_failed" });
    render(<BrainRegistry owner="ada" project="p" brain={brain} runtimeEnabled />);
    expect(screen.getByText("readOnly")).toBeTruthy();
    expect(screen.getByText("syncErrors.auth_failed")).toBeTruthy();
    expect(screen.queryByText("auth_failed")).toBeNull();
    expect(screen.queryByText("publication")).toBeNull();
    expect(await screen.findByText("webhookOff")).toBeTruthy();
    api.mockResolvedValueOnce({
      configured: true,
      url: "https://api.example/webhooks/registry/1",
      secret: "whsec_once",
      authorization_header: "Bearer whsec_once",
      last_synced_at: null,
      sync_error_code: null,
    });
    fireEvent.click(screen.getByRole("button", { name: "webhookCreate" }));
    expect(await screen.findByText("whsec_once")).toBeTruthy();
  });

  it("shows write controls and the tag-race warning only for a write-capable brain", async () => {
    api.mockResolvedValue({ configured: true, url: "https://api.example/webhooks/registry/1", last_synced_at: "2026-01-02T00:00:00Z", sync_error_code: null });
    render(<BrainRegistry owner="ada" project="p" brain={{ ...brain, external_can_push: true, sync_error_code: null }} runtimeEnabled />);
    expect(screen.getByText("readWrite")).toBeTruthy();
    expect(screen.getByText("publication")).toBeTruthy();
    expect(screen.getByText("raceHint")).toBeTruthy();
    expect(screen.getByRole("link", { name: "openSigning" }).getAttribute("href")).toBe("/settings/signing");
  });
});
