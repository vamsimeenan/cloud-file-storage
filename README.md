# Cloud-Based File Storage Application

![CI](https://github.com/vamsimeenan/cloud-file-storage/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.10%20|%203.11%20|%203.12-blue)
![Coverage](https://img.shields.io/badge/coverage-100%25-brightgreen)

A secure file-storage service built with **Flask**. Users register, upload files to cloud object
storage (**AWS S3 or any S3-compatible service such as MinIO**), download them, track storage
usage, and share files through **expiring links**. Backed by an automated test suite and a
GitHub Actions CI/CD pipeline.

## Features

- **Cloud storage backends:** pluggable `StorageBackend` interface with local-disk and S3 implementations, switched by one environment variable.
- **Authentication:** registration and login with salted password hashes and signed, expiring bearer tokens.
- **Per-user isolation:** users can only see, download, share, or delete their own files.
- **Storage quotas:** per-user quota and per-upload size limit, with live usage reporting.
- **Integrity:** SHA-256 checksum stored for every upload.
- **Expiring share links:** signed public links valid from 1 second to 7 days; tampered or expired links are rejected.
- **Safe by design:** filenames sanitised, generated storage keys (no user-controlled paths), path-traversal protection.
- **Web UI:** log in, upload, download, delete, and create share links from the browser.

## Architecture

```
 Browser / API client
        │  (Bearer token)
        ▼
  Flask app ──► SQLite (users, file metadata)
        │
        ▼
  StorageBackend ──► Local disk   or   S3 / MinIO (boto3)
```

## API

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| POST | `/auth/register` | – | Create an account |
| POST | `/auth/login` | – | Get a bearer token |
| POST | `/files` | ✔ | Upload (multipart field `file`) |
| GET | `/files` | ✔ | List your files |
| GET | `/files/<id>/download` | ✔ | Download a file |
| DELETE | `/files/<id>` | ✔ | Delete a file |
| GET | `/usage` | ✔ | Used bytes, quota, file count |
| POST | `/files/<id>/share` | ✔ | Create a share link (`{"expires_in": seconds}`) |
| GET | `/s/<token>` | – | Download via share link |
| GET | `/health` | – | Liveness check |

```bash
curl -X POST localhost:5000/auth/register -H "Content-Type: application/json" \
     -d '{"email":"me@example.com","password":"password123"}'
TOKEN=$(curl -s -X POST localhost:5000/auth/login -H "Content-Type: application/json" \
     -d '{"email":"me@example.com","password":"password123"}' | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
curl -X POST localhost:5000/files -H "Authorization: Bearer $TOKEN" -F "file=@report.pdf"
```

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate
make install
make test        # tests + coverage gate
make lint        # flake8 + black
make security    # bandit
make run         # http://localhost:5000
```

## Run with Docker and S3-compatible storage (MinIO)

```bash
make up          # app on :5000, MinIO console on :9001 (minioadmin / minioadmin)
```

Uploaded files appear as objects in the MinIO `files` bucket.

## Configuration (environment variables)

| Variable | Default | Purpose |
|----------|---------|---------|
| `SECRET_KEY` | random per start | Signs tokens and share links. **Set it in production.** |
| `STORAGE_BACKEND` | `local` | `local` or `s3` |
| `S3_BUCKET`, `S3_ENDPOINT_URL`, `S3_REGION` | – | S3 settings (endpoint only for MinIO etc.) |
| `USER_QUOTA_BYTES` | 50 MB | Per-user quota |
| `MAX_UPLOAD_BYTES` | 10 MB | Max single upload |
| `TOKEN_MAX_AGE` | 86400 | Token lifetime (seconds) |

## CI/CD pipeline

```
push / PR ─► Lint & Security ─► Test matrix (3.10 / 3.11 / 3.12) ─► Docker build & push (main only)
             flake8, black,     pytest + 90% coverage gate           ghcr.io/vamsimeenan/cloud-file-storage
             bandit
```

## Testing

35 tests, 100% coverage: authentication and token expiry, upload validation, quota enforcement,
user isolation, checksums, share-link expiry and tampering, path-traversal protection, and a full
upload → download → delete cycle against a **mocked AWS S3** (`moto`) so cloud behaviour is tested
without cloud credentials.

## Possible extensions

- PostgreSQL instead of SQLite, to run multiple app instances
- Pre-signed S3 URLs so large files bypass the app server
- Multipart/resumable uploads, virus scanning, and file versioning
