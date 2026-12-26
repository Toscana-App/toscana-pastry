from core.config import settings as app_settings
from data.arca.processor_client import ArcaProcessorClient


def get_arca_processor_client() -> ArcaProcessorClient:
    return ArcaProcessorClient(
        base_url=app_settings.ARCA_PROCESSOR_URL,
        token=app_settings.ARCA_API_TOKEN,
        timeout_seconds=app_settings.ARCA_PROCESSOR_TIMEOUT_SECONDS,
    )
