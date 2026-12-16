import type { APIRoute } from "astro";
import { getChannels, getChannelData, getSongMeta } from "../../lib/data";

export function getStaticPaths() {
  return getChannels().map((c) => ({ params: { channel: c.channelId } }));
}

export const GET: APIRoute = ({ params }) => {
  const data = getChannelData(params.channel!);
  const meta = getSongMeta();
  const d: Record<string, number> = {};
  const v = (data?.videos ?? [])
    .filter((x) => x.songs.length)
    .map((x) => [
      x.videoId,
      x.title,
      x.publishedAt.slice(0, 10),
      x.songs.map((s) => {
        const k = `${s.title}\t${s.artist}`;
        const dur = meta.get(k)?.durationSec;
        if (dur) d[k] = dur;
        return [s.timestamp, s.seconds, s.title, s.artist];
      }),
    ]);
  return new Response(JSON.stringify({ v, d }), {
    headers: { "Content-Type": "application/json" },
  });
};
