"""
db/links.py
-----------
CRUD operations for item_family_links.
After every mutation, the family stats are recalculated via sync_families.
"""

from __future__ import annotations
from db.client import get_client
from db.families import get_family_by_id


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_source_item(item_id: str) -> dict | None:
    result = (
        get_client()
        .table("source_items")
        .select("id, item_key, item_name")
        .eq("id", item_id)
        .maybe_single()
        .execute()
    )
    return result.data


def _recalc_family(family_id: str) -> None:
    """
    החישוב מבוצע אוטומטית על-ידי Postgres trigger (trg_sync_family_on_link_change).
    הפונקציה נשמרת לצורך תאימות — אין צורך לקרוא לה ידנית.
    """
    pass


# ---------------------------------------------------------------------------
# Read
# ---------------------------------------------------------------------------

def get_link(source_item_id: str) -> dict | None:
    """מחזיר את הקישור הקיים של פריט, או None."""
    result = (
        get_client()
        .table("item_family_links")
        .select("id, source_item_id, family_id")
        .eq("source_item_id", source_item_id)
        .maybe_single()
        .execute()
    )
    return result.data


# ---------------------------------------------------------------------------
# Write
# ---------------------------------------------------------------------------

def link_item_to_family(source_item_id: str, family_id: str) -> dict:
    """
    משייך פריט מקור למשפחה.

    ולידציות:
    - הפריט חייב להתקיים
    - המשפחה חייבת להתקיים
    - הפריט לא יכול להיות כבר משויך למשפחה אחרת
    """
    client = get_client()

    # ולידציה: פריט קיים
    if not _get_source_item(source_item_id):
        raise ValueError(f"Source item '{source_item_id}' not found.")

    # ולידציה: משפחה קיימת
    if not get_family_by_id(family_id):
        raise ValueError(f"Family '{family_id}' not found.")

    # ולידציה: הפריט לא משויך כבר
    existing = get_link(source_item_id)
    if existing:
        if existing["family_id"] == family_id:
            raise ValueError("Item is already linked to this family.")
        raise ValueError(
            f"Item is already linked to a different family (family_id={existing['family_id']}). "
            "Unlink it first."
        )

    result = (
        client
        .table("item_family_links")
        .insert({"source_item_id": source_item_id, "family_id": family_id})
        .execute()
    )

    _recalc_family(family_id)
    return result.data[0]


def unlink_item(source_item_id: str) -> None:
    """
    מסיר את השיוך של פריט מקור ממשפחתו.
    זורק ValueError אם הפריט לא משויך לאף משפחה.
    """
    existing = get_link(source_item_id)
    if not existing:
        raise ValueError(f"Source item '{source_item_id}' is not linked to any family.")

    family_id = existing["family_id"]

    (
        get_client()
        .table("item_family_links")
        .delete()
        .eq("source_item_id", source_item_id)
        .execute()
    )

    _recalc_family(family_id)
