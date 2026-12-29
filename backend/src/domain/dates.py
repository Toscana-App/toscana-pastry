import datetime

BUSINESS_TZ_NAME = "America/Argentina/Buenos_Aires"
BUSINESS_TZ = datetime.timezone(datetime.timedelta(hours=-3), "ART")


def local_today(now: datetime.datetime | None = None) -> datetime.date:
    """Today in the business timezone (ART, UTC-3), not in the server's timezone."""
    current = now or datetime.datetime.now(datetime.UTC)
    return current.astimezone(BUSINESS_TZ).date()
