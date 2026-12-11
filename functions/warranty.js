import { renderPolicyPage } from '../site_pages_edge.js';
export function onRequestGet(context) { return renderPolicyPage(context, 'warranty'); }
export function onRequestHead(context) { return renderPolicyPage(context, 'warranty').then((r) => new Response(null, { status: r.status, headers: r.headers })); }
