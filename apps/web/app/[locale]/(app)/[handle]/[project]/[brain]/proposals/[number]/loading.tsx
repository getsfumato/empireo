import { SkBox, SkHead, SkPage } from "@/components/Skeletons";

export default function ProposalLoading() {
  return (
    <SkPage brain>
      <SkHead />
      <SkBox rows={2} cols={["w40", "w40"]} />
      <SkBox rows={5} cols={["w30", "w8", "w8", "w8"]} />
    </SkPage>
  );
}
