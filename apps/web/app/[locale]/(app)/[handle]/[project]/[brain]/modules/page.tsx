import { redirect } from "@/i18n/navigation";
import type { Locale } from "@/i18n/routing";

export default async function ModulesIndex({ params }: PageProps<"/[locale]/[handle]/[project]/[brain]/modules">) {
  const { locale, handle, project, brain } = await params;
  redirect({ href: `/${handle}/${project}/${brain}/modules/semantic`, locale: locale as Locale });
}
