import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

vi.mock("@/i18n/navigation", () => ({
  Link: ({ href, children }: { href: string; children: React.ReactNode }) => <a href={href}>{children}</a>,
}));

import { proposalKind, StateWord, verdictKind } from "@/components/Chip";
import { EmptyBrain } from "@/components/EmptyBrain";
import { notInstalledBody, NotInstalledNoteView } from "@/components/NotInstalledNote";
import { VerdictStamps, type VerdictCopy } from "@/components/VerdictStamps";
import type { BrainOut, InstallOut, SnapshotOut } from "@/lib/api";
import { integrityOf } from "@/lib/brains";
import { overviewAuthenticityWhy } from "@/lib/stamps";
import en from "@/messages/en.json";
import es from "@/messages/es.json";

function copy(): VerdictCopy {
  return {
    integrity: en.Brain.integrity,
    intact: en.Brain.intact,
    integrityFailed: en.Brain.integrityFailed,
    unverified: en.Brain.unverified,
    intactWhy: (n) => en.Brain.intactWhy.replace("{n}", String(n)),
    intactWhyUnknown: en.Brain.intactWhyUnknown,
    integrityFailedWhy: en.Brain.integrityFailedWhy,
    unverifiedWhy: en.Brain.unverifiedWhy,
    authenticity: en.Brain.authenticity,
    state: en.Brain.state,
    overviewWhy: en.Brain.overviewWhy,
    indexVerdict: en.Brain.indexVerdict,
  };
}

function brain(install: InstallOut | null, authenticity: string, installed: boolean, blocks?: number | null): BrainOut {
  const snapshot: SnapshotOut | null =
    blocks === undefined
      ? null
      : {
          digest: "sha256:" + "cd".repeat(32),
          parents: [],
          created_at: null,
          labels: null,
          trust_root_digest: null,
          block_count: blocks ?? 0,
          modules: {},
          authenticity,
          source: "registry",
        };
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
    snapshot,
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

function stamps(data: BrainOut) {
  return renderToStaticMarkup(<VerdictStamps data={data} copy={copy()} />);
}

describe("integrity and authenticity stay two stamps", () => {
  it("chooses intact, failed, or not installed without reading authenticity", () => {
    expect(integrityOf({ state: "ready", integrity: true })).toEqual({ status: "intact", kind: "ok" });
    expect(integrityOf({ state: "ready", integrity: false })).toEqual({ status: "failed", kind: "bad" });
    // not judged yet is neutral, not a warning
    expect(integrityOf(null)).toEqual({ status: "unverified", kind: "" });
    expect(integrityOf({ state: "installing", integrity: true })).toEqual({ status: "unverified", kind: "" });
  });

  it("renders two seals whose kinds do not absorb each other", () => {
    const intactButUnsigned = stamps(brain({ state: "ready", manifest_digest: "d", integrity: true, block_count: 2 }, "unsigned", false));
    const failedButAuthorized = stamps(brain({ state: "ready", manifest_digest: "d", integrity: false }, "authorized", true));
    const missingButAuthorized = stamps(brain(null, "authorized", false));

    for (const html of [intactButUnsigned, failedButAuthorized, missingButAuthorized]) {
      expect(html.match(/class="stamp[ "]/g)).toHaveLength(2);
      expect(html.match(/role="group"/g)).toHaveLength(2);
    }
    expect(intactButUnsigned).toContain('class="stamp ok"');
    expect(intactButUnsigned).toContain('class="stamp warn"');
    expect(intactButUnsigned).toContain('aria-label="Integrity: intact (integrity: true)"');
    expect(intactButUnsigned).toContain('aria-label="Authenticity: unsigned"');
    // a protocol state is shown verbatim, marked English, and not said twice
    expect(intactButUnsigned).toContain('<span class="seal" lang="en">unsigned</span>');
    expect(intactButUnsigned).not.toContain("Integrity: unsigned");
    expect(intactButUnsigned).not.toContain("Authenticity: intact");
    expect(failedButAuthorized).toContain('class="stamp bad"');
    expect(failedButAuthorized).toContain('class="stamp ok"');
    expect(failedButAuthorized).toContain('aria-label="Integrity: failed (integrity: false)"');
    expect(failedButAuthorized).toContain('aria-label="Authenticity: authorized"');
    expect(missingButAuthorized).toContain('class="stamp"');
    expect(missingButAuthorized).not.toContain('class="stamp warn"');
    expect(missingButAuthorized).toContain('aria-label="Integrity: unverified"');
    expect(missingButAuthorized).toContain('aria-label="Authenticity: authorized"');
  });

  it("keeps the registry note on an overview seal the install has not judged", () => {
    const uninstalled = stamps(brain({ state: "ready", manifest_digest: "d", integrity: true, block_count: 2 }, "unsigned", false));
    const installed = stamps(brain({ state: "ready", manifest_digest: "d", integrity: false }, "authorized", true));
    expect(uninstalled).toContain(`${en.Brain.overviewWhy.unsigned} · ${en.Brain.indexVerdict}`);
    expect(uninstalled).not.toContain(en.Brain.unsignedWhy);
    expect(installed).toContain(en.Brain.overviewWhy.authorized);
    expect(installed).not.toContain(en.Brain.indexVerdict);
    expect(overviewAuthenticityWhy({ state: "unknown", installed: false }, en.Brain.overviewWhy.unknown, en.Brain.indexVerdict)).toBe(en.Brain.overviewWhy.unknown);
  });

  it("does not invent a block count when neither the install nor the snapshot reported one", () => {
    const unknown = stamps(brain({ state: "ready", manifest_digest: "d", integrity: true, block_count: null }, "unsigned", false));
    const fromSnapshot = stamps(brain({ state: "ready", manifest_digest: "d", integrity: true, block_count: null }, "unsigned", false, 4));
    const zero = stamps(brain({ state: "ready", manifest_digest: "d", integrity: true, block_count: 0 }, "unsigned", false));
    expect(unknown).toContain(en.Brain.intactWhyUnknown);
    expect(unknown).not.toContain("0");
    expect(fromSnapshot).toContain(en.Brain.intactWhy.replace("{n}", "4"));
    expect(zero).toContain(en.Brain.intactWhy.replace("{n}", "0"));
  });
});

describe("empty states", () => {
  it("renders the overview with no head from resolved strings", () => {
    const html = renderToStaticMarkup(<EmptyBrain title={en.Brain.emptyTitle} body={en.Brain.emptyBody} />);
    expect(html).toContain('class="emptystate"');
    expect(html).toContain(en.Brain.emptyTitle);
    expect(html).toContain(en.Brain.emptyBody);
    expect(html).not.toContain("stamp");
  });

  it("uses the failed note only when the install failed", () => {
    const failedBody = notInstalledBody("failed", en.Install.noteFailed, en.Install.noteBody);
    const waitingBody = notInstalledBody("installing", en.Install.noteFailed, en.Install.noteBody);
    // a reader without a session cannot start the install, so they are not promised a page that updates on its own
    expect(notInstalledBody("absent", en.Install.noteFailed, en.Install.noteBody, en.Install.noteSignedOut)).toBe(en.Install.noteSignedOut);
    expect(notInstalledBody("failed", en.Install.noteFailed, en.Install.noteBody, en.Install.noteSignedOut)).toBe(en.Install.noteFailed);
    // an install someone else started still updates the page, so it is not told that it needs an account
    expect(notInstalledBody("installing", en.Install.noteFailed, en.Install.noteBody, en.Install.noteSignedOut)).toBe(en.Install.noteBody);
    const failed = renderToStaticMarkup(<NotInstalledNoteView title={en.Install.noteTitle} body={failedBody} />);
    const waiting = renderToStaticMarkup(<NotInstalledNoteView title={en.Install.noteTitle} body={waitingBody} />);
    expect(failedBody).toBe(en.Install.noteFailed);
    expect(waitingBody).toBe(en.Install.noteBody);
    expect(failed).toContain(en.Install.noteFailed);
    expect(failed).not.toContain(en.Install.noteBody);
    expect(waiting).toContain(en.Install.noteBody);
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

describe("verdict words and colours", () => {
  it("marks a protocol state as English and keeps Empireo's not judged translated", () => {
    expect(renderToStaticMarkup(<StateWord state="unsigned" word={es.Brain.state.unsigned} />)).toBe('<span lang="en">unsigned</span>');
    expect(renderToStaticMarkup(<StateWord state={null} word={es.Brain.state.unknown} />)).toBe("<span>sin juzgar</span>");
  });

  it("colours a block verdict the same everywhere, and a proposal by who it waits on", () => {
    expect(["validated", "contradicted", "rejected", "pending_review", null].map(verdictKind)).toEqual(["ok", "bad", "bad", "warn", "warn"]);
    expect(["open", "planning", "planned", "blocked", "failed", "merged", "closed"].map(proposalKind)).toEqual(["", "", "", "warn", "bad", "ok", ""]);
  });

  it("says a proposal's state in the gender of propuesta", () => {
    expect(es.Proposals.state).toEqual({
      open: "abierta",
      planning: "planificando",
      planned: "planificada",
      blocked: "bloqueada",
      merged: "fusionada",
      closed: "cerrada",
      failed: "fallida",
    });
  });
});
