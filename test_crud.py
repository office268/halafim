"""
test_crud.py
------------
בדיקות ידניות לשכבת ה-CRUD.
מריץ את כל הפעולות ברצף ומדפיס את התוצאות.
"""

from dotenv import load_dotenv
load_dotenv(".env.local")

from db.families import list_families, create_family, get_family_items
from db.links import link_item_to_family, unlink_item, get_link
from db.client import get_client


def hr(title: str) -> None:
    print(f"\n{'='*50}")
    print(f"  {title}")
    print(f"{'='*50}")


def test_list_families():
    hr("1. רשימת כל המשפחות")
    families = list_families()
    if not families:
        print("  (אין משפחות)")
    for f in families:
        print(f"  - [{f['id'][:8]}...] {f['family_name']} | stock={f['total_stock_quantity']}")
    return families


def test_create_family(name: str) -> dict:
    hr(f"2. יצירת משפחה: '{name}'")
    try:
        family = create_family(name)
        print(f"  נוצרה: id={family['id'][:8]}... name={family['family_name']}")
        return family
    except ValueError as e:
        print(f"  שגיאה (צפויה): {e}")
        # מחזיר משפחה קיימת אם יש
        for f in list_families():
            if f["family_name"] == name:
                return f


def test_link_item(item_id: str, family_id: str):
    hr(f"3. שיוך פריט {item_id[:8]}... למשפחה {family_id[:8]}...")
    try:
        link = link_item_to_family(item_id, family_id)
        print(f"  קישור נוצר: {link}")
    except ValueError as e:
        print(f"  שגיאה (צפויה): {e}")


def test_get_family_items(family_id: str):
    hr(f"4. פריטים במשפחה {family_id[:8]}...")
    items = get_family_items(family_id)
    if not items:
        print("  (אין פריטים)")
    for item in items:
        print(f"  - {item['item_key']} | {item['item_name']} | stock={item['stock_quantity']}")


def test_unlink_item(item_id: str):
    hr(f"5. הסרת שיוך פריט {item_id[:8]}...")
    try:
        unlink_item(item_id)
        print("  השיוך הוסר בהצלחה.")
    except ValueError as e:
        print(f"  שגיאה (צפויה): {e}")


def test_validations(family_id: str):
    hr("6. בדיקות ולידציה")

    fake_item_id = "00000000-0000-0000-0000-000000000001"
    fake_family_id = "00000000-0000-0000-0000-000000000002"

    print("\n  [א] שיוך פריט לא קיים:")
    try:
        link_item_to_family(fake_item_id, family_id)
    except ValueError as e:
        print(f"    שגיאה (צפויה): {e}")

    print("\n  [ב] שיוך לפריט קיים אבל משפחה לא קיימת:")
    items = get_client().table("source_items").select("id").limit(1).execute().data
    if items:
        try:
            link_item_to_family(items[0]["id"], fake_family_id)
        except ValueError as e:
            print(f"    שגיאה (צפויה): {e}")

    print("\n  [ג] יצירת משפחה כפולה:")
    families = list_families()
    if families:
        try:
            create_family(families[0]["family_name"])
        except ValueError as e:
            print(f"    שגיאה (צפויה): {e}")


if __name__ == "__main__":
    print("\nמתחיל בדיקות CRUD...\n")

    # 1. רשימת משפחות
    test_list_families()

    # 2. יצירת משפחה חדשה
    family = test_create_family("משפחת בדיקה")

    if family:
        family_id = family["id"]

        # 3. שיוך פריט — לוקח פריט ראשון מ-source_items אם קיים
        items = get_client().table("source_items").select("id").limit(1).execute().data
        if items:
            item_id = items[0]["id"]
            test_link_item(item_id, family_id)
            test_get_family_items(family_id)
            test_unlink_item(item_id)
            test_get_family_items(family_id)
        else:
            print("\n  (אין פריטים ב-source_items — דלג על בדיקות שיוך)")

        # 6. ולידציות
        test_validations(family_id)

    print("\n\nכל הבדיקות הושלמו.")
