import { SkForm, SkHead, SkPage } from "@/components/Skeletons";

export default function NewProjectLoading() {
  return (
    <SkPage className="forge page norail narrow" rail={0}>
      <SkHead />
      <SkForm />
    </SkPage>
  );
}
