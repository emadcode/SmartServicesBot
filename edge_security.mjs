/** Shared backend-origin validation for all Pages functions.
 * Dynamic discovery is limited to the deployed Cloudflare tunnel namespace.
 * Other production hosts must be explicitly configured by the owner.
 */
export function normalizeBackendOrigin(value, configured = false) {
  try {
    const url = new URL(String(value || '').trim());
    if (url.protocol !== 'https:' || url.username || url.password || url.port ||
        url.pathname !== '/' || url.search || url.hash) return '';
    const host = url.hostname.toLowerCase();
    if (!/^[a-z0-9-]+(?:\.[a-z0-9-]+)+$/.test(host) ||
        /^\d+(?:\.\d+)+$/.test(host) || host.endsWith('.local') ||
        ['pages.dev','github.io','netlify.app','vercel.app'].some(s => host === s || host.endsWith('.'+s))) return '';
    if (!configured && !host.endsWith('.trycloudflare.com')) return '';
    return url.origin;
  } catch (_) { return ''; }
}
