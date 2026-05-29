import pytest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app, get_db
from app.database.connection import Base, DbIPRange
from app.services.ingestion import IngestionEngine
from app.providers.base import BaseProviderParser
from app.providers.aws import AWSProviderParser
from app.core.models import IPAddressRange

@pytest.fixture(scope="function")
def test_db():
    # Setup independent, isolated testing Database per test
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    
    # Inject Mock Data directly matching specific CIDR rules
    # Mock range: 104.16.0.0/12 maps to start: 1745879040, end: 1746927615
    db.add(DbIPRange(provider_name="Cloudflare", cidr="104.16.0.0/12", start_ip_int=1745879040, end_ip_int=1746927615))
    db.commit()
    
    yield db
    
    db.close()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()

@pytest.fixture(scope="function")
def client(test_db):
    def _get_test_db():
        yield test_db
    app.dependency_overrides[get_db] = _get_test_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()

# 1. Valid IP with match
def test_lookup_valid_match(client):
    response = client.get("/lookup?ip=104.16.10.20")
    assert response.status_code == 200
    data = response.json()
    assert data["is_matched"] is True
    assert data["matched_ranges"][0]["provider"] == "Cloudflare"

# 2. Valid IP with no match
def test_lookup_no_match(client):
    response = client.get("/lookup?ip=8.8.8.8")
    assert response.status_code == 200
    data = response.json()
    assert data["is_matched"] is False

# 3. Invalid IP input
def test_lookup_invalid_ip_format(client):
    response = client.get("/lookup?ip=invalid-ip-string")
    assert response.status_code == 400
    assert "not a standard properly formed IP" in response.json()["detail"]

# 4. CIDR matching correctness (boundary testing)
def test_cidr_boundary_first_ip_matches(client):
    response = client.get("/lookup?ip=104.16.0.0")
    assert response.status_code == 200
    data = response.json()
    assert data["is_matched"] is True
    assert data["matched_ranges"][0]["matched_cidr"] == "104.16.0.0/12"

def test_cidr_boundary_last_ip_matches(client):
    response = client.get("/lookup?ip=104.31.255.255")
    assert response.status_code == 200
    data = response.json()
    assert data["is_matched"] is True
    assert data["matched_ranges"][0]["matched_cidr"] == "104.16.0.0/12"

def test_cidr_boundary_one_before_does_not_match(client):
    response = client.get("/lookup?ip=104.15.255.255")
    assert response.status_code == 200
    assert response.json()["is_matched"] is False

def test_cidr_boundary_one_after_does_not_match(client):
    response = client.get("/lookup?ip=104.32.0.0")
    assert response.status_code == 200
    assert response.json()["is_matched"] is False

# 5. Duplicate CIDR handling
@pytest.fixture(scope="function")
def db_with_duplicates():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    # 52.95.110.0/24 -> start: 878669312, end: 878669567
    for _ in range(2):
        db.add(DbIPRange(
            provider_name="AWS",
            cidr="52.95.110.0/24",
            start_ip_int=878669312,
            end_ip_int=878669567,
        ))
    db.commit()
    yield db
    db.close()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()

@pytest.fixture(scope="function")
def client_with_duplicates(db_with_duplicates):
    def _get_test_db():
        yield db_with_duplicates
    app.dependency_overrides[get_db] = _get_test_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()

def test_duplicate_cidr_returns_single_match(client_with_duplicates):
    response = client_with_duplicates.get("/lookup?ip=52.95.110.1")
    assert response.status_code == 200
    data = response.json()
    assert data["is_matched"] is True
    matched_cidrs = [m["matched_cidr"] for m in data["matched_ranges"]]
    assert matched_cidrs.count("52.95.110.0/24") == 1

# 6. Source parser test
def test_aws_parser_extracts_ranges_from_json():
    mock_payload = {
        "prefixes": [
            {"ip_prefix": "3.5.140.0/22", "region": "ap-northeast-2", "service": "AMAZON"},
            {"ip_prefix": "15.230.56.104/31", "region": "us-east-1", "service": "AMAZON"},
        ],
        "ipv6_prefixes": []
    }

    mock_response = MagicMock()
    mock_response.json.return_value = mock_payload
    mock_response.raise_for_status = MagicMock()

    with patch("app.providers.aws.requests.get", return_value=mock_response) as mock_get:
        parser = AWSProviderParser()
        result = parser.fetch_and_parse()

        mock_get.assert_called_once()
        assert len(result) == 2

        assert result[0].provider_name == "AWS"
        assert result[0].cidr == "3.5.140.0/22"
        assert result[0].start_ip_int == 50695168
        assert result[0].end_ip_int == 50696191

        assert result[1].cidr == "15.230.56.104/31"

def test_aws_parser_skips_malformed_cidr():
    mock_payload = {
        "prefixes": [
            {"ip_prefix": "not-a-cidr"},
            {"ip_prefix": "10.0.0.0/8"},
        ]
    }

    mock_response = MagicMock()
    mock_response.json.return_value = mock_payload
    mock_response.raise_for_status = MagicMock()

    with patch("app.providers.aws.requests.get", return_value=mock_response):
        parser = AWSProviderParser()
        result = parser.fetch_and_parse()
        assert len(result) == 1
        assert result[0].cidr == "10.0.0.0/8"

# 7. One source failing should not break the full refresh
class _SuccessfulParser(BaseProviderParser):
    def __init__(self, name: str, cidr: str, start: int, end: int):
        self._name = name
        self._cidr = cidr
        self._start = start
        self._end = end

    @property
    def provider_name(self) -> str:
        return self._name

    def fetch_and_parse(self) -> list[IPAddressRange]:
        return [IPAddressRange(
            provider_name=self._name,
            cidr=self._cidr,
            start_ip_int=self._start,
            end_ip_int=self._end,
        )]

class _FailingParser(BaseProviderParser):
    @property
    def provider_name(self) -> str:
        return "BrokenProvider"

    def fetch_and_parse(self) -> list[IPAddressRange]:
        raise ConnectionError("Simulated network failure")

def test_one_failing_source_does_not_break_refresh():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()

    parsers = [
        _SuccessfulParser("ProviderA", "10.0.0.0/8", 167772160, 184549375),
        _FailingParser(),
        _SuccessfulParser("ProviderC", "172.16.0.0/12", 2886729728, 2887778303),
    ]

    ing = IngestionEngine(parsers=parsers)
    summary = ing.execute_refresh(db)

    assert summary["ProviderA"] == 1
    assert summary["ProviderC"] == 1
    assert summary["BrokenProvider"] == 0

    rows = db.query(DbIPRange).all()
    committed_providers = {r.provider_name for r in rows}
    assert "ProviderA" in committed_providers
    assert "ProviderC" in committed_providers
    assert "BrokenProvider" not in committed_providers

    db.close()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()