import ipaddress
from fastapi import FastAPI, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.database.connection import SessionLocal, init_db, DbIPRange
from app.services.ingestion import IngestionEngine
from app.providers.aws import AWSProviderParser
from app.providers.cloudflare import CloudflareProviderParser
from app.providers.gcp import GCPProviderParser
from app.core.models import LookupResult

app = FastAPI(title="IP Lookup Service", version="1.0.0")

# Create tables if they don't exist yet
init_db()

# DB session dependency
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Provider parsers
PROVIDERS = [AWSProviderParser(), CloudflareProviderParser(), GCPProviderParser()]
ingestion_engine = IngestionEngine(parsers=PROVIDERS)

@app.post("/refresh", summary="Refresh IP range data from all providers")
def refresh_data(db: Session = Depends(get_db)):
    summary = ingestion_engine.execute_refresh(db)
    return {"status": "completed", "processed_records": summary}

@app.get("/lookup", response_model=LookupResult, summary="Check if an IP belongs to a known provider")
def lookup_ip(ip: str = Query(..., example="104.16.10.20"), db: Session = Depends(get_db)):
    # Validate input
    try:
        ip_obj = ipaddress.ip_address(ip)
        if ip_obj.version != 4:
            raise HTTPException(status_code=400, detail="Only IPv4 addresses are currently supported.")
        target_int = int(ip_obj)
    except ValueError:
        raise HTTPException(status_code=400, detail="Provided text is not a standard properly formed IP address.")

    # Find matching ranges
    matches = db.query(DbIPRange).filter(
        DbIPRange.start_ip_int <= target_int,
        DbIPRange.end_ip_int >= target_int
    ).all()

    if not matches:
        return LookupResult(ip=ip, is_matched=False, matched_ranges=[])

    seen = set()
    formatted_matches = []
    for m in matches:
        key = (m.provider_name, m.cidr)
        if key not in seen:
            seen.add(key)
            formatted_matches.append({"provider": m.provider_name, "matched_cidr": m.cidr})

    return LookupResult(ip=ip, is_matched=True, matched_ranges=formatted_matches)