/* SmartService overview. Read-only projections of the existing authenticated state.
 * Arrays that are capped by the API are never described as all-time ledgers. */
(function (root, factory) {
  const model = factory();
  if (typeof module === 'object' && module.exports) module.exports = model;
  else root.SSFinanceModel = model;
})(typeof window === 'object' ? window : globalThis, function () {
  'use strict';
  const num = n => n === null || n === undefined || n === '' || typeof n === 'boolean' ? null : Number.isFinite(Number(n)) ? Number(n) : null;
  const nonnegative = n => { const v = num(n); return v !== null && v >= 0 ? v : null; };
  const count = n => { const v = nonnegative(n); return Number.isInteger(v) ? v : null; };
  const ar = n => Array.isArray(n) ? n : null;
  const digits = (value, english=false) => String(value??'').replace(english?/[٠-٩]/g:/[0-9]/g,c=>english?String('٠١٢٣٤٥٦٧٨٩'.indexOf(c)):'٠١٢٣٤٥٦٧٨٩'[Number(c)]);
  const formatNumber = (value, english=false, max=2) => {
    const n=num(value);return n===null?'—':new Intl.NumberFormat(english?'en-GB':'ar-EG-u-nu-arab',{minimumFractionDigits:0,maximumFractionDigits:max}).format(n);
  };
  const formatMoney = (value,english=false) => num(value)===null?'—':formatNumber(value,english,2)+(english?' EGP':' ج.م');
  const roleCanFinance = s => ['super_admin','admin','finance'].includes(s?.admin_role) || !s?.admin_role;
  const sum = (rows,k) => Math.round(rows.reduce((v,r)=>v+r[k],0)*100)/100;
  function projection(state, live) {
    if (!live || !state) return null;
    const st = state.stats || {}, vx = state.vx_metrics || {};
    const ledger = ar(state.wallet_ledger);
    const verified = ledger && roleCanFinance(state) ? new Set(ledger.filter(r =>
      r && r.operation_type === 'auto_recharge_verified' && num(r.amount)>0 && r.tx_id
    ).map(r=>String(r.tx_id))).size : null;
    return {
      revenue:num(st.revenue_total), orders:count(st.orders_total_count), customers:count(st.users_count),
      review:roleCanFinance(state)?count(st.pending_deposits):null, active:count(vx.active_customers_30d),
      verified, paid:count(vx.payments_paid_total), failed:count(vx.payments_failed_total),
      pending:count(vx.payments_pending_total), unmatched:count(st.unclaimed_count),
      sync:/^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}/.test(String(state.last_sync_at||''))?String(state.last_sync_at).slice(0,19).replace('T',' '):null,
      queue:roleCanFinance(state)?ar(state.pending_deposits):null,
      transactions:roleCanFinance(state)?ar(state.wallet_transactions):null,
      audit:ar(state.audit_logs)
    };
  }
  function chartSeries(state, range) {
    const source = state?.analytics?.timeframes;
    if (!source) return null;
    const monthly = range === 'year';
    const rows = ar(source[monthly?'monthly':'daily']);
    if (!rows) return null;
    const dateRE=monthly?/^\d{4}-(0[1-9]|1[0-2])$/:/^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$/;
    const byDate=new Map();
    for(const r of rows){
      if(!r||!dateRE.test(String(r.key||''))) continue;
      const revenue=nonnegative(r.revenue),orders=count(r.orders);
      if(revenue===null || orders===null || byDate.has(String(r.key))) return null;
      byDate.set(String(r.key),{key:String(r.key),revenue,orders});
    }
    const ref=String(state.last_sync_at||'').slice(0,monthly?7:10);
    if (!dateRE.test(ref)) return null;
    let selected;
    if (monthly) {
      // Server returns the latest nonempty 12 monthly buckets. Keep only
      // calendar months in the selected span; do not fabricate missing months.
      const asMonth=k=>Number(k.slice(0,4))*12+Number(k.slice(5,7))-1;
      const end=asMonth(ref),start=end-11;
      selected=[...byDate.values()].filter(r=>asMonth(r.key)>=start&&asMonth(r.key)<=end);
    } else {
      const end=Date.parse(ref+'T00:00:00Z'), days=range==='week'?7:30;
      if (!Number.isFinite(end)) return null;
      const start=new Date(end-(days-1)*86400000).toISOString().slice(0,10);
      selected=[...byDate.values()].filter(r=>r.key>=start && r.key<=ref);
    }
    selected.sort((a,b)=>a.key.localeCompare(b.key));
    if(!selected.length)return {points:[],revenue:null,orders:null,coverage:0,expected:monthly?12:range==='week'?7:30};
    const expected=monthly?12:range==='week'?7:30;
    let points=selected.map(r=>({...r,end:r.key}));
    if (!monthly && range==='month' && selected.length===30) {
      // Six five-day bins make all chart columns practical on a phone.
      points=[];
      for(let i=0;i<selected.length;i+=5){const group=selected.slice(i,i+5);points.push({key:group[0].key,end:group.at(-1).key,revenue:sum(group,'revenue'),orders:sum(group,'orders')});}
    }
    return {points,revenue:sum(selected,'revenue'),orders:sum(selected,'orders'),coverage:selected.length,expected,monthly};
  }
  function paymentMethods(state) {
    const pm=state?.vx_metrics?.payment_methods;
    if(!pm || typeof pm!=='object' || Array.isArray(pm))return null;
    return Object.entries(pm).filter(([name,r])=>name&&r&&nonnegative(r.total)!==null)
      .map(([name,r])=>[String(name).slice(0,80),nonnegative(r.total)]).sort((a,b)=>b[1]-a[1]);
  }
  function customerGrowth(state) {
    const rows=ar(state?.analytics?.customer_growth);
    if(!rows)return null;
    return rows.filter(r=>r && /^\d{4}-\d{2}-\d{2}$/.test(String(r.date)) && count(r.new_users)!==null)
      .sort((a,b)=>a.date.localeCompare(b.date)).slice(-14).map(r=>({date:r.date,n:count(r.new_users)}));
  }
  function recentAutoCredits(state) {
    if(!roleCanFinance(state)||!Array.isArray(state.wallet_ledger))return null;
    const dates=new Map(),seen=new Set();
    for(const row of state.wallet_ledger){
      const day=String(row?.timestamp||'').slice(0,10);
      if(row?.operation_type!=='auto_recharge_verified'||num(row.amount)<=0||!row.tx_id||seen.has(String(row.tx_id))||!/^\d{4}-\d{2}-\d{2}$/.test(day))continue;
      seen.add(String(row.tx_id));dates.set(day,(dates.get(day)||0)+1);
    }
    return [...dates].sort((a,b)=>b[0].localeCompare(a[0])).slice(0,5);
  }
  function verificationMetrics(response) {
    if(response?.ok!==true || response.sandbox_excluded!==true || response.evidence_only_policy!==true || !response.summary)return null;
    const s=response.summary;
    return {verified:count(s.verified_credits_count),unverified:count(s.observed_unverified),mismatched:count(s.mismatch_count)};
  }
  return { num,count,digits,formatNumber,formatMoney,projection,chartSeries,paymentMethods,customerGrowth,recentAutoCredits,verificationMetrics };
});
(function () {
  'use strict';
  if (typeof window==='undefined')return;
  const $=id=>document.getElementById(id),M=window.SSFinanceModel,D=window.SSLiveViewData;
  const overview=$('ssV3Overview');
  if(!overview||!D||!M)return;
  const isEnglish=()=>document.documentElement.lang.toLowerCase().startsWith('en');
  const t=(ar,en)=>isEnglish()?en:M.digits(ar);
  const locale=()=>isEnglish()?'en-GB':'ar-EG-u-nu-latn';
  const money=v=>M.formatMoney(v,isEnglish());
  const count=v=>M.count(v)===null?'—':M.formatNumber(v,isEnglish(),0);
  const fmtDate=k=>{ if(!k)return '—'; const monthly=k.length===7; const date=new Date(k+(monthly?'-01':'')+'T00:00:00Z');return Number.isNaN(date.valueOf())?k:new Intl.DateTimeFormat(locale(),{month:'short',...(monthly?{year:'2-digit'}:{day:'numeric'}),timeZone:'UTC'}).format(date); };
  const set=(id,v)=>{const e=$(id);if(e)e.textContent=v};
  const el=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e};
  let lastState=null,lastLive=false,series='value',verification=null,verificationAsked=false,verificationBusy=false,verificationRequest=0;
  function staticText(){
    overview.querySelectorAll('[data-en]').forEach(e=>{ if(!e.hasAttribute('data-ar'))e.dataset.ar=e.textContent; e.textContent=t(e.dataset.ar,e.dataset.en); });
    overview.querySelectorAll('[data-en-label]').forEach(e=>{if(!e.hasAttribute('data-ar-label'))e.dataset.arLabel=e.getAttribute('aria-label');e.setAttribute('aria-label',t(e.dataset.arLabel,e.dataset.enLabel));});
  }
  function empty(target,message){target.replaceChildren(el('p',message,'fa-empty'));}
  function emptyTable(message){const row=el('tr'),cell=el('td',message,'pa-empty');cell.colSpan=5;row.append(cell);$('paTransfers').replaceChildren(row);}
  const missing=()=>t('غير متاح في البيانات الحالية','Unavailable in the current data');
  const waiting=()=>t('بانتظار بيانات السيرفر','Waiting for server data');
  function pendingRows(data){
    const target=$('paReviewList');target.replaceChildren();
    if(!data){empty(target,missing());window.ssStudioSetRequests?.(null);return;}
    const rows=data.filter(d=>d&&typeof d==='object');
    if(!rows.length){empty(target,t('لا توجد طلبات شحن معلّقة','No pending recharge requests'));window.ssStudioSetRequests?.([]);return;}
    const table=el('table',undefined,'ops-review-table');
    table.setAttribute('aria-labelledby','opsReviewTitle');
    const thead=table.createTHead(), headings=thead.insertRow();
    for(const label of [t('الطلب والعميل','Request / customer'),t('الطريقة','Method'),t('المبلغ','Amount'),t('الحالة','Status'),t('العمر','Age'),t('الإجراء','Action')]){
      const th=el('th',label);th.scope='col';headings.append(th);
    }
    const body=table.createTBody();
    const relative=new Intl.RelativeTimeFormat(locale(),{numeric:'always'});
    for(const request of rows.slice(0,6)){
      const row=body.insertRow();
      const id=String(request.id||request.req_id||'');
      const reference=row.insertCell();
      reference.append(el('bdi',id||'—'),el('small',String(request.username||request.user_id||'—').slice(0,80),'studio-customer'));
      row.dataset.studioRef=id;
      reference.title=String(request.method||request.gateway||t('طلب شحن','Recharge request'));
      row.insertCell().append(el('span',String(request.method||request.gateway||'—').slice(0,80),'studio-method'));
      row.insertCell().append(el('bdi',money(request.amount_egp??request.amount),'ops-amount'));
      row.insertCell().append(el('span',t('بانتظار المراجعة','Awaiting review'),'ops-chip'));
      const date=typeof request.created_at==='number'
        ? request.created_at*(request.created_at<1e12?1000:1)
        : Date.parse(request.created_at);
      const minutes=Math.floor((Date.now()-date)/60000);
      const age=Number.isFinite(minutes)&&minutes>=0
        ? minutes>=1440?relative.format(-Math.floor(minutes/1440),'day')
          : minutes>=60?relative.format(-Math.floor(minutes/60),'hour'):relative.format(-minutes,'minute')
        : '—';
      row.insertCell().textContent=age;
      const review=el('button',t('التفاصيل','Details'),'ops-review-link studio-inspect-button');review.type='button';
      review.setAttribute('aria-label',t('تفاصيل طلب الشحن ','Recharge request details ')+id);review.setAttribute('aria-pressed','false');
      review.addEventListener('click',()=>{
        if(window.ssStudioInspect?.(id,review))return;
        ssV3Navigate('deposits');
        const input=id&&$('depAmt_'+id);
        if(input)input.focus();
      });
      row.insertCell().append(review);
    }
    target.append(table);window.ssStudioSetRequests?.(rows,true);
  }
  function transactionRows(data){
    if(!data){emptyTable(missing());return;}
    const events=D.extract({wallet_transactions:data}).filter(x=>x.kind==='deposit').slice(0,5);
    if(!events.length){emptyTable(t('لا توجد إيداعات مكتملة في السجل المعروض','No completed deposits in the current record'));return;}
    const target=$('paTransfers');target.replaceChildren();
    const headings=[t('المرجع','Reference'),t('الطريقة','Method'),t('المبلغ','Amount'),t('الحالة','Status'),t('التاريخ','Date')];
    for(const e of events){
      const row=el('tr'),id=e.key.slice('deposit:'.length);
      const channel=e.title==='إضافة إدارية'?t('إضافة إدارية','Administrative credit'):e.title==='إيداع رصيد'?t('إيداع رصيد','Balance deposit'):e.title;
      const values=[id,channel,money(e.amount),t('رصيد مضاف','Credited'),M.digits(e.date,isEnglish())];
      values.forEach((v,i)=>{
        const td=el('td');td.dataset.label=headings[i];
        if(i===0){
          const grp=el('div',undefined,'fa-ref'),value=el('bdi',id.length>24?id.slice(0,21)+'…':id);
          value.title=id;grp.append(value);
          if(navigator.clipboard?.writeText){const b=el('button',t('نسخ','Copy'),'fa-copy');b.type='button';b.setAttribute('aria-label',t('نسخ المرجع ','Copy reference ')+id);b.onclick=async()=>{try{await navigator.clipboard.writeText(id);b.textContent=t('تم النسخ','Copied');}catch{b.textContent=t('تعذر النسخ','Unable to copy');}};grp.append(b);}
          td.append(grp);
        }else td.append(el(i===3?'span':'bdi',v,i===3?'pa-ok':undefined));
        row.append(td);
      });target.append(row);
    }
  }
  function bars(id,items,moneyValue=false){
    const dest=$(id);dest.replaceChildren();
    if(items===null){empty(dest,missing());return;}
    const valid=items.filter(r=>r[1]!==null);
    if(!valid.length){empty(dest,t('لا توجد بيانات مسجلة','No recorded data'));return;}
    if(id==='faMethodBars'){
      const total=valid.reduce((n,r)=>n+r[1],0);
      if(total>0&&valid.length<=6){
        const wrapper=el('div',undefined,'studio-method-ring-wrap'),ring=el('div',undefined,'studio-method-ring');ring.setAttribute('aria-hidden','true');wrapper.style.gridRow='1 / span '+valid.length;
        const segments=valid.map(r=>r[1]);
        let start=0;ring.style.background='conic-gradient('+segments.map((v,i)=>{const from=start;start+=v/total*100;return 'var(--studio-chart-'+i+') '+from+'% '+start+'%';}).join(',')+')';
        const center=el('div',undefined,'studio-ring-center');center.append(el('bdi',money(total)),el('small',t('قيمة مسجلة','Recorded value')));ring.append(center);
        wrapper.append(ring);dest.append(wrapper);
      }
    }
    const max=Math.max(1,...valid.map(r=>r[1]));
    for(const [index,[name,v]] of valid.slice(0,8).entries()){const row=el('div',undefined,'fa-bar-row'),label=el('div',undefined,'fa-bar-label'),track=el('div',undefined,'fa-bar-track'),fill=el('span');label.append(el('span',name),el('bdi',moneyValue?money(v):count(v)));if(id==='faMethodBars'&&valid.length<=6){row.style.setProperty('--studio-method-color','var(--studio-chart-'+index+')');row.classList.add('studio-method-colored');}track.setAttribute('aria-hidden','true');fill.style.width=(100*v/max)+'%';track.append(fill);row.append(label,track);dest.append(row);}
    if(valid.length>8)dest.append(el('p',t('أعلى 8 طرق حسب القيمة','Top 8 methods by value'),'fa-caption'));
  }
  function renderGrowth(rows){
    const dest=$('faGrowth');dest.replaceChildren();
    if(!rows){empty(dest,missing());return;}if(!rows.length){empty(dest,t('لا توجد بيانات نشاط مسجلة','No recorded activity'));return;}
    const max=Math.max(1,...rows.map(r=>r.n));
    const title=el('div',undefined,'fa-growth-title');title.append(el('bdi',count(rows.reduce((n,r)=>n+r.n,0))),el('span',t('عميل جديد خلال الأيام المعروضة','New customers in the displayed days')));
    const chart=el('div',undefined,'fa-growth-bars');chart.setAttribute('role','group');chart.setAttribute('aria-label',t('عملاء جدد لكل يوم','New customers per day'));
    for(const r of rows){const b=el('div',undefined,'fa-growth-col');b.title=fmtDate(r.date)+' '+count(r.n);b.setAttribute('aria-label',b.title);const fill=el('i');fill.style.height=(r.n/max*100)+'%';b.append(fill);chart.append(b);}
    const label=el('div',undefined,'fa-growth-label');label.append(el('span',fmtDate(rows[0].date)),el('span',fmtDate(rows.at(-1).date)));
    dest.append(title,chart,label);
  }
  function auditRows(data){const dest=$('faAudit');dest.replaceChildren();if(!data||!data.length){const item=el('li',data?t('لا يوجد سجل نشاط متاح','No audit records available'):missing(),'fa-empty');dest.append(item);return;}data.slice(0,4).filter(Boolean).forEach(a=>{const item=el('li');item.append(el('strong',String(a.action||'—').slice(0,100)),el('small',M.digits(String(a.time||a.timestamp||'—').slice(0,30),isEnglish())));dest.append(item);});}
  function drawChart(state){
    const range=typeof ssV3Range==='string'?ssV3Range:'month', model=M.chartSeries(state,range), target=$('ccChart'), rows=$('faChartRows');
    const period=range==='week'?t('آخر 7 أيام','last 7 days'):range==='year'?t('آخر 12 شهرًا','last 12 months'):t('آخر 30 يومًا','last 30 days');
    const chartHeading=$('ssV3Analytics').querySelector('h2');
    chartHeading.textContent=series==='value'?t('ما قيمة الطلبات؟','Order value?')+' '+period:t('ما عدد الطلبات؟','Order count?')+' '+period;
    target.replaceChildren();rows.replaceChildren();set('paRevenueChart',money(model?.revenue));set('faOrdersChart',count(model?.orders));
    const comparison=$('faChartComparison');comparison.hidden=true;
    const historical=M.num(state?.analytics?.overview?.revenue_7d_change_pct);
    if(range==='week'&&historical!==null&&model?.coverage===7){comparison.textContent=new Intl.NumberFormat(locale(),{signDisplay:'always',style:'percent',maximumFractionDigits:1}).format(historical/100)+' '+t('مقارنة بالأسبوع السابق','vs previous week');comparison.hidden=false;}
    if(!model||!model.points.length){empty(target,model?t('لا توجد سجلات لهذه الفترة','No records for this period'):missing());set('faChartCoverage','');return;}
    set('faChartCoverage',model.monthly?t('الأشهر التي تحتوي على سجلات خلال آخر 12 شهرًا؛ حتى آخر مزامنة.','Recorded months within the last 12 calendar months, through the last sync.'):model.coverage<model.expected?t('البيانات تغطي '+model.coverage+' يومًا من '+model.expected+'؛ المجموع للبيانات المتاحة فقط.','Coverage: '+model.coverage+' of '+model.expected+' days; totals cover available data only.'):range==='month'?t('كل نقطة أو عمود يمثل خمسة أيام.','Each point or column represents five days.'):t('كل نقطة أو عمود يمثل يومًا واحدًا.','Each point or column represents one day.'));
    const key=series==='value'?'revenue':'orders',fmt=series==='value'?money:count;
    const maxReal=Math.max(...model.points.map(r=>r[key]));
    const lineMode=model.coverage===model.expected&&model.points.length>1;
    const magnitude=maxReal>0?Math.pow(10,Math.floor(Math.log10(maxReal))):1;
    const max=maxReal>0?Math.ceil(maxReal/magnitude)*magnitude:1;
    const plot=el('div',undefined,'fa-plot'),axis=el('div',undefined,'fa-plot-axis'),area=el('div',undefined,'fa-plot-area'),cols=el('div',undefined,'fa-plot-cols'),labels=el('div',undefined,'fa-plot-labels'),selected=el('div',undefined,'fa-chart-selection');
    const compact=new Intl.NumberFormat(locale(),{notation:'compact',maximumFractionDigits:1});
    for(let i=4;i>=0;i--){axis.append(el('span',compact.format(max*i/4)));}
    cols.style.setProperty('--columns',model.points.length);labels.style.setProperty('--columns',model.points.length);
    area.setAttribute('aria-label',lineMode?t('اختر نقطة لعرض القيمة','Select a point for details'):t('اختر عمودًا لعرض القيمة','Select a column for details'));area.setAttribute('role','group');
    if(lineMode){
      cols.classList.add('studio-line-plot');
      const ns='http://www.w3.org/2000/svg', svg=document.createElementNS(ns,'svg');
      svg.setAttribute('class','studio-plot-svg');svg.setAttribute('viewBox','0 0 1000 100');svg.setAttribute('preserveAspectRatio','none');svg.setAttribute('aria-hidden','true');
      const points=model.points.map((r,i)=>[((i+.5)/model.points.length)*1000,100-r[key]/max*100]);
      const poly=document.createElementNS(ns,'polygon');poly.setAttribute('class','studio-plot-area');poly.setAttribute('points',[[points[0][0],100],...points,[points.at(-1)[0],100]].map(p=>p.join(',')).join(' '));
      const line=document.createElementNS(ns,'polyline');line.setAttribute('class','studio-plot-line');line.setAttribute('points',points.map(p=>p.join(',')).join(' '));line.setAttribute('vector-effect','non-scaling-stroke');
      svg.append(poly,line);cols.append(svg);
    }
    const pick=(b,r,index)=>{
      cols.querySelectorAll('button').forEach(n=>n.setAttribute('aria-pressed',String(n===b)));
      const name=fmtDate(r.key)+(r.key!==r.end?' – '+fmtDate(r.end):'');
      selected.textContent=name+' | '+money(r.revenue)+' | '+count(r.orders)+' '+t('طلب','orders');
      selected.dataset.index=index;
    };
    model.points.forEach((r,index)=>{
      const label=fmtDate(r.key)+(r.key!==r.end?' – '+fmtDate(r.end):'');
      const b=el('button',undefined,'fa-plot-col');b.type='button';b.setAttribute('aria-pressed','false');b.setAttribute('aria-label',label+' '+fmt(r[key]));
      const bar=el('span');bar.style.height=(r[key]/max*100)+'%';bar.className='fa-plot-bar';b.append(bar);
      b.addEventListener('pointerenter',()=>pick(b,r,index));b.addEventListener('focus',()=>pick(b,r,index));b.addEventListener('click',()=>pick(b,r,index));
      cols.append(b);const axisDate=el('span',fmtDate(r.key));if(model.points.length>8&&index%2===1)axisDate.classList.add('fa-hide-tick');labels.append(axisDate);
      const tr=el('tr');[label,money(r.revenue),count(r.orders)].forEach(x=>tr.append(el('td',x)));rows.append(tr);
    });
    selected.setAttribute('aria-live','polite');
    const controls=el('div',undefined,'fa-chart-controls'),prev=el('button','‹'),next=el('button','›');prev.type=next.type='button';prev.setAttribute('aria-label',t('الفترة السابقة','Previous period'));next.setAttribute('aria-label',t('الفترة التالية','Next period'));
    // The chart is chronological LTR, independent of dashboard language.
    controls.dir='ltr'; controls.append(prev,next); const step=d=>{const i=Math.max(0,Math.min(model.points.length-1,Number(selected.dataset.index)+d));pick(cols.querySelectorAll('button')[i],model.points[i],i);};prev.onclick=()=>step(-1);next.onclick=()=>step(1);
    area.append(cols,labels);plot.append(axis,area);const footer=el('div',undefined,'fa-chart-footer');footer.append(selected,controls);target.append(plot,footer);pick(cols.lastElementChild,model.points.at(-1),model.points.length-1);
  }
  function paintVerification(){
    for(const [id,key] of [['faVerifiedTransfers','verified'],['faObservedUnverified','unverified'],['faMismatches','mismatched']])set(id,count(verification?.[key]));
    $('faVerificationRefresh').disabled=verificationBusy||!lastLive;
    set('faVerificationState',verificationBusy?t('جارٍ الفحص…','Checking…'):verification?t('قراءة محفوظة، '+verification.time,'Last checked, '+verification.time):verificationAsked?t('غير متاح','Unavailable'):t('غير مفحوص','Not checked'));
  }
  async function checkVerification(){
    if(!lastLive||verificationBusy||!['super_admin','admin','finance'].includes(lastState?.admin_role)||typeof window.api!=='function')return;
    verificationAsked=true;verificationBusy=true;paintVerification();
    const req=++verificationRequest;
    try{
      // Existing GET endpoint only. No sync flag, reconciliation, credit or write.
      const response=await window.api('/admin/api/real-payments/overview?limit=80',null,'GET');
      if(req!==verificationRequest||!lastLive)return;
      const values=M.verificationMetrics(response);
      verification=values?{...values,time:new Date().toLocaleTimeString(locale(),{timeZone:'Africa/Cairo'})}:null;
    }catch(_){if(req===verificationRequest)verification=null;}finally{
      if(req===verificationRequest){verificationBusy=false;paintVerification();}
    }
  }
  $('faVerificationRefresh').onclick=checkVerification;
  function render(state,live){
    if(!live||!state){offline(false);return;}
    lastState=state;lastLive=true;const p=M.projection(state,true);if(!p)return;
    const dataState=$('faDataState');dataState.dataset.state=window.__SMARTSERVICE_PREVIEW_FIXTURE__?'fixture':'live';dataState.textContent=window.__SMARTSERVICE_PREVIEW_FIXTURE__?t('بيانات اختبارية فقط','Fixture data only'):t('بيانات الإدارة متاحة','Admin data available');
    set('paRevenue',money(p.revenue));set('paOrders',count(p.orders));set('paReview',count(p.review));set('paReviewBadge',count(p.review));set('paCustomerCount',p.customers===null?'':t('من ','of ')+count(p.customers));set('faActiveCustomers',count(p.active));
    set('faVerifiedCredits',count(p.verified));set('faPaid',count(p.paid));set('faFailed',count(p.failed));set('faUnmatched',count(p.unmatched));
    set('paHealthState',t('استجابة ناجحة','Responded'));$('paHealthDot').dataset.live='true';set('paLastSync',p.sync?M.digits(p.sync,isEnglish())+' '+t('(القاهرة)','(Cairo)'):'—');
    if(state?.settings?.ntfy_connected===true)set('faGatewayHealth',t('قناة الهاتف متصلة','Phone channel connected'));else set('faGatewayHealth',t('حالة البوابة غير مفحوصة','Gateway not checked'));
    pendingRows(p.queue);transactionRows(p.transactions);
    bars('faMethodBars',M.paymentMethods(state),true);
    bars('faPaymentBars',[p.paid,p.pending,p.failed].every(v=>v===null)?null:[[t('مدفوعة','Paid'),p.paid],[t('معلقة','Pending'),p.pending],[t('مرفوضة / فاشلة','Rejected / failed'),p.failed]]);
    renderGrowth(M.customerGrowth(state));auditRows(p.audit);drawChart(state);
    const auto=M.recentAutoCredits(state);bars('faAutoTrend',auto?.map(([day,n])=>[fmtDate(day),n])??null);
    paintVerification();
    if(!verificationAsked&&['super_admin','admin','finance'].includes(state.admin_role))checkVerification();
  }
  function offline(lock){
    window.ssStudioOffline?.(lock);
    window.ssFinanceMapOffline?.(lock);
    lastLive=false;verificationBusy=false;verificationRequest++;paintVerification();
    const status=$('faDataState');status.dataset.state=lock||!lastState?'loading':'stale';status.textContent=lock||!lastState?waiting():t('آخر بيانات محفوظة · غير متصل','Last saved data · disconnected');
    set('paHealthState',t('غير متصل','Disconnected'));set('faBotHealth',t('غير مفحوص','Not checked'));set('faGatewayHealth',t('غير مفحوص','Not checked'));$('paHealthDot').dataset.live='false';
    if(lock||!lastState){
      lastState=null;verification=null;verificationAsked=false;paintVerification();
      for(const id of ['paRevenue','paRevenueChart','paReview','paReviewBadge','paOrders','paLastSync','faActiveCustomers','faVerifiedCredits','faPaid','faFailed','faUnmatched','faOrdersChart'])set(id,'—');
      set('paCustomerCount','');empty($('paReviewList'),waiting());emptyTable(waiting());for(const id of ['faMethodBars','faPaymentBars','faAutoTrend','faGrowth','ccChart'])empty($(id),waiting());
      $('faAudit').replaceChildren(el('li',waiting(),'fa-empty'));$('faChartRows').replaceChildren();set('faChartCoverage','');$('faChartComparison').hidden=true;
    }
  }
  function setSeries(value){series=value;$('faValueSeries').setAttribute('aria-pressed',String(value==='value'));$('faOrderSeries').setAttribute('aria-pressed',String(value==='orders'));if(lastState)drawChart(lastState);}
  $('faValueSeries').onclick=()=>setSeries('value');$('faOrderSeries').onclick=()=>setSeries('orders');
  window.ssPremiumUpdate=render;window.ssPremiumOffline=offline;window.ssPremiumRenderChart=true;
  window.ssPremiumBotHealth=ok=>set('faBotHealth',ok===true?t('متصل','Connected'):ok===false?t('غير متاح','Unavailable'):t('غير مفحوص','Not checked'));
  window.ssPremiumOpenMap=()=>{$('ssEgyptSection').scrollIntoView({block:'start',behavior:'auto'});$('faGeoReset')?.focus({preventScroll:true});};
  staticText();offline(true);
  new MutationObserver(()=>{staticText();if(lastLive&&lastState)render(lastState,true);else offline(!lastState);}).observe(document.documentElement,{attributes:true,attributeFilter:['lang','dir']});
})();
