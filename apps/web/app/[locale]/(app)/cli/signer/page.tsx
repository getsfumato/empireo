import { setRequestLocale } from "next-intl/server";
import type { Locale } from "@/i18n/routing";
import { requireOnboarded } from "@/lib/session";
import { Pair } from "./pair";

export default async function SignerPage({ params }: PageProps<"/[locale]/cli/signer">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const me = await requireOnboarded(locale as Locale);
  return <main className="forge" id="main"><div className="content"><Pair handle={me.handle ?? ""} /></div></main>;
}
