"""Guard exported text cells against spreadsheet formula evaluation."""


def safe_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value
