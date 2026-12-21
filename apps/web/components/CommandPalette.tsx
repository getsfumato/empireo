"use client";

import { Command } from "cmdk";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { useRouter } from "@/i18n/navigation";
import type { ProjectOut } from "@/lib/api";
import { clientApi } from "@/lib/client-api";
import { atTag } from "@/lib/format";

import { Icon } from "./Icon";
import { Dialog, DialogContent } from "./ui/dialog";

/** The command palette: every brain you can open, the pages of the brain you are in, and the few things you can
 * start from anywhere. It opens with ⌘K or Ctrl+K from any page, and with "/" where the top bar has no brain to
 * search. It lists what exists; it is not a search over what brains contain (the brain's own search is that). */
export function CommandPalette({ brain, open, onOpenChange }: { brain: { base: string; name: string } | null; open: boolean; onOpenChange: (open: boolean) => void }) {
  const t = useTranslations("Command");
  const tabs = useTranslations("Brain.tabs");
  const router = useRouter();
  const [projects, setProjects] = useState<ProjectOut[] | null>(null);

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    // read again on every opening, so a project made since shows; the last list stays up meanwhile. Signed out, or
    // the API is down: the palette still offers the pages it knows
    clientApi<ProjectOut[]>("/projects")
      .then((list) => !cancelled && setProjects(list))
      .catch(() => !cancelled && setProjects((last) => last ?? []));
    return () => {
      cancelled = true;
    };
  }, [open]);

  const go = (href: string) => {
    onOpenChange(false);
    router.push(href);
  };
  // the pages of the brain you are in open at the tag you are reading. The palette sits above the brain's pages and is
  // rendered on the server too, so it reads the tag from the address only at the moment you choose (onSelect runs in
  // the browser), which needs no useSearchParams and so no Suspense boundary around the dialog
  const goHere = (href: string) => go(atTag(href, new URLSearchParams(window.location.search).get("tag") ?? undefined));
  const brains = (projects ?? []).flatMap((p) => p.brains.map((b) => ({ href: `/${p.owner}/${p.slug}/${b.slug}`, name: b.slug, where: `${p.owner}/${p.slug}` })));
  const here = brain
    ? [
        { href: `${brain.base}/modules/semantic`, icon: "layers", label: tabs("modules") },
        { href: `${brain.base}/catalog`, icon: "grid", label: tabs("catalog") },
        { href: `${brain.base}/history`, icon: "history", label: tabs("history") },
        { href: `${brain.base}/trust`, icon: "shield", label: tabs("trust") },
        { href: `${brain.base}/proposals`, icon: "merge", label: tabs("proposals") },
      ]
    : [];

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent title={t("title")} top bare>
        <Command className="command" label={t("title")} loop>
          <label className="q">
            <Icon name="search" size={18} />
            <Command.Input placeholder={t("placeholder")} aria-label={t("title")} />
            <kbd>esc</kbd>
          </label>
          <Command.List className="menu">
            <Command.Empty className="none">{t("none")}</Command.Empty>
            {brains.length ? (
              <Command.Group heading={t("brains")}>
                {brains.map((b) => (
                  <Command.Item key={b.href} value={`${b.where}/${b.name}`} onSelect={() => go(b.href)}>
                    <Icon name="layers" size={15} />
                    <span>{b.name}</span>
                    <span className="end">{b.where}</span>
                  </Command.Item>
                ))}
              </Command.Group>
            ) : null}
            {brain ? (
              <Command.Group heading={t("inBrain", { brain: brain.name })}>
                {here.map((item) => (
                  <Command.Item key={item.href} value={`${brain.name} ${item.label}`} onSelect={() => goHere(item.href)}>
                    <Icon name={item.icon} size={15} />
                    <span>{item.label}</span>
                  </Command.Item>
                ))}
              </Command.Group>
            ) : null}
            <Command.Group heading={t("actions")}>
              <Command.Item value={t("projects")} onSelect={() => go("/projects")}>
                <Icon name="grid" size={15} />
                <span>{t("projects")}</span>
              </Command.Item>
              <Command.Item value={t("newProject")} onSelect={() => go("/new/project")}>
                <Icon name="plus" size={15} />
                <span>{t("newProject")}</span>
              </Command.Item>
              <Command.Item value={t("settings")} onSelect={() => go("/settings")}>
                <Icon name="sliders" size={15} />
                <span>{t("settings")}</span>
              </Command.Item>
            </Command.Group>
          </Command.List>
          <footer aria-hidden="true">
            <span>
              <kbd>↑</kbd>
              <kbd>↓</kbd> {t("move")}
            </span>
            <span>
              <kbd>↵</kbd> {t("open")}
            </span>
            <span>
              <kbd>esc</kbd> {t("close")}
            </span>
          </footer>
        </Command>
      </DialogContent>
    </Dialog>
  );
}
