"""
ai/classifier.py
----------------
Uses OpenAI API (gpt-4o) to classify a source item:
  - Step 1: Extract normalized semantic attributes from the item name
  - Step 2: Compare against existing families — match only if ALL attributes are identical
  - Returns: (family_id | None, family_name_to_use)
"""

import os
from openai import OpenAI
from pydantic import BaseModel

from db.families import list_families, get_family_items


# ---------------------------------------------------------------------------
# Pydantic schemas for structured output
# ---------------------------------------------------------------------------

class ItemAttributes(BaseModel):
    brand: str | None = None
    product_type: str | None = None
    volume_or_size: str | None = None  # e.g. "1.5L", "500ml", "גדול"
    variant: str | None = None         # e.g. "diet", "zero sugar", "אדום"
    canonical_name: str                # clean normalized product name


class FamilyMatch(BaseModel):
    matched_family_name: str | None = None  # exact match → link to existing
    new_family_name: str | None = None      # no match → create new family
    reasoning: str


# ---------------------------------------------------------------------------
# Internal helper
# ---------------------------------------------------------------------------

def _client() -> OpenAI:
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise EnvironmentError(
            "OPENAI_API_KEY is not set. Add it to .env.local"
        )
    return OpenAI(api_key=key)


# ---------------------------------------------------------------------------
# Step 1: Extract semantic attributes
# ---------------------------------------------------------------------------

def extract_attributes(item_name: str) -> ItemAttributes:
    """
    Sends the item name to GPT-4o and returns normalized semantic attributes.
    Example: "בקבוק קוקה קולה ליטר וחצי" →
        brand="קוקה קולה", product_type="בקבוק", volume_or_size="1.5L"
    """
    response = _client().beta.chat.completions.parse(
        model="gpt-4o",
        messages=[
            {
                "role": "system",
                "content": (
                    "You extract structured product attributes from product names. "
                    "Be precise about size and volume — 1L and 1.5L are DIFFERENT products."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Extract attributes from this product name: \"{item_name}\"\n\n"
                    "Fields:\n"
                    "  brand: product brand or null\n"
                    "  product_type: type (e.g. בקבוק, קופסה, שקית) or null\n"
                    "  volume_or_size: exact size (e.g. 1.5L, 500ml, גדול, S) or null\n"
                    "  variant: flavor/variant (e.g. diet, zero, אדום) or null\n"
                    "  canonical_name: clean normalized name for this product"
                ),
            },
        ],
        response_format=ItemAttributes,
    )
    return response.choices[0].message.parsed


# ---------------------------------------------------------------------------
# Step 2: Match against existing families
# ---------------------------------------------------------------------------

def find_matching_family(
    item_name: str,
    attrs: ItemAttributes,
    families_with_items: list[dict],
) -> tuple[str | None, str]:
    """
    Compares item against existing families.
    Returns (family_id | None, family_name_to_use).

    Match rules (ALL must be identical):
    - Brand
    - Product type
    - Size / volume  ← 1L ≠ 1.5L
    - Variant (if specified)
    """
    if not families_with_items:
        return None, attrs.canonical_name

    families_text = "\n".join(
        f'  - Family "{f["family_name"]}" | example: "{f["representative"]}"'
        for f in families_with_items
    )

    response = _client().beta.chat.completions.parse(
        model="gpt-4o",
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a precise product identity checker.\n"
                    "Two products are THE SAME if and only if ALL of these match exactly:\n"
                    "  - Brand\n"
                    "  - Product type\n"
                    "  - Size / volume (1L ≠ 1.5L, 330ml ≠ 500ml, small ≠ large)\n"
                    "  - Variant/flavor (if either specifies one)\n"
                    "If there is ANY difference or ANY doubt — they are DIFFERENT products."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"New product: \"{item_name}\"\n"
                    f"Attributes: brand={attrs.brand}, type={attrs.product_type}, "
                    f"size={attrs.volume_or_size}, variant={attrs.variant}\n\n"
                    f"Existing families:\n{families_text}\n\n"
                    "Does this EXACTLY match any existing family?\n"
                    "  matched_family_name: exact family name if match, else null\n"
                    "  new_family_name: normalized name for new family if no match\n"
                    "  reasoning: brief explanation"
                ),
            },
        ],
        response_format=FamilyMatch,
    )

    result = response.choices[0].message.parsed

    # Resolve family_id from the matched name
    family_id = None
    if result.matched_family_name:
        for f in families_with_items:
            if f["family_name"] == result.matched_family_name:
                family_id = f["family_id"]
                break

    family_name = (
        result.matched_family_name
        or result.new_family_name
        or attrs.canonical_name
    )
    return family_id, family_name


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def classify_item(item: dict) -> tuple[str | None, str]:
    """
    Classify a source_items record into a family.

    Args:
        item: dict with at least {"id": ..., "item_name": ...}

    Returns:
        (family_id, family_name) where:
          - family_id is None  → create new family with family_name, then link
          - family_id is not None → link directly to this family
    """
    item_name = (item.get("item_name") or "").strip()
    if not item_name:
        raise ValueError("item must have a non-empty 'item_name'")

    # Step 1: extract semantic attributes
    attrs = extract_attributes(item_name)
    print(
        f"    [AI] brand={attrs.brand} | type={attrs.product_type} | "
        f"size={attrs.volume_or_size} | variant={attrs.variant}"
    )

    # Step 2: load existing families with a representative item each
    families = list_families()
    families_with_items: list[dict] = []
    for family in families:
        items = get_family_items(family["id"])
        representative = items[0]["item_name"] if items else family["family_name"]
        families_with_items.append({
            "family_id": family["id"],
            "family_name": family["family_name"],
            "representative": representative,
        })

    # Step 3: find match
    return find_matching_family(item_name, attrs, families_with_items)
