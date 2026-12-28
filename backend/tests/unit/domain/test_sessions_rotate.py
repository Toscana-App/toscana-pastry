import datetime

import pytest

from domain.auth.logic import create_refresh_token, decode_refresh_token
from domain.auth.sessions import InvalidRefreshToken, rotate_session
from domain.repositories import RefreshTokenRecord

NOW = datetime.datetime.now(datetime.UTC)
USER = "user-1"
FAMILY = "family-1"
FUTURE = NOW + datetime.timedelta(days=7)


class FakeRefreshTokenRepository:
    def __init__(self) -> None:
        self.records: dict[str, RefreshTokenRecord] = {}
        self.calls: list[str] = []

    async def add(self, jti, user_id, family_id, expires_at):
        self.calls.append(f"add:{jti}")
        self.records[jti] = RefreshTokenRecord(
            jti=jti, user_id=user_id, family_id=family_id,
            expires_at=expires_at, revoked_at=None, successor_jti=None,
        )

    async def get(self, jti):
        return self.records.get(jti)

    async def consume(self, jti, now):
        record = self.records.get(jti)
        if record is None or record.revoked_at is not None or record.expires_at <= now:
            return False
        self.calls.append(f"consume:{jti}")
        self.records[jti] = RefreshTokenRecord(
            **{**record.__dict__, "revoked_at": now}
        )
        return True

    async def rotate(self, predecessor_jti, successor_jti, user_id, family_id, expires_at, now):
        record = self.records.get(predecessor_jti)
        if record is None or record.revoked_at is not None or record.expires_at <= now:
            return False
        self.calls.append(f"rotate:{predecessor_jti}->{successor_jti}")
        self.records[predecessor_jti] = RefreshTokenRecord(
            **{**record.__dict__, "revoked_at": now, "successor_jti": successor_jti}
        )
        self.records[successor_jti] = RefreshTokenRecord(
            jti=successor_jti, user_id=user_id, family_id=family_id,
            expires_at=expires_at, revoked_at=None, successor_jti=None,
        )
        return True

    async def record_successor(self, predecessor_jti, successor_jti):
        self.calls.append(f"record_successor:{predecessor_jti}->{successor_jti}")
        record = self.records[predecessor_jti]
        self.records[predecessor_jti] = RefreshTokenRecord(
            **{**record.__dict__, "successor_jti": successor_jti}
        )

    async def revoke_family(self, family_id, now):
        self.calls.append(f"revoke_family:{family_id}")
        for jti, record in list(self.records.items()):
            if record.family_id == family_id and record.revoked_at is None:
                self.records[jti] = RefreshTokenRecord(
                    **{**record.__dict__, "revoked_at": now}
                )

    async def live_record(self, family_id, now):
        live = [
            r for r in self.records.values()
            if r.family_id == family_id and r.revoked_at is None and r.expires_at > now
        ]
        return live[-1] if live else None

    async def revoke_all_for_user(self, user_id):
        for jti, record in list(self.records.items()):
            if record.user_id == user_id and record.revoked_at is None:
                self.records[jti] = RefreshTokenRecord(
                    **{**record.__dict__, "revoked_at": NOW}
                )


def _token(jti: str) -> str:
    return create_refresh_token(sub=USER, jti=jti, family_id=FAMILY)


def _seed(repo: FakeRefreshTokenRepository, jti: str, **overrides) -> None:
    fields = dict(
        jti=jti, user_id=USER, family_id=FAMILY, expires_at=FUTURE,
        revoked_at=None, successor_jti=None,
    )
    fields.update(overrides)
    repo.records[jti] = RefreshTokenRecord(**fields)


async def test_normal_rotation_is_a_single_atomic_rotate():
    repo = FakeRefreshTokenRepository()
    _seed(repo, "old")

    tokens = await rotate_session(repo, _token("old"), now=NOW)

    payload = decode_refresh_token(tokens.refresh_token)
    assert payload["jti"] != "old"
    assert payload["fam"] == FAMILY
    assert repo.records["old"].revoked_at == NOW
    assert repo.records["old"].successor_jti == payload["jti"]
    assert repo.calls == [f"rotate:old->{payload['jti']}"]
    assert not any(c.startswith("revoke_family") for c in repo.calls)


async def test_retry_inside_grace_window_returns_stored_successor_without_new_token():
    repo = FakeRefreshTokenRepository()
    _seed(repo, "old", revoked_at=NOW - datetime.timedelta(seconds=10),
          successor_jti="successor")
    _seed(repo, "successor")

    tokens = await rotate_session(repo, _token("old"), now=NOW)

    assert decode_refresh_token(tokens.refresh_token)["jti"] == "successor"
    assert repo.calls == []  # no consume, no add, no revoke, no record
    assert repo.records["successor"].revoked_at is None


async def test_retry_at_grace_boundary_is_inside_window():
    repo = FakeRefreshTokenRepository()
    _seed(repo, "old", revoked_at=NOW - datetime.timedelta(seconds=30),
          successor_jti="successor")
    _seed(repo, "successor")

    tokens = await rotate_session(repo, _token("old"), now=NOW)

    assert decode_refresh_token(tokens.refresh_token)["jti"] == "successor"
    assert not any(c.startswith("revoke_family") for c in repo.calls)


async def test_reuse_outside_grace_window_revokes_family():
    repo = FakeRefreshTokenRepository()
    _seed(repo, "old", revoked_at=NOW - datetime.timedelta(seconds=31),
          successor_jti="successor")
    _seed(repo, "successor")

    with pytest.raises(InvalidRefreshToken):
        await rotate_session(repo, _token("old"), now=NOW)

    assert repo.calls == ["revoke_family:family-1"]
    assert repo.records["successor"].revoked_at == NOW


async def test_unknown_jti_revokes_family():
    repo = FakeRefreshTokenRepository()
    _seed(repo, "live")

    with pytest.raises(InvalidRefreshToken):
        await rotate_session(repo, _token("ghost"), now=NOW)

    assert repo.calls == ["revoke_family:family-1"]
    assert repo.records["live"].revoked_at == NOW


async def test_expired_token_is_rejected_without_revoking_family():
    repo = FakeRefreshTokenRepository()
    _seed(repo, "old", expires_at=NOW - datetime.timedelta(seconds=1))
    _seed(repo, "successor")

    with pytest.raises(InvalidRefreshToken):
        await rotate_session(repo, _token("old"), now=NOW)

    assert repo.calls == []
    assert repo.records["successor"].revoked_at is None


async def test_consumed_inside_window_without_link_but_live_successor_recovers_it():
    repo = FakeRefreshTokenRepository()
    _seed(repo, "old", revoked_at=NOW - datetime.timedelta(seconds=5),
          successor_jti=None)
    _seed(repo, "successor")  # issued, link never recorded

    tokens = await rotate_session(repo, _token("old"), now=NOW)

    assert decode_refresh_token(tokens.refresh_token)["jti"] == "successor"
    assert repo.records["old"].successor_jti == "successor"
    assert repo.records["successor"].revoked_at is None
    assert not any(c.startswith("revoke_family") or c.startswith("add:")
                   for c in repo.calls)


async def test_grace_retry_with_revoked_successor_is_rejected():
    repo = FakeRefreshTokenRepository()
    _seed(repo, "old", revoked_at=NOW - datetime.timedelta(seconds=10),
          successor_jti="successor")
    _seed(repo, "successor", revoked_at=NOW - datetime.timedelta(seconds=5))

    with pytest.raises(InvalidRefreshToken):
        await rotate_session(repo, _token("old"), now=NOW)

    assert repo.calls == []


async def test_grace_retry_with_expired_successor_is_rejected():
    repo = FakeRefreshTokenRepository()
    _seed(repo, "old", revoked_at=NOW - datetime.timedelta(seconds=10),
          successor_jti="successor")
    _seed(repo, "successor", expires_at=NOW - datetime.timedelta(seconds=1))

    with pytest.raises(InvalidRefreshToken):
        await rotate_session(repo, _token("old"), now=NOW)

    assert repo.calls == []


async def test_grace_retry_with_rotated_successor_returns_live_descendant():
    repo = FakeRefreshTokenRepository()
    _seed(repo, "old", revoked_at=NOW - datetime.timedelta(seconds=10),
          successor_jti="successor")
    _seed(repo, "successor", revoked_at=NOW - datetime.timedelta(seconds=5))
    _seed(repo, "descendant")

    tokens = await rotate_session(repo, _token("old"), now=NOW)

    assert decode_refresh_token(tokens.refresh_token)["jti"] == "descendant"
    assert repo.records["old"].successor_jti == "descendant"
    assert repo.records["descendant"].revoked_at is None
    assert not any(c.startswith("revoke_family") or c.startswith("add:")
                   for c in repo.calls)


async def test_revoked_with_no_live_successor_is_rejected_without_revoking():
    repo = FakeRefreshTokenRepository()
    _seed(repo, "old", revoked_at=NOW - datetime.timedelta(seconds=5),
          successor_jti=None)

    with pytest.raises(InvalidRefreshToken):
        await rotate_session(repo, _token("old"), now=NOW)

    assert repo.calls == []  # logout-shaped state: no new token, no family revoke
