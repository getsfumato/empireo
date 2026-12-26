import { SkHead, SkList, SkPage } from "@/components/Skeletons";

export default function HistoryLoading() {
  return (
    <SkPage brain>
      <SkHead />
      <SkList rows={7} />
    </SkPage>
  );
}
