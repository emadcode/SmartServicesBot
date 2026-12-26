"""Read-only, minimal-data mobile admin projection. No financial mutation."""
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import re, math


def money(value):
    try:
        n=Decimal(str(value or 0))
        return float(n.quantize(Decimal('0.01'))) if n.is_finite() else 0.0
    except (ValueError, TypeError, InvalidOperation, OverflowError):
        return 0.0


def ts(value):
    try:
        n=float(value or 0)
        return n if math.isfinite(n) and 0 <= n <= 4102444800 else 0
    except (ValueError, TypeError):
        return 0


def text(value, length=120):
    return str(value or '')[:length]


def date(value):
    n=ts(value)
    if not n: return ''
    try: return datetime.fromtimestamp(n, ZoneInfo('Africa/Cairo')).strftime('%Y-%m-%d %H:%M:%S')
    except ZoneInfoNotFoundError: return ''  # Never mislabel another zone as Cairo.


def recorded_epoch(value):
    n=ts(value)
    if n: return n
    try:
        d=datetime.fromisoformat(str(value or '').replace('Z','+00:00'))
        if d.tzinfo is None: d=d.replace(tzinfo=ZoneInfo('Africa/Cairo'))
        return d.timestamp()
    except (ValueError,TypeError,OverflowError,ZoneInfoNotFoundError):
        return 0


def possible_unlinked_credit(uid_txs, uid_ledger, amount, created):
    # A same-amount unlinked credit may be from this deposit; do not offer another approval.
    for t in uid_txs:
        if t.get('status')!='completed' or money(t.get('amount'))!=amount: continue
        n=recorded_epoch(t.get('date') or t.get('time') or t.get('timestamp'))
        if not n or not created or n>=created-300: return True
    for l in uid_ledger:
        if money(l.get('amount'))!=amount or amount<=0:continue
        n=recorded_epoch(l.get('timestamp') or l.get('time'))
        if not n or not created or n>=created-300:return True
    return False


def rows(value):
    return [r for r in value if isinstance(r,dict)] if isinstance(value,list) else []


def customer_info(uid, u, fallback=''):
    # Never return credentials, deliveries, email, API tokens or raw user records.
    return {'user_id':str(uid),'username':text(u.get('username') or fallback),'name':text(u.get('full_name') or u.get('first_name')),
            'balance_egp':money(u.get('balance')) if 'balance' in u else None,
            'balance_updated_at':date(u.get('balance_updated_at'))}


def project(users, pending, transactions, processed, ledger, *, view='deposits', query='', page=1, limit=25, now=0):
    if view not in ('customers','deposits'):
        raise ValueError('invalid view')
    if not isinstance(users,dict) or not isinstance(pending,dict) or not isinstance(processed,dict):
        raise ValueError('incomplete data')
    page=max(1,int(page)); limit=max(1,min(50,int(limit))); q=text(query,120).strip().casefold().lstrip('@')
    tx_by_uid=defaultdict(list); ledger_by_uid=defaultdict(list); pending_by_uid=defaultdict(list)
    for t in rows(transactions):
        if t.get('type')=='deposit':tx_by_uid[str(t.get('user_id',''))].append(t)
    for l in rows(ledger):
        ledger_by_uid[str(l.get('customer_id',''))].append(l)
    for rid,r in pending.items():
        if isinstance(r,dict) and r.get('user_id'):
            pending_by_uid[str(r['user_id'])].append((str(rid),r))
    def info(uid,fallback=''):
        u=users.get(uid) or {};return customer_info(uid,u if isinstance(u,dict) else {},fallback)
    if view=='customers':
        out=[]
        for uid,u in users.items():
            if not isinstance(u,dict):continue
            uid=str(uid); record=info(uid)
            if q and not any(q in str(record[k] or '').casefold() for k in ('user_id','username','name')):continue
            record['deposit_count']=len(pending_by_uid[uid]); record['pending_count']=sum(r.get('status')=='pending' for _,r in pending_by_uid[uid]);out.append(record)
        out.sort(key=lambda r:(r['pending_count']>0,r['balance_egp'] or 0,r['user_id']),reverse=True)
    else:
        out=[]
        for uid, reqs in pending_by_uid.items():
            for rid,r in reqs:
                c=info(uid,r.get('username','')); amount=money(r.get('amount_egp',r.get('amount')));status=text(r.get('status') or 'unknown',40)
                ref=text(r.get('ref') or r.get('receiving_ref'),100)
                ids={v for v in (rid,ref,text(r.get('receiving_ref'),100),text(r.get('tx_id'),100)) if v}
                if q and not any(q in str(v or '').casefold() for v in [uid,c['username'],c['name'],ref,r.get('sender_name'),r.get('sending_reference'),r.get('phone'),rid]):continue
                txs=[t for t in tx_by_uid[uid] if str(t.get('status')).lower()=='completed' and money(t.get('amount'))==amount and any(str(t.get(k) or '') in ids for k in ('id','tx_id','req_id'))]
                mark=next((processed.get(k) for k in (ref,rid) if isinstance(processed.get(k),dict)),{})
                mark_ok=str(mark.get('uid',''))==uid and money(mark.get('amount'))==amount
                actual_ref=text(mark.get('ref') or ref,100)
                credits=[l for l in ledger_by_uid[uid] if l.get('operation_type')=='auto_recharge_verified' and money(l.get('amount'))==amount and re.search(r'(?<!\S)ref='+re.escape(actual_ref)+r'(?!\S)',str(l.get('reason') or '')) and re.search(r'(?<!\S)req='+re.escape(rid)+r'(?!\S)',str(l.get('reason') or ''))] if actual_ref else []
                if len(txs)>1 or len(credits)>1:
                    financial='conflict_review'
                elif mark_ok and mark.get('source') in ('SmartCashGatewayVerifiedSMS','SmartCashGatewayVerifiedNotification') and mark.get('status')=='committed' and len(txs)==len(credits)==1:
                    financial='credited_auto'
                elif len(txs)==1 and mark_ok and mark.get('source') in ('DashboardApprove','AdminClaim','AdminEditApproveReceipt','AdminApproveReceipt','TelegramApproved','AdminManualReconciled'):
                    financial='recorded_manual'
                elif len(txs)==1 or mark_ok or status in ('approved','completed','completed_ai'):
                    # Legacy or inconsistent records are never described as verified credit.
                    financial='recorded_review'
                elif status=='pending' and possible_unlinked_credit(tx_by_uid[uid],ledger_by_uid[uid],amount,ts(r.get('time'))):financial='possible_credit_review'
                elif status=='pending':financial='pending'
                elif status in ('rejected','cancelled','expired') or status.startswith('superseded'):financial='closed_unconfirmed'
                else:financial='review'
                c.update(req_id=rid,amount_egp=amount,request_status=status,financial_status=financial,receiving_reference='' if mark.get('source')=='SmartCashGatewayVerifiedNotification' else (actual_ref if financial=='credited_auto' else text(r.get('receiving_ref') or ref,100)),
                         sender_name=text(r.get('sender_name') or r.get('sender_name_claim')),sender_phone=text(r.get('sender_phone_claim') or r.get('phone'),100),method=text(r.get('method'),80),date_cairo=date(r.get('time')),created=ts(r.get('time')),
                         review_available=status=='pending' and financial=='pending')
                out.append(c)
        out.sort(key=lambda r:r['created'],reverse=True)
    start=(page-1)*limit
    return {'ok':True,'view':view,'page':page,'limit':limit,'total':len(out),'has_more':start+limit<len(out),'rows':out[start:start+limit],'server_time_cairo':date(now),'server_time_epoch':ts(now)}
