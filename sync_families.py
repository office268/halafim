"""
sync_families.py
----------------
מחשב ומעדכן את שדות הסיכום בטבלת product_families על בסיס הפריטים המקושרים.

שדות מחושבים:
  - total_stock_quantity      : סכום המלאי של כל הפריטים במשפחה
  - weighted_purchase_price_ils : ממוצע משוקלל לפי מלאי של מחיר הקנייה
  - sale_price_ils            : ממוצע מחיר המכירה של הפריטים במשפחה
"""

import os
from decimal import Decimal
from supabase import create_client, Client


def get_supabase_client() -> Client:
    url = os.environ.get("NEXT_PUBLIC_SUPABASE_URL")
    key = os.environ.get("NEXT_PUBLIC_SUPABASE_ANON_KEY")
    if not url or not key:
        raise EnvironmentError(
            "Missing NEXT_PUBLIC_SUPABASE_URL or NEXT_PUBLIC_SUPABASE_ANON_KEY"
        )
    return create_client(url, key)


def fetch_data(client: Client) -> tuple[list[dict], list[dict], list[dict]]:
    """שולף את שלוש הטבלאות מ-Supabase."""
    source_items = (
        client.table("source_items")
        .select("id, stock_quantity, purchase_price_ils, sale_price_ils")
        .execute()
        .data
    )
    links = (
        client.table("item_family_links")
        .select("source_item_id, family_id")
        .execute()
        .data
    )
    families = (
        client.table("product_families")
        .select("id, family_name")
        .execute()
        .data
    )
    return source_items, links, families


def calculate_family_stats(
    family_id: str,
    links: list[dict],
    items_by_id: dict[str, dict],
) -> dict:
    """
    מחשב את הסטטיסטיקות עבור משפחה אחת.

    מקרי קצה:
    - אין פריטים מקושרים: מחזיר אפסים
    - מלאי כולל == 0: weighted_purchase_price מחושב כממוצע פשוט
    - ערכים חסרים / None: מטופלים כ-0
    """
    family_links = [l for l in links if l["family_id"] == family_id]

    if not family_links:
        return {
            "total_stock_quantity": 0,
            "weighted_purchase_price_ils": Decimal("0"),
            "sale_price_ils": Decimal("0"),
        }

    items = [
        items_by_id[l["source_item_id"]]
        for l in family_links
        if l["source_item_id"] in items_by_id
    ]

    if not items:
        return {
            "total_stock_quantity": 0,
            "weighted_purchase_price_ils": Decimal("0"),
            "sale_price_ils": Decimal("0"),
        }

    total_stock = sum(int(i.get("stock_quantity") or 0) for i in items)

    # ממוצע משוקלל לפי מלאי
    if total_stock > 0:
        weighted_purchase = sum(
            int(i.get("stock_quantity") or 0) * Decimal(str(i.get("purchase_price_ils") or 0))
            for i in items
        ) / Decimal(str(total_stock))
    else:
        # כשאין מלאי — ממוצע פשוט
        prices = [Decimal(str(i.get("purchase_price_ils") or 0)) for i in items]
        weighted_purchase = sum(prices) / Decimal(str(len(prices)))

    # ממוצע מחיר מכירה (ממוצע פשוט, לא משוקלל)
    sale_prices = [Decimal(str(i.get("sale_price_ils") or 0)) for i in items]
    avg_sale_price = sum(sale_prices) / Decimal(str(len(sale_prices)))

    return {
        "total_stock_quantity": total_stock,
        "weighted_purchase_price_ils": round(weighted_purchase, 2),
        "sale_price_ils": round(avg_sale_price, 2),
    }


def sync_families(client: Client, family_ids: list[str] | None = None) -> None:
    """
    לולאה ראשית: שולפת, מחשבת, ומעדכנת את product_families.

    family_ids — אם מועבר, מעדכן רק את המשפחות ברשימה.
                 אם None, מעדכן את כולן.
    """
    source_items, links, families = fetch_data(client)

    if family_ids is not None:
        families = [f for f in families if f["id"] in family_ids]

    items_by_id = {item["id"]: item for item in source_items}

    updated = 0
    skipped = 0

    for family in families:
        family_id = family["id"]
        stats = calculate_family_stats(family_id, links, items_by_id)

        result = (
            client.table("product_families")
            .update({
                "total_stock_quantity": stats["total_stock_quantity"],
                "weighted_purchase_price_ils": float(stats["weighted_purchase_price_ils"]),
                "sale_price_ils": float(stats["sale_price_ils"]),
            })
            .eq("id", family_id)
            .execute()
        )

        if result.data:
            updated += 1
            print(
                f"  [OK] {family['family_name']}: "
                f"stock={stats['total_stock_quantity']}, "
                f"purchase={stats['weighted_purchase_price_ils']}, "
                f"sale={stats['sale_price_ils']}"
            )
        else:
            skipped += 1
            print(f"  [SKIP] {family['family_name']}: no update returned")

    print(f"\nסיכום: {updated} עודכנו, {skipped} דולגו")


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(".env.local")

    client = get_supabase_client()
    print("מתחיל סנכרון משפחות...\n")
    sync_families(client)
    print("\nסנכרון הושלם.")
