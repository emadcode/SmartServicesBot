"""Create an isolated, synthetic-only static preview; production docs untouched."""
from pathlib import Path
from datetime import date,timedelta
import ast, argparse, json, shutil, re
ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser();parser.add_argument('output',type=Path);args=parser.parse_args()
out=args.output.resolve()
assert out!=ROOT and out!=ROOT/'docs' and not (ROOT/'docs') in out.parents
out.mkdir(parents=True,exist_ok=False)
shutil.copytree(ROOT/'docs',out/'site')
site=out/'site'
# No Pages Functions in this tree. All API methods blocked or served fixture-only by JS.
(site/'_routes.json').unlink()
tree=ast.parse((ROOT/'tests/live_view_browser.py').read_text())
state=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='state' for t in n.targets))
state['admin_role']='super_admin'
state['last_sync_at']='2026-12-27 12:00:00'
state['vx_metrics']={'active_customers_30d':12,'payments_paid_total':14,'payments_failed_total':1,'payments_pending_total':2,'payment_methods':{'Vodafone Cash':{'total':650},'InstaPay':{'total':950}}}
state['analytics']={'timeframes':{'daily':[{'key':(date(2026,12,27)-timedelta(days=29-i)).isoformat(),'revenue':(i%7+1)*80,'orders':i%4+1} for i in range(30)],'monthly':[{'key':f'2026-{i:02}','revenue':100*i,'orders':i*3} for i in range(1,13)]},'customer_growth':[{'date':(date(2026,12,27)-timedelta(days=13-i)).isoformat(),'new_users':i%3} for i in range(14)]}
state['pending_deposits']=[{'id':'PREVIEW-REQ-01','username':'sample_customer','user_id':'fixture-1','phone':'01000000000','amount':125,'method':'InstaPay'},{'id':'PREVIEW-REQ-02','username':'example_user','user_id':'fixture-2','phone':'01000000001','amount':50,'method':'Vodafone Cash'}]
state['wallet_ledger']=[{'tx_id':'PREVIEW-AUTO-01','operation_type':'auto_recharge_verified','amount':25,'timestamp':'2026-12-27 11:00:00'}]
state['audit_logs']=[{'action':'PREVIEW — sample record','time':'2026-12-27 10:00:00'}]
state['payments_ledger']={'paid_count':14,'pending_count':2,'failed_count':1,'paid':[],'pending':[],'failed':[]}
verification={'ok':True,'sandbox_excluded':True,'evidence_only_policy':True,'summary':{'verified_credits_count':1,'verified_total_egp':25,'observed_unverified':1,'mismatch_count':0,'observed_count':1},'rails_status':{},'observed_transfers':[{'ref':'PREVIEW-REF','device':'fixture','provider':'InstaPay','account':'sample','sender':'example@fixture','amount_egp':125,'source':'fixture','recon_status':'review_required','note':'Illustrative sample, not a real transfer.'}],'verified_credits':[{'created_at':1798372800,'order_id':'PREVIEW-01','user_id':'fixture','amount_egp':25,'source':'fixture'}],'audit_log':[],'blockers':['Preview only; no financial connection.']}
runtime=(ROOT/'scripts/preview/fixture-runtime.js').read_text().replace('__SMARTSERVICE_FIXTURE__',json.dumps(state,ensure_ascii=False)).replace('__SMARTSERVICE_VERIFICATION__',json.dumps(verification,ensure_ascii=False))
(site/'preview-fixture.js').write_text(runtime)
p=site/'admin.html';html=p.read_text()
html, replacements = re.subn(r'<script src="\./sync\.js\?v=[0-9.]+"></script>',
                            lambda m: '<script src="./preview-fixture.js"></script>\n  ' + m.group(0), html, count=1)
assert replacements == 1, "Preview fixture must precede sync client"
html=html.replace('<title>SMART SERVICE','<title>DESIGN PREVIEW — SMART SERVICE',1)
html=html.replace("dashboardPreference() || 'dark'","dashboardPreference() || 'light'",1)
# An explicit theme link opens the isolated preview in the requested mode.
html=html.replace('function dashboardPreference() {', "function dashboardPreference() { const previewTheme=new URLSearchParams(location.search).get('theme'); if (['light','dark'].includes(previewTheme)) return previewTheme;",1)
p.write_text(html)
# No backend proxy, external connections or real form submission from review origin.
(site/'_headers').write_text("""/*
  Cache-Control: no-store
  X-Robots-Tag: noindex, nofollow
  X-Content-Type-Options: nosniff
  X-Frame-Options: DENY
  Referrer-Policy: no-referrer
  Content-Security-Policy: default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; font-src 'self' data:; img-src 'self' data: blob:; media-src 'self' data: blob:; worker-src 'none'; connect-src 'self'; form-action 'none'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'
  Permissions-Policy: geolocation=(), microphone=(), camera=()
""")
(site/'index.html').write_text('<!doctype html><meta charset="utf-8"><title>SmartService design preview</title><meta name="viewport" content="width=device-width,initial-scale=1"><p>SmartService — isolated design preview.</p><p><a href="/admin">Open preview — no password required</a></p>')
(site/'robots.txt').write_text('User-agent: *\nDisallow: /\n')
# No public listing of the actual storefront, nor any app/backend source or private files.
for f in ['sitemap.xml','products.json']:
    (site/f).unlink(missing_ok=True)
print('Built isolated fixture-only dashboard preview:',site)
