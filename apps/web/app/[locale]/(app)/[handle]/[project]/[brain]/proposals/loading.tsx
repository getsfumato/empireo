import { SkHead, SkList, SkPage } from "@/components/Skeletons";

export default function ProposalsLoading() {
  return (
    <SkPage brain>
      <SkHead />
      <SkList rows={3} />
    </SkPage>
  );
}
