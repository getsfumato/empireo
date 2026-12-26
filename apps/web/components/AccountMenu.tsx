"use client";

import { useClerk, useUser } from "@clerk/nextjs";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";

import { Link } from "@/i18n/navigation";
import { atClerk } from "@/lib/clerk-errors";

import { Avatar } from "./Avatar";
import { Orbit } from "./brand/Orbit";
import { Icon } from "./Icon";
import { Menu, MenuContent, MenuItem, MenuSeparator, MenuTrigger } from "./ui/menu";
import { toast } from "./ui/toast";

/** Who is signed in, and the ways to what is theirs. The photo comes from Clerk's own copy, so a new one shows here the
 * moment it is chosen. Before a handle exists there is nothing to go to: only the way out is offered. */
export function AccountMenu({ handle }: { handle: string | null }) {
  const t = useTranslations("AccountMenu");
  const locale = useLocale();
  const { user } = useUser();
  const clerk = useClerk();
  const [leaving, setLeaving] = useState(false);

  /** Clerk's own signOut leaves the page whether or not the session ended. Here the page is left only once Clerk's
   * client lists no session: a lost call resolves too, with the sessions still there. */
  async function leave() {
    if (leaving) return;
    setLeaving(true);
    try {
      await atClerk(() => clerk.client.removeSessions());
      if (clerk.client.sessions.length > 0) throw new Error("the session is still open");
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- a client navigation would keep pages read as this person
      window.location.assign(`/${locale}`);
    } catch {
      setLeaving(false);
      toast({ bad: true, title: t("stillIn"), body: t("stillInWhy") });
    }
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
          onSelect={() => void leave()}
        >
          <Icon name="out" size={15} />
          {t("signOut")}
        </MenuItem>
      </MenuContent>
    </Menu>
  );
}
