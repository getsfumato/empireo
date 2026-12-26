"use client";

import { useFormStatus } from "react-dom";

import { Orbit } from "./brand/Orbit";
import { Icon } from "./Icon";

/** The glass of a search field; while its form is being answered, the loader takes its place at the same size. */
export function SearchMark() {
  const { pending } = useFormStatus();
  return pending ? <Orbit size={15} label="" /> : <Icon name="search" size={15} />;
}
