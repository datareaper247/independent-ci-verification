# Independent CI verification

What happens if a build replaces its browser test with an unconditional pass?

The build job does exactly that. Only a tiny HTML site crosses the runner boundary.
A second job checks the exact file list and SHA-256 digest, then drives Chrome at
375 and 1280 pixels. It opens the mobile menu and follows a real link. As a control,
the verifier disconnects the click handler in memory and requires a specific failure.
A missing browser or a generic timeout cannot satisfy that assertion.

Run locally with Node 22+, npm, Google Chrome and shasum installed.

```sh
npm ci --ignore-scripts
sh test.sh
```

Try changing the handler in index.html to a no-op. The first mobile check should
fail with “menu failed to reveal link”. The script also checks a wrong digest and
an extra file. The CI artifact check runs before these local fixture tests.

## Trust boundary

On pull requests the verifier comes from the base commit. On pushes it comes from
the pushed commit. The workflow itself still depends on repository governance.
A contributor who can rewrite the workflow could bypass the job. A build can
supply a matching digest for bad content. The digest checks transfer integrity,
while the browser probes one specific behavior. This educational fixture uses
offline browser contexts and assumes trusted input. Use isolated execution and
independently enforced workflows before considering hostile submissions.

Created with AI assistance using a synthetic site. No external service credentials required.
