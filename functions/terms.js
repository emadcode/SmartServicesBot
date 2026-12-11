import { renderPolicyPage } from '../site_pages_edge.js';
export function onRequestGet(context) { return renderPolicyPage(context, 'terms'); }
export function onRequestHead(context) { return renderPolicyPage(context, 'terms').then((r) => new Response(null, { status: r.status, headers: r.headers })); }
