# outcome-focus-dashboard
Mobile-first outcome and time management dashboard.

### Milestone regression tests

The tests load `index-v132.html` directly in fresh Playwright browser contexts.
They use synthetic data, block service workers and abort requests outside the
local fixture. No server, account or cloud credentials are required.

```sh
python -m pip install playwright==1.56.0
python -m playwright install chromium
python -B -m unittest discover -s tests -v
```

Set `CHROMIUM_PATH` to use an existing Chromium executable instead of downloading one.

### Isolated cloud integration suite

With the Playwright dependencies above and a local Docker daemon, run
`python -B tests/cloud/run.py`. It launches temporary PostgreSQL, Supabase
Auth (email auto-confirmed) and PostgREST containers, creates two synthetic
accounts and routes browser requests to loopback services only. Cleanup removes
the test containers and their volumes. No production configuration is needed.
The SQL in `tests/cloud/schema.sql` models the client contract for these tests
only. It does not describe or verify the hosted policies.

Account-specific browser storage keeps guest data and signed-in data separate.
Earlier unscoped records stay untouched. Before upgrading, export the previous
version's data on a trusted device. Sign into the correct account and restore
a verified backup before uploading. Browser storage is not encrypted, so use
separate browser profiles on shared devices.
