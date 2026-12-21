// Reuse the existing publishing controls and validation in a focused workspace.
ssV3Titles.broadcast = 'نشر العروض';
function offerMount() {
  const tab = ccEl('tab-broadcast');
  if (!tab || ccEl('offerWorkspace')) return;
  const workspace = document.createElement('div');
  workspace.id = 'offerWorkspace'; workspace.className = 'offer-workspace';
  workspace.innerHTML = `<div class="offer-layout"><div class="offer-form">
    <section class="offer-block"><h3>بيانات العرض</h3><p>اختر الخدمة وحدد نوع العرض ومحتواه.</p><div class="offer-fields" id="offerContent"></div></section>
    <section class="offer-block"><h3>السعر والمدة</h3><div class="offer-fields" id="offerPricing"></div><div id="offerExtra"></div></section>
    <section class="offer-block"><h3>النشر</h3><div class="offer-fields" id="offerTarget"></div><div class="offer-submit"><button type="button" class="cc-btn cc-primary" id="offerPublish">نشر العرض</button></div></section>
    </div><aside class="offer-side">
    <section class="offer-block"><h3>الإيموجي المتحرك</h3><p>أدخل معرّف إيموجي تيليجرام أو رابط حزمة، ثم اختر إيموجيًا متحركًا.</p>
    <label for="offerEmojiLink">رابط الحزمة أو المعرّف</label><input class="offer-emoji-input" id="offerEmojiLink" placeholder="https://t.me/addemoji/..." dir="ltr">
    <button class="cc-btn" type="button" id="offerImport">تحميل الإيموجي</button>
    <div class="offer-gallery" id="offerGallery"></div>
    <label for="offerEmojiId">معرّف الإيموجي المختار</label><input class="offer-emoji-input" id="offerEmojiId" inputmode="numeric" dir="ltr" placeholder="معرّف تيليجرام">
    <div class="offer-emoji-badge"><span>✨</span> إيموجي العرض</div>
    <button class="cc-btn" type="button" id="offerDefault">حفظ كافتراضي لهذا المتصفح</button><p id="offerFeedback" role="status"></p></section>
    <section class="offer-block"><h3>وسائط العرض</h3><div class="offer-fields" id="offerMedia"></div></section>
    <section class="offer-block"><h3>معاينة العرض</h3><p>معاينة تقريبية للنص والصورة قبل النشر.</p><div class="offer-preview"><div class="offer-preview-media" id="offerPreviewMedia"><span>✦</span></div><div class="offer-preview-copy"><strong id="offerPreviewTitle"></strong><div id="offerPreviewName"></div><b id="offerPreviewPrice"></b><p id="offerPreviewDetails"></p></div></div></section>
    </aside></div>`;
  const labels = {pcType:'نوع العرض',pcServiceSelect:'الخدمة',pcTitle:'عنوان العرض',pcName:'اسم الخدمة',pcDetails:'تفاصيل العرض',pcOldPrice:'السعر السابق',pcPrice:'السعر الجديد',pcDurationHrs:'المدة بالساعات',pcStock:'نص المخزون',pcTarget:'وجهة النشر',pcCustomChat:'معرّف القناة أو المجموعة',pcBtnText:'نص الزر',pcBtnUrl:'رابط الزر',pcImgUrl:'رابط الصورة',pcImgFile:'رفع صورة أو فيديو'};
  const move = (target, ids) => ids.forEach(id => {
    const el=ccEl(id); if (!el) return;
    const wrap=el.parentElement; wrap.classList.add('offer-field');
    if (['pcTitle','pcDetails','pcBtnUrl','pcImgUrl','pcImgFile'].includes(id)) wrap.classList.add('offer-field-wide');
    const label=wrap.querySelector('label'); if(label){label.textContent=labels[id];label.htmlFor=id;}
    ccEl(target).append(wrap);
  });
  // Move controls after insertion so existing event handlers and IDs stay intact.
  const legacy=document.createElement('details');legacy.className='offer-legacy';
  const summary=document.createElement('summary');summary.textContent='إرسال نصي وأدوات إضافية';legacy.append(summary);
  tab.append(workspace);
  move('offerContent',['pcType','pcServiceSelect','pcTitle','pcName','pcDetails']);
  move('offerPricing',['pcOldPrice','pcPrice','pcDurationHrs','pcStock']);
  move('offerTarget',['pcTarget','pcCustomChat','pcBtnText','pcBtnUrl']);
  move('offerMedia',['pcImgUrl','pcImgFile']);
  ['pcStockWarningBanner','pcProfitCalcBox'].forEach(id=>{const el=ccEl(id);if(el)ccEl('offerExtra').append(el);});
  const apply=ccEl('pcApplyPrice');
  if(apply){const row=apply.closest('.row');if(row){row.classList.add('offer-field-wide');ccEl('offerTarget').append(row);}}
  const oldPublish=tab.querySelector('button[onclick="sendPromoCard()"]');if(oldPublish)oldPublish.remove();
  [...tab.childNodes].filter(n=>n!==workspace).forEach(n=>legacy.append(n));tab.append(legacy);
  const feedback = msg => {ccEl('offerFeedback').textContent=msg;};
  const select = id => {
    if(ccEl('offerEmojiId').readOnly)return;
    ccEl('offerEmojiId').value=id;
    ccEl('offerGallery').querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.id===id)));
    feedback('تم اختيار الإيموجي. يتحقق الخادم من الحركة عند النشر.');
  };
  try {ccEl('offerEmojiId').value=localStorage.getItem('ss_offer_emoji_default')||'';} catch (_) {}
  ccEl('offerImport').onclick=async()=>{
    const parsed=studioParseLink(ccEl('offerEmojiLink').value);
    if(parsed?.id){select(parsed.id);return;}
    if(!parsed?.pack){feedback('أدخل رابط حزمة صحيحًا أو معرّفًا رقميًا.');return;}
    const button=ccEl('offerImport');button.disabled=true;feedback('جاري تحميل الحزمة...');
    try {
      const r=await api('/admin/api/custom-emojis/import-pack',{pack:parsed.pack,auto_apply:false});
      if(r.status!=='ok'||!Array.isArray(r.stickers))throw new Error(r.error||'تعذر تحميل الحزمة');
      const gallery=ccEl('offerGallery');gallery.replaceChildren();
      r.stickers.filter(item=>item.is_animated!==false).forEach(item=>{
        const b=document.createElement('button');b.type='button';b.className='offer-emoji-choice';b.dataset.id=item.custom_emoji_id;
        b.setAttribute('aria-label','اختيار إيموجي '+item.custom_emoji_id);b.setAttribute('aria-pressed',String(b.dataset.id===ccEl('offerEmojiId').value));
        if(item.thumb_id){const img=document.createElement('img');img.alt=item.emoji||'إيموجي';b.append(img);studioThumb(img,item.thumb_id);}
        else b.textContent=item.emoji||'✨';
        b.onclick=()=>select(String(item.custom_emoji_id));gallery.append(b);
      });
      feedback('تم تحميل '+gallery.children.length+' إيموجي. الصور المعروضة مصغرة.');
    }catch(e){feedback('تعذر تحميل الحزمة: '+e.message);}finally{button.disabled=false;}
  };
  ccEl('offerDefault').onclick=()=>{
    const id=ccEl('offerEmojiId').value.trim();
    if(!/^\d{10,}$/.test(id)){feedback('اختر معرّفًا رقميًا صحيحًا أولًا.');return;}
    try{localStorage.setItem('ss_offer_emoji_default',id);feedback('تم حفظ الإيموجي كافتراضي لهذا المتصفح.');}catch(_){feedback('تعذر حفظ الإعداد في المتصفح.');}
  };
  ccEl('offerPublish').onclick=()=>{
    const id=ccEl('offerEmojiId').value.trim();
    if(id&&!/^\d{10,}$/.test(id)){feedback('معرّف الإيموجي يجب أن يكون رقميًا.');ccEl('offerEmojiId').focus();return;}
    sendPromoCard();
  };
  let objectUrl='';
  const preview=()=>{
    const value=id=>ccEl(id)?.value||'';
    ccEl('offerPreviewTitle').textContent=value('pcTitle')||'عنوان العرض';
    ccEl('offerPreviewName').textContent=value('pcName');
    syncOfferIcon();
    ccEl('offerPreviewPrice').textContent=value('pcPrice')?value('pcPrice')+' ج.م':'';
    ccEl('offerPreviewDetails').textContent=value('pcDetails');
  };
  const media=()=>{
    const box=ccEl('offerPreviewMedia'),file=ccEl('pcImgFile')?.files?.[0];
    if(objectUrl){URL.revokeObjectURL(objectUrl);objectUrl='';}
    box.replaceChildren();
    const url=file&&file.type.startsWith('image/')?(objectUrl=URL.createObjectURL(file)):(!file?ccEl('pcImgUrl').value.trim():'');
    if(url&&(/^(https?:\/\/|blob:)/i.test(url))){const img=document.createElement('img');img.alt='صورة العرض';img.src=url;img.onerror=()=>{box.textContent='تعذر عرض الصورة';};box.append(img);}
    else{const icon=document.createElement('span');icon.textContent=file?'▶':'✦';box.append(icon);}
  };
  ['pcType','pcTitle','pcName','pcPrice','pcDetails','pcServiceSelect'].forEach(id=>{ccEl(id)?.addEventListener('input',preview);ccEl(id)?.addEventListener('change',preview);});
  ccEl('pcImgUrl')?.addEventListener('change',media);ccEl('pcImgFile')?.addEventListener('change',media);
  preview();media();
}
const offerPreviousSelect=ssV3Select;
ssV3Select=function(name){
  if(name==='broadcast'){offerMount();studioLoad();}
  const active=[...document.querySelectorAll('#ssV3Sidebar [data-cc-key]')].find(b=>b.dataset.ccKey===name);
  if(active&&!document.getElementById('adminWrap')?.classList.contains('neon-collapsed')){const group=active.closest('details');if(group)group.open=true;}
  return offerPreviousSelect(name);
};
