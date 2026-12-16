export function slugify(title: string, artist: string): string {
  const raw = `${title}__${artist}`;
  const base = raw
    .toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 60);

  let hash = 5381;
  for (let i = 0; i < raw.length; i++) {
    hash = ((hash << 5) + hash + raw.charCodeAt(i)) & 0x7fffffff;
  }
  const suffix = hash.toString(36).slice(0, 6);

  return `${base}-${suffix}`;
}
