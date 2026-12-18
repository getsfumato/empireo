import { TopBar } from "@/components/TopBar";

/** Everything behind the door: the top bar, then the page. The landing and the sign-in pages stand outside this
 * group and draw their own frame. */
export default function AppLayout({ children }: LayoutProps<"/[locale]">) {
  return (
    <div className="ui app">
      <TopBar />
      {children}
    </div>
  );
}
