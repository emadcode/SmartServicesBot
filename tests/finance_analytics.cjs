const assert=require('node:assert/strict');
const M=require('../docs/assets/premium-admin.js');
assert.equal(M.digits('٣٠ / ۱۲ / 2026'), '30 / 12 / 2026');
assert.equal(M.formatMoney(12840.5,false),'12,840.5 ج.م');
assert.equal(M.formatMoney(12840,false),'12,840 ج.م');
const sync='2026-12-27 10:30:00';
const daily=Array.from({length:30},(_,i)=>{
 const date=new Date(Date.UTC(2026,11,27)-(29-i)*86400000).toISOString().slice(0,10);
 return {key:date,revenue:i+1,orders:2};
});
const s={admin_role:'super_admin',last_sync_at:sync,stats:{revenue_total:100,orders_total_count:50,users_count:17,pending_deposits:2,unclaimed_count:3},vx_metrics:{active_customers_30d:12,payments_paid_total:14,payments_failed_total:1,payments_pending_total:2,payment_methods:{wallet:{total:10},instapay:{total:30},unknown:{total:null}}},wallet_ledger:[
 {tx_id:'credit-fixture',operation_type:'auto_recharge_verified',amount:15},
 {tx_id:'credit-fixture',operation_type:'auto_recharge_verified',amount:15},
 {tx_id:'manual',operation_type:'manual_credit',amount:15},
 {tx_id:'deduct',operation_type:'auto_recharge_verified',amount:-15},
 {operation_type:'auto_recharge_verified',amount:15}
],pending_deposits:[{id:'fixture'}],wallet_transactions:[],analytics:{timeframes:{daily,monthly:[{key:'2025-10',revenue:99,orders:1},{key:'2026-01',revenue:50,orders:3},{key:'2026-11',revenue:20,orders:5}]},customer_growth:[{date:'2026-12-27',new_users:2},{date:'2026-12-26',new_users:0}]}};
const p=M.projection(s,true);
assert.equal(p.verified,1);assert.equal(p.active,12);assert.equal(p.review,2);assert.equal(p.paid,14);assert.equal(p.failed,1);assert.equal(p.unmatched,3);assert.equal(p.sync,sync);
assert.equal(M.projection(s,false),null);assert.equal(M.projection({stats:{},admin_role:'readonly',orders:[],wallet_ledger:[],pending_deposits:[]},true).verified,null);
assert.equal(M.projection({stats:{}},true).orders,null);
assert.equal(M.projection({stats:{orders_total_count:0}},true).orders,0);
const week=M.chartSeries(s,'week');assert.equal(week.points.length,7);assert.equal(week.orders,14);assert.equal(week.revenue,24+25+26+27+28+29+30);
const month=M.chartSeries(s,'month');assert.equal(month.points.length,6);assert.equal(month.revenue,465);assert.equal(month.orders,60);assert.equal(month.points[0].orders,10);
const incomplete=M.chartSeries({...s,analytics:{timeframes:{daily:daily.slice(-3)}}},'month');assert.equal(incomplete.points.length,3);assert.equal(incomplete.coverage,3);
const year=M.chartSeries(s,'year');assert.equal(year.points.length,2);assert.equal(year.revenue,70);
assert.equal(M.chartSeries({...s,analytics:null},'week'),null);
assert.equal(M.chartSeries({...s,analytics:{timeframes:{daily:[{key:'2026-12-27',revenue:null,orders:1}]}}},'week'),null);
assert.equal(M.chartSeries({...s,analytics:{timeframes:{daily:[]}}},'week').revenue,null);
assert.deepEqual(M.paymentMethods(s),[['instapay',30],['wallet',10]]);
assert.deepEqual(M.customerGrowth(s),[{date:'2026-12-26',n:0},{date:'2026-12-27',n:2}]);
assert.equal(M.customerGrowth({}),null);
console.log('PASS: authenticated projection, exact auto-credit dedupe, restricted role, missing metrics, weekly/monthly/yearly chart coverage, method/customer series');
assert.deepEqual(M.verificationMetrics({ok:true,sandbox_excluded:true,evidence_only_policy:true,summary:{verified_credits_count:8,observed_unverified:2,mismatch_count:1}}),{verified:8,unverified:2,mismatched:1});
assert.equal(M.verificationMetrics({ok:true,sandbox_excluded:false,summary:{verified_credits_count:8}}),null);
assert.deepEqual(M.recentAutoCredits({admin_role:'super_admin',wallet_ledger:[{tx_id:'one',operation_type:'auto_recharge_verified',timestamp:'2026-12-27 12:00:00',amount:'100'},{tx_id:'one',operation_type:'auto_recharge_verified',timestamp:'2026-12-27 12:00:00',amount:'100'},{tx_id:'two',operation_type:'auto_recharge_verified',timestamp:'2026-12-26 12:00:00',amount:'200'},{tx_id:'three',operation_type:'manual',timestamp:'2026-12-26 12:00:00',amount:'200'}]}),[['2026-12-27',1],['2026-12-26',1]]);
