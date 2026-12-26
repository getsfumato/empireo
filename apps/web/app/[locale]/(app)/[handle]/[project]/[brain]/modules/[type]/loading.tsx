import { SkBox, SkHead, SkPage } from "@/components/Skeletons";

export default function ModuleLoading() {
  return (
    <SkPage brain>
      <span className="sk seg-sk" aria-hidden="true" />
      <SkHead />
      <span className="sk input-sk" aria-hidden="true" />
      <SkBox rows={7} cols={["w40", "w8", "w16", "w12"]} />
    </SkPage>
  );
}
