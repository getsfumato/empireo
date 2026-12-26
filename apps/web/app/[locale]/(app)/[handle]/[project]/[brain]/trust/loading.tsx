import { SkBox, SkHead, SkPage } from "@/components/Skeletons";

export default function TrustLoading() {
  return (
    <SkPage brain>
      <SkHead />
      <SkBox rows={1} cols={["w70", "w12"]} />
      <SkBox rows={2} cols={["w30", "w20", "w20", "w8"]} />
      <SkBox rows={1} cols={["w30", "w20", "w20", "w8"]} />
    </SkPage>
  );
}
