"""Compare short texts the way the database does: ignoring capitals and accents."""
import unicodedata


def same_key(text):
    parts = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in parts if not unicodedata.combining(c))
