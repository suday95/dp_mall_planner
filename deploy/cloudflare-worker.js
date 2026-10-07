// Cloudflare Worker that gives the deployment a stable public name (https://<worker>.<account>.workers.dev).
// It forwards read-only traffic to the EC2 server's Cloudflare Tunnel. If the tunnel address changes,
// only ORIGIN changes. Writes are refused here as well as by nginx on the server.
const ORIGIN = "https://suggesting-sally-unit-driving.trycloudflare.com";

export default {
  async fetch(request) {
    if (request.method !== "GET" && request.method !== "HEAD") {
      return new Response(JSON.stringify({ error: "read_only", message: "the public deployment is read-only" }), {
        status: 403,
        headers: { "content-type": "application/json" },
      });
    }
    const url = new URL(request.url);
    const headers = new Headers(request.headers);
    headers.delete("host");
    const upstream = await fetch(ORIGIN + url.pathname + url.search, { method: request.method, headers, redirect: "manual" });
    const response = new Response(upstream.body, upstream);
    if (url.pathname.startsWith("/api/")) response.headers.set("cache-control", "no-store"); // live data: never cache
    return response;
  },
};
