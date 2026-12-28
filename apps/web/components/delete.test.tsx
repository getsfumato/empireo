// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ api: vi.fn(), replace: vi.fn(), refresh: vi.fn() }));
vi.mock("next-intl", () => {
  const t = Object.assign((key: string) => key, { rich: (key: string) => key, has: () => false });
  return { useTranslations: () => t, useLocale: () => "en" };
});
vi.mock("@/i18n/navigation", () => ({ useRouter: () => ({ replace: mocks.replace, refresh: mocks.refresh }) }));
vi.mock("@/lib/client-api", async (load) => ({ ...(await load<object>()), clientApi: mocks.api }));

import { ClientApiError } from "@/lib/client-api";

import { DeleteBrain, DeleteProject } from "./Delete";

const settle = () => act(async () => {});
const hosted = { slug: "notes", provider: "hosted", repository: "localhost:5050/ana/work-notes" };
const type = (value: string) => fireEvent.change(screen.getByRole("textbox"), { target: { value } });
const send = () => fireEvent.submit(screen.getByRole<HTMLInputElement>("textbox").form!);

beforeEach(() => {
  for (const mock of Object.values(mocks)) mock.mockReset();
});
afterEach(cleanup);

describe("deleting a brain", () => {
  it("waits for its exact name, then leaves for the project", async () => {
    render(<DeleteBrain owner="ana" project="work" brain={hosted} />);
    fireEvent.click(screen.getByRole("button", { name: "brainOpen" }));
    type("note");
    send();
    expect(mocks.api).not.toHaveBeenCalled();
    type("notes");
    send();
    await settle();
    expect(mocks.api).toHaveBeenCalledWith("/b/ana/work/notes", { method: "DELETE" });
    expect(mocks.replace).toHaveBeenCalledWith("/ana/work");
  });

  it("stays, and says why, when the API refuses", async () => {
    mocks.api.mockRejectedValue(new ClientApiError(403, "forbidden", "only the owner deletes a brain"));
    render(<DeleteBrain owner="ana" project="work" brain={hosted} />);
    fireEvent.click(screen.getByRole("button", { name: "brainOpen" }));
    type("notes");
    send();
    await settle();
    expect(screen.getByRole("alert")).toBeTruthy();
    expect(mocks.replace).not.toHaveBeenCalled();
  });

  it("only speaks of unlinking one that lives elsewhere", () => {
    render(<DeleteBrain owner="ana" project="work" brain={{ ...hosted, provider: "external" }} />);
    fireEvent.click(screen.getByRole("button", { name: "unlinkOpen" }));
    expect(screen.getByText("keepsLinked")).toBeTruthy();
    expect(screen.queryByText("losesFiles")).toBeNull();
  });
});

it("says nothing of files when every brain of the project is linked, and waits for a save", () => {
  render(<DeleteProject owner="ana" project="work" brains={1} linked={1} disabled />);
  fireEvent.click(screen.getByRole("button", { name: "projectOpen" }));
  expect(screen.queryByText("losesFiles")).toBeNull();
  type("work");
  send();
  expect(mocks.api).not.toHaveBeenCalled();
});

it("deletes a project by its slug and leaves for the list", async () => {
  render(<DeleteProject owner="ana" project="work" brains={2} linked={1} />);
  fireEvent.click(screen.getByRole("button", { name: "projectOpen" }));
  expect(screen.getByText("keepsLinkedOnes") && screen.getByText("losesFiles")).toBeTruthy();
  type("work");
  send();
  await settle();
  expect(mocks.api).toHaveBeenCalledWith("/projects/ana/work", { method: "DELETE" });
  expect(mocks.replace).toHaveBeenCalledWith("/");
});
