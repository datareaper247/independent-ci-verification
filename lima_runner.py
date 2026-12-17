"""Run a smoke test or a single GitHub Actions runner in a disposable Lima VM."""

import argparse
import json
import re
import secrets
import signal
import subprocess
import sys
from pathlib import Path


def command(*args, data=b"", timeout=120):
    result = subprocess.run(args, input=data, capture_output=True, timeout=timeout)
    if result.returncode:
        # Keep guest output and registration details out of host logs.
        raise RuntimeError(f"{args[0]} {args[1]} exited {result.returncode}")
    return result.stdout


def api(path, method="GET", body=None):
    args = ["gh", "api", "--hostname", "github.com", "-X", method, path]
    if body is not None:
        args.extend(["--input", "-"])
    raw = command(*args, data=json.dumps(body).encode() if body else b"")
    if method != "DELETE":
        return json.loads(raw)


def inventory(repo):
    page = api(f"repos/{repo}/actions/runners?per_page=100")
    if page["total_count"] != len(page["runners"]):
        raise RuntimeError("incomplete runner inventory")
    return page["runners"]


def deregister(repo, name):
    path = f"repos/{repo}/actions/runners"
    for runner in inventory(repo):
        if runner["name"] == name:
            api(f"{path}/{int(runner['id'])}", "DELETE")
    if any(r["name"] == name for r in inventory(repo)):
        raise RuntimeError(f"runner still registered: {name}")


def machines():
    return command("limactl", "list", "--quiet").decode().splitlines()


def destroy(name):
    if name in machines():
        command("limactl", "delete", "--force", name)
    if name in machines():
        raise RuntimeError(f"VM still present: {name}")


# Copy the pinned runner archive over stdin, never through a shared directory.
MOUNT_CHECK = """
set -eu
test "$(id -u)" != 0
types=$(findmnt -rn -o FSTYPE)
if printf '%s\\n' "$types" | grep -Eq '^(virtiofs|9p|fuse.sshfs)$'; then
    exit 1
fi
"""
INSTALL = """
mkdir -m 700 "$HOME/actions"
cd "$HOME/actions"
cat > runner.tar.gz
printf '%s  runner.tar.gz\\n' "$1" | sha256sum -c -
tar xzf runner.tar.gz
rm runner.tar.gz
"""
START = """
set -eu
cd "$HOME/actions"
read -r config
exec ./run.sh --jitconfig "$config"
"""


def launch(repo=None, archive=None, digest=None):
    name = "ci-" + secrets.token_hex(8)
    if name in machines():
        raise RuntimeError("VM name collision")
    if repo:
        if not re.fullmatch(r"[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+", repo):
            raise ValueError("use owner/repo")
        if not re.fullmatch("[a-f0-9]{64}", digest or "") or not archive:
            raise ValueError("provide a runner archive and its published SHA-256")
        metadata = api(f"repos/{repo}")
        if metadata["visibility"] != "private" or metadata["full_name"] != repo:
            raise ValueError("use the exact name of a private test repository")
        if inventory(repo):
            raise ValueError("use a dedicated repository with no existing runners")

    print(f"VM and runner name: {name}", flush=True)
    registration_attempted = False
    try:
        command("limactl", "start", "--tty=false", "--plain", "--mount-none",
                f"--name={name}", "template:ubuntu", timeout=600)
        shell = ["limactl", "shell", "--workdir=/tmp", name, "bash", "-c"]
        if not repo:
            command(*shell, MOUNT_CHECK)
            return
        command(*shell, MOUNT_CHECK + INSTALL, "install", digest,
                data=archive.read_bytes(), timeout=300)
        registration_attempted = True
        reply = api(f"repos/{repo}/actions/runners/generate-jitconfig", "POST",
                    {"name": name, "runner_group_id": 1, "labels": [name],
                     "work_folder": "_work"})
        if reply["runner"]["name"] != name or not reply["encoded_jit_config"]:
            raise RuntimeError("unexpected registration response")
        print(f"Dispatch the trusted smoke workflow with label {name}", flush=True)
        config = reply["encoded_jit_config"].encode() + b"\n"
        command(*shell, START, data=config, timeout=900)
    finally:
        try:
            destroy(name)
        finally:
            # GitHub may have registered the runner even if the POST timed out.
            if registration_attempted:
                deregister(repo, name)


def stop(signum, frame):
    raise KeyboardInterrupt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-repo")
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--sha256")
    options = parser.parse_args()
    if not options.private_repo and (options.archive or options.sha256):
        parser.error("runner options require --private-repo")
    signal.signal(signal.SIGTERM, stop)
    try:
        launch(options.private_repo, options.archive, options.sha256)
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
    print("Cleanup verified")
