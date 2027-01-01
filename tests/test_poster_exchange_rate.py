"""Isolated tests for storefront/poster FX consistency; no bot import or real writes."""
import ast
import io
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw, ImageFont

ROOT=Path(__file__).resolve().parents[1]
SOURCE=(ROOT/'bot.py').read_text(encoding='utf8')
TREE=ast.parse(SOURCE)

def extract(name, scope):
    node=next(n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name==name)
    exec(compile(ast.Module(body=[node],type_ignores=[]),'bot.py','exec'),scope)
    return scope[name]

class PosterFXTests(unittest.TestCase):
    def setUp(self):
        self.fx={'usd_rate':50,'usd_egp':50}
        self.scope={'PRICE_SETTINGS':self.fx,'DEFAULT_FIXED_USD_EGP':56.5,
                    '_RATE_CACHE':{},'time':time,'parse_amount':lambda x:float(x) if x else 0,
                    'calculate_service_price':lambda svc:svc['price_egp'],
                    'ACTIVE_OFFERS':{},'__file__':str(ROOT/'bot.py'),'io':io,
                    '_POSTER_MEM_CACHE':{}}
        import os
        self.scope['os']=os
        extract('get_usd_egp_rate',self.scope)
        self.resolve=extract('_resolve_service_poster_prices',self.scope)
        self.service={'id':'fixture','price_egp':480,'old_price_egp':648}

    def test_fixed_rate_ignores_legacy_poster_values(self):
        p,o,offer,usd,sig=self.resolve(self.service)
        self.assertEqual((p,o,offer,usd),(480,648,True,8.50))
        self.assertTrue(sig.endswith('|fx=56.50'))

    def test_approved_admin_rate_updates_signature_without_price_changes(self):
        p1,o1,off1,usd1,sig1=self.resolve(self.service)
        self.fx['custom_usd_egp_rate']=60
        p2,o2,off2,usd2,sig2=self.resolve(self.service)
        self.assertEqual((p1,o1,off1),(p2,o2,off2))
        self.assertEqual((usd1,usd2),(8.5,8.0))
        self.assertNotEqual(sig1,sig2)

    def test_invalid_rate_fails_to_fixed_display_rate(self):
        for bad in (float('inf'),float('nan'),0,None,'broken'):
            with self.subTest(bad=bad):
                original=self.scope['get_usd_egp_rate']
                self.scope['get_usd_egp_rate']=lambda:bad
                try:self.assertEqual(self.resolve(self.service)[3],8.5)
                finally:self.scope['get_usd_egp_rate']=original

    def test_rendered_badge_uses_same_rate_and_refreshes_cached_bytes(self):
        self.scope['_poster_font']=lambda weight,size:ImageFont.truetype(str(ROOT/'docs/fonts/Poppins-SemiBold.ttf'),size)
        extract('_fmt_poster_num',self.scope)
        extract('_draw_price_badge_on_poster',self.scope)
        self.scope['_extract_poster_meta']=lambda svc:('Test','1 month','25 days','',('#059669','#0f766e','test'),[])
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)/'fixture.base.jpg'
            Image.new('RGB',(1200,675),'#eeeeee').save(base)
            self.scope['_poster_base_path']=lambda sid:str(base)
            generate=extract('generate_service_poster_bytes',self.scope)
            calls=[]
            original=ImageDraw.ImageDraw.text
            def capture(draw,xy,text,*a,**kw):
                calls.append(text);return original(draw,xy,text,*a,**kw)
            with patch.object(ImageDraw.ImageDraw,'text',capture):
                a=generate(self.service,use_ai=False).getvalue()
                self.assertIn('~$8.50 USD',calls)
                self.assertIn('480 EGP',calls)
                calls.clear()
                same=generate(self.service,use_ai=False).getvalue()
                self.assertEqual(a,same);self.assertEqual(calls,[])
                self.fx['custom_usd_egp_rate']=60
                b=generate(self.service,use_ai=False).getvalue()
                self.assertIn('~$8.00 USD',calls);self.assertIn('480 EGP',calls)
                self.assertNotEqual(a,b)
                self.assertEqual(Image.open(io.BytesIO(b)).size,(1200,675))
                self.assertEqual(self.service['price_egp'],480)

if __name__=='__main__':unittest.main()
