"""Read-only payment timeout pilot. No Sapo mutation or customer messages."""
from datetime import datetime, timezone
from collections import Counter
import re

TIMEOUT_SECONDS = 300
GRACE_SECONDS = 60

def simulate(*, age, payment, provider, shipped=False, web=True, qr=True):
    """Illustrative decision only. Provider must independently confirm expiration."""
    if not web or not qr or shipped:
        return "excluded"
    if payment != "pending":
        return "protected"
    if age < TIMEOUT_SECONDS:
        return "waiting"
    if age < TIMEOUT_SECONDS + GRACE_SECONDS:
        return "reconciling"
    if provider == "expired_confirmed_no_payment":
        return "would_cancel"
    return "manual_review"

def probe(client, api):
    # Only request metadata needed for eligibility; never return individual orders,
    # buyer details, identifiers, payment references or amounts to the MCP caller.
    result = {"mode": "read_only", "auto_cancel": False,
              "countdown_live": False, "order_api": "not_checked",
              "transaction_api": "not_checked", "provider_expiry": "unverified"}
    # Count and single-row probe distinguish unsupported fields from access.
    # Never persist or export raw API bodies; discard all unrelated fields.
    for key, path, params, expected in (
        ("order_count_api", "orders/count.json", None, "count"),
        ("order_minimal_api", "orders.json", {"limit": 1}, "orders"),
    ):
        try:
            value = api(client, "GET", path, params=params).get(expected)
            valid = isinstance(value, int) if expected == "count" else isinstance(value, list)
            result[key] = "ok" if valid else "unexpected_response"
        except Exception as exc:
            match = re.search(r"HTTP (\d{3})", str(exc))
            result[key] = "HTTP " + match.group(1) if match else "unavailable"
    try:
        raw = api(client, "GET", "orders.json", params={"limit": 10}).get("orders")
        allowed_keys = {"id","source_name","gateway","financial_status","fulfillment_status","created_on","cancelled_on","closed_on"}
        rows = [{k:v for k,v in row.items() if k in allowed_keys} if isinstance(row,dict) else None for row in raw] if isinstance(raw,list) else None
        del raw
        if not isinstance(rows, list) or any(not isinstance(x, dict) for x in rows):
            result["order_api"] = "unexpected_response"
            return result
        result["order_api"] = "ok"
        result["sample_count"] = len(rows)
        web = [r for r in rows if r.get("source_name") == "web"]
        result["web_count"] = len(web)
        pending = [r for r in web if r.get("financial_status") == "pending"
                   and "cancelled_on" in r and r["cancelled_on"] is None
                   and "closed_on" in r and r["closed_on"] is None
                   and "fulfillment_status" in r and r["fulfillment_status"] in (None, "unfulfilled")]
        result["open_pending_web_count"] = len(pending)
        result["gateway_present_count"] = sum(bool(r.get("gateway")) for r in web)
        now = datetime.now(timezone.utc)
        overdue = 0
        for r in pending:
            try:
                created = datetime.fromisoformat(r["created_on"].replace("Z", "+00:00"))
                if created.tzinfo is not None and (now-created).total_seconds() >= TIMEOUT_SECONDS:
                    overdue += 1
            except (ValueError, TypeError, AttributeError, KeyError):
                pass
        result["pending_over_5m_count"] = overdue # Not eligible to cancel, only observation.
        sample = next((r for r in pending + web
                       if isinstance(r.get("id"), int) and r["id"] > 0), None)
        if sample is not None:
            try:
                tx = api(client, "GET", f'orders/{sample["id"]}/transactions.json',
                         params={"fields": "kind,status"}).get("transactions")
                if not isinstance(tx,list) or any(not isinstance(t,dict) for t in tx):
                    result["transaction_api"] = "unexpected_response"
                else:
                    result["transaction_api"] = "ok"
                    allowed = {"pending", "failure", "success", "error"}
                    result["transaction_status_counts"] = dict(Counter(
                        t.get("status") if isinstance(t.get("status"),str) and t["status"] in allowed else "unknown"
                        for t in tx))
            except Exception as exc:
                match = re.search(r"HTTP (\d{3})", str(exc))
                result["transaction_api"] = "HTTP " + match.group(1) if match else "unavailable"
        else:
            result["transaction_api"] = "no_web_sample"
    except Exception as exc:
        match = re.search(r"HTTP (\d{3})", str(exc))
        result["order_api"] = "HTTP " + match.group(1) if match else "unavailable"
    return result
