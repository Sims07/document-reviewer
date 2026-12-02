export const sourceIds = ["mega", "confluence"] as const;
export type SourceId = (typeof sourceIds)[number];

export function isSourceId(value: unknown): value is SourceId {
  return value === "mega" || value === "confluence";
}

export function secureUrl(value: unknown): URL {
  if (
    typeof value !== "string" ||
    value.length > 4096 ||
    /[\u0000-\u0020\u007f]/u.test(value)
  ) {
    throw new Error("URL HTTPS invalide.");
  }
  const url = new URL(value);
  if (url.protocol !== "https:" || url.username || url.password) {
    throw new Error("URL HTTPS sans identifiants requise.");
  }
  return url;
}

export function navigationPolicy(value: unknown, additional: unknown) {
  const url = secureUrl(value);
  if (typeof additional !== "string" || additional.length > 4096) {
    throw new Error("Liste d’origines invalide.");
  }
  const origins = new Set([url.origin]);
  for (const candidate of additional.trim().split(/\s+/u).filter(Boolean)) {
    const origin = secureUrl(candidate);
    if (origin.pathname !== "/" || origin.search || origin.hash) {
      throw new Error(
        "Une origine SSO doit contenir seulement le protocole et le domaine.",
      );
    }
    origins.add(origin.origin);
  }
  return { url: url.href, origins };
}

export function allowsNavigation(
  url: unknown,
  origins: ReadonlySet<string>,
): boolean {
  try {
    return origins.has(secureUrl(url).origin);
  } catch {
    return false;
  }
}
