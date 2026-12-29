"""get_image_storage picks the adapter from IMAGE_STORAGE (US-IMG-01, US-IMG-04 T3)."""

import pytest

import api.v1.products.dependencies as deps
from core.config import settings
from data.storage.local_image_storage import LocalImageStorage
from data.storage.s3_image_storage import S3ImageStorage


@pytest.fixture(autouse=True)
def _fresh_client_cache():
    deps.cached_s3_client.cache_clear()
    yield
    deps.cached_s3_client.cache_clear()


def _use_s3(monkeypatch):
    for name, value in {
        "IMAGE_STORAGE": "s3",
        "S3_ENDPOINT_URL": "http://garage.internal:3900",
        "S3_REGION": "garage",
        "S3_BUCKET": "fotos.tienda.example.com",
        "S3_ACCESS_KEY_ID": "GKexample",
        "S3_SECRET_ACCESS_KEY": "secret-example",
        "S3_ADDRESSING_STYLE": "path",
        "MEDIA_PUBLIC_BASE_URL": "https://fotos.tienda.example.com",
    }.items():
        monkeypatch.setattr(settings, name, value)


def test_local_storage_by_default(monkeypatch):
    monkeypatch.setattr(settings, "IMAGE_STORAGE", "local")
    assert isinstance(deps.get_image_storage(), LocalImageStorage)


def test_s3_storage_uses_the_configured_client_bucket_and_public_domain(monkeypatch):
    _use_s3(monkeypatch)
    built = []

    def fake_build(**kwargs):
        built.append(kwargs)
        return object()

    monkeypatch.setattr(deps, "build_s3_client", fake_build)

    storage = deps.get_image_storage()

    assert isinstance(storage, S3ImageStorage)
    assert storage.bucket == "fotos.tienda.example.com"
    assert storage.public_url("products/p/0123456789abcdef.webp") == (
        "https://fotos.tienda.example.com/products/p/0123456789abcdef.webp"
    )
    assert built == [
        {
            "endpoint_url": "http://garage.internal:3900",
            "region": "garage",
            "access_key_id": "GKexample",
            "secret_access_key": "secret-example",
            "addressing_style": "path",
        }
    ]


def test_s3_client_is_built_once_and_reused(monkeypatch):
    _use_s3(monkeypatch)
    built = []
    monkeypatch.setattr(
        deps, "build_s3_client", lambda **kw: built.append(kw) or object()
    )

    first = deps.get_image_storage()
    second = deps.get_image_storage()

    assert len(built) == 1
    assert first.client is second.client


def test_unknown_storage_fails(monkeypatch):
    monkeypatch.setattr(settings, "IMAGE_STORAGE", "gcs")
    with pytest.raises(RuntimeError, match="IMAGE_STORAGE"):
        deps.get_image_storage()
