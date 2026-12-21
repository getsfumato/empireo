/** The CLI commands the web offers to copy, built only from plain words. Their parts come from the brain (its
 * repository and default tag, typed by a maintainer) and from the address, so each is checked before it is written:
 * letters, digits and . _ - : / only, never a leading "-" or ".", which no shell (POSIX, cmd.exe, PowerShell) acts on.
 * A part that fails leaves no command at all; the page says why instead. The API stores only such values (LinkIn,
 * BrainPatch), so this catches rows written before it did. */

/** An OCI repository without tag or digest: lowercase host, optional port, path. */
const REFERENCE = /^[a-z0-9][a-z0-9.-]*(?::[0-9]+)?(?:\/[a-z0-9][a-z0-9._-]*)+$/;
/** An OCI tag (distribution spec). */
const TAG = /^[A-Za-z0-9_][A-Za-z0-9._-]{0,127}$/;
/** A brain slug or a key fingerprint (sha256:…). */
const WORD = /^[A-Za-z0-9_][A-Za-z0-9._:-]*$/;

export function pullCommand(reference: string, tag: string): string | null {
  if (!REFERENCE.test(reference) || !TAG.test(tag)) return null;
  return `vitruvio dist pull ${reference} --tag ${tag}`;
}

export function pushCommand(reference: string, tag: string): string | null {
  if (!REFERENCE.test(reference) || !TAG.test(tag)) return null;
  return `vitruvio dist push ${reference} --tag ${tag}`;
}

/** Sign the head, then push it again; joined by && so a failed signature never pushes an unsigned head. */
export function signCommand(brain: string, key: string, reference: string, tag: string): string | null {
  if (!WORD.test(brain) || !WORD.test(key) || !REFERENCE.test(reference) || !TAG.test(tag)) return null;
  return `vitruvio --brain ${brain} auth sign ${key} && \\\n  vitruvio --brain ${brain} dist push \\\n  ${reference} \\\n  --tag ${tag}`;
}
