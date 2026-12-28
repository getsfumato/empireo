/** @vitest-environment jsdom */
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const t = Object.assign((key: string) => key, { rich: (key: string) => key, has: () => true });
const router = { refresh: vi.fn() };
const api = vi.hoisted(() => vi.fn());
vi.mock("next-intl", () => ({ useTranslations: () => t }));
vi.mock("@/i18n/navigation", () => ({ useRouter: () => router }));
vi.mock("@/lib/client-api", async (original) => ({ ...(await original<object>()), clientApi: api }));

import { ClientApiError } from "@/lib/client-api";

import { EditProject } from "./EditProject";

const project = { owner: "ana", slug: "ops", name: "Ops", description: null, brains: 1, linked: 0 };
const open = () => fireEvent.click(screen.getByRole("button", { name: "edit" }));
const save = async () => {
  fireEvent.click(screen.getByRole("button", { name: "save" }));
  await act(async () => {});
};

beforeEach(() => {
  api.mockReset();
  router.refresh.mockReset();
});
afterEach(cleanup);

it("saves the name and the description, then closes", async () => {
  api.mockResolvedValue({ ...project, name: "Operations", description: "" });
  render(<EditProject project={project} />);
  open();
  fireEvent.change(screen.getByLabelText("name"), { target: { value: "Operations" } });
  await save();
  const [path, init] = api.mock.calls[0];
  expect(path).toContain("/ana/ops");
  expect(JSON.parse(init.body)).toEqual({ name: "Operations", description: "" });
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(router.refresh).toHaveBeenCalledOnce();
  // opened again before the page has the new project
  open();
  expect(screen.getByLabelText<HTMLInputElement>("name").value).toBe("Operations");
});

it("keeps what was typed when the save fails, and forgets it when the dialog is cancelled", async () => {
  api.mockRejectedValue(new ClientApiError(500, "error", "boom"));
  render(<EditProject project={project} />);
  open();
  fireEvent.change(screen.getByLabelText("name"), { target: { value: "Operations" } });
  await save();
  expect(screen.getByRole("alert")).toBeTruthy();
  expect(screen.getByLabelText<HTMLInputElement>("name").value).toBe("Operations");
  fireEvent.click(screen.getByRole("button", { name: "cancel" }));
  open();
  expect(screen.getByLabelText<HTMLInputElement>("name").value).toBe("Ops");
});

it("sends once, and stays open and unchanged while it is saving", async () => {
  api.mockReturnValue(new Promise(() => {}));
  render(<EditProject project={project} />);
  open();
  const field = screen.getByLabelText<HTMLInputElement>("name");
  await save();
  fireEvent.submit(field.form!);
  fireEvent.keyDown(field, { key: "Escape" });
  expect(api).toHaveBeenCalledOnce();
  expect(screen.getByRole("dialog")).toBeTruthy();
  expect(field.readOnly).toBe(true);
});
