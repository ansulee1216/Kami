// Kami backend: anonymous daily score counter for the "how you stack up" bar.
// Static files in site/ are served by Cloudflare directly; only /api/* reaches this code.
import { DurableObject } from "cloudflare:workers";

// every power total you can actually score: 5 scenes, each worth 0 / 15 / 40 / 80 / 100
const VALID = (() => {
  let s = new Set([0]);
  for (let k = 0; k < 5; k++) {
    const n = new Set();
    for (const v of s) for (const p of [0, 15, 40, 80, 100]) n.add(v + p);
    s = n;
  }
  return s;
})();

// LA-time date key like the game uses (2026-12-14, no zero padding)
const laDay = (offsetDays = 0) => {
  const q = Object.fromEntries(
    new Intl.DateTimeFormat("en-US", { timeZone: "America/Los_Angeles", year: "numeric", month: "numeric", day: "numeric" })
      .formatToParts(new Date(Date.now() + offsetDays * 864e5)).map((x) => [x.type, x.value]));
  return `${q.year}-${+q.month}-${+q.day}`;
};

// one counter per day: {n: players, c: {power: count}}
export class DayStats extends DurableObject {
  async read() {
    return (await this.ctx.storage.get("h")) || { n: 0, c: {} };
  }
  async add(p) {
    const h = await this.read();
    h.n += 1;
    h.c[p] = (h.c[p] || 0) + 1;
    await this.ctx.storage.put("h", h);
    return h;
  }
}

const json = (obj, status = 200) =>
  new Response(JSON.stringify(obj), { status, headers: { "content-type": "application/json", "cache-control": "no-store" } });

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (url.pathname !== "/api/day") return new Response("Not found", { status: 404 });
    const okDays = [laDay(0), laDay(-1), laDay(1)];
    if (req.method === "GET") {
      const d = url.searchParams.get("d");
      if (!okDays.includes(d)) return json({ error: "bad day" }, 400);
      return json(await env.DAYS.get(env.DAYS.idFromName(d)).read());
    }
    if (req.method === "POST") {
      let b;
      try { b = await req.json(); } catch { return json({ error: "bad body" }, 400); }
      const p = Number(b && b.p);
      if (!okDays.includes(b && b.d) || !VALID.has(p)) return json({ error: "bad score" }, 400);
      return json(await env.DAYS.get(env.DAYS.idFromName(b.d)).add(p));
    }
    return json({ error: "method" }, 405);
  },
};
