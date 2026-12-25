"""Single-operator local release promotion; never contacts an external host."""
import argparse
import json
import os
import tempfile
import threading
from pathlib import Path
from urllib.request import build_opener, ProxyHandler

from app import load_release, make_server


# Explicitly bypass inherited proxy settings: health probes are loopback-only.
OPENER = build_opener(ProxyHandler({}))


def probe(manifest):
    """Start real HTTP candidate on an OS-assigned loopback port and probe it."""
    with make_server("127.0.0.1", 0, manifest) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        try:
            with OPENER.open(f"http://127.0.0.1:{server.server_port}/healthz", timeout=2) as response:
                body = json.load(response)
                if response.status != 200 or body != {"version": load_release(manifest)["version"], "status": "ok"}:
                    raise ValueError("candidate health response mismatch")
        finally:
            server.shutdown()
            thread.join()


def atomic_json(path, value):
    """Publish a whole manifest with one same-directory atomic rename."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as output:
        temporary = Path(output.name)
        try:
            json.dump(value, output)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
            os.chmod(temporary, 0o644)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def promote(candidate, directory):
    """Snapshot candidate once, check health, then switch the active manifest."""
    directory.mkdir(parents=True, exist_ok=True)
    active = directory / "active.json"
    previous = directory / "previous.json"
    value = load_release(candidate)
    # The candidate is immutable for this operation, even if its source changes.
    with tempfile.TemporaryDirectory(dir=directory) as staging:
        manifest = Path(staging) / "candidate.json"
        atomic_json(manifest, value)
        probe(manifest)
        if active.exists():
            old = load_release(active)
            if old["version"] == value["version"]:
                if old != value:
                    raise ValueError("cannot reuse version with different content")
                return value["version"]
            atomic_json(previous, old)
        atomic_json(active, value)
    return value["version"]


def rollback(directory):
    previous = directory / "previous.json"
    if not previous.exists():
        raise ValueError("no previous release")
    return promote(previous, directory)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=Path("state"))
    commands = parser.add_subparsers(dest="command", required=True)
    deploy = commands.add_parser("promote")
    deploy.add_argument("manifest", type=Path)
    commands.add_parser("rollback")
    args = parser.parse_args()
    try:
        version = promote(args.manifest, args.state) if args.command == "promote" else rollback(args.state)
    except (OSError, ValueError) as error:
        parser.exit(1, f"release refused: {error}\n")
    print(f"active release: {version}")


if __name__ == "__main__":
    main()
