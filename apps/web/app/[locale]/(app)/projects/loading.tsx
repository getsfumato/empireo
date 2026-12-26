import { SkBox, SkHead, SkPage } from "@/components/Skeletons";

export default function ProjectsLoading() {
  return (
    <SkPage className="forge page">
      <SkHead action />
      <SkBox rows={2} cols={["w30", "w20", "w16"]} />
      <SkBox rows={1} cols={["w30", "w20", "w16"]} />
    </SkPage>
  );
}
