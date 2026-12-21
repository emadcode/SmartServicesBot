(() => {
  const $ = id => document.getElementById(id);
  const make = (tag, text, cls) => {
    const el = document.createElement(tag);
    if (text != null) el.textContent = text;
    if (cls) el.className = cls;
    return el;
  };
  let chosen = '', liveStyle = {}, presets = {}, dirty = false, pending = false;
  const original='./assets/smartservice-start.png';
  let upload='', photoBusy=false, photoKey=null;
  function currentPhoto(){
    if(photoBusy||upload)return;
    const settings=STATE.settings||{};
    const key=settings.has_custom_banner?'uploaded':settings.welcome_banner_url||original;
    if(photoKey===key)return;
    photoKey=key;
    $('startPreview').src=key==='uploaded'?window.API_BASE+'/api/public/asset/welcome_banner?t='+Date.now():key;
  }
  $('startUpload').onchange=async()=>{
    const file=$('startUpload').files[0];
    upload=''; $('startSave').disabled=true;photoKey=null;currentPhoto();
    if(!file)return;
    if(!['image/png','image/jpeg'].includes(file.type)||file.size>6*1024*1024){
      $('startStatus').textContent='اختار PNG أو JPG بحجم لا يتجاوز 6 ميجابايت.';return;
    }
    const reader=new FileReader();
    reader.onload=()=>{
      if($('startUpload').files[0]!==file)return;
      upload=reader.result;$('startPreview').src=upload;$('startSave').disabled=false;
      $('startStatus').textContent='معاينة فقط. اضغط حفظ الصورة للتطبيق.';
    };
    reader.readAsDataURL(file);
  };
  async function savePhoto(reset){
    if(photoBusy||(!reset&&!upload))return;
    photoBusy=true;$('startPhotoControls').disabled=true;
    $('startStatus').textContent='جارٍ حفظ الصورة…';
    try{
      const payload=reset?{clear_welcome_banner:true}:{welcome_banner_data:upload};
      const result=await api('/admin/api/bot-branding',{...payload,apply_telegram:false});
      if(result.status!=='ok'||result.warnings?.length)throw new Error(result.warnings?.join(' '));
      STATE.settings={...STATE.settings,has_custom_banner:!reset,welcome_banner_url:''};
      if(STATE.bot_style)STATE.bot_style.welcome_banner_url='';
      if($('bsBannerUrl'))$('bsBannerUrl').value='';
      $('startPreview').src=reset?original:upload;
      photoKey=reset?original:'uploaded';upload='';$('startUpload').value='';$('startSave').disabled=true;
      $('startStatus').textContent='تم الحفظ. أرسل /start لعرض الصورة في رسالة جديدة.';
    }catch(e){$('startStatus').textContent='تعذر حفظ الصورة. '+(e.message||'حاول مرة أخرى.');}
    finally{photoBusy=false;$('startPhotoControls').disabled=false;}
  }
  $('startSave').onclick=()=>savePhoto(false);
  $('startOriginal').onclick=()=>savePhoto(true);
  const colors = ['primary','success','danger'];
  function tone(value) { return colors.includes(value) ? value : 'plain'; }
  function renderPreview() {
    const preset = presets[chosen];
    if (!preset) return;
    const phone = $('lookPhone');
    phone.replaceChildren();
    const count = STATE?.stats?.users_count;
    const banner = make('div',null,'look-banner');
    if($('lookMode').value==='welcome'){
      const img=$('startPreview').cloneNode(false);
      img.removeAttribute('id');
      img.style.width='100%';
      banner.append(img);
      banner.style.background='transparent';
    }else banner.append(make('small','DIGITAL STORE'), make('strong',liveStyle.store_name || 'SMART SERVICE'));
    if ($('lookCount').checked) banner.append(make('span','عدد العملاء  ·  '+(count == null ? '—' : Number(count).toLocaleString('en-US'))));
    phone.append(banner);
    function row(items, color) {
      const line=make('div',null,'look-row');
      items.forEach(([label,override]) => line.append(make('span',label,tone(override===undefined?color:override))));
      phone.append(line);
    }
    if ($('lookMode').value === 'welcome') {
      phone.append(make('b','أهلاً بك في المتجر'),make('div','اسم المستخدم   ·   @username\nرقم المعرّف   ·   —\nالعضوية   ·   Starter\nالرصيد   ·   —\nإجمالي المشتريات   ·   —','look-profile'));
      row([['الشراء من الموقع']],preset.primary_btn);
      row([['المتجر والخدمات']],preset.secondary_btn);
      row([['المحفظة'],['الهدايا'],['حسابي',preset.secondary_btn]],preset.primary_btn);
      row([['الدعم',preset.secondary_btn],['API الموزعين'],['مسح المحادثة','danger']],preset.primary_btn);
      row([['كن موزعاً']],preset.primary_btn);
    } else {
      const cols=Number($('lookCols').value);
      const brands=(STATE.bot_categories||[]).filter(b=>b.visible!==false && (liveStyle.unavail_placement!=='hide'||b.has_available));
      const visible=brands.slice(0,Number($('lookSize').value));
      for(let i=0;i<visible.length;i+=cols)row(visible.slice(i,i+cols).map(b=>[(chosen==='smart_grid'?b.label_en:b.label_ar)||b.key,b.has_available?(b.custom_style||preset.avail_btn):preset.unavail_btn]));
      const services=new Map((STATE.services||[]).map(s=>[String(s.id),s]));
      visible.flatMap(b=>b.product_ids||[]).map(id=>services.get(id)).filter(s=>s&&!s.is_out_of_stock&&s.is_active!==false)
        .sort((a,b)=>b.sold_count-a.sold_count).slice(0,Number($('lookFeatured').value)).forEach(s=>{
        row([[s.name+' | '+s.selling_price+' EGP | 📦 '+(s.stock??'∞')]],preset.primary_btn);
      });
      const pages=Math.max(1,Math.ceil(brands.length/Number($('lookSize').value)));
      row([['تحديث'],['1/'+pages,'plain'],...(pages>1?[['التالي']]:[])],preset.nav_btn);
      row([['بحث',preset.footer_btn],['الرئيسية',preset.home_btn]]);
    }
  }
  function choose(key, initial=false) {
    const p=presets[key];
    if(!p)return;
    chosen=key;
    const defaults=initial?liveStyle:p;
    $('lookCols').value=defaults.menu_columns||2;
    $('lookSize').value=defaults.menu_page_size||12;
    $('lookFeatured').value=defaults.featured_count||0;
    if(initial)$('lookCount').checked=liveStyle.show_customer_count!==false;
    $('lookGrid').querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.key===key)));
    dirty=!initial;
    $('lookStatus').textContent=initial?'المظهر الحالي محفوظ':'معاينة فقط حتى تطبيق التغييرات';
    renderPreview();
  }
  function loadLooks() {
    if(STATE)currentPhoto();
    if(dirty||pending||!STATE?.bot_style_presets)return;
    presets=STATE.bot_style_presets;
    liveStyle=STATE.bot_style||{};
    const grid=$('lookGrid');grid.replaceChildren();
    Object.entries(presets).sort(([a],[b])=>Number(b==='smart_grid')-Number(a==='smart_grid')).forEach(([key,p])=>{
      const card=make('button',null,'look-card');card.type='button';card.dataset.key=key;
      const swatch=make('span',null,'look-swatch');
      for(const color of [p.primary_btn,p.secondary_btn,p.avail_btn,p.home_btn])swatch.append(make('i',null,tone(color)));
      card.append(swatch,make('strong',p.label||key),make('small',(p.menu_columns||2)+' أعمدة'+(key===liveStyle.theme?'  •  المطبّق':'')));
      card.onclick=()=>window.applyBotLook(key);grid.append(card);
    });
    choose(liveStyle.theme in presets?liveStyle.theme:Object.keys(presets)[0],true);
  }
  $('lookMode').onchange=renderPreview;
  $('startPreview').onload=()=>{if($('lookMode').value==='welcome')renderPreview();};
  for(const id of ['lookCols','lookSize','lookFeatured','lookCount'])$(id).onchange=()=>{dirty=true;$('lookStatus').textContent='تغييرات غير محفوظة';renderPreview();};
  $('lookReset').onclick=()=>{dirty=false;loadLooks();};
  window.applyBotLook=key=>{
    if(pending)return;
    if(!presets[key])loadLooks();
    if(!presets[key])return;
    choose(key);
    return $('lookSave').onclick(true);
  };
  $('lookSave').onclick=async(resetPreset)=>{
    if(!presets[chosen]||pending||!dirty)return;
    pending=true;
    const panel=$('lookControls');panel.disabled=true;
    $('lookStatus').textContent='جاري التطبيق…';
    try {
      const data={bot_theme:chosen,menu_columns:+$('lookCols').value,menu_page_size:+$('lookSize').value,featured_count:+$('lookFeatured').value,show_customer_count:$('lookCount').checked};
      if(resetPreset!==true && chosen===liveStyle.theme)delete data.bot_theme;
      const result=await api('/admin/api/bot-style',data);
      if(result.status!=='ok'||!result.bot_style)throw new Error();
      const saved=(await api('/admin/api/bot-style?verify='+Date.now())).bot_style;
      if(saved?.theme!==chosen||['menu_columns','menu_page_size','featured_count','show_customer_count'].some(k=>saved[k]!==data[k]))throw new Error();
      STATE.bot_style=saved;
      dirty=false;pending=false;loadLooks();
      $('lookStatus').textContent='تم التطبيق. افتح البوت من جديد أو اضغط تحديث المنتجات.';
      if(typeof toast==='function')toast('تم تطبيق '+presets[chosen].label+' · افتح /start لعرضه');
      if(typeof renderBotStyle==='function')renderBotStyle();
    } catch {
      if(typeof toast==='function')toast('تعذر تأكيد حفظ المظهر. أعد المحاولة',true);
      $('lookStatus').textContent='تعذر تأكيد حفظ المظهر. أعد المحاولة.';
    }
    finally { pending=false;panel.disabled=false; }
  };
  const select=window.ssV3Select;
  window.ssV3Select=function(name){select(name);if(name==='botlooks')loadLooks();};
  window.loadBotLooks=loadLooks;
})();
