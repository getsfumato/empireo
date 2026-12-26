"use client";

import { useUser } from "@clerk/nextjs";
import { useTranslations } from "next-intl";
import { useRef, useState, type ChangeEvent, type FormEvent } from "react";

import { useRouter } from "@/i18n/navigation";
import { atClerk, clerkMessage } from "@/lib/clerk-errors";
import { clientApi } from "@/lib/client-api";

import { Avatar } from "./Avatar";
import { Orbit } from "./brand/Orbit";
import { useFieldError } from "./FieldError";
import { Icon } from "./Icon";
import { SubmitButton } from "./SubmitButton";
import { toast } from "./ui/toast";
import { useApiError } from "./useApiError";

const PHOTO_TYPES = ["image/png", "image/jpeg", "image/webp", "image/gif"];
/** Clerk refuses a photo larger than this. */
const PHOTO_BYTES = 10 * 1024 * 1024;

/** The photo and the name. Both live at Clerk, which owns identity; once Clerk has the change, Empireo's copy (the one
 * the member lists read) is brought up to date in the same step. */
export function ProfileForm({ handle }: { handle: string }) {
  const { isLoaded, user } = useUser();
  if (!isLoaded || !user) return <ProfileSkeleton />;
  return <Fields key={user.id} user={user} handle={handle} />;
}

function ProfileSkeleton() {
  const t = useTranslations("Profile");
  return (
    <div className="form" role="status" aria-label={t("loading")}>
      <div className="photo" aria-hidden="true">
        <span className="sk avatar lg" />
        <span className="sk btn-sk" />
      </div>
      <span className="sk input-sk" aria-hidden="true" />
      <span className="sk input-sk" aria-hidden="true" />
    </div>
  );
}

function Fields({ user, handle }: { user: NonNullable<ReturnType<typeof useUser>["user"]>; handle: string }) {
  const t = useTranslations("Profile");
  const apiError = useApiError();
  const router = useRouter();
  const [first, setFirst] = useState(user.firstName ?? "");
  const [last, setLast] = useState(user.lastName ?? "");
  const [busy, setBusy] = useState<"photo" | "remove" | "name" | null>(null);
  const [photoError, setPhotoError] = useState<string | null>(null);
  const [nameError, setNameError] = useState<string | null>(null);
  const picker = useRef<HTMLInputElement>(null);
  const choose = useRef<HTMLButtonElement>(null);
  const photo = useFieldError(photoError);
  const name = useFieldError(nameError);
  const changed = first.trim() !== (user.firstName ?? "") || last.trim() !== (user.lastName ?? "");

  /** Runs a change at Clerk, then copies it here. If only the copy fails the change stands: the webhook, or the next
   * change, brings it over. */
  async function run(what: "photo" | "remove" | "name", change: () => Promise<unknown>, done: string, fail: (message: string | null) => void) {
    if (busy) return;
    setBusy(what);
    fail(null);
    try {
      await atClerk(change);
    } catch (err) {
      const said = clerkMessage(err);
      fail(said ? t("refused", { message: said }) : apiError(err));
      setBusy(null);
      return;
    }
    await clientApi("/me/refresh", { method: "POST" }).catch(() => {});
    setBusy(null);
    toast({ title: done });
    router.refresh();
  }

  function pick(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = ""; // the same file can be chosen again after a failure
    if (!file) return;
    if (!PHOTO_TYPES.includes(file.type)) return setPhotoError(t("photoType"));
    if (file.size > PHOTO_BYTES) return setPhotoError(t("photoSize"));
    void run("photo", () => user.setProfileImage({ file }), t("photoSaved"), setPhotoError);
  }

  function save(event: FormEvent) {
    event.preventDefault();
    if (!changed) return;
    void run("name", () => user.update({ firstName: first.trim(), lastName: last.trim() }), t("saved"), setNameError);
  }

  return (
    <form className="form" onSubmit={save}>
      <div className="field" role="group" aria-labelledby="photo-l">
        <span id="photo-l">{t("photo")}</span>
        <div className="photo">
          <span className={busy === "photo" || busy === "remove" ? "frame busy" : "frame"}>
            <Avatar src={user.hasImage ? user.imageUrl : null} name={handle} size="lg" />
            {busy === "photo" || busy === "remove" ? <Orbit size={40} label={t("uploading")} /> : null}
          </span>
          <div className="photoacts">
            <div className="formrow">
              <button ref={choose} className="btn" type="button" onClick={() => picker.current?.click()} disabled={busy === "name"} aria-busy={busy === "photo" || undefined} aria-describedby="photo-h">
                <span>{busy === "photo" ? t("uploading") : user.hasImage ? t("change") : t("upload")}</span>
              </button>
              {user.hasImage ? (
                <button
                  className="btn ghost"
                  type="button"
                  disabled={busy === "name" || busy === "photo"}
                  aria-busy={busy === "remove" || undefined}
                  onClick={() => {
                    // the button goes with the photo: the focus waits on the one that stays
                    choose.current?.focus();
                    void run("remove", () => user.setProfileImage({ file: null }), t("photoRemoved"), setPhotoError);
                  }}
                >
                  {t("remove")}
                </button>
              ) : null}
            </div>
            <p className="hint" id="photo-h">
              {t("photoHint")}
            </p>
          </div>
          <input ref={picker} type="file" accept={PHOTO_TYPES.join(",")} onChange={pick} hidden aria-hidden="true" tabIndex={-1} />
        </div>
      </div>
      {photo.alert}
      <div className="pair">
        <label className="field">
          <span>{t("first")}</span>
          <input type="text" name="given-name" autoComplete="given-name" value={first} onChange={(e) => setFirst(e.target.value)} maxLength={100} {...name.invalid} />
        </label>
        <label className="field">
          <span>{t("last")}</span>
          <input type="text" name="family-name" autoComplete="family-name" value={last} onChange={(e) => setLast(e.target.value)} maxLength={100} {...name.invalid} />
        </label>
      </div>
      {name.alert}
      <div className="formrow">
        <SubmitButton label={t("save")} busyLabel={t("saving")} loading={t("saving")} busy={busy === "name"} disabled={!changed || busy !== null} />
        {changed && !busy ? (
          <p className="hint">
            <Icon name="warn" size={13} /> {t("unsaved")}
          </p>
        ) : null}
      </div>
    </form>
  );
}
