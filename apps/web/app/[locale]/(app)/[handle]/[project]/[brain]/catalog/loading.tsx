import { SkBox, SkHead, SkList, SkPage } from "@/components/Skeletons";

export default function CatalogLoading() {
  return (
    <SkPage className="forge wide norail" rail={0} brain>
      <SkHead />
      <div className="catalog">
        <SkList rows={4} />
        <SkBox rows={5} cols={["w40", "w12", "w8"]} />
      </div>
    </SkPage>
  );
}
