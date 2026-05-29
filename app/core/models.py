from pydantic import BaseModel, Field

class IPAddressRange(BaseModel):
    provider_name: str = Field(..., description="Name of the cloud/CDN/WAF provider")
    cidr: str = Field(..., description="Original normalized CIDR notation string")
    start_ip_int: int = Field(..., description="32-bit integer representation of lower range bound")
    end_ip_int: int = Field(..., description="32-bit integer representation of upper range bound")

class LookupResult(BaseModel):
    ip: str
    is_matched: bool
    matched_ranges: list[dict] = []