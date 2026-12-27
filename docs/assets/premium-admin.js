/* Graphite operations: read-only projection of the existing authenticated admin snapshot. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const D = window.SSLiveViewData;
  if (!D || !$('paOpsBoard')) return;
  const num = v => D.num(v);
  const money = v => num(v)===null ? '—' : Number(v).toLocaleString('en-US',{maximumFractionDigits:2})+' EGP';
  const count = v => num(v)===null ? '—' : Number(v).toLocaleString('en-US');
  const set = (id,v) => { const e=$(id); if(e)e.textContent=v; };
  const el=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;};
  function emptyTable(message){const row=el('tr'),cell=el('td',message,'pa-empty');cell.colSpan=5;row.append(cell);$('paTransfers').replaceChildren(row);}
  function pendingRows(data){const target=$('paReviewList');target.replaceChildren();
    if(!Array.isArray(data)){target.append(el('p','بيانات المراجعة غير متاحة','pa-empty'));return;}
    const rows=data.filter(d=>d&&typeof d==='object');
    if(!rows.length){target.append(el('p','لا توجد طلبات شحن معلّقة','pa-empty'));return;}
    rows.slice(0,3).forEach(d=>{
      const row=el('div',undefined,'pa-queue-row');
      const icon=el('span','◷','pa-queue-icon');icon.setAttribute('aria-hidden','true');
      const info=el('span',undefined,'pa-queue-info');
      info.append(el('b',String(d.method || d.gateway || 'طلب شحن').slice(0,70)),
        el('small',String(d.id || d.req_id || '—').slice(0,35)));
      row.append(icon,info,el('bdi',money(d.amount_egp ?? d.amount)));
      target.append(row);
    });
  }
  function transactionRows(state){const events=D.extract(state).filter(x=>x.kind==='deposit').slice(0,5);
    if(!Array.isArray(state.wallet_transactions)){emptyTable('بيانات التحويلات غير متاحة');return;}
    if(!events.length){emptyTable('لا توجد إيداعات مكتملة في السجل المعروض');return;}
    const target=$('paTransfers');target.replaceChildren();
    for(const e of events){
      const row=el('tr');
      const id=e.key.slice('deposit:'.length);
      for (const [i,v] of [id,e.title,money(e.amount),'رصيد مضاف',e.date].entries()){
        const td=el('td'); const content=el(i===3?'span':'bdi',String(v),i===3?'pa-ok':undefined);if(i===0){content.title=id;content.textContent=id.length>28?id.slice(0,25)+'…':id;}
        td.append(content);row.append(td);
      }target.append(row);
    }
  }
  function update(state,live){if(!live||!state){offline(false);return;}
    const m=D.metrics(state);
    set('paRevenue',money(m.revenue));set('paOrders',count(m.orders));set('paReview',count(m.review));set('paReviewBadge',count(m.review));
    set('paCustomerCount','العملاء: '+count(m.customers));
    let periodTotal=null;
    if(Array.isArray(state.orders)&&typeof window.neonBuckets==='function'){const range=typeof ssV3Range==='string'?ssV3Range:'month';const bins=window.neonBuckets(state.orders,range==='week'?7:range==='year'?365:30);periodTotal=bins.reduce((sum,b)=>sum+(num(b.revenue)??0),0);}
    set('paRevenueChart',money(periodTotal));
    set('paHealthState','متصل');$('paHealthDot').dataset.live='true';
    set('paLastSync',D.stamp(state.last_sync_at)||'غير متاح');
    pendingRows(state.pending_deposits);transactionRows(state);
  }
  function offline(lock){
    set('paHealthState',lock?'بانتظار الاتصال':'غير متصل');$('paHealthDot').dataset.live='false';
    if(lock){for(const id of ['paRevenue','paRevenueChart','paReview','paReviewBadge','paOrders','paLastSync'])set(id,'—');set('paCustomerCount','العملاء: —');$('paReviewList').replaceChildren(el('p','بانتظار بيانات السيرفر','pa-empty'));emptyTable('بانتظار بيانات السيرفر');}
  }
  window.ssPremiumUpdate=update;window.ssPremiumOffline=offline;
  window.ssPremiumOpenMap=()=>{const details=$('paLiveDetails');details.open=true;const canvas=$('lvEarthCanvas');details.scrollIntoView({block:'start',behavior:'auto'});if(canvas&&!canvas.closest('[hidden]'))canvas.focus({preventScroll:true});};
})();
