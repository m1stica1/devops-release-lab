# Local Release & Rollback Lab

A small DevOps learning lab: a dependency-free Python HTTP service, a container definition, CI test jobs for GitHub and GitLab, and an executable local release gate. It demonstrates **candidate → health check → atomic promotion → rollback**, with no credentials, cloud accounts, or production endpoints.

> **Learning lab · Python 3.12 · Docker Compose · GitHub Actions / GitLab CI**  
> Local verification: 6 tests passed. Hosted CI and container validation are separate from these results.

## Architecture

```mermaid
flowchart LR
    A["Candidate manifest"] --> B["Validate & stage"]
    B --> C{"HTTP health probe"}
    C -->|Healthy| D["Atomic active manifest update"]
    C -->|Unhealthy or timeout| E["Keep current release"]
    D --> F["Live HTTP service"]
    G["Previous manifest"] -->|Rollback via same gate| B
```

**What to look for:** a successful candidate becomes active without restarting the live service, an unhealthy candidate leaves the current release unchanged, and rollback reuses the health gate.

[Run locally](#run-the-lab) · [Container option](#container-option) · [Implementation](#how-it-works) · [Verification](#verification)

## Run the lab

Requirements: Python 3.12; Docker + Compose is optional. No pip dependencies.

```sh
python -m unittest discover -s tests -v
python release.py promote release.json
python app.py --manifest state/active.json
```

In another terminal (use `curl.exe` on Windows PowerShell if needed):

```sh
curl http://127.0.0.1:8080/healthz  # v1, ok
python release.py promote examples/v2.json
curl http://127.0.0.1:8080/version  # v2, ok
python release.py promote examples/v3-bad.json  # returns exit 1 / HTTP 503
curl http://127.0.0.1:8080/version  # still v2
python release.py rollback
curl http://127.0.0.1:8080/version  # v1, ok
```

Stop the service with Ctrl+C. `state/` contains disposable local manifests and is not tracked by Git.

## Container option

First initialize the local release state with `python release.py promote release.json`. Then run:

```sh
docker compose up --build -d
docker compose ps
curl http://127.0.0.1:8080/healthz
# Run the same promotion and rollback commands above from the host.
docker compose down
```

Compose publishes only loopback, uses a non-root service user, a read-only filesystem and a read-only state directory mount, drops capabilities, and defines a health check. Do not mount real credentials into this lab. The Python base image is patch-version tagged, not digest-pinned; verify and pin its digest before production use.

## How it works

1. `release.py` reads and validates a candidate manifest, copies it into private temporary staging, and starts the same HTTP service on an ephemeral loopback port.
2. Promotion requires a real HTTP 200 response with the candidate version and healthy status. A failed or timed-out probe has no effect on active or previous manifests.
3. The known previous release is retained; the active manifest is replaced atomically within one directory. The running service reads the active manifest for each request.
4. Rollback revalidates the previous manifest and promotes it through the same gate.

This is **manifest promotion**, not a container-image/code rollout. The health flag intentionally models a failing artifact. Single local operator only: concurrent promotions are unsupported; history is one release deep, and the previous/active pair is not a crash-atomic transaction. No availability, performance, or production safety claim is made. Real delivery would require immutable images, a trusted deployment target, serialization, readiness and external probes, and a durable release journal. CI jobs run the local test suite only; they do not deploy or use deployment credentials.

## Verification

Local Python 3.12.16 run: **6 tests passed**. The integration test exercises the CLI and real loopback HTTP endpoint: v1 → v2 → rejected unhealthy candidate (v2 remains active) → rollback to v1, without restarting the live service. Other tests cover invalid manifest, missing active release, missing rollback target, idempotent retry, and probe timeout. Docker and hosted CI were not executed in the development environment; their configurations are provided for independent verification.

## Learning exercise

AI-assisted learning lab. Run it yourself and be able to explain why an HTTP 503 prevents promotion, why atomic rename avoids partial reads, what the previous manifest contains, and how you would replace this teaching model with a genuine immutable-image rollout. Do not represent this as paid production experience.
