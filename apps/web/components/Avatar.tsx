import Image from "next/image";

/** A person: their photo, or the first letter of their handle when they have none. The name beside it is what a screen
 * reader reads, so the picture itself is silent. */
export function Avatar({ src, name, size = "md" }: { src?: string | null; name: string; size?: "sm" | "md" | "lg" }) {
  const px = { sm: 22, md: 30, lg: 88 }[size];
  return (
    <span className={size === "md" ? "avatar" : `avatar ${size}`} aria-hidden="true">
      {src ? <Image src={src} alt="" width={px} height={px} unoptimized referrerPolicy="no-referrer" /> : name.slice(0, 1).toUpperCase()}
    </span>
  );
}
