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


def normalize_ipa(value):
    value = str(value or "").strip().lower()
    return value if ipa_key(value) else ""

def request_addresses(req):
    return {normalize_ipa(req.get(k)) for k in ("sender_name","direct_ipa_claim","phone","sender_phone_claim")} - {""}

def declared_checkout(req, ipa, policy):
    """A pre-transfer declaration binds a Telegram request, not ownership of a bank account."""
    return (isinstance(req, dict) and req.get("direct_ipa_checkout") is True
            and req.get("status") == "pending" and normalize_ipa(req.get("sender_name")) == ipa
            and normalize_ipa(req.get("direct_ipa_claim")) == ipa
            and req.get("receiving_provider") == "instapay"
            and req.get("receiving_account") == policy.get("account")
            and bool(req.get("user_id")))

def candidate_payer(ipa, pending, processed, policy, rid, event):
    payer = registered_payer(ipa, pending, processed)
    if payer:
        return payer
    # Optional risk-based first-payment policy: never override an existing identity,
    # and never infer a prior declaration from a receipt or a historical checkout.
    if not policy.get("first_checkout_enabled") or not normalize_ipa(ipa) or ipa_key(ipa) in processed:
        return None
    req = pending.get(rid)
    if not declared_checkout(req, ipa, policy):
        return None
    try:
        cut = int(policy["first_checkout_cutover"])
        start = int(req["direct_checkout_at"])
        if not cut <= start < event <= int(req["expires"]) or event - start > 900 or int(req["expires"]) != start + 900 or int(req["time"]) != start:
            return None
        if any(isinstance(v, dict) and k != rid and v.get("status") == "pending"
               and ipa in request_addresses(v)
               for k, v in pending.items()):
            return None
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    return {"uid": str(req["user_id"]), "declared_only": True}

DELAYED_PAIR_RECHECK_SECONDS = 24 * 60 * 60

def delayed_pair_window(req, ipa, account, event, now):
    """Only new, explicitly persisted pre-transfer checkouts may recover a late bank pair.

    The payment window is unchanged (15 minutes). The extra time is for delivery
    and rechecking evidence, NOT for making a later payment or claiming an old one.
    """
    try:
        if (not isinstance(req, dict) or req.get("delayed_pair_recheck") is not True
                or req.get("direct_ipa_checkout") is not True or req.get("status") != "pending"
                or req.get("receipt_processing") or req.get("receipt_review_required")
                or not normalize_ipa(ipa) or normalize_ipa(req.get("direct_ipa_claim")) != normalize_ipa(ipa)
                or normalize_ipa(req.get("sender_name")) != normalize_ipa(ipa)
                or req.get("receiving_provider") != "instapay" or req.get("receiving_account") != account
                or str(req.get("currency") or "").upper() != "EGP"
                or not (500 <= piastres(req.get("amount_egp", req.get("amount"))) <= 50000)):
            return False
        start, expires, event, now = int(req["direct_checkout_at"]), int(req["expires"]), int(event), int(now)
        return (int(req["time"]) == start and 0 < start < event <= expires == start + 900
                and event <= now <= event + DELAYED_PAIR_RECHECK_SECONDS)
    except (KeyError, TypeError, ValueError, OverflowError):
        return False


def has_eligible_checkout(pending, processed, policy, now, *, include_delayed=True):
    for rid, req in pending.items():
        if not isinstance(req, dict) or req.get("status") != "pending":
            continue
        ipa = normalize_ipa(req.get("direct_ipa_claim"))
        if ipa and candidate_payer(ipa, pending, processed, policy, rid, now):
            return True
        if not include_delayed:
            continue
        # Poll for a late paired event without pretending the checkout is still
        # accepting new payments. The eventual event timestamp is checked again.
        try:
            latest_possible_event = min(now, int(req["expires"]))
            if (ipa and delayed_pair_window(req, ipa, policy.get("account"), latest_possible_event, now)
                    and candidate_payer(ipa, pending, processed, policy, rid, latest_possible_event)):
                return True
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
    return False

def still_authorized(c,pending,processed,now,policy):
    try:
        if not policy.get("enabled") or c.get("provider")!="instapay" or c.get("source")!="sms" or c.get("device_source_allowed") is not True:return False
        if c.get("account")!=policy["account"] or c.get("device")!=policy["device"] or c.get("sim")!=policy["sim"] or str(c.get("origin")).upper()!="QNB EGYPT":return False
        if c.get("bank_sender") not in ("qnb-"+policy["suffix"],"qnbegypt-"+policy["suffix"]):return False
        if not re.fullmatch(r"[0-9a-f]{8}",str(c.get("ref",""))) or not c.get("event_id") or not c.get("observation_id"):return False
        event=int(c["occurred"]);received=int(c["received"]);ot=int(c["observation_occurred"]);rr=int(c["observation_received"]);cut=int(policy["cutover"])
        if min(event,ot,received,rr)<cut or max(event,ot,received,rr)>now or abs(event-ot)>120 or now-max(received,rr,event,ot)<120:return False
        late = min(event,ot)<now-900 or abs(received-event)>120 or abs(rr-ot)>120
        if late:
            req = pending.get(str(c["external_id"]))
            if (not delayed_pair_window(req, c.get("direct_ipa"), c.get("account"), min(event,ot), now)
                    or not delayed_pair_window(req, c.get("direct_ipa"), c.get("account"), max(event,ot), now)
                    or not event <= received <= now or not ot <= rr <= now):
                return False
        payer=candidate_payer(c.get("direct_ipa"),pending,processed,policy,str(c["external_id"]),min(event,ot))
        if not payer or (not payer.get("declared_only") and int(payer.get("verified_at") or 0)>=min(event,ot)):return False
        rid=str(c["external_id"]);uid=str(payer["uid"]);req=pending.get(rid)
        if not isinstance(req,dict) or req.get("status")!="pending" or str(req.get("user_id"))!=uid or req.get("receipt_processing") or req.get("receipt_review_required"):return False
        if "instapay" not in str(req.get("method","")).lower() or req.get("wallet_intent_id"):return False
        start=int(req.get("direct_checkout_at") or 0)
        if not (cut<=start<=event and event-start<=900):return False
        if piastres(req.get("amount_egp",req.get("amount")))!=c["amount"] or c["amount"]<500 or (payer.get("declared_only") and c["amount"]>50000):return False
        claim=str(req.get("sender_name") or "").strip().lower()
        if claim and "@" in claim and claim!=str(c["direct_ipa"]):return False
        if not (claim or req.get("file_unique_id") or req.get("photo_id")):return False
        if req.get("direct_ipa_checkout") and not declared_checkout(req,c["direct_ipa"],policy):return False
        for k,v in pending.items():
            if k==rid or not isinstance(v,dict) or v.get("status")!="pending":continue
            if str(v.get("sender_name") or "").lower()==c["direct_ipa"]:return False
            if str(v.get("user_id"))==uid and "instapay" in str(v.get("method","")).lower() and piastres(v.get("amount_egp",v.get("amount")))==c["amount"]:return False
        old_notification=processed.get(notification_amount_alias(c["direct_ipa"],c["amount"]))
        if isinstance(old_notification,dict) and abs(int(old_notification.get("notification_occurred") or 0)-event)<=900:return False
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
        ref=str(o.get("possible_receiving_ref") or "").lower()
        events=[e for e in transfers if isinstance(e,dict) and str(e.get("ref") or "").lower()==ref and e.get("provider")=="instapay" and e.get("source")=="sms" and e.get("account")==o.get("account") and e.get("device")==o.get("device") and e.get("amount")==o.get("amount")]
        if len(events)!=1:continue
        e=events[0]
        if e.get("device_source_allowed") not in (1,True) or not ref:continue
        if sum(isinstance(v,dict) and str(v.get("possible_receiving_ref") or "").lower()==ref and v.get("account")==o.get("account") for v in observations)!=1:continue
        for rid,req in pending.items():
            try:
                payer=candidate_payer(ipa,pending,processed,policy,rid,min(int(e["occurred"]),int(o["occurred"])))
            except (KeyError,TypeError,ValueError,OverflowError):continue
            if not payer or not isinstance(req,dict) or str(req.get("user_id"))!=str(payer.get("uid")):continue
            c={**e,"ref":ref,"event_id":str(e.get("id") or ""),"bank_sender":e.get("sender"),"sender":ipa,"direct_ipa":ipa,
               "direct_instapay_verified_pair":True,"observation_id":str(o.get("id") or ""),"observation_occurred":o.get("occurred"),
               "observation_received":o.get("received"),"external_id":rid,"device_source_allowed":True}
            if still_authorized(c,pending,processed,now,policy):
                # A bounded list cannot establish uniqueness for historical
                # evidence when either result set may be truncated.
                delayed = (min(int(e["occurred"]), int(o["occurred"])) < now - 900
                           or abs(int(e["received"]) - int(e["occurred"])) > 120
                           or abs(int(o["received"]) - int(o["occurred"])) > 120)
                if delayed and (len(transfers) >= 100 or len(observations) >= 100):
                    continue
                out.append(c)
    # Reject competing complete pairs for one checkout, bank ref or app observation.
    return [c for c in out if all(sum(o[k]==c[k] for o in out)==1 for k in ("external_id","ref","observation_id"))]

def routed_snapshot(c,pending):
    rid=c["external_id"];req=dict(pending[rid])
    req.update({"receiving_provider":"instapay","receiving_account":c["account"],"phone":c["direct_ipa"],"sender":c["direct_ipa"],"sender_name":c["direct_ipa"],"ref":c["ref"],"time":req["direct_checkout_at"]})
    return {rid:req}


# A notification-only credit deliberately uses a LOCAL observation ID, never a manufactured bank reference.
# Without the bank reference, repeated equal payments from this payer must remain review-only.
def notification_ref(observation_id):
    return "IPOBS_" + str(observation_id).replace("-", "").upper()

def notification_amount_alias(ipa, amount):
    return "scg_ipobs_amount_" + hashlib.sha256((str(ipa).lower()+"|"+str(amount)).encode()).hexdigest()

def notification_aliases(c):
    return {notification_amount_alias(c["direct_ipa"],c["amount"]), str(c["external_id"])}

def active_notification_source(sources, policy):
    return any(isinstance(s,dict) and s.get("id")==policy.get("notification_source")
        and s.get("enabled") in (True,1) and s.get("provider")=="instapay"
        and s.get("source_type")=="notification" and s.get("receiving_account")==policy.get("account")
        and s.get("package_name")=="com.egyptianbanks.instapay" and re.fullmatch(r"[0-9a-fA-F]{64}",str(s.get("signer_sha256") or ""))
        and s.get("verification_mode")=="monitoring_only" for s in sources)

def notification_authorized(c,pending,processed,now,policy):
    try:
        if not policy.get("enabled") or not policy.get("notification_enabled") or c.get("direct_instapay_notification_only") is not True:
            return False
        if c.get("source")!="notification" or c.get("provider")!="instapay" or c.get("device_source_allowed") is not True or c.get("notification_source_active") is not True:
            return False
        if c.get("account")!=policy.get("account") or c.get("device")!=policy.get("device") or c.get("source_id")!=policy.get("notification_source"):
            return False
        oid=str(c["observation_id"]); ipa=str(c["direct_ipa"]).lower()
        if not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",oid) or c.get("event_id")!=oid or c.get("ref")!=notification_ref(oid) or c.get("sender")!=ipa:
            return False
        if c.get("matching_status")!="unlinked_or_ambiguous_review" or c.get("possible_receiving_ref") or c.get("no_bank_conflict") is not True or c.get("unique_notification") is not True:
            return False
        amount=c["amount"]
        if type(amount) is not int or not 500<=amount<=50000:return False
        event=int(c["occurred"]); received=int(c["received"]); cut=int(policy["notification_cutover"])
        # Short freshness window, no retroactive activation, wait for delayed second notification/SMS.
        if not (cut<=event<=received<=now and received-event<=120 and now-received>=20 and now-event<=300):return False
        payer=candidate_payer(ipa,pending,processed,policy,str(c["external_id"]),event)
        if not payer or (not payer.get("declared_only") and int(payer.get("verified_at") or 0)>=event):return False
        uid=str(payer["uid"]); rid=str(c["external_id"]); req=pending.get(rid)
        if not isinstance(req,dict) or req.get("status")!="pending" or str(req.get("user_id"))!=uid or req.get("receipt_processing") or req.get("receipt_review_required"):return False
        if "instapay" not in str(req.get("method","")).lower() or req.get("wallet_intent_id"):return False
        # A name/photo alone is never enough: match the exact payment address.
        if str(req.get("sender_name") or "").strip().lower()!=ipa:return False
        if req.get("direct_ipa_checkout") and not declared_checkout(req,ipa,policy):return False
        start=int(req.get("direct_checkout_at") or 0)
        if not cut<=start<=event or event-start>900 or piastres(req.get("amount_egp",req.get("amount")))!=amount:return False
        for key,v in pending.items():
            if str(key)==rid or not isinstance(v,dict):continue
            same_uid=str(v.get("user_id"))==uid
            is_direct="instapay" in str(v.get("method","")).lower() and not v.get("wallet_intent_id")
            if v.get("status")=="pending":
                if ipa in request_addresses(v) or (same_uid and is_direct):return False
            # A fresh notification ID after a resend is not proof of a second bank transfer.
            # Previously settled equal payments from this payer need a real bank reference.
            elif (same_uid or ipa in request_addresses(v)) and is_direct and v.get("status") in ("approved","completed","completed_ai") and piastres(v.get("amount_egp",v.get("amount")))==amount:
                return False
        for key in (c["ref"],"scg_ref_instapay_"+c["ref"].upper(),"scg_ipobs_"+oid,*notification_aliases(c)):
            mark=processed.get(key)
            if mark is not None and not (isinstance(mark,dict) and mark.get("status")=="reserved" and mark.get("req_id")==rid and str(mark.get("uid"))==uid and mark.get("ref")==c["ref"] and mark.get("direct_observation_id")==oid):return False
        # If the user already settled this amount via a manual or paired request during this checkout, do not credit.
        return True
    except (KeyError,TypeError,ValueError,OverflowError):return False

def notification_candidates(transfers,observations,pending,processed,now,policy,sources):
    if not policy.get("notification_enabled") or not active_notification_source(sources,policy):return []
    out=[]
    for o in observations:
        if not isinstance(o,dict) or o.get("kind")!="notification_observation" or o.get("sender_type")!="ipa":continue
        if o.get("source_id")!=policy.get("notification_source"):continue
        ipa=str(o.get("sender") or "").strip().lower()
        try:
            event=int(o["occurred"]);amount=o["amount"];oid=str(o["id"])
            # Fail closed when a busy account truncates the relevant evidence window.
            if len(transfers)>=100 and min(int(t.get("occurred") or 0) for t in transfers if isinstance(t,dict))>event-120:continue
            if len(observations)>=100 and min(int(v.get("received") or 0) for v in observations if isinstance(v,dict))>event-300:continue
            # Ambiguous bank events and duplicate app alerts must not become fallback credits.
            bank_conflict=any(isinstance(t,dict) and t.get("provider")=="instapay" and t.get("account")==o.get("account") and t.get("amount")==amount and abs(int(t.get("occurred") or 0)-event)<=120 for t in transfers)
            duplicate=any(isinstance(v,dict) and v.get("id")!=oid and v.get("account")==o.get("account") and str(v.get("sender") or "").lower()==ipa and v.get("amount")==amount for v in observations)
            if bank_conflict or duplicate:continue
            for rid,req in pending.items():
                payer=candidate_payer(ipa,pending,processed,policy,rid,event)
                if not payer or not isinstance(req,dict) or str(req.get("user_id"))!=str(payer.get("uid")):continue
                c={**o,"source":"notification","ref":notification_ref(oid),"event_id":oid,"observation_id":oid,"direct_ipa":ipa,"sender":ipa,"external_id":rid,
                   "direct_instapay_notification_only":True,"device_source_allowed":True,"notification_source_active":True,"no_bank_conflict":True,"unique_notification":True}
                if notification_authorized(c,pending,processed,now,policy):out.append(c)
        except (KeyError,TypeError,ValueError,OverflowError):continue
    return [c for c in out if all(sum(v[k]==c[k] for v in out)==1 for k in ("external_id","ref","observation_id"))]
