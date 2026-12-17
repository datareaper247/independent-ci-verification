# Independent CI verification

A build replaces its own browser test with `process.exit(0)`. Will a broken
mobile menu still fail CI?

[The workflow](.github/workflows/check.yml) builds a small site and tests it
on a second runner. Two companion tools check which commit passed and dispose
of a runner after one job.

## Reproduce locally

Use Node 22+, npm, Google Chrome, shasum and Python 3.11+ on Linux or macOS.
The tests need no GitHub credentials or VM. For Chromium, set `CHROME_BIN` to
the browser executable.

```sh
npm ci --ignore-scripts
sh test.sh
python3 -m unittest -v
```

| Example | What to try | Expected result |
| --- | --- | --- |
| [Browser acceptance](verify.mjs) | Change `menu.onclick` to `menu.disabledHandler` in a copy of index.html. | The mobile check fails even though the build's verifier exits zero. |
| [Pull request checks](check_pr.py) | Run `python3 -m unittest -v test_check_pr`. | A push during lookup invalidates the earlier result. |
| [Disposable runner](lima_runner.py) | Run `python3 -m unittest -v test_lima_runner`. | An interrupted registration still triggers both cleanup checks. |

## Browser acceptance

On pull requests, the verifier comes from the base commit. On pushes, it comes
from the pushed commit. Only the site crosses between jobs. The verifier checks
the file list and digest, opens the site at 375 and 1280 pixels, and follows
the trail link. It then disconnects the mobile handler in memory and requires
the specific missing-link assertion. A timeout cannot satisfy the control.

The digest detects transfer errors. The build can still produce bad HTML and
its matching hash. The test only covers this fixture, and someone able to edit
the workflow could remove the check. Keep these jobs unprivileged.

## Pull request checks

Use an authenticated GitHub CLI with read access. Supply the expected PR head
and each required GitHub App ID and check name from trusted policy. For example,
after substituting the values for your repository:

```sh
python3 check_pr.py OWNER/REPO 7 "$HEAD_SHA" --base main \
  --require "$APP_ID:build" --require "$APP_ID:verify"
```

The [checker](check_pr.py) reads the PR, requests the latest check runs for
that exact SHA and rereads the PR. It requires one successful result per
specified name from the expected app. Missing, skipped, duplicate and pending
results block the decision. It refuses incomplete pages rather than guessing.

Exit 0 means the supplied checks passed at observation time. Exit 1 blocks
the change. Exit 2 indicates invalid arguments or a failed lookup.

This tool never merges. It does not discover branch rules, validate workflow
identity, or cover legacy statuses or merge queue commits. Two workflows can
use the same app. The PR can change after the final read. Keep branch
protection enabled and require the expected head on the merge operation.

## Disposable runner

[Run a local Lima smoke test](RUNNER.md) before connecting any runner.
Public CI tests the lifecycle with simulated GitHub and Lima calls. Linux
also runs the guest installation and launch scripts against a stub archive.
A passing suite does not establish that a real VM ran a GitHub job.

These examples use synthetic data and were developed with AI assistance.
