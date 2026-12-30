"use client";

import { useFormatter, useTranslations } from "next-intl";
import { useRef, useState, type FormEvent } from "react";

import { clientApi } from "@/lib/client-api";

import { Chip } from "./Chip";
import { ConfirmAction } from "./ConfirmAction";
import { useFieldError } from "./FieldError";
import { Icon } from "./Icon";
import { SubmitButton } from "./SubmitButton";
import { useApiError } from "./useApiError";
import { Button } from "./ui/button";

export type Credential = {
  id: string;
  host: string;
  username: string;
  label: string | null;
  created_at: string;
  last_used_at: string | null;
  brains: number;
  provider?: string;
  config?: Record<string, unknown>;
  status?: string;
  can_pull?: boolean;
  can_push?: boolean;
  last_checked_at?: string | null;
  last_error_code?: string | null;
};

export type RegistryOptions = {
  providers: string[];
  allowed_hosts: string[];
  allow_custom_hosts: boolean;
  external_runtime_enabled: boolean;
};

export const EXTERNAL_HOSTS = ["docker.io", "ghcr.io"] as const;

const PROVIDERS = ["dockerhub", "ghcr", "ecr", "harbor", "oci"] as const;
type ProviderId = (typeof PROVIDERS)[number];

const DEFAULT_OPTIONS: RegistryOptions = {
  providers: [...PROVIDERS],
  allowed_hosts: [...EXTERNAL_HOSTS],
  allow_custom_hosts: false,
  external_runtime_enabled: false,
};

function defaultHost(provider: ProviderId): string {
  if (provider === "dockerhub") return "docker.io";
  if (provider === "ghcr") return "ghcr.io";
  return "";
}

function needsCustomHost(provider: ProviderId): boolean {
  return provider === "harbor" || provider === "oci";
}

function capabilityKind(credential: Credential): "" | "ok" | "warn" {
  if (credential.can_push) return "ok";
  if (credential.can_pull) return "warn";
  return "";
}

export function Credentials({ initial, options = DEFAULT_OPTIONS }: { initial: Credential[]; options?: RegistryOptions }) {
  const t = useTranslations("Registries");
  const apiError = useApiError();
  const format = useFormatter();
  const [rows, setRows] = useState(initial);
  const available = PROVIDERS.filter((id) => options.providers.includes(id) && (options.allow_custom_hosts || !needsCustomHost(id)));
  const [provider, setProvider] = useState<ProviderId>(available[0] ?? "dockerhub");
  const [host, setHost] = useState(defaultHost(available[0] ?? "dockerhub"));
  const [username, setUsername] = useState("");
  const [token, setToken] = useState("");
  const [label, setLabel] = useState("");
  const [repository, setRepository] = useState("");
  const [realmHosts, setRealmHosts] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [rowError, setRowError] = useState<{ id: string; message: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [acting, setActing] = useState<string | null>(null);
  const [rotating, setRotating] = useState<string | null>(null);
  const [rotateToken, setRotateToken] = useState("");
  const [rotateUser, setRotateUser] = useState("");
  const [rotateRepo, setRotateRepo] = useState("");
  const form = useFieldError(formError);
  const row = useFieldError(rowError?.message ?? null);
  const te = useTranslations("Errors");
  const [listError, setListError] = useState<string | null>(null);
  const list = useFieldError(listError);
  const listRef = useRef<HTMLDivElement>(null);
  const focusList = () => listRef.current?.focus();

  async function reload() {
    setListError(null);
    try {
      setRows(await clientApi<Credential[]>("/me/registry-credentials"));
    } catch {
      setListError(te("reloadFailed"));
    }
  }

  function chooseProvider(next: ProviderId) {
    setProvider(next);
    setHost(defaultHost(next));
    setUsername("");
    setToken("");
    setRepository("");
    setRealmHosts("");
  }

  function payload() {
    const config: Record<string, unknown> = {};
    if (repository.trim()) config.sample_repository = repository.trim();
    if (provider === "oci" && realmHosts.trim()) {
      config.token_realm_hosts = realmHosts
        .split(/[,\s]+/)
        .map((item) => item.trim())
        .filter(Boolean);
    }
    return {
      host: host.trim(),
      username,
      token,
      label: label || null,
      provider,
      config,
      repository: repository.trim() || null,
    };
  }

  async function add(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setFormError(null);
    setRowError(null);
    try {
      await clientApi("/me/registry-credentials", { method: "POST", body: JSON.stringify(payload()), timeoutMs: null });
      setUsername("");
      setToken("");
      setLabel("");
      setRepository("");
      setRealmHosts("");
      await reload();
    } catch (err) {
      setFormError(apiError(err));
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: string, brains: number) {
    setFormError(null);
    setRowError(null);
    try {
      const suffix = brains > 0 ? "?force=true" : "";
      await clientApi(`/me/registry-credentials/${id}${suffix}`, { method: "DELETE" });
      await reload();
    } catch (err) {
      setRowError({ id, message: apiError(err) });
      throw err;
    }
  }

  async function check(id: string, sample?: string) {
    if (acting) return;
    setActing(id);
    setRowError(null);
    try {
      await clientApi(`/me/registry-credentials/${id}/check`, {
        method: "POST",
        body: JSON.stringify(sample ? { repository: sample } : {}),
        timeoutMs: null,
      });
      await reload();
    } catch (err) {
      setRowError({ id, message: apiError(err) });
    } finally {
      setActing(null);
    }
  }

  async function rotate(event: FormEvent, id: string) {
    event.preventDefault();
    if (acting || !rotateToken) return;
    setActing(id);
    setRowError(null);
    try {
      await clientApi(`/me/registry-credentials/${id}`, {
        method: "PATCH",
        timeoutMs: null,
        body: JSON.stringify({
          token: rotateToken,
          username: rotateUser || null,
          repository: rotateRepo.trim() || null,
        }),
      });
      setRotating(null);
      setRotateToken("");
      setRotateUser("");
      setRotateRepo("");
      await reload();
    } catch (err) {
      setRowError({ id, message: apiError(err) });
    } finally {
      setActing(null);
    }
  }

  const hostLocked = provider === "dockerhub" || provider === "ghcr";
  const usernameLabel = provider === "ecr" ? t("accessKey") : provider === "harbor" ? t("robot") : t("username");
  const tokenLabel = provider === "ecr" ? t("secretKey") : t("token");

  return (
    <>
      <div aria-live="polite" ref={listRef} tabIndex={-1}>
        {rows.length === 0 ? (
          <div className="emptyrow">
            <p>{t("none")}</p>
          </div>
        ) : (
          <ul className="items rise">
            {rows.map((c) => (
              <li key={c.id}>
                <span className="name">
                  <b>{c.label ?? c.host}</b>{" "}
                  <span className="mono muted">
                    {c.provider ?? "oci"} · {c.host} · {c.username}
                  </span>
                  <span className="detail">
                    {format.dateTime(new Date(c.created_at), { dateStyle: "medium" })}
                    {c.last_used_at ? ` · ${t("lastUsed")} ${format.relativeTime(new Date(c.last_used_at))}` : ""} · {t("usedBy", { n: c.brains })}
                    {c.last_checked_at ? ` · ${t("lastChecked")} ${format.relativeTime(new Date(c.last_checked_at))}` : ""}
                  </span>
                  <span className="chips">
                    <Chip kind={capabilityKind(c)}>{c.can_push ? t("readWrite") : t("readOnly")}</Chip>
                    {c.status ? <Chip>{t(`status.${c.status}` as "status.active")}</Chip> : null}
                  </span>
                  {c.last_error_code ? <span className="detail">{t("connectionError", { code: c.last_error_code })}</span> : null}
                  {c.last_error_code === "EXTERNAL_REPO_NOT_FOUND" ? <span className="detail">{t("missingRepo")}</span> : null}
                  {c.last_error_code === "EXTERNAL_TAG_IMMUTABLE" ? <span className="detail">{t("immutableTag")}</span> : null}
                </span>
                <span className="acts">
                  <Button type="button" onClick={() => void check(c.id, typeof c.config?.sample_repository === "string" ? c.config.sample_repository : undefined)} disabled={!!acting} busy={acting === c.id}>
                    {acting === c.id ? t("checking") : t("test")}
                  </Button>
                  <Button
                    type="button"
                    onClick={() => {
                      setRotating(c.id);
                      setRotateUser(c.username);
                      setRotateToken("");
                      setRotateRepo(typeof c.config?.sample_repository === "string" ? c.config.sample_repository : "");
                    }}
                    disabled={!!acting}
                  >
                    {t("rotate")}
                  </Button>
                </span>
                <ConfirmAction
                  label={t("remove")}
                  labelNamed={t("removeNamed", { host: c.label ?? c.host })}
                  why={t("removeWhy", { n: c.brains, host: c.host })}
                  confirmLabel={t("removeConfirm")}
                  busyLabel={t("removing")}
                  onConfirm={() => remove(c.id, c.brains)}
                  focusAfter={focusList}
                />
                {rotating === c.id ? (
                  <form className="form" onSubmit={(event) => void rotate(event, c.id)}>
                    <h3>{t("rotateTitle")}</h3>
                    <label className="field short">
                      <span>{usernameLabel}</span>
                      <input type="text" className="mono" value={rotateUser} onChange={(e) => setRotateUser(e.target.value)} autoComplete="off" maxLength={200} />
                    </label>
                    <label className="field">
                      <span>{tokenLabel}</span>
                      <input type="password" className="input mono" value={rotateToken} onChange={(e) => setRotateToken(e.target.value)} autoComplete="off" required maxLength={4000} />
                      <span className="desc">{t("rotateHint")}</span>
                    </label>
                    <label className="field short">
                      <span>{t("repository")}</span>
                      <input type="text" className="mono" value={rotateRepo} onChange={(e) => setRotateRepo(e.target.value)} maxLength={300} />
                    </label>
                    <div className="formrow">
                      <SubmitButton label={t("rotateSave")} busyLabel={t("saving")} loading={t("loading")} busy={acting === c.id} disabled={!rotateToken} />
                      <Button type="button" onClick={() => setRotating(null)}>
                        {t("rotateCancel")}
                      </Button>
                    </div>
                  </form>
                ) : null}
                {rowError?.id === c.id ? row.alert : null}
              </li>
            ))}
          </ul>
        )}
      </div>
      {list.alert}
      <form className="form" onSubmit={add}>
        <h2>{t("addTitle")}</h2>
        {!options.allow_custom_hosts ? <p className="hint">{t("customOff")}</p> : null}
        <label className="field short">
          <span>{t("provider")}</span>
          <span className="sel wide">
            <select name="provider" value={provider} onChange={(e) => chooseProvider(e.target.value as ProviderId)}>
              {available.map((id) => (
                <option key={id} value={id}>
                  {t(`providers.${id}`)}
                </option>
              ))}
            </select>
            <Icon name="down" size={13} />
          </span>
          <span className="desc">{t(`hints.${provider}`)}</span>
        </label>
        <label className="field short">
          <span>{t("host")}</span>
          {hostLocked ? (
            <input type="text" className="mono" name="host" value={host} readOnly />
          ) : (
            <input
              type="text"
              className="mono"
              name="host"
              value={host}
              onChange={(e) => setHost(e.target.value)}
              placeholder={provider === "ecr" ? "123456789012.dkr.ecr.us-east-1.amazonaws.com" : "harbor.example.com"}
              required
              maxLength={253}
              spellCheck={false}
            />
          )}
        </label>
        <label className="field short">
          <span>{usernameLabel}</span>
          <input type="text" className="mono" name="username" value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="off" required maxLength={200} />
        </label>
        <label className="field">
          <span>{tokenLabel}</span>
          <input type="password" className="input mono" name="token" value={token} onChange={(e) => setToken(e.target.value)} autoComplete="off" required maxLength={4000} {...form.invalid} />
          <span className="desc">{provider === "ecr" ? t("ecrHint") : t("tokenHint")}</span>
        </label>
        <label className="field short">
          <span>{t("repository")}</span>
          <input type="text" className="mono" name="repository" value={repository} onChange={(e) => setRepository(e.target.value)} placeholder={t("repositoryPlaceholder")} maxLength={300} />
          <span className="desc">{t("repositoryHint")}</span>
        </label>
        {provider === "oci" ? (
          <label className="field">
            <span>{t("realmHosts")}</span>
            <input type="text" className="mono" name="token_realm_hosts" value={realmHosts} onChange={(e) => setRealmHosts(e.target.value)} maxLength={500} />
            <span className="desc">{t("realmHint")}</span>
          </label>
        ) : null}
        {form.alert}
        <label className="field short">
          <span>{t("label")}</span>
          <input type="text" name="label" value={label} onChange={(e) => setLabel(e.target.value)} placeholder={t("labelPlaceholder")} maxLength={100} />
        </label>
        <div className="formrow">
          <SubmitButton label={t("add")} busyLabel={t("saving")} loading={t("loading")} busy={busy} disabled={!username || !token || !host.trim()} />
        </div>
      </form>
    </>
  );
}
