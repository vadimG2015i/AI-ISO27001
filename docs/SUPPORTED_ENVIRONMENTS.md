# Supported Environment Matrix

| Component | Supported | Notes |
|---|---|---|
| Python | 3.11+ | `requires-python = ">=3.11"` |
| Operating system | Windows, Linux | Single-host only |
| Database | SQLite (embedded) | WAL mode, foreign keys enforced |
| Application server | Streamlit single process | `--server.headless true` for hosts |
| LLM provider | `mock`, `openai`, `ollama` | `mock` requires no external service |
| Deployment profile | Local Development, Local/Single-Host | See `docs/DEPLOYMENT.md` |
| Containerization | Not required / not provided | Docker is optional and unsupported as a deployment unit |
| Kubernetes / distributed | Not supported | Single-process SQLite architecture |
| Multi-worker SQLite | Not supported | Would require a different database architecture |

## Explicitly out of scope

* Kubernetes, service mesh, distributed tracing backends.
* Multi-node or multi-tenant SaaS deployment.
* Automatic zero-downtime upgrades.
* Cloud-managed database backends.

## Change control

Changing the Python version, dependency versions or the database engine requires
a new deployment/upgrade review; this milestone does not authorize those changes.