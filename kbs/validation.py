import re

EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def clean_name(value, label="Name", limit=100):
    value = " ".join((value or "").split())
    if not value:
        raise ValueError(f"{label} is required.")
    if len(value) > limit:
        raise ValueError(f"{label} must be at most {limit} characters.")
    return value


def clean_email(value):
    value = (value or "").strip().lower()
    if len(value) > 255 or not EMAIL.fullmatch(value):
        raise ValueError("Enter a valid email address.")
    return value


def clean_password(value):
    value = value or ""
    if len(value) < 8:
        raise ValueError("Password must be at least 8 characters.")
    if len(value) > 256:
        raise ValueError("Password must be at most 256 characters.")
    return value


def clean_delta(value):
    """Check a Quill Delta and return (delta, plain text)."""
    ops = value.get("ops") if isinstance(value, dict) else None
    if not isinstance(ops, list):
        raise ValueError("Document content is not valid.")
    clean, text = [], []
    for op in ops:
        insert = op.get("insert") if isinstance(op, dict) else None
        if not isinstance(insert, (str, dict)) or not insert:
            raise ValueError("Document content is not valid.")
        item = {"insert": insert}
        attributes = op.get("attributes")
        if attributes is not None:
            if not isinstance(attributes, dict):
                raise ValueError("Document content is not valid.")
            item["attributes"] = attributes
        clean.append(item)
        text.append(insert if isinstance(insert, str) else " ")
    return {"ops": clean}, "".join(text).strip()
