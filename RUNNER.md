# One job per Lima VM

## Local smoke test

Install Lima with Linux virtualisation support and Python 3.11+. Run as an
ordinary user. The first boot may download an Ubuntu image.

```sh
python3 lima_runner.py
```

The script prints a unique name, starts a plain VM without shared folders,
checks the guest user and common shared filesystem types, deletes the VM and
checks the inventory. This path makes no GitHub API calls.

## Optional live run

Use an empty **private** test repository under your control with no runners,
untrusted contributors, other workflows, or valuable secrets. Never attach
this runner to the public example repository. A label helps select a job,
but another workflow could also request the runner.

Add this file as `.github/workflows/smoke.yml` on the private default branch:

```yaml
name: Disposable smoke
on:
  workflow_dispatch:
    inputs:
      label:
        required: true
        type: string
permissions: {}
jobs:
  smoke:
    runs-on: ${{ inputs.label }}
    timeout-minutes: 2
    steps:
      - run: |
          test "$(id -u)" != 0
          uname -sm
```

Authenticate the host's GitHub CLI with permission to administer repository
runners. Download the [official Linux runner archive](https://github.com/actions/runner/releases)
for the guest architecture and copy the published SHA-256 for that release.
The example assumes the default runner group ID 1 and a compatible Ubuntu image.

```sh
python3 lima_runner.py --private-repo OWNER/REPO \
  --archive "$ARCHIVE" --sha256 "$PUBLISHED_SHA256"
```

Wait for the dispatch prompt. From a second terminal run:

```sh
gh workflow run smoke.yml -R OWNER/REPO -f label=ci-REPLACE_WITH_PRINTED_NAME
```

The host sends the archive over stdin. The guest verifies it before extraction.
The host then requests a [just-in-time registration](https://docs.github.com/en/rest/actions/self-hosted-runners#generate-jit-configuration-for-a-repository-runner)
and sends the configuration over stdin. The guest runner receives it as a
command argument. Treat the guest as sensitive until it is destroyed.

Check the Actions job log for the printed runner name and Linux architecture.
The host's cleanup message says nothing about whether the job passed.
The runner has a 15-minute window including queue time. Cancel a stranded
workflow before retrying.

## Failure checks

The host tries both cleanup operations even if VM deletion fails or a
registration response is lost. Each cleanup checks inventory again.
A hard kill, delayed registration or API outage can leave resources behind.
After an interruption inspect both lists:

```sh
limactl list
gh api repos/OWNER/REPO/actions/runners --jq '.runners[] | [.id, .name]'
```

Match the printed name exactly. Remove only that VM with
`limactl delete --force NAME` and that registration under Settings → Actions →
Runners. Recheck both lists. A stale registration or an unverified VM is a
failed cleanup. This example does not run a background reconciler.
