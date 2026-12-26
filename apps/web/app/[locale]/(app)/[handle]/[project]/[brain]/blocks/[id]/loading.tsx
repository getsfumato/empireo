import { SkBox, SkHead, SkPage } from "@/components/Skeletons";

export default function BlockLoading() {
  return (
    <SkPage brain>
      <SkHead />
      <SkBox rows={4} cols={["w16", "w60"]} />
    </SkPage>
  );
}
