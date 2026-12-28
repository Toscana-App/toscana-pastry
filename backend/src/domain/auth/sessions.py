import datetime
import uuid
from dataclasses import dataclass

from core.config import settings
from domain.auth.logic import (
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
)
from domain.repositories import RefreshTokenRepository


class InvalidRefreshToken(Exception):
    pass


@dataclass(frozen=True)
class SessionTokens:
    access_token: str
    refresh_token: str


async def _issue(
    repo: RefreshTokenRepository, user_id: str, family_id: str, now: datetime.datetime
) -> tuple[SessionTokens, str]:
    jti = uuid.uuid4().hex
    expires_at = now + datetime.timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    await repo.add(jti, user_id, family_id, expires_at)
    return (
        SessionTokens(
            access_token=create_access_token({"sub": user_id}),
            refresh_token=create_refresh_token(sub=user_id, jti=jti, family_id=family_id),
        ),
        jti,
    )


async def start_session(repo: RefreshTokenRepository, user_id: str) -> SessionTokens:
    tokens, _ = await _issue(
        repo, user_id, family_id=uuid.uuid4().hex, now=datetime.datetime.now(datetime.UTC)
    )
    return tokens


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
    if await repo.consume(payload["jti"], now):
        tokens, successor_jti = await _issue(repo, payload["sub"], payload["fam"], now)
        await repo.record_successor(payload["jti"], successor_jti)
        return tokens

    record = await repo.get(payload["jti"])
    if record is not None and record.revoked_at is not None:
        if now - record.revoked_at <= datetime.timedelta(
            seconds=settings.REFRESH_REUSE_GRACE_SECONDS
        ):
            if record.successor_jti is not None:
                return SessionTokens(
                    access_token=create_access_token({"sub": record.user_id}),
                    refresh_token=create_refresh_token(
                        sub=record.user_id,
                        jti=record.successor_jti,
                        family_id=record.family_id,
                    ),
                )
            live = await repo.live_record(record.family_id, now)
            if live is None:
                raise InvalidRefreshToken()
            await repo.record_successor(payload["jti"], live.jti)
            return SessionTokens(
                access_token=create_access_token({"sub": live.user_id}),
                refresh_token=create_refresh_token(
                    sub=live.user_id, jti=live.jti, family_id=live.family_id
                ),
            )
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
