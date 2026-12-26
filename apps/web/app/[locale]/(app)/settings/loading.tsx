import { LoadingLine, SkBox, SkForm, SkHead } from "@/components/Skeletons";

/** The settings menu stays; only the section beside it is on its way. */
export default function SettingsLoading() {
  return (
    <>
      <SkHead />
      <SkBox rows={2} cols={["w40", "w12"]} />
      <SkForm fields={2} />
      <LoadingLine />
    </>
  );
}
