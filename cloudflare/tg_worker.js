const REPO = "gyutedy/CRUSADER_DELTA_LIGHT";
const WORKFLOW = "bot_webhook.yml";

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (url.pathname === "/setup") {
      const hook = `${url.origin}/tg`;
      const q = new URLSearchParams({ url: hook, secret_token: env.TG_SECRET || "" });
      const r = await fetch(
        `https://api.telegram.org/bot${env.TG_TOKEN}/setWebhook?${q}`
      );
      const data = await r.json();
      return new Response(JSON.stringify(data), {
        status: data.ok ? 200 : 502,
        headers: { "content-type": "application/json" },
      });
    }

    if (url.pathname !== "/tg") {
      return new Response("not found", { status: 404 });
    }
    if (request.method !== "POST") {
      return new Response("method not allowed", { status: 405 });
    }
    if (env.TG_SECRET && request.headers.get("x-telegram-bot-api-secret-token") !== env.TG_SECRET) {
      return new Response("forbidden", { status: 403 });
    }

    let update;
    try {
      update = await request.json();
    } catch {
      return new Response("bad json", { status: 400 });
    }

    const body = JSON.stringify({ ref: "main", inputs: { update: JSON.stringify(update) } });
    const r = await fetch(
      `https://api.github.com/repos/${REPO}/actions/workflows/${WORKFLOW}/dispatches`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${env.GH_PAT}`,
          Accept: "application/vnd.github+json",
          "Content-Type": "application/json",
          "User-Agent": "crusader-tg-webhook",
        },
        body,
      }
    );
    if (!r.ok) {
      return new Response(`github ${r.status}`, { status: 502 });
    }
    return new Response(JSON.stringify({ ok: true }), {
      headers: { "content-type": "application/json" },
    });
  },
};
