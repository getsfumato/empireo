/** How long a call to the API may take before it is given up, on the server and in the browser alike. Longer than the
 * API's own 15 seconds for a remote runtime, so its answer (RUNTIME_TIMEOUT) arrives before ours. A call that waits on
 * a registry (link, sync) passes its own limit, or none. */
export const REQUEST_TIMEOUT_MS = 30_000;

/** One path segment from the address. Next hands pages their params decoded, so a handle, project or brain may hold
 * a literal "/", "?" or "#"; encoded, it stays one segment of the API path instead of reaching another endpoint or
 * adding a query. Every API path built from the address goes through `projectApi`, `brainApi` or this. */
export const seg = (value: string) => encodeURIComponent(value);

/** The API path of a project, and of a brain, from the segments of the address. */
export const projectApi = (owner: string, project: string) => `/projects/${seg(owner)}/${seg(project)}`;
export const brainApi = (owner: string, project: string, brain: string) => `/b/${seg(owner)}/${seg(project)}/${seg(brain)}`;

/** Whether an API path stays where it says: the last check before a call leaves, on the server and in the browser.
 * A segment that decodes to "." or ".." is resolved by the URL parser into another endpoint (and takes the session
 * with it); one that decodes to a slash, backslash, "?" or "#" would split the path or start a query; control
 * characters are dropped by the parser, so ".\t." would become "..". Any of these and the call is refused. */
export function safeApiPath(path: string): boolean {
  const route = path.split(/[?#]/, 1)[0];
  if (/[\u0000-\u001f\u007f\\]/.test(route)) return false;
  return route.split("/").every((segment) => {
    let decoded: string;
    try {
      decoded = decodeURIComponent(segment);
    } catch {
      return false;
    }
    return decoded !== "." && decoded !== ".." && !/[\\/?#\u0000-\u001f\u007f]/.test(decoded);
  });
}
