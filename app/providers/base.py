from abc import ABC, abstractmethod
from app.core.models import IPAddressRange

class BaseProviderParser(ABC):
    """Base class that all provider parsers must implement."""
    @property
    @abstractmethod
    def provider_name(self) -> str:
        pass

    @abstractmethod
    def fetch_and_parse(self) -> list[IPAddressRange]:
        """Fetch IP ranges from the provider and return them as a list."""
        pass