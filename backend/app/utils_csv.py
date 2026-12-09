"""Helpers for CSV files opened in spreadsheets."""


def spreadsheet_cell(value):
    # OWASP CSV Injection: quoting CSV syntax alone does not stop formula evaluation.
    # https://owasp.org/www-community/attacks/CSV_Injection
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value
