import requests
import ipaddress
from app.providers.base import BaseProviderParser
from app.core.models import IPAddressRange

class AWSProviderParser(BaseProviderParser):
    @property
    def provider_name(self) -> str:
        return "AWS"

    def fetch_and_parse(self) -> list[IPAddressRange]:
        url = "https://ip-ranges.amazonaws.com/ip-ranges.json"
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        data = response.json()

        ranges = []
        # Extract IPv4 prefixes
        for prefix in data.get("prefixes", []):
            cidr_str = prefix.get("ip_prefix")
            if cidr_str:
                try:
                    net = ipaddress.ip_network(cidr_str)
                    ranges.append(IPAddressRange(
                        provider_name=self.provider_name,
                        cidr=cidr_str,
                        start_ip_int=int(net.network_address),
                        end_ip_int=int(net.broadcast_address)
                    ))
                except ValueError:
                    continue
        return ranges