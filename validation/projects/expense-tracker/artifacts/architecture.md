# Architecture — expense-tracker

## System design

build an Expense Tracker

Conventional layered architecture: a domain core with no IO, a storage layer persisting the domain model, an API layer exposing domain operations over HTTP, and a minimal web client consuming the API.

## Module diagram

```mermaid
graph TD
    domain["domain (backend)"]
    storage["storage (database)"]
    api["api (backend)"]
    web["web (frontend)"]
    storage --> domain
    api --> domain
    api --> storage
    web --> api
```

## Modules

| Module | Lane | Purpose | Depends on | Covers |
|---|---|---|---|---|
| domain | backend | Business logic and invariants for: build an Expense Tracker | - | R1, R2, R3, R4, T2 |
| storage | database | Persistence for the domain model. | domain | T1 |
| api | backend | HTTP API exposing the domain operations. | domain, storage | - |
| web | frontend | Minimal web client over the API. | api | T3 |

## API contracts

| Method | Path | Purpose |
|---|---|---|
| GET | /health | liveness probe |
| GET | /items | list domain items |
| POST | /items | create a domain item |
| PATCH | /items/{id} | update a domain item |
| DELETE | /items/{id} | delete a domain item |

## Database schema

### item
- id: str — unique identifier
- payload: json — domain item fields
- created_at: timestamp
- updated_at: timestamp

Generic store entity; refine per domain in revision.

## Folder structure

```
expense_tracker/domain.py
expense_tracker/storage.py
expense_tracker/api.py
expense_tracker/web/index.html
tests/test_expense_tracker.py
README.md
```

## Deployment plan

1. Package the application with its dependency manifest.
2. Run the test suite; deployment proceeds only from a green build.
3. Serve the API behind a process manager or container runtime.
4. Serve the web client as static files from the same origin.

## Design notes

- Derived by ConventionArchitect: layered monolith convention applied to the PRD; endpoints and schema are conventional CRUD over one item entity.

## Requirements traceability

| Requirement | Statement | Covered by |
|---|---|---|
| R1 | users can record an expense with amount, category, description, and date | domain |
| R2 | users can list expenses and filter them by category and by month | domain |
| R3 | users can see monthly totals and a per-category breakdown | domain |
| R4 | users can set a monthly budget and see when spending exceeds it | domain |
| T1 | persist expenses to a JSON file store | storage |
| T2 | expose the operations through a command-line interface | domain |
| T3 | provide a web page listing expenses with an entry form | web |
