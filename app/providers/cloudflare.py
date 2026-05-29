import requests
import ipaddress
from app.providers.base import BaseProviderParser
from app.core.models import IPAddressRange

class CloudflareProviderParser(BaseProviderParser):
    @property
    def provider_name(self) -> str:
        return "Cloudflare"

    def fetch_and_parse(self) -> list[IPAddressRange]:
        url = "https://www.cloudflare.com/ips-v4"
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        
        ranges = []
        for line in response.text.strip().split("\n"):
            cidr_str = line.strip()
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