"""Visual review on the owner's Windows Chrome only; synthetic preview, never production.
Run: py -m pip install playwright
     py tests/local_chrome_workbench.py --output screenshots
Requires the locally installed Google Chrome; does not install/run a cloud browser.
"""
from argparse import ArgumentParser
from pathlib import Path
from urllib.parse import urlsplit
import json, os, sys, time
from playwright.sync_api import sync_playwright
p=ArgumentParser()
p.add_argument('--url',default='https://premium-workspace-preview.smartservicesbot.pages.dev/admin')
p.add_argument('--output',default='smartservice-workbench-qa')
p.add_argument('--mobile-polish-only',action='store_true',help='Run 360/390/430px in Arabic dark mode for the targeted polish.')
args=p.parse_args()
if os.name!='nt':
    raise SystemExit('Owner-approved testing is limited to local Windows Chrome.')
u=urlsplit(args.url)
if u.scheme!='https' or not u.hostname or not u.hostname.endswith('.smartservicesbot.pages.dev'):
    raise SystemExit('Only the isolated Cloudflare preview origin is allowed.')
out=Path(args.output);out.mkdir(parents=True,exist_ok=True)
sizes=[(320,568),(360,800),(390,844),(430,932),(768,1024),(1024,768),(1280,720),(1366,768),(1440,900),(1920,1080)]
if args.mobile_polish_only:sizes=[(360,800),(390,844),(430,932)]
origin=f'{u.scheme}://{u.netloc}'
all_results=[]
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='chrome',headless=False)
    try:
        for width,height in sizes:
            for lang in (('ar',) if args.mobile_polish_only else ('ar','en')):
                for theme in (('dark',) if args.mobile_polish_only else ('light','dark')):
                    name=f'{width}x{height}-{lang}-{theme}'
                    ctx=browser.new_context(viewport={'width':width,'height':height},locale='ar-EG' if lang=='ar' else 'en-GB',device_scale_factor=1, reduced_motion='reduce')
                    ctx.add_init_script(f"localStorage.setItem('ss_lang',{json.dumps(lang)});localStorage.setItem('ss_admin_lang',{json.dumps(lang)});localStorage.setItem('ss_theme_mode',{json.dumps(theme)});")
                    ctx.route('**/*', lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                    page=ctx.new_page();issues=[];errors=[];failed=[]
                    page.on('pageerror',lambda e:errors.append(str(e)))
                    page.on('requestfailed',lambda r:failed.append((r.url,r.failure)))
                    try:
                        page.goto(args.url,wait_until='domcontentloaded')
                        page.wait_for_function('window.__SMARTSERVICE_PREVIEW_FIXTURE__===true')
                        page.locator('#wsSignIn').wait_for(state='visible')
                        page.screenshot(path=str(out/f'{name}-login.png'))
                        page.locator('#wsSignIn').click()
                        page.locator('#adminWrap').wait_for(state='visible')
                        page.wait_for_function("document.querySelector('#wbViewOperations')?.hidden===false && document.querySelector('#paRevenue')?.textContent!=='—'")
                        if lang=='ar':
                            if page.locator('#paRevenue').inner_text()!='12,840 ج.م':issues.append('Incorrect Western digit money formatting')
                            if page.locator('#neonDate option[value=month]').inner_text()!='آخر 30 يومًا':issues.append('Incorrect Western digits in date filter')
                            if page.locator('.wb-customer-ratio').inner_text().replace('\n',' ').strip()!='12 من 19':issues.append('Customer ratio incorrect')
                        if page.locator('#wsSnapshotStatus').is_visible() or page.locator('#faDataState').is_visible():issues.append('Duplicate fixture notice')
                        page.locator('#paReview').click()
                        if not page.locator('#wbReviewQueue').evaluate('(e)=>Math.abs(e.getBoundingClientRect().top)<innerHeight'):issues.append('Pending stat did not scroll to review')
                        for view in ('Operations','Financial','Geography'):
                            page.locator('#wbNav'+view).click()
                            page.locator('#wbView'+view).wait_for(state='visible')
                            if page.evaluate('document.documentElement.scrollWidth > innerWidth+2'): issues.append(f'{view}: horizontal page overflow')
                            page.screenshot(path=str(out/f'{name}-{view}.png'))
                        page.locator('#wbNavOperations').click()
                        # All original navigation links are executed, including
                        # those normally inside collapsed sidebar groups.
                        routes=page.locator('#ssV3Sidebar [data-cc-key]').evaluate_all("(els)=>els.map(e=>e.dataset.ccKey)")
                        for route in routes:
                            if route=='nora':continue
                            page.locator(f'#ssV3Sidebar [data-cc-key="{route}"]').evaluate('(e)=>e.click()')
                            if route=='reports':continue
                            page.wait_for_function("(id)=>document.getElementById('tab-'+id)?.classList.contains('active')",arg=route,timeout=3000)
                            if page.evaluate('document.documentElement.scrollWidth > innerWidth+2'):issues.append(f'{route}: horizontal page overflow')
                        page.evaluate("ssV3Navigate('master')")
                        launch=page.locator('#wbNoraLauncher') if width<=1024 else page.locator('#ssNoraFab')
                        launch.click()
                        page.locator('#ssNoraDialog[open]').wait_for(state='visible')
                        panel=page.locator('#ssNoraDialog').bounding_box()
                        if width<=760 and panel and panel['height']>height*.65:issues.append('Nora default panel occupies over 65% of viewport')
                        if page.locator('#aiMicBtn').is_visible():issues.append('Preview mic is visible')
                        send=page.locator('#aiAssistantDrawer .ai-drw-foot .send')
                        if send.is_enabled():issues.append('Empty composer send enabled')
                        page.locator('#aiChatInput').fill('اختبار' if lang=='ar' else 'test')
                        if not send.is_enabled():issues.append('Nonempty composer send disabled')
                        page.locator('#aiChatInput').fill('')
                        if send.is_enabled():issues.append('Cleared composer send enabled')
                        if width<=760:
                            handle=page.locator('#ssNoraDragHandle')
                            if not page.locator('#ssNoraDialog').evaluate('(e)=>e.matches(":modal")'):issues.append('No native modal backdrop')
                            if page.locator('#ssNoraMinimize').is_visible() or page.locator('#ssNoraExpand').is_visible():issues.append('Extra Nora header controls')
                            for control in (handle,page.locator('#ssNoraClose'),page.locator('#ssNoraUtilities'),send):
                                box=control.bounding_box()
                                if not box or min(box['width'],box['height'])<44:issues.append('Nora touch target below 44px')
                            handle.click()
                            if handle.get_attribute('aria-expanded')!='true':issues.append('Handle did not expand')
                            handle.click()
                            if handle.get_attribute('aria-expanded')!='false':issues.append('Handle did not collapse')
                        page.screenshot(path=str(out/f'{name}-nora.png'))
                        if width<=760 and panel and panel['y']>10:
                            page.mouse.click(width/2,panel['y']/2)
                        else:page.locator('#ssNoraClose').click()
                        page.locator('#ssNoraDialog').wait_for(state='hidden')
                        if page.locator('html').get_attribute('dir')!=('rtl' if lang=='ar' else 'ltr'):issues.append('Incorrect direction')
                        if page.locator('html').get_attribute('data-theme')!=theme:issues.append('Incorrect theme')
                    except Exception as exc:issues.append(str(exc))
                    finally:
                        all_results.append({'case':name,'issues':issues,'page_errors':errors,'failed_requests':failed})
                        ctx.close()
                        (out/'results.json').write_text(json.dumps(all_results,ensure_ascii=False,indent=2),encoding='utf-8')
    finally:browser.close()
print('Cases:',len(all_results),'with issues:',sum(bool(r['issues'] or r['page_errors']) for r in all_results))
sys.exit(1 if any(r['issues'] or r['page_errors'] for r in all_results) else 0)
