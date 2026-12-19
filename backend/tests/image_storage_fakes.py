"""In-memory ImageStorage for tests (US-IMG-01)."""

from domain.image_storage import validate_storage_key


class InMemoryImageStorage:
    def __init__(self, public_base_url: str = "http://media.test/media") -> None:
        self.public_base_url = public_base_url.rstrip("/")
        self.objects: dict[str, tuple[bytes, str]] = {}

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        self.objects[validate_storage_key(key)] = (bytes(data), content_type)

    async def delete(self, key: str) -> None:
        self.objects.pop(validate_storage_key(key), None)

    async def read(self, key: str) -> bytes:
        return self.objects[validate_storage_key(key)][0]

    def public_url(self, key: str) -> str:
        return f"{self.public_base_url}/{validate_storage_key(key)}"
