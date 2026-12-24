# outcome-focus-dashboard
Mobile-first outcome and time management dashboard.

### Milestone regression tests

The tests load `index-v133.html` directly in fresh Playwright browser contexts.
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

### V1.33 beta candidate

Open `index-v133.html` in a private, trusted browser profile. The V1.32
page and root entry point are unchanged. Earlier versions still show legacy
data on shared profiles. Signing out of V1.33 does not sign out of older pages.
Sign Out opens a review. If changes are unverified, stay signed in to save
them or download a private backup and verify it before confirming. Choosing
to discard changes can permanently lose edits that exist only in this browser.
Confirmation clears the signed-in account's V1.33 planner, sync state and
session across tabs. Guest data, V1.32 records, downloaded files and cloud
backups remain. After signing back in, choose Restore Cloud Data to This
Device before editing. Automatic sync must be enabled again. Offline logout
cannot guarantee server revocation. Session expiry hides the account without
discarding its unsaved cache. Sign in again to recover it and sign out
explicitly to remove the copy.

1. On a trusted device, pause older sync clients. Export and verify the
   V1.32 backup before signing out and closing old tabs. Protect downloaded
   JSON files as private unencrypted data.
2. Sign into the correct V1.33 account. Preserve any existing device and
   cloud versions separately before choosing which to use. If the cloud copy
   is authoritative, use Restore Cloud Data on a fresh profile.
3. For file migration, save a safety copy, select a trusted export and review
   the destination. Legacy files have no verified owner. The owner field on
   newer exports prevents accidental mix-ups, not deliberate file tampering.
   Restore replaces the active profile's data. Staging requires space for
   both copies. Free space outside planner storage if the restore fails.
4. Check outcomes, habits, dated history and linked completion. Sync stays
   off after manual restore. Upload only after reconciling differences.
   Automatic sync requires identical copies and pauses on conflicting edits.
5. To back out, pause sync and export V1.33 first. V1.32 can still open its
   original unscoped data on a trusted profile. It will not include subsequent
   V1.33 changes. Keep both backups and avoid concurrent edits across versions.

Before beta, verify production settings with read-only metadata access.
`review/privacy.sql` checks table flags, columns, client grants and policy
presence. It does not certify the policy expressions. Review ownership rules
for reads, inserts and updates in the project console and verify email
confirmation, account isolation, sync and cleanup with two dedicated accounts.
Never run the disposable schema on a hosted database.
