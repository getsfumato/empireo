"use client";

import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { useRouter } from "@/i18n/navigation";
import type { ProjectOut } from "@/lib/api";
import { projectApi } from "@/lib/api-path";
import { clientApi } from "@/lib/client-api";

import { useFieldError } from "./FieldError";
import { SubmitButton } from "./SubmitButton";
import { Dialog, DialogClose, DialogContent, DialogTrigger } from "./ui/dialog";
import { toast } from "./ui/toast";
import { useApiError } from "./useApiError";

/** The project's name and description, edited over its page. The slug is shown with the reason it stays: it is part of
 * the name of every repository. */
export function EditProject({ project }: { project: Pick<ProjectOut, "owner" | "slug" | "name" | "description"> }) {
  const t = useTranslations("EditProject");
  const tc = useTranslations("Common");
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  return (
    <Dialog open={open} onOpenChange={(now) => !busy && setOpen(now)}>
      <DialogTrigger asChild>
        <button className="btn" type="button">
          {t("edit")}
        </button>
      </DialogTrigger>
      {/* the fields live with the panel: opened again, they start from what the project says now */}
      <DialogContent title={t("title")}>
        <Fields project={project} busy={busy} setBusy={setBusy} done={() => setOpen(false)}>
          <DialogClose asChild>
            <button className="btn quiet" type="button" disabled={busy}>
              {tc("cancel")}
            </button>
          </DialogClose>
        </Fields>
      </DialogContent>
    </Dialog>
  );
}

function Fields({ project, busy, setBusy, done, children }: { project: Pick<ProjectOut, "owner" | "slug" | "name" | "description">; busy: boolean; setBusy: (busy: boolean) => void; done: () => void; children: React.ReactNode }) {
  const t = useTranslations("EditProject");
  const apiError = useApiError();
  const router = useRouter();
  const [name, setName] = useState(project.name);
  const [description, setDescription] = useState(project.description ?? "");
  const [error, setError] = useState<string | null>(null);
  const field = useFieldError(error);

  async function save(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await clientApi(projectApi(project.owner, project.slug), { method: "PATCH", body: JSON.stringify({ name, description }) });
      done();
      toast({ title: t("saved") });
      router.refresh();
    } catch (err) {
      setError(apiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="form" onSubmit={save}>
      <label className="field">
        <span>{t("name")}</span>
        <input type="text" name="name" value={name} onChange={(e) => setName(e.target.value)} placeholder={project.slug} maxLength={200} {...field.invalid} />
      </label>
      <label className="field">
        <span>{t("description")}</span>
        <textarea name="description" rows={3} value={description} onChange={(e) => setDescription(e.target.value)} maxLength={2000} {...field.invalid} />
      </label>
      <p className="hint">{t.rich("slug", { slug: () => <code>{project.slug}</code> })}</p>
      {field.alert}
      <div className="formrow">
        <SubmitButton label={t("save")} busyLabel={t("saving")} loading={t("saving")} busy={busy} />
        {children}
      </div>
    </form>
  );
}
