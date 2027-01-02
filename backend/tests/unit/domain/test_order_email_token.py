"""US-MAIL-01 T9: signed token of the unsubscribe link (no session)."""

import datetime

import pytest

from domain.order_email_token import (
    InvalidUnsubscribeToken,
    make_unsubscribe_token,
    read_unsubscribe_token,
)

SECRET = "test-secret-key-0123456789"
NOW = datetime.datetime(2027, 1, 2, 12, 0, tzinfo=datetime.UTC)


def test_round_trip_gives_the_user_back():
    token = make_unsubscribe_token("user-1", secret=SECRET, now=NOW)
    assert read_unsubscribe_token(token, secret=SECRET, now=NOW) == "user-1"


def test_an_expired_token_is_rejected():
    token = make_unsubscribe_token("user-1", secret=SECRET, now=NOW)
    later = NOW + datetime.timedelta(days=366)
    with pytest.raises(InvalidUnsubscribeToken):
        read_unsubscribe_token(token, secret=SECRET, now=later)


def test_a_tampered_user_is_rejected():
    token = make_unsubscribe_token("user-1", secret=SECRET, now=NOW)
    other = make_unsubscribe_token("user-2", secret=SECRET, now=NOW)
    forged = other.split(".")[0] + "." + ".".join(token.split(".")[1:])
    with pytest.raises(InvalidUnsubscribeToken):
        read_unsubscribe_token(forged, secret=SECRET, now=NOW)


def test_another_secret_is_rejected():
    token = make_unsubscribe_token("user-1", secret=SECRET, now=NOW)
    with pytest.raises(InvalidUnsubscribeToken):
        read_unsubscribe_token(token, secret="another-secret", now=NOW)


@pytest.mark.parametrize("token", ["", "abc", "a.b", "a.b.c.d", "!!.1.x"])
def test_garbage_is_rejected(token):
    with pytest.raises(InvalidUnsubscribeToken):
        read_unsubscribe_token(token, secret=SECRET, now=NOW)


def test_the_key_is_bound_to_its_purpose():
    """A plain HMAC of the payload with SECRET_KEY must not validate."""
    import base64
    import hashlib
    import hmac

    token = make_unsubscribe_token("user-1", secret=SECRET, now=NOW)
    user_part, exp, _ = token.split(".")
    raw = hmac.new(SECRET.encode(), f"{user_part}.{exp}".encode(), hashlib.sha256)
    naive = base64.urlsafe_b64encode(raw.digest()).rstrip(b"=").decode()
    with pytest.raises(InvalidUnsubscribeToken):
        read_unsubscribe_token(f"{user_part}.{exp}.{naive}", secret=SECRET, now=NOW)


# Review of #268: a link stops working once the customer turns the emails on
# again, because the token is bound to when they were last turned on.


def test_a_token_bound_to_an_older_switch_is_rejected():
    token = make_unsubscribe_token(
        "user-1", secret=SECRET, now=NOW, bound_to="2027-01-01T10:00:00+00:00"
    )
    assert (
        read_unsubscribe_token(
            token, secret=SECRET, now=NOW, bound_to="2027-01-01T10:00:00+00:00"
        )
        == "user-1"
    )
    with pytest.raises(InvalidUnsubscribeToken):
        read_unsubscribe_token(
            token, secret=SECRET, now=NOW, bound_to="2027-01-02T09:00:00+00:00"
        )


def test_the_user_id_can_be_read_before_the_check():
    from domain.order_email_token import unverified_user_id

    token = make_unsubscribe_token("user-1", secret=SECRET, now=NOW)
    assert unverified_user_id(token) == "user-1"
    assert unverified_user_id("garbage") is None
    assert unverified_user_id("!!.1.x") is None
