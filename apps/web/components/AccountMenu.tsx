"use client";

import { useClerk, useUser } from "@clerk/nextjs";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { Link } from "@/i18n/navigation";

import { Avatar } from "./Avatar";
import { Orbit } from "./brand/Orbit";
import { Icon } from "./Icon";
import { Menu, MenuContent, MenuItem, MenuSeparator, MenuTrigger } from "./ui/menu";
import { toast } from "./ui/toast";

const SIGNED_OUT = "empireo:signed-out";

/** Who is signed in, and the ways to what is theirs. The photo comes from Clerk's own copy, so a new one shows here the
 * moment it is chosen. Before a handle exists there is nothing to go to: only the way out is offered. */
export function AccountMenu({ handle }: { handle: string | null }) {
  const t = useTranslations("AccountMenu");
  const locale = useLocale();
  const { isLoaded, user } = useUser();
  const clerk = useClerk();
  const [leaving, setLeaving] = useState(false);

  // signed out in another tab: this one asks the server again, which no longer knows anybody here
  const tabs = useRef<BroadcastChannel | null>(null);
  useEffect(() => {
    const channel = new BroadcastChannel(SIGNED_OUT);
    channel.onmessage = () => window.location.reload();
    tabs.current = channel;
    return () => {
      tabs.current = null;
      channel.close();
    };
  }, []);

  /** Clerk's own signOut leaves the page whether or not the session ended. Here Clerk's client decides: a lost call can
   * resolve with the sessions still there, and one that throws may have ended them. */
  async function leave() {
    if (leaving) return;
    setLeaving(true);
    await clerk.client?.removeSessions().catch(() => {});
    if (clerk.client?.sessions.length === 0) {
      // on the channel it listens to, which does not hear itself: a second one would reload this tab too
      const gone = tabs.current ? null : new BroadcastChannel(SIGNED_OUT); // the reader left this page meanwhile
      (tabs.current ?? gone)?.postMessage(null);
      gone?.close();
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- a client navigation would keep pages read as this person
      window.location.assign(`/${locale}`);
      return;
    }
    setLeaving(false);
    toast({ bad: true, title: t("stillIn"), body: t("stillInWhy") });
  }

  const email = user?.primaryEmailAddress?.emailAddress ?? "";
  const name = user?.fullName || (handle ? `@${handle}` : email);
  return (
    <Menu>
      <MenuTrigger asChild>
        <button className="account" type="button" aria-label={t("open", { name })} aria-busy={leaving || undefined}>
          {leaving ? <Orbit size={26} label="" /> : <Avatar src={user?.hasImage ? user.imageUrl : null} name={handle ?? (email || "·")} />}
        </button>
      </MenuTrigger>
      <MenuContent aria-label={t("title")}>
        <div className="whoami">
          <b>{name}</b>
          <span>{handle && user?.fullName ? `@${handle}` : email}</span>
        </div>
        <MenuSeparator />
        {handle ? (
          <>
            <MenuItem asChild>
              <Link href="/projects">
                <Icon name="grid" size={15} />
                {t("projects")}
              </Link>
            </MenuItem>
            <MenuItem asChild>
              <Link href="/settings/profile">
                <Icon name="user" size={15} />
                {t("profile")}
              </Link>
            </MenuItem>
            <MenuItem asChild>
              <Link href="/settings/account">
                <Icon name="sliders" size={15} />
                {t("settings")}
              </Link>
            </MenuItem>
            <MenuItem asChild>
              <Link href="/settings/billing">
                <Icon name="card" size={15} />
                {t("billing")}
              </Link>
            </MenuItem>
            <MenuSeparator />
          </>
        ) : null}
        <MenuItem
          disabled={!isLoaded}
          onSelect={() => void leave()}
        >
          <Icon name="out" size={15} />
          {t("signOut")}
        </MenuItem>
      </MenuContent>
    </Menu>
  );
}
