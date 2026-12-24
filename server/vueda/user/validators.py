"""Validators for user account fields."""

__all__ = ("validate_ascii_email_local_part",)

from django.core.exceptions import ValidationError


def validate_ascii_email_local_part(value: str) -> None:
    """
    Raise ``ValidationError`` when the part of an email address before the ``@`` holds a character outside ASCII.

    Django's email validator matches that part case-insensitively. It therefore accepts four non-ASCII letters that
    a case-insensitive match treats as ASCII letters: U+017F (long s), U+212A (Kelvin sign), U+0131 (dotless i), and
    U+0130 (capital I with dot). An address with U+017F or U+212A also matches another account's address in VUEDA's
    account lookup, yet names a different mailbox. VUEDA does not support non-ASCII characters before the ``@`` at
    all, so this validator refuses them. The part after the ``@`` may still be an internationalized domain name.
    """

    local_part = value.rpartition("@")[0]
    if not local_part.isascii():
        raise ValidationError(
            "Use only ASCII letters, digits, and punctuation before the @ in an email address.",
            code="email_local_part_not_ascii",
        )
