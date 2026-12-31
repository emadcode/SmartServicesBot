"""Read-only Binance Pay readiness; never logs keys, amounts, payer names or IDs."""
import hashlib
import hmac
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def signed_get(api_key, api_secret, path, params):
    if path not in ("/sapi/v1/account/apiRestrictions", "/sapi/v1/pay/transactions"):
        raise ValueError("unsupported_read_only_endpoint")
    query = urllib.parse.urlencode({**params, "timestamp": int(time.time()*1000), "recvWindow": 5000})
    signature = hmac.new(api_secret.encode(), query.encode(), hashlib.sha256).hexdigest()
    req = urllib.request.Request("https://api.binance.com"+path+"?"+query+"&signature="+signature,
                                 headers={"X-MBX-APIKEY": api_key}, method="GET")
    with urllib.request.build_opener(NoRedirect).open(req, timeout=12) as response:
        return json.loads(response.read(2*1024*1024))


def check(api_key, secret, recipient_id, get=signed_get):
    if not api_key and not secret:
        return "missing_read_only_credentials"
    if not api_key:
        return "missing_api_key"
    if not secret:
        return "missing_api_secret"
    if not recipient_id.isascii() or not recipient_id.isdigit():
        return "invalid_configured_recipient"
    try:
        permissions = get(api_key, secret, "/sapi/v1/account/apiRestrictions", {})
        if (not isinstance(permissions, dict) or permissions.get("enableReading") is not True
                or any(value is True for key, value in permissions.items()
                       if (key.startswith("enable") or key.startswith("permits"))
                       and key not in ("enableReading", "enableFixReadOnly"))):
            return "unsafe_or_unverified_key_permissions"
        now = int(time.time()*1000)
        data = get(api_key, secret, "/sapi/v1/pay/transactions",
                   {"startTime":now-7*86400*1000,"endTime":now,"limit":10})
        if not isinstance(data,dict) or data.get("success") is not True or str(data.get("code"))!="000000" or not isinstance(data.get("data"),list):
            return "pay_history_not_verified"
        from decimal import Decimal, InvalidOperation
        for row in data["data"]:
            if not isinstance(row,dict) or row.get("orderType")!="C2C":
                continue
            receiver=row.get("receiverInfo")
            payer=row.get("payerInfo")
            if (not isinstance(receiver,dict) or str(receiver.get("binanceId"))!=recipient_id
                    or not isinstance(payer,dict) or not str(payer.get("name") or "").strip()
                    or not str(row.get("transactionId") or "").strip()
                    or not isinstance(row.get("transactionTime"),int)
                    or not now-7*86400*1000<=row["transactionTime"]<=now):
                continue
            try:
                amount=Decimal(str(row.get("amount")))
            except (InvalidOperation,ValueError):
                continue
            if amount.is_finite() and amount>0 and row.get("currency")=="USDT":
                return "read_only_history_and_recipient_observed"
        return "read_only_history_available_recipient_not_yet_observed"
    except urllib.error.HTTPError as exc:
        return "api_unavailable_http_"+str(exc.code)
    except (OSError,ValueError,TypeError):
        return "api_unavailable"


if __name__ == "__main__":
    result = check(os.getenv("BINANCE_API_KEY",""),os.getenv("BINANCE_API_SECRET",""),
                   os.getenv("BINANCE_EXPECTED_RECIPIENT","").strip())
    print("Binance readiness:",result)
    # This probe never authorizes production credit, even for a successful result.
