"""
ai/listener.py
--------------
Supabase Realtime listener for source_items.

When a new item is INSERTed or UPDATEd:
  1. Check if already linked to a family → skip if yes
  2. Call Claude to classify the item
  3. Create new family if needed, then link the item

The Postgres trigger (trg_sync_family_on_link_change) updates
product_families automatically after each link is created.

Usage:
    python -m ai.listener
"""

import asyncio
import os
import sys

from dotenv import load_dotenv
from supabase import create_client, Client

from ai.classifier import classify_item
from db.client import get_client
from db.families import create_family
from db.links import get_link, link_item_to_family


# ---------------------------------------------------------------------------
# Event handler
# ---------------------------------------------------------------------------

def _handle_change(payload: dict) -> None:
    """
    Called by Supabase Realtime on INSERT or UPDATE to source_items.
    Runs synchronously inside the event loop callback.
    """
    event_type = payload.get("eventType", "UNKNOWN")
    record = payload.get("new") or payload.get("record") or {}

    if not record:
        return

    item_id = record.get("id")
    item_name = record.get("item_name", "")

    print(f"\n[{event_type}] {item_name!r}  (id={str(item_id)[:8]}...)")

    if not item_id or not item_name:
        print("  → שדות חסרים, מדלג")
        return

    # Skip if already linked
    try:
        existing = get_link(item_id)
    except Exception as e:
        print(f"  → שגיאה בבדיקת קישור קיים: {e}")
        return

    if existing:
        print("  → כבר משויך למשפחה, מדלג")
        return

    # Classify with Claude
    try:
        family_id, family_name = classify_item(record)
    except Exception as e:
        print(f"  → שגיאת AI: {e}")
        return

    # Create family if new, then link
    try:
        if family_id is None:
            print(f"  → AI: משפחה חדשה — \"{family_name}\"")
            new_family = create_family(family_name)
            family_id = new_family["id"]
        else:
            print(f"  → AI: משפחה קיימת — \"{family_name}\"")

        link_item_to_family(item_id, family_id)
        print("  ✓ שויך בהצלחה")

    except ValueError as e:
        print(f"  → שגיאת שיוך: {e}")
    except Exception as e:
        print(f"  → שגיאה בלתי צפויה: {e}")


# ---------------------------------------------------------------------------
# Realtime setup
# ---------------------------------------------------------------------------

async def listen() -> None:
    url = os.environ.get("NEXT_PUBLIC_SUPABASE_URL")
    key = os.environ.get("NEXT_PUBLIC_SUPABASE_ANON_KEY")

    if not url or not key:
        print("שגיאה: NEXT_PUBLIC_SUPABASE_URL / NEXT_PUBLIC_SUPABASE_ANON_KEY חסרים")
        sys.exit(1)

    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("שגיאה: ANTHROPIC_API_KEY חסר — הוסף אותו ל-.env.local")
        sys.exit(1)

    client: Client = create_client(url, key)

    channel = client.channel("source-items-ai-classifier")
    channel.on_postgres_changes(
        event="INSERT",
        schema="public",
        table="source_items",
        callback=_handle_change,
    ).on_postgres_changes(
        event="UPDATE",
        schema="public",
        table="source_items",
        callback=_handle_change,
    ).subscribe()

    print("=" * 50)
    print("  AI Classifier — מאזין לשינויים ב-source_items")
    print("=" * 50)
    print("כל פריט חדש יסווג אוטומטית לפי שם המוצר.")
    print("לחץ Ctrl+C לעצירה.\n")

    try:
        while True:
            await asyncio.sleep(1)
    except (KeyboardInterrupt, asyncio.CancelledError):
        print("\nמאזין הופסק.")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    load_dotenv(".env.local")
    asyncio.run(listen())
