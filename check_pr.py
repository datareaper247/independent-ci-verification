"""Read-only check of a pull request against a caller-supplied policy."""

import argparse
import json
import re
import subprocess
import sys


class Blocked(Exception):
    pass


def get(path):
    data = subprocess.check_output(
        ["gh", "api", "--hostname", "github.com", path], timeout=30
    )
    return json.loads(data)


def inspect_pr(repo, number, base, head, required, read=get):
    if not re.fullmatch(r"[\w-]+/[\w.-]+", repo, re.ASCII) or number < 1:
        raise Blocked("invalid repository or PR number")
    if not re.fullmatch("[0-9a-f]{40}", head) or not required:
        raise Blocked("expected a full SHA and at least one check")

    def snapshot():
        pr = read(f"repos/{repo}/pulls/{number}")
        if pr["state"] != "open" or pr["draft"] is not False:
            raise Blocked("PR is closed or a draft")
        if pr["base"]["ref"] != base or pr["head"]["sha"] != head:
            raise Blocked("unexpected branch or commit")
        return pr["base"]["sha"]

    base_sha = snapshot()
    page = read(f"repos/{repo}/commits/{head}/check-runs?filter=latest&per_page=100")
    runs = page["check_runs"]
    if len(runs) != page["total_count"] or len(runs) > 100:
        raise Blocked("incomplete check list")

    for name, app_id in required.items():
        matches = [r for r in runs if r["name"] == name]
        if len(matches) != 1:
            raise Blocked(f"{name}: expected one result, found {len(matches)}")
        run = matches[0]
        if run["head_sha"] != head or run["app"]["id"] != app_id:
            raise Blocked(f"{name}: wrong commit or producer")
        if run["status"] != "completed" or run["conclusion"] != "success":
            raise Blocked(f"{name}: {run['conclusion'] or run['status']}")

    if snapshot() != base_sha:
        raise Blocked("base moved during lookup")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", help="owner/repository")
    parser.add_argument("number", type=int)
    parser.add_argument("head", help="expected PR head SHA")
    parser.add_argument("--base", default="main")
    parser.add_argument("--require", action="append", required=True, metavar="APP_ID:NAME")
    args = parser.parse_args()
    policy = {}
    for spec in args.require:
        app, _, name = spec.partition(":")
        if not app.isdecimal() or int(app) < 1 or not name.strip() or name in policy:
            parser.error("use a positive app ID and unique check name")
        policy[name] = int(app)
    try:
        inspect_pr(args.repo, args.number, args.base, args.head, policy)
    except Blocked as error:
        print(f"Blocked: {error}", file=sys.stderr)
        return 1
    except (OSError, subprocess.SubprocessError, KeyError, ValueError, TypeError) as error:
        print(f"Cannot verify PR: {error}", file=sys.stderr)
        return 2
    print(f"Required checks passed for {args.head}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
