"""
exporter.py -- Export attendance records to Excel format using pandas.
Saves files to data/exports/ with a timestamped filename.
"""

import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config.settings import EXPORTS_DIR
from database.queries import get_attendance

try:
    import pandas as pd
    PANDAS_AVAILABLE = True
except ImportError:
    PANDAS_AVAILABLE = False
    print("[Exporter] pandas not installed. Export disabled.")


def export_to_excel(date_filter: str = None, name_filter: str = None) -> str | None:
    """
    Export attendance records to an Excel (.xlsx) file.

    Args:
        date_filter: Optional date string 'YYYY-MM-DD'
        name_filter: Optional student name substring

    Returns:
        Absolute path to the generated file, or None on failure.
    """
    if not PANDAS_AVAILABLE:
        print("[Exporter] pandas not available.")
        return None

    records = get_attendance(date_filter=date_filter, name_filter=name_filter)
    if not records:
        print("[Exporter] No records found for the given filters.")
        return None

    df = pd.DataFrame(records)

    # ── Friendly column ordering ──────────────────────────────────────────────
    cols = ["id", "name", "date", "time", "status", "camera_id", "snapshot"]
    df   = df[[c for c in cols if c in df.columns]]
    df.columns = [c.replace("_", " ").title() for c in df.columns]

    # ── Build filename ────────────────────────────────────────────────────────
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    parts     = ["attendance"]
    if date_filter:
        parts.append(date_filter)
    if name_filter:
        parts.append(name_filter.replace(" ", "_"))
    parts.append(timestamp)
    filename  = "_".join(parts) + ".xlsx"
    filepath  = os.path.join(EXPORTS_DIR, filename)

    os.makedirs(EXPORTS_DIR, exist_ok=True)

    # ── Style with openpyxl ───────────────────────────────────────────────────
    try:
        with pd.ExcelWriter(filepath, engine="openpyxl") as writer:
            df.to_excel(writer, index=False, sheet_name="Attendance")
            ws = writer.sheets["Attendance"]
            # Auto-fit column widths
            for col in ws.columns:
                max_len = max(len(str(cell.value or "")) for cell in col) + 2
                ws.column_dimensions[col[0].column_letter].width = min(max_len, 40)
    except ImportError:
        # Fallback without styling
        df.to_excel(filepath, index=False)

    print(f"[Exporter] Excel saved: {filepath}  ({len(records)} record(s))")
    return filepath

