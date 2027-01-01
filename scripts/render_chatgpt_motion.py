# Original SmartServices motion demo renderer (Pillow, FFmpeg, Debian Noto/DejaVu fonts).
from PIL import Image,ImageDraw,ImageFont
import os,math,subprocess,sys
ROOT=sys.argv[1] if len(sys.argv)>1 else 'docs/assets/original-demos'
os.makedirs(ROOT,exist_ok=True)
W,H,FPS=960,540,24
BG='#11151C'; PANEL='#1B222D'; PANEL2='#222C3B'; EDGE='#3A475C'; TXT='#F1F4F8'; MUTED='#BAC6D9'; COBALT='#87AEF7'; GREEN='#8ED0AC'
sans='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
bold='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
ar='/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf'
arb='/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf'
mono='/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf'
fonts={}
def font(path,size):
    key=(path,size)
    if key not in fonts: fonts[key]=ImageFont.truetype(path,size)
    return fonts[key]
def roundr(d,xy,fill,stroke=None,r=13,w=1):
    d.rounded_rectangle(tuple(map(int,xy)),radius=r,fill=fill,outline=stroke,width=w)
def left(d,xy,s,size=23,color=TXT,b=False,m=False):
    d.text(xy,s,font=font(mono if m else bold if b else sans,size),fill=color,anchor='lt')
def rtl(d,xy,s,size=24,color=TXT,b=False):
    d.text(xy,s,font=font(arb if b else ar,size),fill=color,anchor='rt',direction='rtl',language='ar')
def ease(x): x=min(1,max(0,x));return 1-(1-x)**3
def draw(t,kind):
    im=Image.new('RGB',(W,H),BG);d=ImageDraw.Draw(im)
    # Matte storefront-compatible chrome; this is a deliberately original UI.
    roundr(d,(12,12,948,528),PANEL,EDGE,18)
    d.line((13,66,947,66),fill=EDGE,width=1)
    roundr(d,(30,27,62,55),COBALT,None,8)
    d.line((39,41,46,48,54,34),fill=BG,width=3,joint='curve')
    left(d,(76,27),'ChatGPT',24,TXT,True)
    rtl(d,(925,26),'عرض توضيحي - ليس محادثة حية',18,MUTED)
    # Prompt pane, consistent with the product's content and task.
    roundr(d,(29,86,355,461),'#151B25',EDGE,14)
    roundr(d,(44,100,103,130),PANEL2,None,9);left(d,(55,107),'01',15,COBALT,True)
    rtl(d,(338,102),'الطلب',21,TXT,True)
    if kind=='writing':
        title='الكتابة والتخطيط'
        prompt=['خطط لإطلاق متجر','اشتراكات رقمي خلال','أسبوع واحد.']
        heading='خطة إطلاق المتجر'
        rows=[('01','حدد الجمهور','اختر الخدمات المطلوبة'),('02','جهّز المحتوى','صور المنتجات والأسعار'),('03','راجع وانشر','اختبر تجربة العميل')]
    else:
        title='البرمجة والتحليل'
        prompt=['اكتب دالة برمجية','لتنسيق سعر منتج','بالجنيه المصري.']
        heading='دالة تنسيق الأسعار'
    rtl(d,(337,160),title,25,COBALT,True)
    def show_line(y,s,i):
        if t>=.25+i*.52: rtl(d,(337,y+int(8*(1-ease((t-.25-i*.52)/.4)))),s,23,TXT,False)
    for i,s in enumerate(prompt):show_line(207+i*45,s,i)
    # Input and send action; change of state is visible, not an invented live call.
    roundr(d,(46,384,339,442),PANEL2,EDGE,12)
    rtl(d,(321,396),'مثال طلب',18,MUTED)
    roundr(d,(55,394,96,433),COBALT,None,12)
    d.line((66,414,85,414),fill=BG,width=3);d.line((78,408,85,414,78,420),fill=BG,width=3)
    # Result pane
    roundr(d,(369,86,930,461),'#151B25',EDGE,14)
    roundr(d,(387,100,446,130),PANEL2,None,9);left(d,(397,107),'02',15,COBALT,True)
    rtl(d,(912,102),'نتيجة المثال',21,TXT,True)
    if t<1.9:
        for i in range(3):
            y=206+i*48
            roundr(d,(394,y,900-int(i*42),y+14),PANEL2,None,7)
        for i in range(3):
            v=(math.sin(t*7-i*.9)+1)/2
            color=(int(88+v*48),int(115+v*59),int(159+v*70))
            d.ellipse((615+i*18,330,625+i*18,340),fill=color)
        rtl(d,(910,384),'جاري إعداد المثال…',19,MUTED)
    elif kind=='writing':
        rtl(d,(910,153),heading,28,TXT,True)
        for i,(num,headline,desc) in enumerate(rows):
            start=2.15+i*1.18
            if t<start:continue
            y=202+i*75+int(13*(1-ease((t-start)/.42)))
            roundr(d,(391,y,910,y+65),PANEL2,EDGE,10)
            roundr(d,(403,y+10,445,y+53),COBALT,None,8)
            left(d,(414,y+21),num,14,BG,True)
            rtl(d,(893,y+5),headline,21,TXT,True)
            rtl(d,(893,y+34),desc,18,MUTED)
        if t>=6.4:
            rtl(d,(908,433),'نموذج خطة جاهز للمراجعة',18,GREEN,True)
    else:
        rtl(d,(911,153),heading,26,TXT,True)
        roundr(d,(391,194,910,395),'#11151C',EDGE,10)
        roundr(d,(391,194,910,228),PANEL2,None,9)
        left(d,(407,202),'example.py',14,MUTED,True)
        for idx,color in enumerate(['#D39C9D','#EACB8B',GREEN]):d.ellipse((856+idx*13,205,864+idx*13,213),fill=color)
        lines=[('def format_price(amount):',COBALT),('    return f"{amount:.2f} EGP"',GREEN),('',TXT),('print(format_price(430))',TXT)]
        span=max(0,int((t-2.0)*30))
        for i,(s,col) in enumerate(lines):
            n=min(len(s),span);span=max(0,span-len(s)-7)
            if n or s=='':left(d,(411,240+i*34),s[:n],21,col,m=True)
        if t>=6.3:
            roundr(d,(392,405,909,448),PANEL2,EDGE,9)
            left(d,(406,417),'OUTPUT',13,MUTED,True)
            left(d,(524,414),'430.00 EGP',23,GREEN,True,m=True)
    # Compact footer and real 10 sec timeline.
    d.line((29,478,930,478),fill=EDGE,width=1)
    left(d,(31,491),'SMARTSERVICES   /   ORIGINAL MOTION',13,MUTED,True)
    roundr(d,(382,500,850,506),'#3B465A',None,3)
    roundr(d,(382,500,382+int(468*min(1,t/10)),506),COBALT,None,3)
    left(d,(862,492),f'{int(t):02d}s / 10s',13,MUTED)
    return im
def render(kind):
    name='chatgpt-'+kind
    mp4=os.path.join(ROOT,name+'.mp4')
    cmd=['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-an','-c:v','libx264','-preset','fast','-crf','24','-pix_fmt','yuv420p','-movflags','+faststart',mp4]
    pipe=subprocess.Popen(cmd,stdin=subprocess.PIPE)
    for i in range(FPS*10): pipe.stdin.write(draw(i/FPS,kind).tobytes())
    pipe.stdin.close();assert pipe.wait()==0
    subprocess.run(['ffmpeg','-y','-loglevel','error','-i',mp4,'-an','-c:v','libvpx-vp9','-b:v','0','-crf','34','-deadline','good','-cpu-used','4',os.path.join(ROOT,name+'.webm')],check=True)
    draw(8.2,kind).save(os.path.join(ROOT,name+'.webp'),'WEBP',quality=88)
    draw(8.2,kind).save(os.path.join(ROOT,name+'-preview.png'))
    # exact actual storyboard frames (export from the rendering function)
    sheet=Image.new('RGB',(976,576),'#E5EAF1')
    for i,ts in enumerate([1.0,3.2,5.8,8.2]):
        frame=draw(ts,kind).resize((480,270),Image.Resampling.LANCZOS);sheet.paste(frame,(4+(i%2)*488,4+(i//2)*286))
    sheet.save(os.path.join(ROOT,name+'-storyboard.png'))
for kind in ['writing','coding']:render(kind)
