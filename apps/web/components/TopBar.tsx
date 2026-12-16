import { Show, UserButton } from "@clerk/nextjs";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";

import { Link } from "@/i18n/navigation";

import { Lockup } from "./brand/Mark";
import { LangSwitch } from "./LangSwitch";
import { TopSearch } from "./TopSearch";

/** The top bar of every page behind the door: the lockup, the search over the brain being read, the language switch
 * and the account control. Where you are is said by the page under it, not here. */
export async function TopBar() {
  const t = await getTranslations("TopBar");
  return (
    <header className="top">
      <Link className="wordmark" href="/" aria-label="empireo">
        <Lockup />
      </Link>
      <span className="spacer" />
      <TopSearch />
      <LangSwitch />
      <Suspense fallback={<span className="avatar" aria-hidden="true" />}>
        <Show when="signed-in">
          <UserButton />
        </Show>
        <Show when="signed-out">
          <Link className="btn sm" href="/sign-in">
            {t("signIn")}
          </Link>
        </Show>
      </Suspense>
    </header>
  );
}
