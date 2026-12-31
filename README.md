# DevOps Release Lab

[![GitHub Actions on main](https://github.com/m1stica1/devops-release-lab/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/m1stica1/devops-release-lab/actions/workflows/ci.yml)

Promote or roll back a release manifest while a Python HTTP service keeps running. The CLI starts a temporary candidate and checks its health over HTTP. If the check fails or times out, the service keeps the current release and the rollback target stays intact.

[Architecture](#architecture) · [Quick start](#quick-start) · [Verified results](#verified-results) · [Scope](#scope-and-limitations)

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

### How it works

1. [The release CLI](release.py) validates a manifest, stages a snapshot in a temporary directory and starts a candidate on a random loopback port.
2. `GET /healthz` must return HTTP 200, the expected version and status `ok`. The probe has a two-second timeout.
3. For a new version, the CLI saves the old manifest as `state/previous.json` and atomically replaces `state/active.json`. [The live service](app.py) reads the active file on each request.
4. Rollback sends the previous manifest through the same checks. Promoting an identical manifest again preserves the rollback target.

## Quick start

Use Python 3.12. The lab uses the standard library and local loopback connections. Docker Compose is optional.

### Run the lab

In one terminal, clone the repository, run the tests, initialize v1 and start the service.

```sh
git clone https://github.com/m1stica1/devops-release-lab.git
cd devops-release-lab
python -m unittest discover -s tests -v
python release.py promote release.json
python app.py --manifest state/active.json
```

In a second terminal, check the current version and promote [v2](examples/v2.json). On Windows PowerShell, use `curl.exe` if `curl` resolves to an alias.

```sh
curl http://127.0.0.1:8080/healthz
python release.py promote examples/v2.json
curl http://127.0.0.1:8080/version
```

Try the [unhealthy candidate](examples/v3-bad.json). **Exit code 1 is expected.** The candidate returns HTTP 503 and the CLI refuses promotion.

```sh
python release.py promote examples/v3-bad.json
```

Confirm that the live service still reports v2, then roll back and check for v1.

```sh
curl http://127.0.0.1:8080/version
python release.py rollback
curl http://127.0.0.1:8080/version
```

Stop the service with Ctrl+C. Git ignores the disposable manifests in `state/`.

### Container option

Stop any local copy using port 8080. Start the [Compose service](compose.yaml) with the same host state.

```sh
python release.py promote release.json
docker compose up --build -d
docker compose ps
curl http://127.0.0.1:8080/healthz
```

Repeat the promotion and rollback commands on the host. Run `docker compose down` when finished.

Compose publishes the service on loopback, runs it as a non-root user, drops capabilities and checks `/healthz`. The container filesystem and state mount are read-only. The [Dockerfile](Dockerfile) uses a Python patch tag. Verify and pin the image digest before production use. Keep credentials out of the lab.

## Verified results

<a name="verification"></a>

### Local verification on 2026-12-30

All **six tests** passed on Windows with Python 3.12.16 and in a disposable Linux container using `python:3.12.16-slim`. The [integration test](tests/test_release.py) queried one running HTTP service through promotion, rejection of the unhealthy candidate and rollback.

### GitHub Actions

<!-- ci:results:start -->

[Run #4](https://github.com/m1stica1/devops-release-lab/actions/runs/52914922406) **passed** on 2026-12-31 UTC at commit [`b001c11`](https://github.com/m1stica1/devops-release-lab/commit/b001c11deee284a71d91490cdf8db416ec3303f2). [Workflow](.github/workflows/ci.yml)

`actions/checkout` v7.0.1 ran on **Node.js 24**. The job log contained no Node.js 20 deprecation warnings.

The [release job](https://github.com/m1stica1/devops-release-lab/actions/runs/52914922406/job/163821004416) passed **all six tests** in `python:3.12.16-slim` on Ubuntu 26.04. The live service kept serving v2 after the candidate returned HTTP 503. Rollback then restored v1.

<!-- ci:results:end -->

| Scenario | Observed result |
| --- | --- |
| Promote v1, then v2 | The live endpoint reported v1, then returned HTTP 200 with v2 and status `ok`. |
| Reject `v3-bad` | The candidate returned HTTP 503. Both manifests stayed byte-for-byte unchanged and the live service still returned v2. |
| Roll back | The live endpoint returned HTTP 200 with v1 and status `ok`. |
| Retry v2 | Repeating the promotion preserved v1 as the rollback target. |
| Simulate a probe timeout | The original v1 manifest remained active. |
| Invalid or missing state | The CLI refused malformed input and a rollback without a previous version. The service returned HTTP 503 for a missing active manifest. |

GitHub Actions and the [GitLab CI configuration](.gitlab-ci.yml) both run the Python suite. Local validation also passed `docker compose config --quiet`. These results cover the Python tests and Compose configuration only. A container deployment and a GitLab run remain unverified.

## Scope and limitations

- The CLI switches JSON manifests. The `healthy` flag simulates an unhealthy release. Application code and container images stay fixed.
- Use one operator at a time. History holds one previous release. Each file replacement is atomic, but the pair can become inconsistent if the process stops between writes.
- These local checks establish behavior under the tested conditions. They provide no uptime or performance guarantee.

### Learning exercise

This AI-assisted lab is a learning project. Trace why HTTP 503 blocks promotion, how atomic replacement prevents partial reads and which version rollback will use. For image deployments, consider immutable digests, serialized releases, external health checks and a durable release history.
