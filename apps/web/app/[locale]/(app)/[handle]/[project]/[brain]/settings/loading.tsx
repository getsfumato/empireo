import { SkForm, SkHead, SkPage } from "@/components/Skeletons";

export default function BrainSettingsLoading() {
  return (
    <SkPage brain>
      <SkHead />
      <SkForm fields={3} />
    </SkPage>
  );
}
