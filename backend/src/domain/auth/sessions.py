import datetime
import uuid
from dataclasses import dataclass

from core.config import settings
from domain.auth.logic import (
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
)
from domain.repositories import RefreshTokenRecord, RefreshTokenRepository


class InvalidRefreshToken(Exception):
    pass


@dataclass(frozen=True)
class SessionTokens:
    access_token: str
    refresh_token: str


def _mint(user_id: str, jti: str, family_id: str) -> SessionTokens:
    return SessionTokens(
        access_token=create_access_token({"sub": user_id}),
        refresh_token=create_refresh_token(sub=user_id, jti=jti, family_id=family_id),
    )


async def _issue(
    repo: RefreshTokenRepository, user_id: str, family_id: str, now: datetime.datetime
) -> tuple[SessionTokens, str]:
    jti = uuid.uuid4().hex
    expires_at = now + datetime.timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    await repo.add(jti, user_id, family_id, expires_at)
    return _mint(user_id, jti, family_id), jti


async def start_session(repo: RefreshTokenRepository, user_id: str) -> SessionTokens:
    tokens, _ = await _issue(
        repo,
        user_id,
        family_id=uuid.uuid4().hex,
        now=datetime.datetime.now(datetime.UTC),
    )
    return tokens


def _remint(record: RefreshTokenRecord) -> SessionTokens:
    return SessionTokens(
        access_token=create_access_token({"sub": record.user_id}),
        refresh_token=create_refresh_token(
            sub=record.user_id, jti=record.jti, family_id=record.family_id
        ),
    )


def _is_live(record: RefreshTokenRecord, now: datetime.datetime) -> bool:
    return record.revoked_at is None and record.expires_at > now


async def rotate_session(
    repo: RefreshTokenRepository,
    refresh_token: str,
    now: datetime.datetime | None = None,
) -> SessionTokens:
    try:
        payload = decode_refresh_token(refresh_token)
    except ValueError as exc:
        raise InvalidRefreshToken() from exc

    now = now or datetime.datetime.now(datetime.UTC)
    successor_jti = uuid.uuid4().hex
    if await repo.rotate(
        payload["jti"],
        successor_jti,
        payload["sub"],
        payload["fam"],
        now + datetime.timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        now,
    ):
        return _mint(payload["sub"], successor_jti, payload["fam"])

    record = await repo.get(payload["jti"])
    if record is not None and record.revoked_at is not None:
        if now - record.revoked_at <= datetime.timedelta(
            seconds=settings.REFRESH_REUSE_GRACE_SECONDS
        ):
            candidate = (
                await repo.get(record.successor_jti)
                if record.successor_jti is not None
                else None
            )
            if candidate is not None and _is_live(candidate, now):
                return _remint(candidate)
            live = await repo.live_record(record.family_id, now)
            if live is None:
                raise InvalidRefreshToken()
            await repo.record_successor(payload["jti"], live.jti)
            return _remint(live)
        await repo.revoke_family(payload["fam"], now)
        raise InvalidRefreshToken()

    if record is None:
        await repo.revoke_family(payload["fam"], now)
        raise InvalidRefreshToken()
    raise InvalidRefreshToken()


async def end_session(repo: RefreshTokenRepository, refresh_token: str) -> None:
    try:
        payload = decode_refresh_token(refresh_token)
    except ValueError:
        return
    await repo.revoke_family(payload["fam"], datetime.datetime.now(datetime.UTC))
