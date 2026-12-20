/* Neon workspace visualizations. All figures are derived from the loaded store. */
const neonColors=['#8057ff','#20d9e8','#e64ba8','#398bff','#f4b760','#8493b5'];
function neonNumber(v){return v==null||!Number.isFinite(Number(v))?'—':Number(v).toLocaleString('en-US',{maximumFractionDigits:2});}
function neonBuckets(orders,days){
  const count=days===7?7:days===30?10:12, now=new Date();
  const end=Date.UTC(now.getUTCFullYear(),now.getUTCMonth(),now.getUTCDate()), start=end-(days-1)*86400000;
  const bins=Array.from({length:count},(_,i)=>({date:new Date(start+Math.floor(i*days/count)*86400000),revenue:0,orders:0}));
  orders.forEach(o=>{
    const day=Date.parse(String(o.date||'').slice(0,10)+'T00:00:00Z');
    const i=Math.floor((day-start)/86400000*count/days);
    if(!Number.isFinite(i)||i<0||i>=count)return;
    bins[i].orders++;
    if(!(typeof _VX_BAD_ST!=='undefined'&&_VX_BAD_ST.has(String(o.status||'').toLowerCase())))bins[i].revenue+=Number(o.total)||0;
  });
  return bins;
}
function neonSmooth(points){
  if(!points.length)return '';
  let d='M'+points[0].join(' ');
  for(let i=1;i<points.length;i++){
    const a=points[i-1],b=points[i],x=(a[0]+b[0])/2;
    d+=' C'+x+' '+a[1]+' '+x+' '+b[1]+' '+b[0]+' '+b[1];
  }
  return d;
}
function neonSpark(values,tone){
  if(!values.length||values.every(v=>v===0))return '';
  const max=Math.max(1,...values),pts=values.map((v,i)=>[i*56/Math.max(1,values.length-1),19-v/max*16]);
  return '<svg viewBox="0 0 58 22" aria-hidden="true"><path d="'+neonSmooth(pts)+'" fill="none" stroke="'+tone+'" stroke-width="2"/></svg>';
}
function neonChart(bins){
  const el=ccEl('ccChart');if(!el)return;
  const w=480,h=190,l=40,r=12,t=14,b=28;
  const maxR=Math.max(1,...bins.map(x=>x.revenue)),maxO=Math.max(1,...bins.map(x=>x.orders));
  const x=i=>l+i*(w-l-r)/Math.max(1,bins.length-1),y=(v,max)=>h-b-v/max*(h-t-b);
  const rev=bins.map((v,i)=>[x(i),y(v.revenue,maxR)]),ord=bins.map((v,i)=>[x(i),y(v.orders,maxO)]);
  const grid=Array.from({length:5},(_,i)=>{
    const yy=y(maxR*i/4,maxR);
    const label=Intl.NumberFormat('en',{notation:'compact',maximumFractionDigits:1}).format(maxR*i/4);
    return '<path d="M'+l+' '+yy+' H'+(w-r)+'" stroke="#303b57" stroke-dasharray="3 5"/><text x="'+(l-7)+'" y="'+(yy+4)+'" text-anchor="end" fill="#929bb5" font-size="10">'+label+'</text>';
  }).join('');
  const labels=bins.map((v,i)=>i%2&&bins.length>7&&i!==bins.length-1?'':'<text x="'+x(i)+'" y="'+(h-8)+'" text-anchor="middle" fill="#929bb5" font-size="10">'+new Intl.DateTimeFormat('en-GB',{day:'numeric',month:'short',timeZone:'UTC'}).format(v.date)+'</text>').join('');
  const area=neonSmooth(rev)+' L'+x(bins.length-1)+' '+(h-b)+' L'+l+' '+(h-b)+' Z';
  el.innerHTML='<svg viewBox="0 0 '+w+' '+h+'" role="img" aria-label="الإيرادات والطلبات خلال الفترة"><defs><linearGradient id="neonArea" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#8057ff" stop-opacity=".42"/><stop offset="1" stop-color="#8057ff" stop-opacity=".015"/></linearGradient></defs>'+grid+'<path d="'+area+'" fill="url(#neonArea)"/><path d="'+neonSmooth(rev)+'" fill="none" stroke="#a580ff" stroke-width="3"/><path d="'+neonSmooth(ord)+'" fill="none" stroke="#20d9e8" stroke-width="2.5"/>'+labels+
    bins.map((v,i)=>'<circle cx="'+x(i)+'" cy="'+rev[i][1]+'" r="3" fill="#a580ff"/><rect tabindex="0" data-bin="'+i+'" x="'+Math.max(l,x(i)-(w-l-r)/Math.max(1,bins.length-1)/2)+'" y="'+t+'" width="'+((w-l-r)/Math.max(1,bins.length-1)/2*(i===0||i===bins.length-1?1:2))+'" height="'+(h-t-b)+'" fill="transparent"><title>'+neonNumber(v.revenue)+' EGP · '+v.orders+' طلب</title></rect>').join('')+'</svg><div class="neon-chart-tooltip" hidden></div>';
  const tip=el.querySelector('.neon-chart-tooltip');
  el.querySelectorAll('[data-bin]').forEach(rect=>{
    const show=()=>{const v=bins[Number(rect.dataset.bin)];tip.textContent=neonNumber(v.revenue)+' EGP · '+v.orders+' طلب';tip.hidden=false;tip.style.left=Math.min(72,Math.max(0,Number(rect.dataset.bin)*78/Math.max(1,bins.length-1)))+'%';tip.style.top='4px';};
    rect.addEventListener('pointerenter',show);rect.addEventListener('focus',show);
    rect.addEventListener('pointerleave',()=>tip.hidden=true);rect.addEventListener('blur',()=>tip.hidden=true);
  });
}
function neonDistribution(orders){
  const colors=['#20d9e8','#8057ff','#e64ba8','#657391'];
  const groups=[['مكتمل',0],['قيد التنفيذ',0],['معلق',0],['أخرى',0]];
  orders.forEach(o=>{const s=String(o.status||'').toLowerCase();groups[s==='completed'?0:s==='processing'?1:s==='pending'?2:3][1]++;});
  const total=orders.length;let position=0;
  const stops=groups.map((g,i)=>{const start=position;position+=total?g[1]/total*100:0;return colors[i]+' '+start+'% '+position+'%';});
  const donut=ccEl('neonOrderDonut'),legend=ccEl('neonOrderLegend');
  let dayPosition=0;
  const dayColors=['#007985','#633ac4','#b52e75','#52637b'];
  const dayStops=groups.map((g,i)=>{const start=dayPosition;dayPosition+=total?g[1]/total*100:0;return dayColors[i]+' '+start+'% '+dayPosition+'%';});
  if(donut)donut.style.setProperty('--donut-day',total?'conic-gradient('+dayStops.join(',')+')':'#d5deeb');
  if(donut){donut.style.background=total?'conic-gradient('+stops.join(',')+')':'#283451';donut.innerHTML='<div><b>'+neonNumber(total)+'</b><small>طلب</small></div>';}
  if(legend){legend.replaceChildren();groups.forEach(([label,n],i)=>{const row=document.createElement('div');const name=document.createElement('span'),dot=document.createElement('i'),val=document.createElement('b');dot.style.background=colors[i];name.append(dot,document.createTextNode(label));val.textContent=neonNumber(n);row.append(name,val);legend.append(row);});}
}
function neonBars(id,entries){
  const el=ccEl(id);if(!el)return;el.replaceChildren();
  if(!entries.length){el.textContent='لا توجد بيانات متاحة للفترة الحالية';return;}
  const max=Math.max(1,...entries.map(e=>e[1]));
  entries.slice(0,5).forEach(([label,value],i)=>{
    const row=document.createElement('div'),head=document.createElement('div'),bar=document.createElement('div'),fill=document.createElement('i');
    row.className='neon-bar-row';head.className='neon-bar-label';bar.className='neon-bar-track';
    const name=document.createElement('span'),n=document.createElement('b');name.textContent=label;n.textContent=neonNumber(value);head.append(name,n);
    fill.style.width=Math.max(0,value/max*100)+'%';fill.style.background=neonColors[i%neonColors.length];bar.append(fill);row.append(head,bar);el.append(row);
  });
}
function neonWorld(users){
  const el=ccEl('neonWorld');if(!el)return;
  const countries={EG:[30,27],SA:[45,24],AE:[54,24],KW:[47,29],QA:[51,25],BH:[50,26],OM:[57,21],JO:[36,31],IQ:[44,33],MA:[-7,32],DZ:[3,28],TN:[10,34],LY:[17,27],SD:[30,15],US:[-98,39],GB:[-2,54],DE:[10,51],FR:[2,46],TR:[35,39],IN:[79,22],CA:[-106,57],AU:[134,-25]};
  const counts={};
  users.forEach(u=>{const code=String(u.country_code||u.country||'').trim().toUpperCase();if(countries[code])counts[code]=(counts[code]||0)+1;});
  const max=Math.max(1,...Object.values(counts));
  const dots=Object.entries(counts).map(([code,n])=>{const [lon,lat]=countries[code];return '<circle cx="'+((lon+180)*2)+'" cy="'+((85-lat)*2)+'" r="'+(4+8*n/max)+'" fill="#20d9e8" fill-opacity=".8" stroke="#b5fbff" stroke-width="1.5"><title>'+code+' · '+n+'</title></circle>';}).join('');
  el.innerHTML='<div class="neon-map-art"><img src="./world-map.svg" alt="خريطة العالم"><svg viewBox="0 0 720 300" aria-label="مواقع البلدان المسجلة">'+dots+'</svg></div><p>'+(dots?'البلدان المسجلة في بيانات العملاء':'لا توجد رموز بلدان معروفة في بيانات العملاء الحالية')+'</p>';
}
function neonPopularRender(state){
  const el=ccEl('neonPopular');if(!el)return;
  const rows=Array.isArray(state.popular_services)?state.popular_services.slice(0,4):[];
  el.replaceChildren();
  if(!rows.length){el.textContent='لا توجد مشتريات مكتملة مسجلة للعرض بعد.';return;}
  const max=Math.max(1,...rows.map(r=>Number(r.orders)||0));
  rows.forEach((r,i)=>{
    const card=document.createElement('button');card.type='button';card.className='neon-popular-card';
    const rank=document.createElement('span');rank.className='neon-popular-rank';rank.textContent=String(i+1).padStart(2,'0');
    const name=document.createElement('strong');name.textContent=r.name;
    const count=document.createElement('small');count.textContent=neonNumber(r.orders)+' طلب مكتمل';
    const bar=document.createElement('span');bar.className='neon-popular-track';
    const fill=document.createElement('i');fill.style.width=(100*Number(r.orders)/max)+'%';bar.append(fill);
    card.append(rank,name,count,bar);
    card.addEventListener('click',()=>{
      ssV3Navigate('prices');
      const q=ccEl('neonCatalogQuery');if(q){q.value=r.name;q.dispatchEvent(new Event('input'));}
    });
    el.append(card);
  });
}
function neonRender(state,live){
  if(!state)return;
  const st=state.stats||{},orders=Array.isArray(state.orders)?state.orders:[],users=Array.isArray(state.users)?state.users:[];
  const days=ssV3Range==='week'?7:ssV3Range==='month'?30:365,bins=neonBuckets(orders,days);
  const metrics=ccEl('ccMetrics');if(!metrics)return;
  const defs=[
    ['إجمالي الإيرادات',st.revenue_total,'EGP','finance',neonColors[0],bins.map(b=>b.revenue)],
    ['إجمالي الطلبات',st.orders_total_count??orders.length,'','orders',neonColors[1],bins.map(b=>b.orders)],
    ['العملاء',st.users_count??users.length,'','users',neonColors[2],[]],
    ['إيرادات اليوم',st.revenue_today,'EGP','finance',neonColors[3],[]],
    ['قيد التنفيذ',st.orders_pending,'','monitoring',neonColors[4],[]],
    ['شحن معلق',st.pending_deposits??state.pending_deposits?.length,'','deposits',neonColors[0],[]]
  ];
  metrics.replaceChildren();
  defs.forEach(([label,value,unit,key,tone,series])=>{
    const card=document.createElement('article');card.className='neon-stat';card.style.setProperty('--tone',tone);
    const top=document.createElement('div'),name=document.createElement('span'),symbol=document.createElement('span');
    top.className='neon-stat-top';name.textContent=label;symbol.className='neon-stat-icon';
    symbol.innerHTML=ccEl('ssV3Sidebar')?.querySelector('[data-cc-key="'+key+'"] svg')?.outerHTML||'✦';top.append(name,symbol);
    const val=document.createElement('div');val.className='neon-stat-value';val.textContent=neonNumber(value)+' ';
    if(unit){const small=document.createElement('small');small.textContent=unit;val.append(small);}
    const foot=document.createElement('div');foot.className='neon-stat-foot';const txt=document.createElement('span');txt.textContent=series.length?'نشاط الفترة':'إجمالي المتجر';foot.append(txt);foot.insertAdjacentHTML('beforeend',neonSpark(series,tone));
    card.append(top,val,foot);metrics.append(card);
  });
  neonChart(bins);neonDistribution(orders);neonWorld(users);neonPopularRender(state);
  const growth=ccEl('neonGrowth'),cg=Array.isArray(state.analytics?.customer_growth)?state.analytics.customer_growth.slice(-10):[];
  if(growth){const vals=cg.map(x=>Number(x.new_users)||0);growth.innerHTML=vals.length?'<div class="neon-growth-number">'+neonNumber(vals.reduce((a,b)=>a+b,0))+' <small>عميل جديد</small></div>'+neonSpark(vals,'#20d9e8'):'لا توجد بيانات نمو متاحة';}
  const pm=state.vx_metrics?.payment_methods||{};
  neonBars('neonPayments',Object.entries(pm).map(([k,v])=>[k,Number(v.total)||0]).sort((a,b)=>b[1]-a[1]));
  const services=new Map();
  orders.forEach(o=>{if(typeof _VX_BAD_ST!=='undefined'&&_VX_BAD_ST.has(String(o.status||'').toLowerCase()))return;const label=String(o.items_summary||'').trim();if(label)services.set(label,(services.get(label)||0)+1);});
  neonBars('neonServices',Array.from(services).sort((a,b)=>b[1]-a[1]));
  const status=ccEl('neonLive');if(status){status.classList.toggle('off',!live);status.querySelector('span').textContent=live?'متصل مباشرة':'بيانات محفوظة';}
  if(ccEl('neonDate'))ccEl('neonDate').value=ssV3Range;
  neonCatalogRender(state);
}
function neonCatalogRender(state){
  const grid=ccEl('neonCatalogGrid');if(!grid||!state)return;
  const q=ccEl('neonCatalogQuery').value.trim().toLowerCase(),category=ccEl('neonCatalogCategory').value;
  const services=Array.isArray(state.services)?state.services:[];
  const select=ccEl('neonCatalogCategory'),previous=select.value;
  const cats=[...new Set(services.map(s=>String(s.category||'')).filter(Boolean))].sort();
  select.replaceChildren(new Option('كل التصنيفات',''),...cats.map(c=>new Option(c,c)));select.value=cats.includes(previous)?previous:'';
  grid.replaceChildren();
  services.filter(s=>(!q||String(s.name||'').toLowerCase().includes(q))&&(!category||s.category===category)).forEach(s=>{
    const card=document.createElement('article');card.className='neon-panel neon-product';
    const icon=document.createElement('span');icon.className='neon-product-image';icon.textContent=String(s.name||'S').slice(0,1).toUpperCase();
    const title=document.createElement('h3');title.textContent=s.name||'خدمة';
    const sub=document.createElement('p');sub.textContent=s.category||'خدمات';
    const price=document.createElement('b');price.textContent=neonNumber(s.price_egp??s.selling_price)+' EGP';
    const custom=(state.custom_services||[]).find(x=>String(x.id)===String(s.id));
    const edit=document.createElement('button');edit.type='button';edit.className='cc-btn';edit.textContent=custom?'تعديل الخدمة':'تفاصيل الإدارة';
    edit.addEventListener('click',()=>{const legacy=ccEl('neonCatalogLegacy');if(legacy)legacy.open=true;if(custom&&typeof editCustomService==='function'){editCustomService(custom);ccEl('csName')?.scrollIntoView({behavior:'smooth',block:'center'});}else legacy?.scrollIntoView({behavior:'smooth',block:'start'});});
    const meta=document.createElement('div');meta.className='neon-product-meta';
    const availability=document.createElement('span');availability.textContent=s.is_active===false||s.is_out_of_stock?'غير متاحة':'متاحة';meta.append(price,availability);
    card.append(icon,title,sub,meta,edit);grid.append(card);
  });
  if(!grid.children.length)grid.textContent='لا توجد خدمات مطابقة.';
}
function neonCatalogMount(){
  const tab=ccEl('tab-prices');if(!tab||ccEl('neonCatalog'))return;
  const legacy=document.createElement('details');legacy.id='neonCatalogLegacy';legacy.className='neon-legacy';
  const summary=document.createElement('summary');summary.textContent='أدوات إدارة الخدمات المتقدمة';legacy.append(summary);
  while(tab.firstChild)legacy.append(tab.firstChild);
  const section=document.createElement('section');section.id='neonCatalog';
  section.innerHTML='<div class="neon-catalog-tools"><input id="neonCatalogQuery" type="search" placeholder="ابحث عن خدمة" aria-label="البحث عن خدمة"><select id="neonCatalogCategory" aria-label="تصنيف الخدمات"><option value="">كل التصنيفات</option></select></div><div id="neonCatalogGrid" class="neon-catalog-grid"></div>';
  tab.append(section,legacy);
  ccEl('neonCatalogQuery').addEventListener('input',()=>neonCatalogRender(ssV3Data));
  ccEl('neonCatalogCategory').addEventListener('change',()=>neonCatalogRender(ssV3Data));
}
const neonRenderPrevious=ssV3Render;
ssV3Render=function(state,live){neonRenderPrevious(state,live);neonRender(state,live);neonFinanceRender(state);};
const neonSelectPrevious=ssV3Select;
ssV3Select=function(name){if(name==='prices')neonCatalogMount();if(name==='finance')neonFinanceMount();neonSelectPrevious(name);if(name==='prices')neonCatalogRender(ssV3Data);if(name==='finance')neonFinanceRender(ssV3Data);};
function neonFinanceMount(){
  const tab=ccEl('tab-finance');if(!tab||ccEl('neonFinance'))return;
  const legacy=document.createElement('details');legacy.className='neon-legacy';
  const summary=document.createElement('summary');summary.textContent='أدوات المركز المالي';legacy.append(summary);
  while(tab.firstChild)legacy.append(tab.firstChild);
  const section=document.createElement('section');section.id='neonFinance';
  section.innerHTML='<div id="neonFinanceMetrics" class="neon-metrics"></div><div class="neon-panel"><div class="neon-panel-head"><div><span class="neon-overline">FINANCE WORKSPACE</span><h2>متابعة المدفوعات</h2><p>انتقل إلى مساحة العمل المناسبة لمراجعة العمليات.</p></div></div><div class="neon-catalog-tools"><button class="cc-btn" data-finance-tab="deposits">طلبات الشحن</button><button class="cc-btn" data-finance-tab="payments">إدارة المدفوعات</button></div></div>';
  section.querySelectorAll('[data-finance-tab]').forEach(b=>b.addEventListener('click',()=>ssV3Navigate(b.dataset.financeTab)));
  tab.append(section,legacy);
}
function neonFinanceRender(state){
  const el=ccEl('neonFinanceMetrics');if(!el||!state)return;
  const st=state.stats||{},ov=state.analytics?.overview||{};
  el.replaceChildren();
  [['الإيرادات',st.revenue_total,'EGP'],['صافي الربح',ov.net_profit_egp,'EGP'],['أرصدة العملاء',st.total_user_balance,'EGP'],['طلبات شحن معلقة',st.pending_deposits,'']].forEach(([label,value,unit],i)=>{
    const card=document.createElement('article');card.className='neon-stat';card.style.setProperty('--tone',neonColors[i]);
    const name=document.createElement('div'),num=document.createElement('div');name.className='neon-stat-top';name.textContent=label;num.className='neon-stat-value';num.textContent=neonNumber(value)+' '+unit;card.append(name,num);el.append(card);
  });
}
ccEl('neonCollapse')?.addEventListener('click',()=>{
  const app=ccEl('adminWrap'),collapsed=app.classList.toggle('neon-collapsed'),btn=ccEl('neonCollapse');
  btn.textContent=collapsed?'›':'‹';btn.title=collapsed?'فتح القائمة':'طي القائمة';btn.setAttribute('aria-label',btn.title);
});
