"""Offline fixture Playwright smoke test. Run with Python playwright and Chromium installed."""
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from functools import partial
from threading import Thread
from pathlib import Path
from playwright.sync_api import sync_playwright
import json,os,copy
ROOT=Path(__file__).resolve().parents[1]
OUT=Path(os.environ.get('LIVE_VIEW_SCREENSHOTS','/tmp/live-view-screenshots'))
OUT.mkdir(parents=True,exist_ok=True)
class Quiet(SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
server=ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=str(ROOT/'docs')));Thread(target=server.serve_forever,daemon=True).start()
base=f'http://127.0.0.1:{server.server_port}'
state={'services':[{'id':'f1','name':'اشتراك تجريبي','selling_price':150,'stock':10,'category':'AI'}],'users':[],'orders':[{'order_id':'FIXTURE-001','user_id':'fixture','items_summary':'اشتراك تجريبي','total':220,'status':'completed','date':'2026-12-27 02:39:00','source':'website','governorate_code':'ALX'}],
'pending_deposits':[],'settings':{},'stats':{'orders_total_count':28,'users_count':19,'revenue_today':1890,'revenue_total':12840,'orders_awaiting_payment':4,'orders_processing':3,'pending_deposits':2},'geo_analytics':{'totals':{'orders':28,'located_orders':20,'unknown_orders':8},'governorates':[{'code':'CAI','ar':'القاهرة','orders':8,'revenue':800},{'code':'GIZ','ar':'الجيزة','orders':5,'revenue':500},{'code':'ALX','ar':'الإسكندرية','orders':4,'revenue':400},{'code':'DKH','ar':'الدقهلية','orders':2,'revenue':200},{'code':'ASY','ar':'أسيوط','orders':1,'revenue':100}],'unknown':{'orders':8},'products':[]},'geo_purchases':[{'order_id':'FIXTURE-001','date':'2026-12-27 02:39:00','service':'اشتراك تجريبي','amount':220,'source':'website','status':'completed','governorate_code':'ALX'}],'wallet_transactions':[{'id':'FIXTURE-TX','type':'deposit','status':'completed','date':'2026-12-27 02:39:05','amount':25,'method':'Vodafone Cash'}],'last_sync_at':'2026-12-27 02:40:00','live_activity':[],'coupons':[],'tickets':[],'audit_logs':[],'analytics':{},'overview':{},'vx_metrics':{},'service_overrides':{},'subscriptions':[],'abandoned_carts':[],'product_reviews':[]}
errors=[];blocked=[];reqs=[]
with sync_playwright() as p:
 browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
 def setup(w,h):
  page=browser.new_page(viewport={'width':w,'height':h},device_scale_factor=1)
  page.on('pageerror',lambda e:errors.append(str(e)))
  def route(r):
   u=r.request.url;reqs.append(u)
   if not u.startswith(base):blocked.append(u);r.abort();return
   path=u[len(base):].split('?')[0]
   if path.startswith('/admin/api/') or path.startswith('/api/') or path=='/health':
    obj=state if path=='/admin/api/state' else {'ok':True,'status':'ok','online':True}
    r.fulfill(status=200,content_type='application/json',body=json.dumps(obj));return
   r.continue_()
  page.route('**/*',route)
  page.add_init_script(f"""localStorage.setItem('ss_api_url','{base}');sessionStorage.setItem('ss_admin_key','fixture-local-only');sessionStorage.setItem('ss_admin_verified','1');""")
  page.goto(base+'/admin.html?api='+base)
  page.wait_for_selector('#adminWrap',state='visible',timeout=20000)
  page.wait_for_selector('#lvEarthCanvas[data-ready=true]',state='attached',timeout=20000)
  page.wait_for_function("document.getElementById('paOrders')?.textContent==='28'",timeout=20000)
  page.evaluate("document.fonts.ready")
  page.evaluate("""()=>{const note=document.createElement('p');note.textContent='معاينة اختبار · بيانات اصطناعية بالكامل';note.style='position:fixed;bottom:0;left:0;z-index:99999;background:#fff;color:#242424;border:1px solid #aaa;padding:4px 8px;font:12px Arial;pointer-events:none';document.body.append(note)}""")
  return page
 page=setup(1536,1100)
 print('loaded',page.locator('#lvOrders').inner_text(),page.locator('#lvCustomers').inner_text(),errors)
 assert page.locator('#lvOrders').inner_text()=='28'
 assert page.locator('#lvSignal').evaluate("e=>getComputedStyle(e).display==='none'")
 page.evaluate('scrollTo(0,0)');page.screenshot(path=OUT/'integrated-dark.png')
 page.locator('#ssThemeToggle').click();page.screenshot(path=OUT/'integrated-light.png')
 page.locator('.pa-map-preview').click()
 state['geo_purchases'].insert(0,{'order_id':'FIXTURE-002','date':'2026-12-27 02:40:05','service':'شراء تجريبي جديد','amount':150,'source':'telegram_bot','status':'completed','governorate_code':'CAI'})
 state['last_sync_at']='2026-12-27 02:40:08';page.evaluate('loadState(true)');page.wait_for_function("document.getElementById('lvNewEvent').textContent.includes('1 حدث جديد')",timeout=20000)
 assert 'القاهرة' in page.locator('#lvDetail').inner_text();page.wait_for_function("getComputedStyle(document.getElementById('lvSignal')).display!=='none'");page.screenshot(path=OUT/'integrated-event.png')
 page.locator('#lvEgyptMode').click();assert page.locator('#lvEgypt path').count()==27;page.locator('#lvQuery').fill('الجيزة');page.locator('#lvQuery').press('Enter');assert 'الجيزة' in page.locator('#lvDetail').inner_text()
 # existing admin navigation works after header/layout restructuring
 page.evaluate("ssV3Navigate('deposits')");assert page.locator('#tab-deposits').is_visible();page.evaluate("ssV3Navigate('payments')");assert page.locator('#tab-payments').is_visible();page.evaluate("ssV3Navigate('real_transfers')");assert page.locator('#tab-real_transfers').is_visible();page.evaluate("ssV3Navigate('master')")
 m=setup(390,844);m.screenshot(path=OUT/'integrated-mobile.png');assert m.evaluate('document.documentElement.scrollWidth===innerWidth'),m.evaluate('document.documentElement.scrollWidth')
 # Explicitly open the assistant: overview-only checks cannot catch dialog overlap.
 def verify_nora(p, label):
  p.evaluate("_AI_BRIEF_LOADED=true")
  p.locator('#ssNoraFab').click()
  p.wait_for_selector('#ssNoraDialog[open]')
  p.wait_for_function("getComputedStyle(document.getElementById('ssNoraDialog')).opacity==='1'")
  def geometry():
   return p.evaluate("""()=>{const d=document.querySelector('#ssNoraDialog'),b=d.getBoundingClientRect();const c=[...d.querySelectorAll('.ss-nora-hdr-btn,#ssNoraTalk,#aiMicBtn,.ai-drw-foot .send')].map(e=>e.getBoundingClientRect()).filter(r=>r.width);return c.every(r=>r.left>=b.left-1&&r.right<=b.right+1&&r.top>=b.top-1&&r.bottom<=b.bottom+1)&&c.every((a,i)=>c.slice(i+1).every(z=>Math.min(a.right,z.right)-Math.max(a.left,z.left)<=1||Math.min(a.bottom,z.bottom)-Math.max(a.top,z.top)<=1))}""")
  assert geometry(),label
  p.screenshot(path=OUT/('nora-'+label+'.png'))
  p.evaluate("ssNoraSetState('speaking')")
  assert p.locator('#ssNoraInterruptBtn').is_visible()
  p.locator('#ssNoraUtilities').click()
  p.locator('.ss-nora-quick [data-menu="voice"]').click()
  assert p.locator('.ai-voice-bar').is_visible()
  p.locator('.ss-nora-quick [data-menu="tools"]').click()
  assert p.locator('.nora-tools-bar').is_visible()
  p.locator('.ss-nora-quick [data-menu="tools"]').click()
  p.locator('#ssNoraUtilities').click()
  p.get_by_role('button', name='تصغير', exact=True).click()
  assert p.locator('#ssNoraDialog').evaluate("e=>e.classList.contains('ss-nora-minimized')")
  p.get_by_role('button', name='استعادة المحادثة', exact=True).click()
  if label=='mobile':
   assert p.evaluate("document.activeElement.id!=='aiChatInput'")
   p.set_viewport_size({'width':320,'height':640});assert geometry()
   p.set_viewport_size({'width':390,'height':460});assert geometry()
  p.get_by_role('button', name='إغلاق', exact=True).click()
  p.wait_for_function("!document.getElementById('ssNoraDialog').open && document.activeElement.id==='ssNoraFab'")
 verify_nora(page,'desktop');verify_nora(m,'mobile')
 print('PASS fixture auth entry, real snapshot, metrics, baseline/new pulse, province search, dark, original nav routes, mobile, Nora launcher and controls; blocked external URLs',len(blocked),'page errors',errors[:10])
 assert not errors,errors
server.shutdown()
