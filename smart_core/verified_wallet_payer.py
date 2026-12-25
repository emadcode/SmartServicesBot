"""Owner-confirmed cross-channel wallet payer bindings, never name-only credit."""
import json
import re
from datetime import datetime
from zoneinfo import ZoneInfo
from .auto_recharge import amount_to_piastres, normalize_sender, normalize_arabic_name, supplementary_name_match, receiving_provider_for_request, is_cross_channel_request


def policy(raw, account, receiving_phone):
    try:
        rows = json.loads(raw or '[]')
        if not isinstance(rows, list) or not account:
            return []
        out = []
        for r in rows:
            if not isinstance(r, dict):
                return []
            phone = normalize_sender('vodafone', r.get('phone'))
            if (not re.fullmatch(r'01[0125]\d{8}', phone or '') or phone == normalize_sender('vodafone', receiving_phone)
                    or not str(r.get('uid', '')).isdigit() or not str(r.get('req_id', ''))
                    or not re.fullmatch(r'\d{12}', str(r.get('ref', '')))
                    or len(normalize_arabic_name(r.get('name')).split()) < 2
                    or r.get('account') != account or not r.get('device') or r.get('sim') not in (1, 2)
                    or (r.get('ipa') and not re.fullmatch(r'[a-z0-9._-]{3,64}@instapay', str(r['ipa']).lower()))
                    or int(r.get('verified_at', 0)) <= 0 or int(r.get('initial_amount', 0)) < 500):
                return []
            out.append(dict(r, phone=phone, uid=str(r['uid'])))
        if len({r['phone'] for r in out}) != len(out) or len({r['uid'] for r in out}) != len(out):
            return []
        return out
    except (ValueError, TypeError, KeyError, OverflowError):
        return []


def _amount(req):
    return amount_to_piastres(req.get('amount_egp', req.get('amount')))


def _claim(req):
    return str(req.get('sender_name') or req.get('sender_name_claim') or req.get('phone') or '').strip()


def _claim_matches(req, binding):
    claim = _claim(req).lower()
    if '@' in claim:
        return bool(binding.get('ipa') and claim == str(binding['ipa']).lower())
    return supplementary_name_match(claim, binding['name'])


def _initial_paid(binding, processed):
    mark = processed.get(binding['ref'])
    return (isinstance(mark, dict) and mark.get('source') == 'SmartCashGatewayVerifiedSMS'
            and mark.get('status') == 'committed' and str(mark.get('uid')) == binding['uid']
            and str(mark.get('req_id')) == str(binding['req_id'])
            and amount_to_piastres(mark.get('amount')) == int(binding['initial_amount']))


def _same_reservation(mark, rid, uid, ref):
    return (isinstance(mark, dict) and mark.get('status') == 'reserved'
            and str(mark.get('req_id')) == str(rid) and str(mark.get('uid')) == uid and mark.get('ref') == ref)


def aliases(req, rid, ref):
    return {str(rid), str(ref), 'scg_ref_vodafone_' + str(ref).upper(),
            *[str(req[k]) for k in ('sending_reference', 'img_hash') if req.get(k)],
            *(['fuid_' + str(req['file_unique_id'])] if req.get('file_unique_id') else [])}


def still_authorized(c, pending, processed, now, bindings):
    try:
        ref, rid = str(c['ref']), str(c['external_id'])
        if (c.get('provider') != 'vodafone' or c.get('source') != 'sms' or c.get('device_source_allowed') is not True
                or str(c.get('origin', '')).lower() != 'vf-cash' or not c.get('event_id')
                or not re.fullmatch(r'\d{12}', ref)):
            return False
        matches = [b for b in bindings if b['phone'] == normalize_sender('vodafone', c.get('sender'))
                   and b['account'] == c.get('account') and b['device'] == c.get('device') and b['sim'] == c.get('sim')]
        if len(matches) != 1:
            return False
        b = matches[0]
        if normalize_arabic_name(c.get('sender_name')) != normalize_arabic_name(b['name']):
            return False
        if c.get('sender_phone') and normalize_sender('vodafone', c['sender_phone']) != b['phone']:
            return False
        req = pending.get(rid)
        if (not isinstance(req, dict) or req.get('status') != 'pending' or str(req.get('user_id')) != b['uid']
                or req.get('receipt_processing') or req.get('receipt_review_required') or req.get('wallet_intent_id')
                or receiving_provider_for_request(req) != 'vodafone' or not is_cross_channel_request(req, 'vodafone')
                or str(req.get('currency', 'EGP')).upper() != 'EGP' or _amount(req) != c['amount'] or c['amount'] < 500):
            return False
        if req.get('receiving_account') and req['receiving_account'] != b['account']:
            return False
        if req.get('receiving_ref') and req['receiving_ref'] != ref:
            return False
        claim_phone = str(req.get('sender_phone_claim') or '')
        if re.fullmatch(r'01[0125]\d{8}', normalize_sender('vodafone', claim_phone) or '') and normalize_sender('vodafone', claim_phone) != b['phone']:
            return False
        if not _claim_matches(req, b):
            return False
        event, received, checkout = int(c['occurred']), int(c['received']), int(req.get('direct_checkout_at') or 0)
        verified_at = int(b['verified_at'])
        if not (0 < checkout <= event <= received <= now and event - checkout <= 900 and received - event <= 300):
            return False
        initial = ref == b['ref'] and rid == str(b['req_id']) and c['amount'] == int(b['initial_amount'])
        if initial:
            if not (event <= verified_at <= now and now - event <= 3600):
                return False
        elif not (_initial_paid(b, processed) and verified_at <= checkout and verified_at < event and now-event <= 900):
            return False
        # Competing requests must go to review; never guess which customer paid.
        for k, v in pending.items():
            if str(k) == rid or not isinstance(v, dict) or v.get('status') != 'pending' or _amount(v) != c['amount']:
                continue
            start = int(v.get('direct_checkout_at') or 0)
            if not (0 < start <= event and event-start <= 900):
                continue
            if str(v.get('user_id')) == b['uid'] or _claim_matches(v, b):
                return False
        for key in aliases(req, rid, ref):
            mark = processed.get(key)
            if mark is not None and not _same_reservation(mark, rid, b['uid'], ref):
                return False
        return True
    except (ValueError, TypeError, KeyError, OverflowError):
        return False


def candidates(transfers, pending, processed, now, bindings):
    out = []
    for e in transfers:
        if not isinstance(e, dict) or e.get('device_source_allowed') not in (1, True):
            continue
        for rid, req in pending.items():
            if not isinstance(req, dict):
                continue
            c = dict(e, event_id=str(e.get('id') or ''), external_id=str(rid), device_source_allowed=True, verified_wallet_payer=True)
            if still_authorized(c, pending, processed, now, bindings):
                out.append(c)
    return [c for c in out if all(sum(v[k] == c[k] for v in out) == 1 for k in ('ref', 'event_id', 'external_id'))]


def routed_snapshot(c, pending):
    req = dict(pending[c['external_id']])
    req.update(receiving_provider='vodafone', receiving_account=c['account'], sender_phone_claim=c['sender'], phone=c['sender'], receiving_ref=c['ref'], time=req['direct_checkout_at'])
    return {c['external_id']: req}


def has_unlinked_credit(ledger, uid, amount, occurred, ref, rid):
    # Admin may credit while evidence is being reviewed. Fail closed on that race.
    for v in ledger:
        if not isinstance(v, dict) or str(v.get('customer_id')) != str(uid) or amount_to_piastres(v.get('amount')) != amount:
            continue
        if v.get('operation_type') == 'auto_recharge_verified' and ('ref=' + ref) in str(v.get('reason')) and ('req=' + rid) in str(v.get('reason')):
            continue
        try:
            raw = v.get('timestamp')
            if isinstance(raw, (int, float)):
                ts = float(raw)
            else:
                d = datetime.fromisoformat(str(raw).replace('Z', '+00:00'))
                ts = d.replace(tzinfo=ZoneInfo('Africa/Cairo')).timestamp() if d.tzinfo is None else d.timestamp()
            if ts >= occurred:
                return True
        except (TypeError, ValueError, OverflowError):
            return True
    return False
