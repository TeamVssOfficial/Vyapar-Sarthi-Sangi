"""
Multi-Worksheet & Multi-Dataset Relationship Intelligence Engine.
Inspects candidate join keys, cardinality (1:1, 1:N, M:N), duplicate/missing keys,
and prevents unsafe silent joins across business datasets.
"""

from typing import Dict, Any, List
import pandas as pd


_PRIORITY_JOIN_KEYS = [
    "product_id", "sku", "customer_id", "supplier_id", "invoice_id",
    "order_id", "bill_id", "user_id", "item_code", "date", "order_date"
]


def analyze_dataset_join(
    df_left: pd.DataFrame,
    left_name: str,
    df_right: pd.DataFrame,
    right_name: str
) -> Dict[str, Any]:
    """Analyzes candidate relationships between two DataFrames without mutating data."""
    if df_left is None or df_right is None or df_left.empty or df_right.empty:
        return {
            "can_join": False,
            "is_safe_join": False,
            "reason": "One or both datasets are empty.",
            "candidates": []
        }

    left_map = {str(c).strip().lower(): str(c) for c in df_left.columns}
    right_map = {str(c).strip().lower(): str(c) for c in df_right.columns}

    shared_lower = [k for k in left_map.keys() if k in right_map and not k.startswith("unnamed:")]
    # Sort priority keys first
    shared_lower.sort(key=lambda k: (0 if any(pk in k for pk in _PRIORITY_JOIN_KEYS) else 1, k))

    candidates: List[Dict[str, Any]] = []
    for key_low in shared_lower[:8]:
        l_col = left_map[key_low]
        r_col = right_map[key_low]

        l_series = df_left[l_col].dropna().astype(str).str.strip()
        r_series = df_right[r_col].dropna().astype(str).str.strip()
        l_nulls = int(df_left[l_col].isnull().sum())
        r_nulls = int(df_right[r_col].isnull().sum())

        l_dups = int(l_series.duplicated().sum())
        r_dups = int(r_series.duplicated().sum())

        l_set = set(l_series.unique())
        r_set = set(r_series.unique())
        overlap = len(l_set & r_set)

        if l_dups == 0 and r_dups == 0:
            cardinality = "one-to-one"
        elif l_dups > 0 and r_dups == 0:
            cardinality = "many-to-one"
        elif l_dups == 0 and r_dups > 0:
            cardinality = "one-to-many"
        else:
            cardinality = "many-to-many"

        null_pct = max(
            l_nulls / max(1, len(df_left)),
            r_nulls / max(1, len(df_right))
        )
        is_safe = bool(overlap > 0 and cardinality != "many-to-many" and null_pct <= 0.30)

        warnings = []
        if overlap == 0:
            warnings.append("Zero matching key values found between both sheets.")
        if cardinality == "many-to-many":
            warnings.append("Many-to-many keys will multiply row counts and distort totals.")
        if null_pct > 0.30:
            warnings.append(f"High missing key rate ({round(null_pct * 100, 1)}%).")
        if l_dups > 0 or r_dups > 0:
            warnings.append(f"Duplicate keys detected (left: {l_dups}, right: {r_dups}).")

        candidates.append({
            "left_column": l_col,
            "right_column": r_col,
            "cardinality": cardinality,
            "overlap_keys": overlap,
            "left_null_keys": l_nulls,
            "right_null_keys": r_nulls,
            "left_duplicate_keys": l_dups,
            "right_duplicate_keys": r_dups,
            "is_safe_join": is_safe,
            "warnings": warnings,
        })

    best = next((c for c in candidates if c["is_safe_join"]), candidates[0] if candidates else None)
    return {
        "left_dataset": left_name,
        "right_dataset": right_name,
        "left_rows": len(df_left),
        "right_rows": len(df_right),
        "can_join": bool(best and best["overlap_keys"] > 0),
        "is_safe_join": bool(best and best["is_safe_join"]),
        "recommended_key": best,
        "candidates": candidates,
        "explanation": (
            f"Recommended {best['cardinality']} join on '{best['left_column']}' ↔ '{best['right_column']}' ({best['overlap_keys']} matching keys)."
            if best else "No common identifier or date columns found between these datasets."
        ),
    }
