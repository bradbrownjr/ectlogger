"""Helpers for CSV files opened in spreadsheets."""

# A cell starting with one of these is read as a formula by spreadsheets.
FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


def spreadsheet_cell(value):
    # OWASP CSV Injection: quoting CSV syntax alone does not stop formula evaluation.
    # https://owasp.org/www-community/attacks/CSV_Injection
    if isinstance(value, str) and value.startswith(FORMULA_STARTS):
        return "'" + value
    return value


def unprotect_cell(value: str) -> str:
    """The value spreadsheet_cell protected, read back: a leading ' before a
    formula start is dropped, so a file this app wrote (a roster export, an
    import's corrections or reference keys) imports as the values it held.
    The cost: a value that really starts with ' and a formula start loses
    its '."""
    if value.startswith("'") and value[1:].startswith(FORMULA_STARTS):
        return value[1:]
    return value
