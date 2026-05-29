import os
from sqlalchemy import create_engine, Column, String, Integer, Index
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./ip_lookup.db")

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False} if "sqlite" in DATABASE_URL else {})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class DbIPRange(Base):
    __tablename__ = "ip_ranges"

    id = Column(Integer, primary_key=True, index=True)
    provider_name = Column(String, nullable=False, index=True)
    cidr = Column(String, nullable=False)
    start_ip_int = Column(Integer, nullable=False)
    end_ip_int = Column(Integer, nullable=False)

Index("idx_ip_range_lookup", DbIPRange.start_ip_int, DbIPRange.end_ip_int)

def init_db():
    Base.metadata.create_all(bind=engine)