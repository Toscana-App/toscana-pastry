"""Email normalization shared by every auth path (RNF-P1-12)."""


def normalize_email(email: str) -> str:
    """Strip and lower: the only email normalization in the app.

    Register, login, recovery, Google sign-in/link and the login lockout all
    use it, and the frontend matches it with ``toLowerCase``. ``casefold`` is
    not used: it maps "ß" to "ss", so an account stored with "ß" (by
    ``lower``) could never be found again.
    """
    return email.strip().lower()
