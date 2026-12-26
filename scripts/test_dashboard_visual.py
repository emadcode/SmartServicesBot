"""Isolated Chromium smoke test; all remote requests are blocked.
Run from repository root: python scripts/test_dashboard_visual.py
Optional CHROMIUM_EXECUTABLE and DASHBOARD_SCREENSHOTS directory.
"""
import datetime, pathlib, mimetypes, os
from playwright.sync_api import sync_playwright
ROOT=pathlib.Path(__file__).resolve().parents[1]/'docs'
SCREENSHOTS=pathlib.Path(os.environ.get('DASHBOARD_SCREENSHOTS','/tmp/dashboard-review'))
SCREENSHOTS.mkdir(parents=True,exist_ok=True)
today=datetime.datetime.now(datetime.timezone.utc)
orders=[dict(order_id='DEMO-'+str(i+101),username='حساب تجريبي '+str(i+1),total=(i+1)*45,status=['completed','processing','awaiting_payment'][i%3],date=(today-datetime.timedelta(days=i%6)).strftime('%Y-%m-%d'),items_summary=['ChatGPT Plus','Canva Pro','CapCut Pro'][i%3]) for i in range(10)]
state=dict(stats=dict(orders_awaiting_payment=3,orders_processing=4,pending_deposits=2,revenue_today=450,revenue_total=2475,orders_total_count=10,users_count=24),orders=orders,users=[],settings={},services=[],live_activity=[],popular_services=[dict(name='ChatGPT Plus',orders=4),dict(name='Canva Pro',orders=3),dict(name='CapCut Pro',orders=2)],analytics=dict(customer_growth=[dict(new_users=i) for i in [1,4,3,5,6,4]]),vx_metrics=dict(payment_methods={'Vodafone Cash':{'total':260},'InstaPay':{'total':190}}))
from urllib.parse import urlparse
def route(r):
    u=urlparse(r.request.url)
    if u.hostname!='preview.invalid': return r.abort()
    p=(ROOT/u.path.strip('/')).resolve()
    if p.is_relative_to(ROOT) and p.is_file(): return r.fulfill(path=str(p),content_type=mimetypes.guess_type(p.name)[0] or 'application/octet-stream')
    if u.path.startswith('/admin/api/state'): return r.fulfill(json=state)
    return r.fulfill(status=404,json={'ok':False})
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
    for name,w,h in [('desktop',1440,1000),('mobile',390,844)]:
        c=b.new_context(viewport=dict(width=w,height=h),device_scale_factor=1)
        c.route('**/*',route)
        p=c.new_page(); errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
        p.goto('http://preview.invalid/admin.html',wait_until='domcontentloaded')
        p.wait_for_timeout(1000)
        assert p.locator('#adminAuthGate').is_visible()
        assert not p.locator('#adminWrap').is_visible()
        p.locator('.vx-auth-eye').click()
        assert p.locator('#gateKeyInput').get_attribute('type') == 'text'
        p.locator('.vx-auth-eye').click()
        assert p.locator('#gateKeyInput').get_attribute('type') == 'password'
        if name=='desktop':p.screenshot(path=str(SCREENSHOTS/'auth.png'))
        # sandbox only: feed an illustrative state through the live renderer; no network to production
        p.evaluate("""state=>{document.querySelector('#adminAuthGate').style.display='none';document.querySelector('#adminWrap').style.display='grid';window.STATE=state;ssV3Data=state;ssV3Render(state,false);neonRender(state,false);window.ssRenderNotifications?.(state);}""",state)
        p.evaluate("""()=>{document.querySelector('#ssGreeting').insertAdjacentHTML('afterend','<small style="color:var(--ss-muted)">معاينة محلية ببيانات تجريبية</small>')}""")
        p.wait_for_timeout(800)
        p.mouse.move(1,1)
        p.evaluate('window.scrollTo(0,0)')
        p.screenshot(path=str(SCREENSHOTS/(name+'-light.png')),full_page=True)
        p.screenshot(path=str(SCREENSHOTS/(name+'-light-fold.png')))
        assert p.evaluate('document.documentElement.scrollWidth-innerWidth') <= 1
        assert p.locator('#ccMetrics button').count()==4
        assert p.locator('#ssPendingQueue button').count()==3
        assert not errors, errors
        assert p.locator('#ccOrders tr').count()==5
        assert p.locator('#ccChart svg').is_visible()
        assert p.locator('#ssEgyptSection').is_visible()
        p.locator('details.performance summary').click()
        assert p.locator('#ssExecKpis').is_visible()
        p.locator('details.performance summary').click()
        p.locator('#ssThemeToggle').click();p.wait_for_timeout(200)
        p.mouse.move(1,1)
        p.evaluate('window.scrollTo(0,0)')
        p.wait_for_timeout(100)
        assert p.evaluate('document.documentElement.dataset.theme') == 'dark'
        p.screenshot(path=str(SCREENSHOTS/(name+'-dark.png')),full_page=True)
        p.screenshot(path=str(SCREENSHOTS/(name+'-dark-fold.png')))
        def navigate(key, group):
            if name=='mobile':
                p.get_by_role('button',name='فتح القائمة').click()
                assert p.locator('#ssV3Sidebar').is_visible()
            p.locator(f'#ssWorkspaceRail [data-workspace="{group}"]').click()
            assert p.locator(f'#ssWorkspaceRail [data-workspace="{group}"]').get_attribute('aria-pressed')=='true'
            p.locator(f'[data-cc-key="{key}"]').click()
            assert p.locator('#tab-'+key).is_visible(), key
        if name=='desktop':
            p.locator('#neonCollapse').click()
            assert p.locator('#adminWrap').evaluate("(el)=>el.classList.contains('neon-collapsed')")
            p.locator('#ssWorkspaceRail [data-workspace="1"]').click()
            assert not p.locator('#adminWrap').evaluate("(el)=>el.classList.contains('neon-collapsed')")
        for key,group in [('deposits',1),('payments',1),('real_transfers',1),('users',1),('orders',1),('finance',1),('prices',1),('monitoring',2),('security',3),('master',0)]:
            navigate(key,group)
        # Pending and finance tiles are still the original navigation actions.
        p.locator('#ssPendingQueue button').last.click()
        assert p.locator('#tab-deposits').is_visible()
        navigate('master',0)
        p.locator('#ccMetrics button').first.click()
        assert p.locator('#tab-finance').is_visible()
        # Search uses the real navigation binding.
        p.locator('#ccSearch').fill('العملاء')
        p.locator('#ccSearchResults button').first.click()
        assert p.locator('#tab-users').is_visible()
        assert not errors, errors
        print(name+': auth, layout, 7 metrics, charts, performance, theme, payments, transfers, users, orders, finance, catalogue, search passed')
        c.close()
    b.close()
