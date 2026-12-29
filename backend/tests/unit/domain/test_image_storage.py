import ast
import hashlib
import re
from pathlib import Path

import pytest

from domain.image_storage import product_image_key, validate_storage_key

KEY_PATTERN = re.compile(
    r"^products/(?P<pid>[^/]+)/(?P<hash>[0-9a-f]{16})\.(?P<ext>[a-z]+)$"
)


def test_same_bytes_give_same_key():
    assert product_image_key("p1", b"abc", "png") == product_image_key(
        "p1", b"abc", "png"
    )


def test_other_bytes_give_other_key():
    assert product_image_key("p1", b"abc", "png") != product_image_key(
        "p1", b"abd", "png"
    )


def test_key_format_is_product_folder_hash_and_extension():
    key = product_image_key("prod-123", b"photo-bytes", "webp")
    match = KEY_PATTERN.match(key)
    assert match is not None, key
    assert match["pid"] == "prod-123"
    assert match["hash"] == hashlib.sha256(b"photo-bytes").hexdigest()[:16]
    assert match["ext"] == "webp"


@pytest.mark.parametrize("product_id", ["", "a/b", "..", "a\\b", "../x", "."])
def test_unsafe_product_id_is_rejected(product_id):
    with pytest.raises(ValueError):
        product_image_key(product_id, b"abc", "png")


@pytest.mark.parametrize("ext", ["", "p/ng", "png.", "../x", "PNG"])
def test_unsafe_extension_is_rejected(ext):
    with pytest.raises(ValueError):
        product_image_key("p1", b"abc", ext)


@pytest.mark.parametrize(
    "key",
    [
        "",
        "/etc/passwd",
        "../x.png",
        "products/../x.png",
        "products\\x.png",
        "products//x.png",
        "products/./x.png",
        "products/x.png/",
    ],
)
def test_validate_storage_key_rejects_unsafe_keys(key):
    with pytest.raises(ValueError):
        validate_storage_key(key)


def test_validate_storage_key_accepts_nested_relative_key():
    assert (
        validate_storage_key("products/p1/0123456789abcdef.png")
        == "products/p1/0123456789abcdef.png"
    )


def test_module_has_no_db_or_cloud_imports():
    source = Path(__file__).resolve().parents[3] / "src" / "domain" / "image_storage.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert imported.isdisjoint(
        {"sqlalchemy", "data", "boto3", "botocore", "aioboto3", "api"}
    )
