import { SkBox, SkForm, SkHead, SkPage } from "@/components/Skeletons";

/** In a route group of its own: at the project's segment it would also wrap every brain, whose layout must answer a
 * missing brain with a 404 before anything is sent. */
export default function ProjectLoading() {
  return (
    <SkPage className="forge page">
      <SkHead />
      <SkBox rows={3} cols={["w30", "w20", "w16"]} />
      <SkForm fields={2} />
    </SkPage>
  );
}
