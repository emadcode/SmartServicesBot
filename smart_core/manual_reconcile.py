"""Owner-reviewed linkage of an existing manual credit. This module never changes balances."""
import re
from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone

def _piastres(value):
    try:
        d = Decimal(str(value)) * 100
        return int(d) if d.is_finite() and d == int(d) else -1
    except (ValueError, TypeError, InvalidOperation, OverflowError):
        return -1

def _date(value):
    try:return datetime.fromisoformat(str(value)).replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):return None

def plan_reconciliation(pending, transactions, wallet_ledger, processed, transfers, observations,
                        bank_ref, sending_ref, manual_id):
    bank_ref = str(bank_ref).lower()
    if not re.fullmatch(r'[0-9a-f]{8}',bank_ref) or not re.fullmatch(r'[0-9]{12}',str(sending_ref)) or not re.fullmatch(r'adm_[a-f0-9]{8}',str(manual_id)):
        return {"ok":False,"reason":"invalid_reference"}
    matched = [(k,v) for k,v in pending.items() if isinstance(v,dict) and str(v.get("sending_reference") or "")==sending_ref]
    if len(matched)!=1:return {"ok":False,"reason":"ambiguous_request"}
    req_id,req=matched[0];uid=str(req.get("user_id") or "")
    if req.get("manual_credit_tx_id")==manual_id and str(req.get("ref")).lower()==bank_ref and req.get("status")=="approved":
        return {"ok":True,"already_reconciled":True}
    if req.get("status")!="pending" or not uid:return {"ok":False,"reason":"request_not_pending"}
    if any(isinstance(v,dict) and v.get("manual_credit_tx_id")==manual_id for k,v in pending.items() if k!=req_id):
        return {"ok":False,"reason":"manual_credit_already_linked"}
    amount=_piastres(req.get("amount_egp",req.get("amount")));ipa=str(req.get("sender_name") or "").strip().lower()
    if amount<=0 or not re.fullmatch(r'[a-z0-9._-]{3,64}@instapay',ipa):return {"ok":False,"reason":"invalid_request"}
    bank=[v for v in transfers if isinstance(v,dict) and str(v.get("ref","")).lower()==bank_ref and v.get("source")=="sms" and v.get("provider")=="instapay" and str(v.get("origin","")).upper()=="QNB EGYPT" and v.get("amount")==amount and isinstance(v.get("sim"),int) and v.get("device") and v.get("account")]
    if len(bank)!=1:return {"ok":False,"reason":"bank_evidence_unavailable_or_ambiguous"}
    event=bank[0]
    try:
        request_time=float(req.get("time"))
        event_time=int(event.get("occurred"))
    except (ValueError,TypeError,OverflowError):return {"ok":False,"reason":"invalid_time"}
    if abs(request_time-event_time)>900:return {"ok":False,"reason":"request_time_outside_window"}
    obs=[v for v in observations if isinstance(v,dict) and v.get("device")==event.get("device") and v.get("account")==event.get("account") and v.get("provider")=="instapay" and v.get("sender_type")=="ipa" and str(v.get("sender","")).lower()==ipa and v.get("amount")==amount and str(v.get("possible_receiving_ref","")).lower()==bank_ref]
    if len(obs)!=1:return {"ok":False,"reason":"notification_evidence_unavailable_or_ambiguous"}
    try:
        if abs(int(obs[0].get("occurred"))-event_time)>120:return {"ok":False,"reason":"notification_time_outside_window"}
    except (ValueError,TypeError):return {"ok":False,"reason":"invalid_time"}
    tx=[v for v in transactions if isinstance(v,dict) and v.get("id")==manual_id and v.get("status")=="completed" and v.get("type")=="deposit" and v.get("method")=="Admin Telegram Credit" and str(v.get("user_id"))==uid and _piastres(v.get("amount"))==amount]
    if len(tx)!=1:return {"ok":False,"reason":"manual_credit_not_found"}
    tx=tx[0]; dt=_date(tx.get("date"))
    if not dt or dt.timestamp()<max(request_time,event_time) or dt.timestamp()-event_time>86400:return {"ok":False,"reason":"manual_credit_time_outside_window"}
    # Runner transaction date is UTC, wallet ledger may use Cairo's local wall time.
    # Require one existing, completed same-customer balance update at the exact second.
    ledger=[]
    for v in wallet_ledger:
        if not isinstance(v,dict) or str(v.get("customer_id"))!=uid or v.get("status")!="completed" or v.get("operation_type")!="balance_update" or _piastres(v.get("amount"))!=amount:continue
        ld=_date(v.get("timestamp"))
        if ld and any(abs((ld-dt).total_seconds()-offset)<=2 for offset in (0,7200,10800)):ledger.append(v)
    if len(ledger)!=1:return {"ok":False,"reason":"authoritative_ledger_not_unique"}
    aliases={str(req_id),bank_ref,bank_ref.upper(),sending_ref,"scg_ref_instapay_"+bank_ref.upper(),"manual_reconciled_"+manual_id}
    if req.get("file_unique_id"):aliases.add("fuid_"+str(req["file_unique_id"]))
    if req.get("img_hash"):aliases.add(str(req["img_hash"]))
    collisions=[processed[k] for k in aliases if k in processed]
    if collisions and not all(isinstance(v,dict) and v.get("source")=="AdminManualReconciled" and v.get("req_id")==req_id and v.get("manual_credit_tx_id")==manual_id and v.get("ref")==bank_ref and v.get("sending_reference")==sending_ref for v in collisions):
        return {"ok":False,"reason":"reference_already_used"}
    return {"ok":True,"req_id":req_id,"uid":uid,"amount":float(Decimal(amount)/100),"aliases":sorted(aliases),
            "bank_ref":bank_ref,"sending_ref":sending_ref,"manual_id":manual_id,"event_id":str(event.get("id") or "")}
