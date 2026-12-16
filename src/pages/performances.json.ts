import type { APIRoute } from "astro";
import { getChannels, getChannelData, getSongMeta } from "../lib/data";

type Take = [string, number];

export const GET: APIRoute = () => {
  const channels = getChannels();
  const videos: Record<string, [string, string, number]> = {};
  const takes = new Map<string, Take[]>();

  channels.forEach((ch, chIdx) => {
    const data = getChannelData(ch.channelId);
    if (!data) return;
    for (const v of data.videos) {
      if (v.videoStatus === "unavailable") continue;
      for (const s of v.songs) {
        if (!s.seconds || s.seconds <= 0) continue;
        const key = `${s.title}\t${s.artist}`;
        const list = takes.get(key);
        if (list) list.push([v.videoId, s.seconds]);
        else takes.set(key, [[v.videoId, s.seconds]]);
        videos[v.videoId] = [v.title, v.publishedAt.slice(0, 10), chIdx];
      }
    }
  });

  const meta = getSongMeta();
  const songs: Record<string, Take[]> = {};
  const m: Record<string, [number, string[]]> = {};
  for (const [key, list] of takes) {
    const sm = meta.get(key);
    m[key] = [sm?.durationSec ?? 0, sm?.tags ?? []];
    list.sort((a, b) => {
      const da = videos[a[0]][1], db = videos[b[0]][1];
      return da < db ? -1 : da > db ? 1 : a[1] - b[1];
    });
    songs[key] = list;
  }

  return new Response(
    JSON.stringify({ c: channels.map((c) => c.name), v: videos, s: songs, m }),
    { headers: { "Content-Type": "application/json" } }
  );
};
