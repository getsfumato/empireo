/** Where Empireo lives. Shared links and the social image resolve against it, and a handle's trust-root subject is
 * written on its host (`empireo.studio/<handle>`). Set NEXT_PUBLIC_EMPIREO_SITE_URL for a preview or a local stack. */
export const SITE = new URL(process.env.NEXT_PUBLIC_EMPIREO_SITE_URL ?? "https://empireo.studio");
