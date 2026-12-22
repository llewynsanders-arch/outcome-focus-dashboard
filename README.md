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
