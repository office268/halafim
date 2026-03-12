"""
app.py
------
Streamlit UI — ניהול משפחות מוצרים + הוספת פריטים חדשים עם סיווג AI.

הרצה:
    streamlit run app.py
"""

import streamlit as st
from dotenv import load_dotenv

load_dotenv(".env.local")

from db.client import get_client
from db.families import list_families, get_family_items, create_family
from db.links import link_item_to_family, get_link
from ai.classifier import classify_item

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="ניהול משפחות מוצרים",
    page_icon="📦",
    layout="wide",
)

st.title("📦 ניהול משפחות מוצרים")


# ---------------------------------------------------------------------------
# Helper: add a new source item directly to Supabase
# ---------------------------------------------------------------------------

def add_source_item(
    item_key: str,
    item_name: str,
    stock_quantity: int,
    purchase_price_ils: float,
    sale_price_ils: float,
) -> dict:
    result = (
        get_client()
        .table("source_items")
        .insert({
            "item_key": item_key,
            "item_name": item_name,
            "stock_quantity": stock_quantity,
            "purchase_price_ils": purchase_price_ils,
            "sale_price_ils": sale_price_ils,
        })
        .execute()
    )
    return result.data[0]


# ---------------------------------------------------------------------------
# Section 1: Product Families table
# ---------------------------------------------------------------------------

col_title, col_refresh = st.columns([6, 1])
with col_title:
    st.subheader("משפחות מוצרים")
with col_refresh:
    st.write("")
    if st.button("🔄 רענן"):
        st.cache_data.clear()
        st.rerun()


@st.cache_data(ttl=30)
def load_families():
    return list_families()


families = load_families()

if not families:
    st.info("אין משפחות מוצרים עדיין. הוסף מוצר למטה כדי להתחיל.")
else:
    for family in families:
        fid = family["id"]
        fname = family["family_name"]
        stock = family["total_stock_quantity"] or 0
        purchase = family["weighted_purchase_price_ils"] or 0
        sale = family["sale_price_ils"] or 0

        with st.expander(
            f"**{fname}** &nbsp;|&nbsp; מלאי: {stock} &nbsp;|&nbsp; "
            f"קנייה: ₪{float(purchase):.2f} &nbsp;|&nbsp; מכירה: ₪{float(sale):.2f}"
        ):
            items = get_family_items(fid)
            if not items:
                st.write("_אין פריטים מקושרים_")
            else:
                rows = [
                    {
                        "מק\"ט": i.get("item_key", ""),
                        "שם פריט": i.get("item_name", ""),
                        "מלאי": i.get("stock_quantity", 0),
                        "מחיר קנייה ₪": float(i.get("purchase_price_ils") or 0),
                        "מחיר מכירה ₪": float(i.get("sale_price_ils") or 0),
                    }
                    for i in items
                ]
                st.table(rows)


st.divider()


# ---------------------------------------------------------------------------
# Section 2: Add new product form
# ---------------------------------------------------------------------------

st.subheader("➕ הוספת מוצר חדש")
st.caption("לאחר ההוספה, ה-AI יסווג את המוצר ויקשר אותו למשפחה המתאימה אוטומטית.")

with st.form("add_item_form", clear_on_submit=True):
    col1, col2 = st.columns(2)

    with col1:
        item_key = st.text_input("מק\"ט *", placeholder="לדוגמה: COKE-1.5L")
        item_name = st.text_input("שם מוצר *", placeholder="לדוגמה: בקבוק קוקה קולה ליטר וחצי")
        stock_quantity = st.number_input("כמות במלאי", min_value=0, value=0, step=1)

    with col2:
        purchase_price = st.number_input("מחיר קנייה ₪", min_value=0.0, value=0.0, step=0.5, format="%.2f")
        sale_price = st.number_input("מחיר מכירה ₪", min_value=0.0, value=0.0, step=0.5, format="%.2f")

    submitted = st.form_submit_button("הוסף מוצר וסווג עם AI", type="primary", use_container_width=True)

if submitted:
    # Validate required fields
    if not item_key.strip() or not item_name.strip():
        st.error("מק\"ט ושם מוצר הם שדות חובה.")
    else:
        with st.spinner("שומר מוצר ומסווג עם AI..."):
            try:
                # Step 1: Insert to source_items
                new_item = add_source_item(
                    item_key=item_key.strip(),
                    item_name=item_name.strip(),
                    stock_quantity=int(stock_quantity),
                    purchase_price_ils=float(purchase_price),
                    sale_price_ils=float(sale_price),
                )

                # Step 2: Skip if already linked (shouldn't happen for new item)
                existing_link = get_link(new_item["id"])
                if existing_link:
                    st.warning("המוצר כבר משויך למשפחה.")
                else:
                    # Step 3: AI classification
                    family_id, family_name = classify_item(new_item)

                    # Step 4: Create family if new, then link
                    if family_id is None:
                        new_family = create_family(family_name)
                        family_id = new_family["id"]
                        st.success(f"✅ נוצרה משפחה חדשה: **{family_name}**")
                    else:
                        st.success(f"✅ שויך למשפחה קיימת: **{family_name}**")

                    link_item_to_family(new_item["id"], family_id)

                # Step 5: Refresh table
                st.cache_data.clear()
                st.rerun()

            except ValueError as e:
                st.error(f"שגיאה: {e}")
            except Exception as e:
                st.error(f"שגיאה בלתי צפויה: {e}")
