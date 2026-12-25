"""Verified payer plus independent, scoped bank SMS and signed InstaPay observations."""
import hashlib,re
from decimal import Decimal,InvalidOperation

def ipa_key(ipa):
    s=str(ipa or "").strip().lower()
    return "verified_ip_payer_"+hashlib.sha256(s.encode()).hexdigest() if re.fullmatch(r"[a-z0-9._-]{3,64}@instapay",s) else ""

def piastres(value):
    try:
        n=Decimal(str(value))*100
        return int(n) if n.is_finite() and n==int(n) else -1
    except (ValueError,TypeError,InvalidOperation,OverflowError):return -1

def registered_payer(ipa,pending,processed):
    marker=processed.get(ipa_key(ipa))
    if not isinstance(marker,dict) or marker.get("source")!="AdminVerifiedInstaPayPayer" or str(marker.get("ipa","")).lower()!=str(ipa).lower():return None
    rid=marker.get("req_id");req=pending.get(rid);proof=processed.get(str(marker.get("ref") or ""))
    if not isinstance(req,dict) or req.get("status")!="approved" or not req.get("manual_reconciled") or str(req.get("user_id"))!=str(marker.get("uid")) or str(req.get("sender_name","")).lower()!=str(ipa).lower():return None
    if not isinstance(proof,dict) or proof.get("source")!="AdminManualReconciled" or str(proof.get("uid"))!=str(marker.get("uid")) or proof.get("req_id")!=rid or req.get("ref")!=marker.get("ref"):return None
    return marker

def still_authorized(c,pending,processed,now,policy):
    try:
        if not policy.get("enabled") or c.get("provider")!="instapay" or c.get("source")!="sms" or c.get("device_source_allowed") is not True:return False
        if c.get("account")!=policy["account"] or c.get("device")!=policy["device"] or c.get("sim")!=policy["sim"] or str(c.get("origin")).upper()!="QNB EGYPT":return False
        if c.get("bank_sender") not in ("qnb-"+policy["suffix"],"qnbegypt-"+policy["suffix"]):return False
        if not re.fullmatch(r"[0-9a-f]{8}",str(c.get("ref",""))) or not c.get("event_id") or not c.get("observation_id"):return False
        event=int(c["occurred"]);received=int(c["received"]);ot=int(c["observation_occurred"]);rr=int(c["observation_received"]);cut=int(policy["cutover"])
        if min(event,ot,received,rr)<cut or min(event,ot)<now-900 or max(event,ot,received,rr)>now or abs(event-ot)>120 or now-max(received,rr,event,ot)<120:return False
        if abs(received-event)>120 or abs(rr-ot)>120:return False
        payer=registered_payer(c.get("direct_ipa"),pending,processed)
        if not payer or int(payer.get("verified_at") or 0)>=min(event,ot):return False
        rid=str(c["external_id"]);uid=str(payer["uid"]);req=pending.get(rid)
        if not isinstance(req,dict) or req.get("status")!="pending" or str(req.get("user_id"))!=uid or req.get("receipt_processing") or req.get("receipt_review_required"):return False
        if "instapay" not in str(req.get("method","")).lower() or req.get("wallet_intent_id"):return False
        start=int(req.get("direct_checkout_at") or 0)
        if not (cut<=start<=event and event-start<=900):return False
        if piastres(req.get("amount_egp",req.get("amount")))!=c["amount"] or c["amount"]<500:return False
        claim=str(req.get("sender_name") or "").strip().lower()
        if claim and "@" in claim and claim!=str(c["direct_ipa"]):return False
        if not (claim or req.get("file_unique_id") or req.get("photo_id")):return False
        for k,v in pending.items():
            if k==rid or not isinstance(v,dict) or v.get("status")!="pending":continue
            if str(v.get("sender_name") or "").lower()==c["direct_ipa"]:return False
            if str(v.get("user_id"))==uid and "instapay" in str(v.get("method","")).lower() and piastres(v.get("amount_egp",v.get("amount")))==c["amount"]:return False
        for k in (c["ref"],"scg_ref_instapay_"+c["ref"].upper(),"scg_ipobs_"+c["observation_id"],rid):
            m=processed.get(k)
            if m is not None and not (isinstance(m,dict) and m.get("status")=="reserved" and m.get("req_id")==rid and str(m.get("uid"))==uid and m.get("ref")==c["ref"] and m.get("direct_observation_id")==c["observation_id"]):return False
        return True
    except (KeyError,TypeError,ValueError,OverflowError):return False

def candidates(transfers,observations,pending,processed,now,policy):
    if not policy.get("enabled"):return []
    out=[]
    for o in observations:
        if not isinstance(o,dict) or o.get("kind")!="notification_observation" or o.get("matching_status")!="unique_pair_review_only" or o.get("sender_type")!="ipa" or o.get("provider")!="instapay" or o.get("account")!=policy.get("account") or o.get("device")!=policy.get("device"):continue
        ipa=str(o.get("sender") or "").strip().lower()
        payer=registered_payer(ipa,pending,processed)
        if not payer:continue
        ref=str(o.get("possible_receiving_ref") or "").lower()
        events=[e for e in transfers if isinstance(e,dict) and str(e.get("ref") or "").lower()==ref and e.get("provider")=="instapay" and e.get("source")=="sms" and e.get("account")==o.get("account") and e.get("device")==o.get("device") and e.get("amount")==o.get("amount")]
        if len(events)!=1:continue
        e=events[0]
        if e.get("device_source_allowed") not in (1,True) or not ref:continue
        if sum(isinstance(v,dict) and str(v.get("possible_receiving_ref") or "").lower()==ref and v.get("account")==o.get("account") for v in observations)!=1:continue
        for rid,req in pending.items():
            if not isinstance(req,dict) or str(req.get("user_id"))!=str(payer.get("uid")):continue
            c={**e,"ref":ref,"event_id":str(e.get("id") or ""),"bank_sender":e.get("sender"),"sender":ipa,"direct_ipa":ipa,
               "direct_instapay_verified_pair":True,"observation_id":str(o.get("id") or ""),"observation_occurred":o.get("occurred"),
               "observation_received":o.get("received"),"external_id":rid,"device_source_allowed":True}
            if still_authorized(c,pending,processed,now,policy):out.append(c)
    # Reject competing complete pairs for one checkout, bank ref or app observation.
    return [c for c in out if all(sum(o[k]==c[k] for o in out)==1 for k in ("external_id","ref","observation_id"))]

def routed_snapshot(c,pending):
    rid=c["external_id"];req=dict(pending[rid])
    req.update({"receiving_provider":"instapay","receiving_account":c["account"],"phone":c["direct_ipa"],"sender":c["direct_ipa"],"sender_name":c["direct_ipa"],"ref":c["ref"],"time":req["direct_checkout_at"]})
    return {rid:req}
