import { renderPolicyPage } from '../site_pages_edge.js';
export function onRequestGet(context) { return renderPolicyPage(context, 'refund'); }
export function onRequestHead(context) { return renderPolicyPage(context, 'refund').then((r) => new Response(null, { status: r.status, headers: r.headers })); }
