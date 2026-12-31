# app/services/invoice_cache.py

from ..utils.cache import (
    cache_delete,
    cache_delete_pattern,
    cache_get_json,
    cache_set_json,
)

INVOICE_DETAIL_CACHE_TTL = 300  # 5 min: facturas cambian con devoluciones o estados
INVOICE_LIST_CACHE_TTL = 120    # 2 min: listados sensibles a nuevas compras

def invoice_detail_cache_key(invoice_number: str) -> str:
    normalized = (invoice_number or "").strip().upper()
    return f"invoice:number:{normalized}"


def invoice_id_cache_key(invoice_id: int) -> str:
    return f"invoice:id:{invoice_id}"


def invoice_list_cache_key(scope: str, target_user_id: int | None = None) -> str:
    if scope == "admin":
        user_part = "all" if target_user_id is None else f"user:{target_user_id}"
        return f"invoices:list:admin:{user_part}"
    return f"invoices:list:user:{target_user_id}"


def get_cached_invoice_by_number(invoice_number: str) -> dict | None:
    return cache_get_json(invoice_detail_cache_key(invoice_number))


def set_cached_invoice_by_number(
    invoice_number: str,
    payload: dict,
    invoice_id: int | None = None,
) -> None:
    cache_set_json(
        invoice_detail_cache_key(invoice_number),
        payload,
        ttl=INVOICE_DETAIL_CACHE_TTL,
    )
    if invoice_id is not None:
        cache_set_json(
            invoice_id_cache_key(invoice_id),
            payload,
            ttl=INVOICE_DETAIL_CACHE_TTL,
        )


def get_cached_invoices_list(scope: str, target_user_id: int | None = None) -> list[dict] | None:
    return cache_get_json(invoice_list_cache_key(scope, target_user_id))


def set_cached_invoices_list(
    payload: list[dict],
    scope: str,
    target_user_id: int | None = None,
) -> None:
    cache_set_json(
        invoice_list_cache_key(scope, target_user_id),
        payload,
        ttl=INVOICE_LIST_CACHE_TTL,
    )


def invalidate_invoice_caches(
    invoice_id: int | None = None,
    invoice_number: str | None = None,
    user_id: int | None = None,
) -> None:
    
    if invoice_number:
        cache_delete(invoice_detail_cache_key(invoice_number))
    if invoice_id is not None:
        cache_delete(invoice_id_cache_key(invoice_id))

    cache_delete_pattern("invoices:list:admin:*")
    if user_id is not None:
        cache_delete(invoice_list_cache_key("user", user_id))
        cache_delete_pattern(f"invoices:list:admin:user:{user_id}")
    else:
        cache_delete_pattern("invoices:list:user:*")