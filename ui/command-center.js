/* Command center navigation, data visualization and page headings. */
let ssV3Range = 'week';
let ssV3Data = null;
let ssV3Live = false;
const ssV3Titles = {
  master:'نظرة عامة', orders:'الطلبات', users:'العملاء', prices:'المنتجات والخدمات',
  finance:'المركز المالي', deposits:'طلبات الشحن', payments:'إدارة المدفوعات',
  website:'إدارة الموقع', tg_bot:'بوت تيليجرام', campaigns:'التسويق والحملات',
  automation:'الأتمتة الذكية', extapi:'تكاملات API', monitoring:'مراقبة النظام',
  backups:'النسخ الاحتياطي', settings:'الإعدادات', security:'الأمان والصلاحيات',
  notifications:'الإشعارات', tickets:'الدعم', phone_feed:'إشعارات الهاتف',
  receipt_ai:'الإيصالات', growth:'نمو القناة', api_monitor:'متابعة المزودين'
};
const ccEl = id => document.getElementById(id);
const ccNumber = n => Number.isFinite(Number(n)) ? Number(n).toLocaleString('en-US',{maximumFractionDigits:2}) : '0';
const ccShortOrderId = id => {
  const s=String(id ?? '—');
  return s.length>17?s.slice(0,15)+'…':s;
};
function ssV3Menu(open) { ccEl('adminWrap')?.classList.toggle('cc-menu-open', open); }
function ssV3Pop(id) {
  const el = ccEl(id);
  if (!el) return;
  el.hidden = !el.hidden;
  el.previousElementSibling?.setAttribute('aria-expanded', String(!el.hidden));
}
function ssV3Navigate(key) {
  ssV3Menu(false);
  ['ccQuick','ccSearchResults'].forEach(id => { if (ccEl(id)) ccEl(id).hidden = true; });
  if (key === 'reports') {
    showTab('master');
    setTimeout(() => ccEl('ssV3Analytics')?.scrollIntoView({behavior:'smooth',block:'start'}), 80);
    return;
  }
  ssNavigate(key);
}
function ssV3Refresh() {
  if (ccEl('ccQuick')) ccEl('ccQuick').hidden = true;
  if (typeof loadState === 'function') loadState(true);
}
function ssV3Select(name) {
  const nav = ccEl('ssV3Sidebar');
  if (!nav) return;
  nav.querySelectorAll('[data-cc-key]').forEach(b => {
    if (b.dataset.ccKey === name) b.setAttribute('aria-current','page');
    else b.removeAttribute('aria-current');
  });
  if (ccEl('ccCrumb')) ccEl('ccCrumb').textContent = ssV3Titles[name] || name;
  document.querySelectorAll('.cc-page-head').forEach(h => h.remove());
  const section = ccEl('tab-' + name);
  if (section && name !== 'master' && section.classList.contains('section')) {
    const originalTitle = section.querySelector('h1,h2');
    if (originalTitle && !originalTitle.closest('.ss-module-card,.cc-order-tools')) originalTitle.classList.add('cc-legacy-title');
    const head = document.createElement('header');
    head.className = 'cc-page-head';
    const kicker = document.createElement('div'); kicker.className = 'cc-eyebrow';
    kicker.textContent = 'مساحة العمل';
    const title = document.createElement('h2'); title.textContent = ssV3Titles[name] || name;
    head.append(kicker,title);
    section.prepend(head);
  }
}
function ssV3MountPages() {
  const main = document.querySelector('#adminWrap > .saas-main');
  if (!main) return;
  document.querySelectorAll('body > [id^="tab-"]').forEach(section => main.append(section));
  const backup = ccEl('tab-backups');
  if (backup) {
    const actions = Array.from(main.children).filter(e => e.matches('button[onclick="downloadCustomersBackup()"],button[onclick="recoverOldOrders()"]'));
    if (actions.length) {
      const group = document.createElement('div'); group.className = 'cc-extra-actions';
      group.append(...actions); backup.append(group);
    }
  }
  const orders = ccEl('tab-orders');
  if (orders && !ccEl('ccOrderWorkspace')) {
    const tools = document.createElement('details'); tools.className='cc-order-tools';
    const summary = document.createElement('summary'); summary.textContent='أدوات إدارة الطلبات المتقدمة';
    tools.append(summary);
    while (orders.firstChild) tools.append(orders.firstChild);
    const workspace = document.createElement('section'); workspace.id='ccOrderWorkspace'; workspace.className='cc-panel';
    workspace.innerHTML='<div class="cc-panel-head"><div><h3>سجل الطلبات</h3><p>البحث والتصفية وعرض تفاصيل الطلبات</p></div></div><div class="cc-order-filters"><input id="ccOrderQuery" type="search" placeholder="ابحث برقم الطلب أو العميل أو الخدمة" aria-label="البحث في الطلبات"><select id="ccOrderStatus" aria-label="حالة الطلب"><option value="">كل الحالات</option><option value="completed">مكتمل</option><option value="processing">قيد التنفيذ</option><option value="pending">معلق</option><option value="refunded">مرتجع</option><option value="cancelled">ملغي</option><option value="failed">فشل</option></select></div><div class="cc-table-wrap"><table class="cc-table"><thead><tr><th>الطلب</th><th>العميل</th><th>الخدمة</th><th>الإجمالي</th><th>الحالة</th><th>التاريخ</th></tr></thead><tbody id="ccOrderRows"></tbody></table></div><div class="cc-order-pager"><button type="button" class="cc-btn" id="ccOrderPrev">السابق</button><span id="ccOrderCount"></span><button type="button" class="cc-btn" id="ccOrderNext">التالي</button></div>';
    orders.append(workspace,tools);
    ccEl('ccOrderQuery').addEventListener('input',()=>{ssV3OrderPage=0;ssV3OrderRender();});
    ccEl('ccOrderStatus').addEventListener('change',()=>{ssV3OrderPage=0;ssV3OrderRender();});
    ccEl('ccOrderPrev').addEventListener('click',()=>{ssV3OrderPage=Math.max(0,ssV3OrderPage-1);ssV3OrderRender();});
    ccEl('ccOrderNext').addEventListener('click',()=>{ssV3OrderPage++;ssV3OrderRender();});
  }
}
let ssV3OrderPage=0;
function ssV3OrderRender() {
  const body=ccEl('ccOrderRows'); if(!body)return;
  const q=ccEl('ccOrderQuery').value.trim().toLowerCase(), status=ccEl('ccOrderStatus').value;
  const orders=Array.isArray(ssV3Data?.orders)?ssV3Data.orders:[];
  const filtered=orders.filter(o=>(!status || String(o.status||'').toLowerCase()===status) &&
    (!q || [o.order_id,o.username,o.user_id,o.items_summary].some(v=>String(v??'').toLowerCase().includes(q))));
  const size=12;ssV3OrderPage=Math.min(ssV3OrderPage,Math.max(0,Math.ceil(filtered.length/size)-1));
  body.replaceChildren();
  filtered.slice(ssV3OrderPage*size,(ssV3OrderPage+1)*size).forEach(o=>{
    const tr=document.createElement('tr');
    [o.order_id??'—',o.username||o.user_id||'—',o.items_summary||'—',ccNumber(o.total)+' EGP',
      ({completed:'مكتمل',processing:'قيد التنفيذ',pending:'معلق',refunded:'مرتجع',cancelled:'ملغي',failed:'فشل'})[String(o.status||'').toLowerCase()]||o.status||'—',String(o.date||'').slice(0,10)].forEach((v,i)=>{
      const td=document.createElement('td');td.dataset.label=['الطلب','العميل','الخدمة','الإجمالي','الحالة','التاريخ'][i];
      if(i===0 && o.order_id!=null){const b=document.createElement('button');b.type='button';b.className='cc-btn';b.textContent=ccShortOrderId(v);b.title=String(v);b.setAttribute('aria-label','تفاصيل الطلب '+v);b.addEventListener('click',()=>openOrderDetail(o.order_id));td.append(b);}
      else td.textContent=String(v);
      tr.append(td);
    });body.append(tr);
  });
  if(!filtered.length){const tr=document.createElement('tr'),td=document.createElement('td');td.colSpan=6;td.className='cc-empty';td.textContent='لا توجد طلبات مطابقة';tr.append(td);body.append(tr);}
  ccEl('ccOrderCount').textContent=ccNumber(filtered.length)+' طلب';
  ccEl('ccOrderPrev').disabled=ssV3OrderPage===0;
  ccEl('ccOrderNext').disabled=(ssV3OrderPage+1)*size>=filtered.length;
}
function ssV3Period(range) {
  if (!['week','month','year'].includes(range)) return;
  ssV3Range = range;
  document.querySelectorAll('[data-cc-period]').forEach(b => b.setAttribute('aria-pressed',String(b.dataset.ccPeriod === range)));
  if (ssV3Data) ssV3Render(ssV3Data,ssV3Live);
}
function ssV3Series(orders, days) {
  const today = new Date();
  const end = Date.UTC(today.getUTCFullYear(),today.getUTCMonth(),today.getUTCDate());
  const count = days === 7 ? 7 : days === 30 ? 10 : 12;
  const start = end - (days-1)*86400000;
  const buckets = Array.from({length:count},(_,i) => ({
    value:0, date:new Date(start + Math.floor(i*days/count)*86400000)
  }));
  orders.forEach(o => {
    const day = Date.parse(String(o.date || '').slice(0,10) + 'T00:00:00Z');
    const index = Math.floor((day-start)/86400000*count/days);
    if (index < 0 || index >= count || !Number.isFinite(index)) return;
    if (typeof _VX_BAD_ST !== 'undefined' && _VX_BAD_ST.has(String(o.status || '').toLowerCase())) return;
    buckets[index].value += Number(o.total) || 0;
  });
  return buckets;
}
function ssV3Chart(buckets) {
  const w=520,h=175,left=45,right=10,top=12,bottom=29;
  const max=Math.max(1,...buckets.map(b=>b.value));
  const px=i=>left+i*(w-left-right)/Math.max(1,buckets.length-1);
  const py=v=>h-bottom-v/max*(h-top-bottom);
  const points=buckets.map((b,i)=>[px(i),py(b.value)]);
  const line=points.map(([x,y],i)=>(i?'L':'M')+x.toFixed(1)+' '+y.toFixed(1)).join(' ');
  const grid=Array.from({length:4},(_,i)=>{
    const v=max*i/3,y=py(v);
    return '<path d="M'+left+' '+y+' H'+(w-right)+'" stroke="#344052" stroke-dasharray="3 4"/><text x="'+(left-6)+'" y="'+(y+4)+'" text-anchor="end" fill="#98a7bd" font-size="10">'+ccNumber(Math.round(v))+'</text>';
  }).join('');
  const labels=buckets.map((b,i)=>{
    if (buckets.length>7 && i%2 && i!==buckets.length-1) return '';
    const label=new Intl.DateTimeFormat('en-GB',{day:'numeric',month:'short',timeZone:'UTC'}).format(b.date);
    return '<text x="'+px(i)+'" y="'+(h-8)+'" text-anchor="middle" fill="#98a7bd" font-size="10">'+label+'</text>';
  }).join('');
  const dots=points.map(([x,y],i)=>'<circle cx="'+x+'" cy="'+y+'" r="3" fill="#b8aaff"><title>'+ccNumber(buckets[i].value)+' EGP</title></circle>').join('');
  return '<svg viewBox="0 0 '+w+' '+h+'" role="img" aria-label="رسم الإيرادات حسب الفترة"><defs><linearGradient id="ccArea" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#9a88ff" stop-opacity=".35"/><stop offset="1" stop-color="#9a88ff" stop-opacity=".02"/></linearGradient></defs>'+grid+'<path d="'+line+' L'+px(points.length-1)+' '+(h-bottom)+' L'+left+' '+(h-bottom)+' Z" fill="url(#ccArea)"/><path d="'+line+'" fill="none" stroke="#aa99ff" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>'+dots+labels+'</svg>';
}
function ssV3Render(state, live) {
  if (!state || !ccEl('ccMetrics')) return;
  ssV3Data=state; ssV3Live=live;
  ssV3OrderRender();
  const st=state.stats || {}, orders=Array.isArray(state.orders)?state.orders:[];
  const users=Array.isArray(state.users)?state.users:[];
  const defs=[
    ['إجمالي الإيرادات',st.revenue_total ?? 0,'EGP','finance','إجمالي المتجر'],
    ['إجمالي الطلبات',st.orders_total_count ?? orders.length,'','orders','جميع الطلبات'],
    ['العملاء',st.users_count ?? users.length,'','users','إجمالي العملاء'],
    ['قيد التنفيذ',st.orders_pending ?? 0,'','monitoring','طلبات تحتاج متابعة']
  ];
  const metrics=ccEl('ccMetrics'); metrics.replaceChildren();
  defs.forEach(([label,value,unit,key,foot])=>{
    const item=document.createElement('article'); item.className='cc-metric';
    const top=document.createElement('div'); top.className='cc-metric-top';
    const name=document.createElement('span'); name.textContent=label;
    const symbol=document.createElement('span'); symbol.className='cc-icon';
    symbol.innerHTML=ccEl('ssV3Sidebar')?.querySelector('[data-cc-key="'+key+'"] svg')?.outerHTML || '';
    top.append(name,symbol);
    const val=document.createElement('div'); val.className='cc-metric-value'; val.textContent=ccNumber(value)+' ';
    if(unit){const small=document.createElement('small');small.textContent=unit;val.append(small);}
    const sub=document.createElement('div');sub.className='cc-metric-foot';sub.textContent=foot;
    item.append(top,val,sub);metrics.append(item);
  });
  const days=ssV3Range==='week'?7:ssV3Range==='month'?30:365;
  ccEl('ccChart').innerHTML=ssV3Chart(ssV3Series(orders,days));
  const insights=ccEl('ccInsights'); insights.replaceChildren();
  [['طلبات قيد التنفيذ',st.orders_pending ?? 0],['طلبات شحن معلقة',st.pending_deposits ?? (state.pending_deposits || []).length]].forEach(([label,n])=>{
    const row=document.createElement('div');row.className='cc-insight-row';
    const text=document.createElement('span');text.textContent=label;
    const count=document.createElement('b');count.textContent=ccNumber(n);row.append(text,count);insights.append(row);
  });
  if(ccEl('ccRole')) ccEl('ccRole').textContent=live?'بيانات المتجر متصلة':'معاينة البيانات';
  const body=ccEl('ccOrders');body.replaceChildren();
  orders.slice(0,5).forEach(o=>{
    const tr=document.createElement('tr');
    const cells=[o.order_id ?? '—',o.username || o.user_id || '—',ccNumber(o.total)+' EGP',o.status || '—',String(o.date || '').slice(0,10)];
    cells.forEach((value,i)=>{
      const td=document.createElement('td');td.dataset.label=['الطلب','العميل','الإجمالي','الحالة','التاريخ'][i];
      if(i===0 && o.order_id != null){
        const btn=document.createElement('button');btn.type='button';btn.className='cc-btn';btn.textContent=ccShortOrderId(value);btn.title=String(value);btn.setAttribute('aria-label','تفاصيل الطلب '+value);
        btn.addEventListener('click',()=>{if(typeof openOrderDetail==='function')openOrderDetail(o.order_id);});td.append(btn);
      } else if(i===3){
        const badge=document.createElement('span');const status=String(value).toLowerCase();
        badge.className='cc-status '+(status==='completed'?'done':status==='pending'?'pending':'');
        badge.textContent=({completed:'مكتمل',pending:'معلق',processing:'قيد التنفيذ',failed:'فشل',refunded:'مرتجع',cancelled:'ملغي'})[status] || String(value);td.append(badge);
      } else td.textContent=String(value);
      tr.append(td);
    });body.append(tr);
  });
  if(!orders.length){const tr=document.createElement('tr');const td=document.createElement('td');td.colSpan=5;td.className='cc-empty';td.textContent='لا توجد طلبات للعرض';tr.append(td);body.append(tr);}
}
function ssV3Search(query) {
  const box=ccEl('ccSearchResults'); if(!box) return;
  box.replaceChildren(); const q=query.trim().toLowerCase();box.hidden=!q;
  if(!q)return;
  Object.entries(ssV3Titles).filter(([,label])=>label.toLowerCase().includes(q)).slice(0,8).forEach(([key,label])=>{
    const b=document.createElement('button');b.type='button';b.textContent=label;
    b.addEventListener('click',()=>{ssV3Navigate(key);ccEl('ccSearch').value='';});box.append(b);
  });
  const orders=Array.isArray(ssV3Data?.orders)?ssV3Data.orders:[];
  orders.filter(o=>[o.order_id,o.username,o.user_id].some(v=>String(v ?? '').toLowerCase().includes(q))).slice(0,4).forEach(o=>{
    const b=document.createElement('button');b.type='button';b.textContent='طلب '+String(o.order_id ?? '—')+' · '+String(o.username || o.user_id || '');
    b.addEventListener('click',()=>{box.hidden=true;ccEl('ccSearch').value='';if(typeof openOrderDetail==='function')openOrderDetail(o.order_id);});
    box.append(b);
  });
  if(!box.children.length){const p=document.createElement('div');p.className='cc-empty';p.textContent='لا توجد أقسام مطابقة';box.append(p);}
}
document.addEventListener('keydown',e=>{
  if((e.ctrlKey || e.metaKey) && e.key.toLowerCase()==='k' && ccEl('adminWrap')?.offsetParent!==null){
    e.preventDefault();ccEl('ccSearch')?.focus();
  }
  if(e.key==='Escape'){ssV3Menu(false);['ccQuick','ccSearchResults'].forEach(id=>{if(ccEl(id))ccEl(id).hidden=true;});}
});
document.addEventListener('click',e=>{
  if(!e.target.closest('.cc-search') && ccEl('ccSearchResults'))ccEl('ccSearchResults').hidden=true;
  if(!e.target.closest('#ccQuick') && !e.target.closest('[onclick*="ccQuick"]') && ccEl('ccQuick'))ccEl('ccQuick').hidden=true;
});
ssV3MountPages();
function ssV3PrepareNora() {
  const profile=document.querySelector('#ssNoraDialog .ss-nora-profile');
  if(!profile || profile.querySelector('.cc-nora-close')) return;
  const close=document.createElement('button');close.type='button';close.className='cc-nora-close';
  close.textContent='×';close.setAttribute('aria-label','إغلاق مساحة نورا');
  close.addEventListener('click',()=>toggleAiAssistantDrawer(false));profile.append(close);
  const interrupt=profile.querySelector('button[onclick="ssNoraInterrupt()"]');
  const extra=profile.querySelector('.ss-nora-extra');
  if(interrupt && extra){
    const group=document.createElement('div');group.className='cc-nora-actions';
    interrupt.before(group);group.append(interrupt,extra);
  }
  const input=ccEl('aiChatInput');if(input)input.placeholder='اكتب رسالتك لنورا...';
}
ssV3PrepareNora();
