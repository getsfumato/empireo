import { redirect } from "@/i18n/navigation";
import type { Locale } from "@/i18n/routing";
import { atTag } from "@/lib/format";

export default async function ModulesIndex({ params, searchParams }: PageProps<"/[locale]/[handle]/[project]/[brain]/modules">) {
  const { locale, handle, project, brain } = await params;
  const { tag } = await searchParams;
  redirect({ href: atTag(`/${handle}/${project}/${brain}/modules/semantic`, typeof tag === "string" ? tag : undefined), locale: locale as Locale });
}
