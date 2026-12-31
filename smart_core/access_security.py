"""Small, dependency-free access controls for the storefront/admin API."""
from collections import OrderedDict, deque
from ipaddress import ip_address, ip_network
from threading import Lock
import time

class SlidingRateLimit:
    """Bounded per-bucket counters. Never clear live limits when capacity is hit."""
    def __init__(self, capacity=4096, clock=time.monotonic):
        self.capacity = capacity
        self.clock = clock
        self.entries = OrderedDict()
        self.lock = Lock()

    def allow(self, key, limit, window=60):
        now = self.clock()
        with self.lock:
            if key not in self.entries and len(self.entries) >= self.capacity:
                for old, (hits, expiry) in list(self.entries.items()):
                    if expiry <= now:
                        del self.entries[old]
                if len(self.entries) >= self.capacity:
                    return False
            hits, _ = self.entries.get(key, (deque(), now))
            while hits and hits[0] <= now - window:
                hits.popleft()
            if len(hits) >= limit:
                return False
            hits.append(now)
            self.entries[key] = (hits, now + window)
            return True

def client_ip(peer, cf_connecting_ip, trusted_proxy_cidrs):
    """Use the Cloudflare-provided client address only from configured trusted peers.

    Normalize invalid/untrusted headers to the transport peer. Never trust XFF.
    """
    try:
        addr = ip_address(peer)
    except (ValueError, TypeError):
        return 'unknown'
    for entry in str(trusted_proxy_cidrs or '').split(','):
        try:
            trusted = ip_network(entry.strip(), strict=False)
        except ValueError:
            continue
        if addr in trusted:
            try:
                return str(ip_address(str(cf_connecting_ip or '').strip()))
            except ValueError:
                break
    return str(addr)

# Only narrow operational routes are available to delegated staff. Unknown
# roles and routes are denied, even if a new endpoint is later added.
_SERVICE = {'service-price','prices/bulk','offer','service-override','service-override/reset',
            'custom-service','custom-service/delete','external-services/import','external-services/delete',
            'coupon','coupon/delete','discounts/apply'}
_SUPPORT = {'customer/lookup','ticket-reply','customer/note'}
_FINANCE = {'payments-ledger','user-balance','user/balance','deposit','real-payments/overview',
            'cash-gateway/ledger','verify-sms','reseller-discount'}
_READ_ONLY = {'state','bot-presence'}
_OP_ADMIN = _SERVICE | _SUPPORT | _FINANCE | {'monitoring/ping','customer/ban','provider/sync-prices','provider/sync-balance',
    'provider/dismiss-alert','reviews/delete','order-status','subscriptions/remind','abandoned-cart/remind'}

def staff_route_allowed(role, path, method):
    if role == 'super_admin':
        return True
    if role not in {'admin','finance','support','services','readonly'}:
        return False
    prefix = '/admin/api/'
    if not path.startswith(prefix):
        return False
    route = path[len(prefix):].strip('/')
    method = method.upper()
    read = method in {'GET','HEAD'}
    if route in _READ_ONLY:
        return read
    if role == 'readonly':
        return False
    if route.startswith('customer/') and route.count('/') == 1 and read:
        return role in {'admin','support','finance'}
    allowed = {'admin':_OP_ADMIN,'services':_SERVICE,'support':_SUPPORT,'finance':_FINANCE}[role]
    return route in allowed

def staff_state(payload, role):
    """Build least-privilege state without altering authoritative stored records."""
    if role == 'super_admin':
        return payload
    common = {'last_sync_at','admin_role'}
    # Owners/admin staff need general operational views; narrower staff don't
    # receive other departments' detailed records via the monolithic state API.
    operational = {'services','popular_services','custom_services','service_overrides','bot_categories',
                   'coupons','product_reviews','bundles','discounts_summary'}
    support = {'users','orders','tickets','subscriptions'}
    finance = {'users','orders','pending_deposits','wallet_transactions','wallet_ledger',
               'payments_ledger','reseller_report','vx_metrics'}
    reports = {'analytics','geo_analytics','geo_purchases','geo_governorates','vx_metrics'}
    allowed = {'admin':common|operational|support|finance|reports|{'bot_health'},
               'support':common|support, 'services':common|operational,
               'finance':common|finance|{'bot_health'}, 'readonly':common}[role]
    result = {k:v for k,v in payload.items() if k in allowed}
    # The shell can still render basic counters without financial/provider
    # credentials or sensitive details.
    stats = payload.get('stats') or {}
    result['stats'] = {k:stats[k] for k in ('users_count','orders_count','orders_total_count','orders_completed') if k in stats}
    if role in {'admin','finance'}:
        result['stats'].update({k:stats[k] for k in ('revenue_today','revenue_total','pending_deposits','orders_awaiting_payment','orders_processing','total_user_balance') if k in stats})
    result['settings'] = {k:v for k,v in (payload.get('settings') or {}).items() if k in {'store_name','bot_name','dash_theme','dash_shape'}}
    result.update({'services':result.get('services',[]),'users':result.get('users',[]),'orders':result.get('orders',[]),
                   'pending_deposits':result.get('pending_deposits',[])})
    return result


def private_telegram_actor(call):
    """Return the authenticated private-chat actor, never a group/chat ID."""
    message = getattr(call, 'message', None)
    chat = getattr(message, 'chat', None)
    actor = getattr(getattr(call, 'from_user', None), 'id', None)
    chat_id = getattr(chat, 'id', None)
    if getattr(chat, 'type', None) != 'private' or actor is None or chat_id is None:
        return None
    if str(actor) != str(chat_id) or not str(actor).isascii() or not str(actor).isdigit():
        return None
    return str(actor)


def consume_wallet_confirmation(records, lock, order_id, action, actor, now, ttl=900):
    """Consume a fresh confirmation exactly once, only for its actual owner."""
    if action not in {'ok', 'no'} or not actor or not order_id:
        return None
    with lock:
        record = records.get(order_id)
        if not isinstance(record, dict) or str(record.get('telegram_id')) != actor:
            return None
        try:
            age = now - float(record.get('created_at'))
        except (ValueError, TypeError, OverflowError):
            return None
        if not 0 <= age <= ttl:
            return None
        return records.pop(order_id, None)


def finite_cent_amount(value, *, allow_negative=False, allow_zero=False):
    """Validate monetary inputs without silently rounding an invalid amount."""
    import math
    if isinstance(value, bool):
        return None
    try:
        amount = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(amount):
        return None
    rounded = round(amount, 2)
    # Tolerance only for binary-floating-point representation noise.
    if abs(amount - rounded) > 1e-8 or (not allow_negative and rounded < 0):
        return None
    if rounded == 0 and not allow_zero:
        return None
    return rounded


def safe_activity_label(value):
    """Historical/free-form analytics labels are never exposed as message text."""
    value = str(value or '')
    allowed = {'visit', 'button', 'command', 'text_message', 'photo', 'message', '/start', 'start'}
    if value in allowed:
        return value
    return "button" if value.startswith('cb:') else "text_message"
