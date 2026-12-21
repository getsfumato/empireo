/** How long a call to the API may take before it is given up, on the server and in the browser alike. */
export const REQUEST_TIMEOUT_MS = 15_000;

/** Whether an API path stays where it says. Paths are built from the address (handles, projects, brains, block ids),
 * and a segment such as `%2e%2e` decodes to `..` and is resolved by the URL parser, sending the call (and the
 * session that goes with it) to another endpoint. Such a path, or one with an encoded slash or backslash, is refused. */
export function safeApiPath(path: string): boolean {
  const route = path.split(/[?#]/, 1)[0];
  return route.split("/").every((segment) => {
    let decoded: string;
    try {
      decoded = decodeURIComponent(segment);
    } catch {
      return false;
    }
    return decoded !== "." && decoded !== ".." && !/[\\/]/.test(decoded) && !/[\\]/.test(segment);
  });
}
