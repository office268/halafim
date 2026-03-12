"""
db/families.py
--------------
CRUD operations for product_families.
"""

from __future__ import annotations
from db.client import get_client


# ---------------------------------------------------------------------------
# Read
# ---------------------------------------------------------------------------

def list_families() -> list[dict]:
    """מחזיר את כל המשפחות מטבלת product_families."""
    result = (
        get_client()
        .table("product_families")
        .select("id, family_name, total_stock_quantity, weighted_purchase_price_ils, sale_price_ils, created_at, updated_at")
        .order("family_name")
        .execute()
    )
    return result.data


def get_family_by_id(family_id: str) -> dict | None:
    """מחזיר משפחה לפי ID, או None אם לא נמצאה."""
    result = (
        get_client()
        .table("product_families")
        .select("*")
        .eq("id", family_id)
        .maybe_single()
        .execute()
    )
    return result.data


def get_family_items(family_id: str) -> list[dict]:
    """
    מחזיר את כל פריטי המקור ששייכים למשפחה.
    מחזיר רשימה ריקה אם המשפחה לא קיימת או שאין לה פריטים.
    """
    if not get_family_by_id(family_id):
        raise ValueError(f"Family '{family_id}' not found.")

    result = (
        get_client()
        .table("item_family_links")
        .select("source_item_id, source_items(id, item_key, item_name, stock_quantity, purchase_price_ils, sale_price_ils)")
        .eq("family_id", family_id)
        .execute()
    )

    return [row["source_items"] for row in result.data if row.get("source_items")]


# ---------------------------------------------------------------------------
# Write
# ---------------------------------------------------------------------------

def create_family(family_name: str) -> dict:
    """
    יוצר משפחה חדשה.
    זורק ValueError אם השם כבר קיים.
    """
    family_name = family_name.strip()
    if not family_name:
        raise ValueError("family_name cannot be empty.")

    try:
        result = (
            get_client()
            .table("product_families")
            .insert({"family_name": family_name})
            .execute()
        )
    except Exception as e:
        if "unique" in str(e).lower() or "duplicate" in str(e).lower():
            raise ValueError(f"Family '{family_name}' already exists.") from e
        raise

    return result.data[0]
