/** @vitest-environment jsdom */
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { LandingTabs, type LandingTab } from "./LandingTabs";

const TABS: LandingTab[] = [
  { key: "brain", label: "Brain" },
  { key: "history", label: "History" },
  { key: "block", label: "A block" },
];

function mount() {
  return render(
    <div className="site" data-show="brain">
      <LandingTabs label="Example" tabs={TABS} />
    </div>,
  );
}

afterEach(cleanup);

describe("LandingTabs", () => {
  it("starts on the first tab and leaves the page on its view", () => {
    const { container } = mount();
    expect(screen.getByRole("tab", { name: "Brain" }).getAttribute("aria-selected")).toBe("true");
    expect(container.querySelector(".site")?.getAttribute("data-show")).toBe("brain");
  });

  it("switches the page's view with the tab", () => {
    const { container } = mount();
    fireEvent.click(screen.getByRole("tab", { name: "A block" }));
    expect(screen.getByRole("tab", { name: "A block" }).getAttribute("aria-selected")).toBe("true");
    expect(screen.getByRole("tab", { name: "Brain" }).getAttribute("aria-selected")).toBe("false");
    expect(container.querySelector(".site")?.getAttribute("data-show")).toBe("block");
  });

  it("moves between tabs with the arrow keys and wraps around", () => {
    const { container } = mount();
    fireEvent.keyDown(screen.getByRole("tablist"), { key: "ArrowLeft" });
    expect(screen.getByRole("tab", { name: "A block" }).getAttribute("aria-selected")).toBe("true");
    expect(document.activeElement).toBe(screen.getByRole("tab", { name: "A block" }));
    fireEvent.keyDown(screen.getByRole("tablist"), { key: "ArrowRight" });
    expect(container.querySelector(".site")?.getAttribute("data-show")).toBe("brain");
  });
});
