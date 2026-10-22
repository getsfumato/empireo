import { Show, UserButton } from "@clerk/nextjs";
import { getTranslations } from "next-intl/server";
import { Suspense, type ReactNode } from "react";

import { Link } from "@/i18n/navigation";

import { LangSwitch } from "./LangSwitch";

/** The sticky top bar of every page: the S lockup, the crumbs the page provides, the language switch and the
 * account control. The 2px Vermilion rule below it is the page's one committed red line. */
export async function TopBar({ children }: { children?: ReactNode }) {
  const t = await getTranslations("TopBar");
  return (
    <header className="top">
      <div className="in">
        <Link className="wordmark" href="/" aria-label="empireo">
          {/* eslint-disable-next-line @next/next/no-img-element -- a fixed-colour SVG, no optimisation to do */}
          <img src="/brand/lockup-h-s-on-pitch.svg" alt="empireo" width={107} height={24} />
        </Link>
        {children}
        <span className="spacer" />
        <LangSwitch />
        <Suspense fallback={<span className="avatar" aria-hidden="true" />}>
          <Show when="signed-in">
            <UserButton />
          </Show>
          <Show when="signed-out">
            <Link className="topbtn" href="/sign-in">
              {t("signIn")}
            </Link>
          </Show>
        </Suspense>
      </div>
    </header>
  );
}
