# IP Lookup Service

A FastAPI service that fetches public IP ranges from cloud/CDN providers (AWS, GCP, Cloudflare), stores them locally, and lets you check whether a given IP belongs to any of them.

## 🚀 How to Run the Project

### Option A: Local Python Environment
1. **Clone the repository and enter the directory**:
   ```bash
   cd ip_lookup
   ```

2. **Create and activate a virtual environment**:
   ```bash
   python -m venv venv
   source venv/bin/activate
   ```

3. **Install the dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Run the FastAPI server**:
   ```bash
   uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   ```

### Option B: Docker (Recommended)
Alternatively, use Docker Compose:
```bash
docker-compose up -d --build
```

The API will be accessible at `http://127.0.0.1:8000`. 
**API Docs:** Swagger UI is available at `http://127.0.0.1:8000/docs`.

---

## 🏛️ Architecture Diagram

```mermaid
graph TD
    Client((Client)) -->|HTTP POST /refresh| API[FastAPI App]
    Client -->|HTTP GET /lookup| API
    
    API -->|Lookup Query O log N| DB[(SQLite Database)]
    API -->|Trigger Refresh| Ingest[Ingestion Engine]
    
    Ingest -->|Polymorphic Fetch| AWS[AWS Parser]
    Ingest -->|Polymorphic Fetch| GCP[GCP Parser]
    Ingest -->|Polymorphic Fetch| CF[Cloudflare Parser]
    
    AWS -->|HTTPS GET| AWSEndpoint((AWS Public JSON))
    GCP -->|HTTPS GET| GCPEndpoint((GCP Public JSON))
    CF -->|HTTPS GET| CFEndpoint((Cloudflare Public Text))
    
    Ingest -->|Deduplicate & Bulk Insert| DB
```

---

## 🧪 How to Run Tests

11 test cases covering lookup logic, CIDR boundaries, parser mocking, duplicate handling, and ingestion fault tolerance.

To run the tests:
```bash
# Make sure your virtual environment is activated
source venv/bin/activate

# Execute pytest on the test suite
python -m pytest tests/test_app.py -v
```

## 🔄 How to Refresh IP Data

Hit the `/refresh` endpoint to pull the latest IP ranges from all providers and update the database.

**Using cURL:**
```bash
curl -X POST "http://127.0.0.1:8000/refresh"
```
**Example Response:**
```json
{
  "status": "completed",
  "processed_records": {
    "AWS": 8206,
    "Cloudflare": 15,
    "Google Cloud": 322
  }
}
```

## 🔍 How to Perform Lookup

Use the `/lookup` endpoint to check if an IP address belongs to any of the supported providers.

**Using cURL:**
```bash
curl "http://127.0.0.1:8000/lookup?ip=104.16.10.20"
```
**Example Response (Match found):**
```json
{
  "ip": "104.16.10.20",
  "is_matched": true,
  "matched_ranges": [
    {
      "provider": "Cloudflare",
      "matched_cidr": "104.16.0.0/12"
    }
  ]
}
```

## 🌐 Sources Used

IP ranges are fetched from these public endpoints:
- **AWS**: [https://ip-ranges.amazonaws.com/ip-ranges.json](https://ip-ranges.amazonaws.com/ip-ranges.json)
- **Cloudflare**: [https://www.cloudflare.com/ips-v4](https://www.cloudflare.com/ips-v4)
- **Google Cloud (GCP)**: [https://www.gstatic.com/ipranges/cloud.json](https://www.gstatic.com/ipranges/cloud.json)

---

## 🗄️ Storage/Database Choice

**SQLite** via **SQLAlchemy ORM**. CIDRs are converted to integer start/end boundaries for fast range queries.

### Why SQLite + integer ranges
- **Zero setup**: No external DB server needed. Just works.
- **Integer comparisons are fast**: Converting IPs to integers lets the DB do simple numeric range checks instead of string/regex matching.
- **Composite index**: A B-Tree index on `(start_ip_int, end_ip_int)` keeps lookups at `O(log N)` even with hundreds of thousands of ranges.

### How Lookup Works
When an IP string (e.g., `104.16.10.20`) is provided:
1. The API validates the string and converts it to a standard 32-bit integer.
2. We query the SQLite database for any records where the input integer falls between the `start_ip_int` and `end_ip_int`.
3. The composite index avoids a full table scan — lookups run in `O(log N)`.

### How Refresh Works
1. The `IngestionEngine` loops over each provider parser.
2. Each parser fetches and converts CIDRs into `IPAddressRange` models with integer boundaries.
3. Old data for that specific provider is deleted, then new ranges are bulk-inserted.
4. If a provider fails (e.g., timeout), only that provider's changes are rolled back — the rest continue normally.

### Scaling considerations
- The composite index means lookup time grows logarithmically — going from 10k to 1M ranges barely affects query speed.
- `bulk_save_objects` keeps ingestion fast by batching inserts.
- SQLite can be swapped to PostgreSQL by changing the `DATABASE_URL` env var if needed for production deployments.

---

## 🏗️ Design Decisions

- **Provider interface (`BaseProviderParser`)**: Adding a new provider (e.g., Azure) just means creating a new parser class — no changes to the ingestion engine.
- **Per-provider rollback**: If one provider's fetch fails, the others still commit successfully.
- **Separation of concerns**: Models, DB, API routes, and provider logic are in separate modules.
- **Duplicate handling**: AWS publishes the same CIDR across multiple services/regions. Duplicates are filtered during ingestion and again at the API response level.

## Known Limitations

- **IPv4 Only**: Currently, the system only parses and evaluates IPv4 CIDR blocks and IP queries. Upstream IPv6 prefixes are silently ignored.
- **Refresh Overhead**: The `/refresh` endpoint is synchronous. A slow upstream provider will block the HTTP response until the full refresh loop finishes.
