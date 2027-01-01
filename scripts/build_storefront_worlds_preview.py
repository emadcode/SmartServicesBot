"""Create a public-catalogue-only design preview; never copy private data or enable checkout."""
from __future__ import annotations
import ast, io, json, pathlib, re, shutil, sys, urllib.parse, urllib.request, os
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw, ImageFont
ROOT=pathlib.Path(__file__).resolve().parents[1]
OUT=pathlib.Path(sys.argv[1]).resolve()
if OUT.exists() and any(OUT.iterdir()): raise SystemExit("Preview output must be empty")
OUT.mkdir(parents=True,exist_ok=True)
BASE="https://smartservicesbot.pages.dev"
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**k):return None
opener=urllib.request.build_opener(NoRedirect())
def read(path,limit):
    req=urllib.request.Request(BASE+path,headers={"User-Agent":"SmartServices isolated storefront preview"})
    with opener.open(req,timeout=25) as res:
        result=res.read(limit+1)
        if len(result)>limit:raise ValueError("response too large")
        return result
raw=json.loads(read("/api/public/store",2_000_000))
allowed={"id","name","category","cat_label","description","duration","warranty","warranty_policy","refund_policy","delivery_type","stock","sold_count","rating_avg","reviews_count","price_egp","old_price_egp","is_offer","feature_badge","features","logo_url","banner_img","image_alt","gallery_images","video_url","video_title","video_thumbnail","video_provider","video_status","video_verified","video_show_details","video_show_card"}
services=[{k:v for k,v in s.items() if k in allowed} for s in raw["services"] if isinstance(s,dict) and re.fullmatch(r"[a-zA-Z0-9_-]{1,120}",str(s.get("id","")))]
rate=float(raw["usd_egp"]);assert 10<rate<200 and services
# Only assets required by the public storefront. No admin, functions, private storage or bot code.
for name in ("index.html","bot_logo.png","bs_icon.png","brand_logo.svg","banner.jpg","hero_ai.jpg","robots.txt"):
    src=ROOT/"docs"/name
    if src.is_file():shutil.copy2(src,OUT/name)
for name in ("logos","fonts"):
    shutil.copytree(ROOT/"docs"/name,OUT/name)
(OUT/"assets"/"vendor").mkdir(parents=True)
for name in ("gsap-3.13.0.min.js","GSAP-NOTICE.txt","lucide-0.468.0.min.js","LUCIDE-LICENSE.txt"):
    shutil.copy2(ROOT/"docs"/"assets"/"vendor"/name,OUT/"assets"/"vendor"/name)
for name in ("product-worlds.css","product-worlds.js","compact-showcase.js","storefront-mark.svg","product-worlds-cinema.css","product-worlds-cinema.js","product-worlds-library.css","product-worlds-library.js","product-worlds-gallery.css","product-worlds-gallery.js","product-worlds-detail.css","product-worlds-detail.js","product-worlds-grid.css","storefront-actions.css"):
    shutil.copy2(ROOT/"docs"/"assets"/name,OUT/"assets"/name)
shutil.copytree(ROOT/"docs"/"assets"/"product-worlds",OUT/"assets"/"product-worlds")
shutil.copytree(ROOT/"docs"/"assets"/"original-demos",OUT/"assets"/"original-demos")
assert not (ROOT/"docs"/"assets"/"service-art").exists(), "Unapproved media must not be packaged"
assert not (ROOT/"docs"/"assets"/"service-reference").exists(), "Unapproved media must not be packaged"
assert not (ROOT/"docs"/"assets"/"service-demos").exists(), "Unapproved media must not be packaged"
# Use the reviewed price-stamping function on the public artwork for preview FX.
# This is display-only, independent of all payment and database logic.
tree=ast.parse((ROOT/"bot.py").read_text(encoding="utf-8"))
scope={"os":os,"__file__":str(ROOT/"bot.py")}
for fname in ("_poster_font","_fmt_poster_num","_draw_price_badge_on_poster"):
    fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==fname)
    exec(compile(ast.Module(body=[fn],type_ignores=[]),"bot.py","exec"),scope)
(OUT/"api"/"poster").mkdir(parents=True)
def poster(s):
    sid=str(s["id"]);price=float(s["price_egp"]);old=float(s.get("old_price_egp") or 0)
    qs={"p":price,"fxv":str(rate)+"-2"}
    if old>price:qs["o"]=old
    try:
        data=read("/api/poster/"+urllib.parse.quote(sid,safe="")+".jpg?"+urllib.parse.urlencode(qs),2_000_000)
        img=Image.open(io.BytesIO(data)).convert("RGBA")
        assert img.size==(1200,675)
        # Remove the prior stamped text, then use the reviewed price badge.
        ImageDraw.Draw(img).rounded_rectangle((48,386,532,538),radius=20,fill=(11,18,34,255))
        img=scope["_draw_price_badge_on_poster"](img,price,old,old>price,(37,99,235),round(price/rate,2))
        img.convert("RGB").save(OUT/"api"/"poster"/(sid+".jpg"),quality=88)
    except Exception:
        src=ROOT/"docs"/"posters"/(sid+".jpg")
        if src.exists():shutil.copy2(src,OUT/"api"/"poster"/(sid+".jpg"))
        else:Image.open(ROOT/"docs"/"hero_ai.jpg").convert("RGB").save(OUT/"api"/"poster"/(sid+".jpg"),quality=85)
    s["banner_img"]="/api/poster/"+sid+".jpg"
    s["gallery_images"]=[] # no external content/session dependencies in the isolated preview
    # Only same-origin recognizable logo paths; never expose arbitrary external URLs.
    logo=s.get("logo_url") or ""
    basename=pathlib.PurePosixPath(urllib.parse.urlsplit(logo).path).name
    if basename and (OUT/"logos"/basename).is_file():s["logo_url"]="/logos/"+basename
    else:
        n=str(s.get("name","")).lower()
        aliases=[("chatgpt","chatgpt"),("claude","claude"),("canva","canva"),("muse","muse"),("edx","edx"),("express","express"),("udemy","udemy"),("grammarly","grammarly"),("surfshark","surfshark"),("proton","proton"),("spotify","spotify"),("outlook","outlook"),("autodesk","autodesk"),("codex","chatgpt"),("esim","esim"),("picsart","picsart"),("capcut","capcut"),("youtube","youtube"),("كانفا","canva"),("مايكروسوفت","ms365")]
        match=next((brand for key,brand in aliases if key in n and (OUT/"logos"/(brand+"_mark.png")).is_file()),None)
        s["logo_url"]="/logos/"+match+"_mark.png" if match else "/bot_logo.png"
with ThreadPoolExecutor(max_workers=5) as pool:list(pool.map(poster,services))
snapshot={"store_name":"SmartServices","bot_username":"TheSmartServices_bot","services":services,"usd_egp":rate,"bundles":raw.get("bundles",[]),"news":[],"proof_stats":raw.get("proof_stats",{}),"site_appearance":{k:v for k,v in raw.get("site_appearance",{}).items() if k in {"site_theme","site_layout","site_card_style","site_show_hero","site_show_bundles","site_show_news","site_show_faq","site_view_mode"}},"site_theme":raw.get("site_theme","eneba_pro"),"site_layout":raw.get("site_layout","bento_showcase")}
(OUT/"worlds-preview-data.json").write_text(json.dumps(snapshot,ensure_ascii=False),encoding="utf-8")
(OUT/"sync.js").write_text("""window.__WORLDS_PREVIEW__=true;window.SmartSync={getApiUrl:()=>location.origin,autoDiscoverApi:async()=>{},fetchApi:(path,opts={})=>{if(String(opts.method||'GET').toUpperCase()!=='GET')return Promise.resolve(new Response(JSON.stringify({ok:false,error:'preview_only'}),{status:403,headers:{'Content-Type':'application/json'}}));if(String(path).startsWith('/api/public/store'))return fetch('/worlds-preview-data.json',{cache:'no-store'});return Promise.resolve(new Response(JSON.stringify({ok:false,error:'preview_only'}),{status:403,headers:{'Content-Type':'application/json'}}));},getUserId:()=>null,getUser:()=>null};""",encoding="utf-8")
shutil.copy2(ROOT/"design-previews"/"storefront-concepts.html", OUT/"concepts.html")
html=(OUT/"index.html").read_text(encoding="utf-8")
html=html.replace("<body class=\"layout-bento_showcase\">","<body class=\"layout-bento_showcase\"><div style=\"padding:8px 12px;background:#fff2cf;color:#503c13;text-align:center;font:700 12px system-ui\">DESIGN PREVIEW · بيانات للمعاينة فقط · لا عمليات مالية حقيقية</div>",1)
# External purchase buttons/links and Telegram bridge cannot act in this preview.
html=html.replace('<script src="https://telegram.org/js/telegram-web-app.js"></script>','')
html=html.replace("</body>","<script>window.open=()=>{alert('Design preview only — external purchasing is disabled.');return null};document.addEventListener('click',e=>{const a=e.target.closest('a[href]');if(a&&a.origin!==location.origin){e.preventDefault();e.stopImmediatePropagation();alert('Design preview only — external purchasing is disabled.');}},true);</script></body>")
(OUT/"index.html").write_text(html,encoding="utf-8")
# Deep links on a static Pages preview use the same safe shell, never a real API.
(OUT/"_redirects").write_text("/p/* /index.html 200\n",encoding="utf-8")
(OUT/"robots.txt").write_text("User-agent: *\nDisallow: /\n",encoding="utf-8")
(OUT/"_headers").write_text("/*\n  X-Robots-Tag: noindex, nofollow\n  X-Content-Type-Options: nosniff\n  Referrer-Policy: no-referrer\n  Content-Security-Policy: connect-src 'self'; form-action 'none'; frame-ancestors 'none'; object-src 'none'; base-uri 'self'\n",encoding="utf-8")
assert not (OUT/"admin.html").exists() and not (OUT/"_routes.json").exists()
print(f"Isolated preview: {len(services)} public services; FX {rate}; financial writes disabled.")
