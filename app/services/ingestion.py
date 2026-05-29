import logging
from sqlalchemy.orm import Session
from app.database.connection import DbIPRange
from app.providers.base import BaseProviderParser

logger = logging.getLogger(__name__)

class IngestionEngine:
    def __init__(self, parsers: list[BaseProviderParser]):
        self.parsers = parsers

    def execute_refresh(self, db: Session) -> dict[str, int]:
        results_summary = {}

        for parser in self.parsers:
            try:
                # Fetch from source
                logger.info(f"Starting ingestion refresh for {parser.provider_name}")
                parsed_ranges = parser.fetch_and_parse()

                if not parsed_ranges:
                    logger.warning(f"No ranges fetched from provider: {parser.provider_name}")
                    continue

                # Wipe old data for this provider before re-inserting
                db.query(DbIPRange).filter(DbIPRange.provider_name == parser.provider_name).delete()

                # Deduplicate and bulk insert
                seen_cidrs = set()
                db_records = []
                for r in parsed_ranges:
                    if r.cidr not in seen_cidrs:
                        seen_cidrs.add(r.cidr)
                        db_records.append(
                            DbIPRange(
                                provider_name=r.provider_name,
                                cidr=r.cidr,
                                start_ip_int=r.start_ip_int,
                                end_ip_int=r.end_ip_int
                            )
                        )
                db.bulk_save_objects(db_records)
                db.commit()

                results_summary[parser.provider_name] = len(db_records)
                logger.info(f"Refreshed {len(db_records)} ranges for {parser.provider_name}")

            except Exception as e:
                db.rollback()
                logger.error(f"Refresh failed for {parser.provider_name}: {str(e)}")
                results_summary[parser.provider_name] = 0

        return results_summary