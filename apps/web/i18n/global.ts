import en from "../messages/en.json";
import es from "../messages/es.json";

declare module "use-intl" {
  interface AppConfig {
    Messages: typeof en;
  }
}

/** Leaf strings collapse to `true`, so only the key tree is compared. ICU wording can differ. */
type Shape<T> = T extends string ? true : { [K in keyof T]: Shape<T[K]> };

type Equal<A, B> =
  (<T>() => T extends A ? 1 : 2) extends <T>() => T extends B ? 1 : 2 ? true : false;

type Assert<T extends true> = T;

type MessagesMatch = Assert<Equal<Shape<typeof en>, Shape<typeof es>>>;

export const messagesMatch: MessagesMatch = true;
