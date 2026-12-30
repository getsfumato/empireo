import { setRequestLocale } from "next-intl/server";
import type { Locale } from "@/i18n/routing";
import { requireOnboarded } from "@/lib/session";
import { Unlock } from "./unlock";

export default async function PasskeyPage({ params }: PageProps<"/[locale]/cli/passkey-unlock">) {
  const { locale } = await params;
  setRequestLocale(locale);
  await requireOnboarded(locale as Locale);
  return <main className="forge" id="main"><div className="content"><Unlock /></div></main>;
}
