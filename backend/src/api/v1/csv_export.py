"""CSV export hardening shared by every endpoint that returns a CSV file."""

FORMULA_PREFIXES: tuple[str, ...] = ("=", "+", "-", "@", "\t", "\r")


def csv_safe(value: str) -> str:
    """Neutralize spreadsheet formula injection in a text cell.

    A leading apostrophe makes Excel and similar tools treat the cell as text,
    so a value like ``=HYPERLINK(...)`` is shown instead of evaluated. Apply it
    only to text columns: numeric columns (negative amounts) must stay intact.
    """
    if value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value
