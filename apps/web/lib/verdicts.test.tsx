import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { authKind } from "@/components/Chip";
import { EmptyBrain } from "@/components/EmptyBrain";
import { NotInstalledNoteView } from "@/components/NotInstalledNote";
import { Stamp } from "@/components/Stamp";
import type { BrainOut, InstallOut } from "@/lib/api";
import { authenticityOf, integrityOf } from "@/lib/brains";
import { stateKind } from "@/lib/proposals";
import en from "@/messages/en.json";
import es from "@/messages/es.json";

const STATES = ["open", "planning", "planned", "blocked", "merged", "closed", "failed"] as const;

function brain(install: InstallOut | null, authenticity: string, installed: boolean): BrainOut {
  return {
    owner: "ada",
    project: "p",
    role: "reader",
    head: {
      tag: "latest",
      branch: "main",
      manifest_digest: "sha256:" + "ab".repeat(32),
      snapshot_digest: "sha256:" + "cd".repeat(32),
      protocol_version: 1,
      trust_root_digest: null,
      module_summary: {},
      history_count: 1,
      authenticity,
      signers: [],
      resolved_at: "2026-01-01T00:00:00Z",
    },
    snapshot: null,
    signatures: [],
    trust_root: [],
    tags: [],
    pull_reference: "localhost/ada/p-b",
    install:
      install && installed
        ? {
            ...install,
            authenticity: { state: authenticity, signatures: [], findings: [] },
          }
        : install,
    brain: {
      id: "1",
      slug: "b",
      description: null,
      visibility: "private",
      provider: "hosted",
      repository: "localhost/ada/p-b",
      default_tag: "latest",
      created_at: "2026-01-01T00:00:00Z",
      head: null,
    },
  };
}

/** The two seals the overview renders. Integrity is chosen by `integrityOf` alone; authenticity by `authenticityOf`. */
function twoStamps(data: BrainOut) {
  const integrity = integrityOf(data.install);
  const auth = authenticityOf(data);
  return [
    { label: "integrity" as const, kind: integrity.kind, verdict: integrity.status },
    { label: "authenticity" as const, kind: authKind(auth.state), verdict: auth.state },
  ];
}

describe("integrity and authenticity stay two stamps", () => {
  it("chooses intact, failed, or not installed without reading authenticity", () => {
    expect(integrityOf({ state: "ready", integrity: true })).toEqual({ status: "intact", kind: "ok" });
    expect(integrityOf({ state: "ready", integrity: false })).toEqual({ status: "failed", kind: "bad" });
    expect(integrityOf(null)).toEqual({ status: "unverified", kind: "warn" });
    expect(integrityOf({ state: "installing", integrity: true })).toEqual({ status: "unverified", kind: "warn" });
  });

  it("does not let either stamp absorb the other", () => {
    const intactButUnsigned = twoStamps(brain({ state: "ready", manifest_digest: "d", integrity: true }, "unsigned", false));
    const failedButAuthorized = twoStamps(brain({ state: "ready", manifest_digest: "d", integrity: false }, "authorized", true));
    const missingButAuthorized = twoStamps(brain(null, "authorized", false));

    for (const pair of [intactButUnsigned, failedButAuthorized, missingButAuthorized]) {
      expect(pair).toHaveLength(2);
      expect(pair[0].label).toBe("integrity");
      expect(pair[1].label).toBe("authenticity");
      expect(pair[0].verdict).not.toBe(pair[1].verdict);
    }
    // an intact unsigned head is not "authorized", and a failed authorized head is not "intact"
    expect(intactButUnsigned[0]).toMatchObject({ kind: "ok", verdict: "intact" });
    expect(intactButUnsigned[1]).toMatchObject({ kind: "warn", verdict: "unsigned" });
    expect(failedButAuthorized[0]).toMatchObject({ kind: "bad", verdict: "failed" });
    expect(failedButAuthorized[1]).toMatchObject({ kind: "ok", verdict: "authorized" });
    expect(missingButAuthorized[0].kind).toBe("warn");
    expect(missingButAuthorized[1].kind).toBe("ok");
  });

  it("renders two seals, and one fused seal would fail this", () => {
    const data = brain({ state: "ready", manifest_digest: "d", integrity: true }, "unsigned", false);
    const [integrity, authenticity] = twoStamps(data);
    const html = renderToStaticMarkup(
      <div className="stamps">
        <Stamp kind={integrity.kind} label="Integrity" verdict={integrity.verdict} why="every block recomputes" />
        <Stamp kind={authenticity.kind} label="Authenticity" verdict={authenticity.verdict} why="no signature refers to this head" />
      </div>,
    );
    expect(html.match(/role="group"/g)).toHaveLength(2);
    expect(html).toContain('aria-label="Integrity: intact"');
    expect(html).toContain('aria-label="Authenticity: unsigned"');
    expect(html).not.toContain("Integrity: unsigned");
    expect(html).not.toContain("Authenticity: intact");
  });
});

describe("empty states", () => {
  it("renders the overview with no head from resolved strings", () => {
    const html = renderToStaticMarkup(<EmptyBrain title={en.Brain.emptyTitle} body={en.Brain.emptyBody} />);
    expect(html).toContain('class="empty"');
    expect(html).toContain(en.Brain.emptyTitle);
    expect(html).toContain(en.Brain.emptyBody);
    expect(html).not.toContain("stamp");
  });

  it("renders NotInstalledNote, and the failed install, without booting Next", () => {
    const waiting = renderToStaticMarkup(<NotInstalledNoteView title={en.Install.noteTitle} body={en.Install.noteBody} />);
    const failed = renderToStaticMarkup(<NotInstalledNoteView title={en.Install.noteTitle} body={en.Install.noteFailed} />);
    expect(waiting).toContain(en.Install.noteTitle);
    expect(waiting).toContain(en.Install.noteBody);
    expect(failed).toContain(en.Install.noteFailed);
    expect(failed).not.toContain(en.Install.noteBody);
  });
});

describe("proposal states are not verdicts", () => {
  it("gives every workflow state a neutral chip", () => {
    for (const state of STATES) expect(stateKind(state)).toBe("");
  });
});

describe("authenticity copy", () => {
  it("keeps the overview reason to one sentence, with no key list", () => {
    for (const sentence of Object.values(en.Brain.overviewWhy)) {
      expect(sentence).not.toContain("·");
      expect(sentence).not.toContain("{");
    }
    for (const sentence of Object.values(es.Brain.overviewWhy)) {
      expect(sentence).not.toContain("·");
    }
  });

  it("does not print a stray 1 for a single earlier Spanish snapshot", () => {
    const one = es.Brain.signedEarlier.match(/one \{([^}]*)\}/)?.[1] ?? "";
    expect(one).not.toContain("#");
    expect(one.startsWith("un ")).toBe(true);
  });
});
