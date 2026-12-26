import { SkList, SkPage } from "@/components/Skeletons";

export default function SearchLoading() {
  return (
    <SkPage brain>
      <span className="sk input-sk tall" aria-hidden="true" />
      <SkList rows={4} />
    </SkPage>
  );
}
