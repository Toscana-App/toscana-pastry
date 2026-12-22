"""Caps shared by request schemas of several domains (US-SEC-14).

docs/specs/security.md §14. Domain caps (names, notes, phones) live next to
their schemas or in the domain module that enforces them.
"""

# Ids are `str(uuid.uuid4())`.
MAX_ID_LENGTH = 36

# Lines of a document an admin builds by hand: orders, budgets, invoices,
# cost recipes and price previews. Not taken from the database: a bound against
# abuse, well above a real order.
MAX_ADMIN_LIST_ITEMS = 200

# Longest address RFC 3696 allows (64 local + @ + 255 domain).
MAX_EMAIL_LENGTH = 320
