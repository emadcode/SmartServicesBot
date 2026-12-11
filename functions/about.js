import { renderPolicyPage } from '../site_pages_edge.js';
export function onRequestGet(context) { return renderPolicyPage(context, 'about'); }
export function onRequestHead(context) { return renderPolicyPage(context, 'about').then((r) => new Response(null, { status: r.status, headers: r.headers })); }
