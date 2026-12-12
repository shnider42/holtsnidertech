# Daily Flyer project catalog

HoltsniderTech reads the catalog published at
`https://dfe-directory.onrender.com/projects.json`. The maintained source is
`apps/directory/projects.json` on the `feat/dfe-directory` branch of
`shnider42/daily_flyer`. Project descriptions, release notes, creation dates,
device guidance and launch destinations belong in that source.

<!-- catalog-snapshot:start -->
The bundled fallback contains **70 projects**, normalized from
[directory commit `b9cf324`](https://github.com/shnider42/daily_flyer/commit/b9cf3243e1d92e0bf7630a9e43207dc476d5c477).
Its **69 distinct covers** are fitted from that same commit's artwork.
The snapshot is a recovery copy, not a separate catalog to maintain.
<!-- catalog-snapshot:end -->

`app/static/data/dfe-projects.json` supplies an immediately available startup
fallback. New canonical metadata reaches the live site through its background
refresh. Artwork is packaged locally and is refreshed with the maintenance
command below; it does not require a live image request to the Directory.

## Application API

```python
from app.project_catalog import get_projects, get_featured_projects

projects = get_projects()
featured_projects = get_featured_projects(projects)
project_count = len(projects)
```

`get_projects()` returns a fresh list of canonical project dictionaries. The
featured function selects `dayboard`, `mayhem-managed`, `infierno`, and
`irish-today` in that order, adding local `focus` and `context` text. This
business-facing selection is separate from the Directory's approved weekly
Featured pool. Canonical metadata and that pool's eligibility remain intact.

Each normalized record has an HTTPS `url`: its app URL when supplied, otherwise
its `sourceUrl`. Source-only records retain `linkKind: "source"` so the interface
can label them appropriately. An app may omit `sourceUrl`; that field normalizes
to `null`. At least one valid destination is required, and a supplied nonempty
URL must be HTTPS. Removed projects are skipped; new valid projects appear in
the full catalog automatically. Pass an existing list to keep a page's count
and featured items on the same snapshot, or omit it to read the current cache.

Supported optional metadata includes `updatedAt` (an ISO calendar date),
`updateSummary`, `updateSource` (HTTPS), and
`device: {best: "desktop" | "mobile" | "both", note}`. Invalid optional fields
are dropped without replacing an otherwise valid record. Creation dates remain
separate: `createdAt`, `datePrecision` and `dateSource` are not rewritten when a
project is updated or newly discovered.

## Refresh and availability

- The first request returns the checked-in snapshot and starts a daemon refresh.
- Each process allows only one refresh at a time. Network work never runs in the
  page request, and readers keep using their last valid snapshot.
- Successful refreshes are cached for 15 minutes. Failures back off from one
  minute to five minutes. The next request after the interval starts a refresh.
- The fetch has a three-second socket timeout and a 512 KiB body limit. Only the
  fixed public URL is requested; redirects are rejected.
- A catalog must contain 1–512 valid records, unique safe IDs, supported types,
  safe artwork keys, bounded text/lists, HTTPS destinations, and valid creation
  dates. An invalid required field rejects the entire update.
- Gunicorn workers cache independently. Restarting returns them to the bundled
  snapshot until their next successful refresh.

There are no directory writes, scheduled jobs, account credentials, or
per-project uptime requests in this integration. Public catalog entries remain
the existing curated selection; this integration does not discover private
experiences, preview services, backend services or excluded projects.

## Refresh the bundled catalog and covers

Use Python 3 and Node.js with an existing checkout of `shnider42/daily_flyer`.
Fetch and review the desired Directory commit, then use its full commit SHA:

```sh
python scripts/sync_dfe_catalog.py \
  --source-dir /path/to/daily_flyer \
  --revision REVIEWED_40_CHARACTER_COMMIT_SHA
```

The helper reads `projects.json` and `artwork.js` from that exact Git commit,
ignoring uncommitted checkout contents. It normalizes the snapshot with this
application's validator, checks that every catalog artwork key has a canonical
design, and generates all referenced SVG covers. It updates the source pin
above. Its work is local: it neither fetches, commits, pushes nor deploys.

To check the generated files without changing them, repeat the command with
`--check`. This compares the normalized catalog, every generated cover, and the
documentation's source pin byte for byte. All output is deterministic for the
reviewed commit and this site's validator. Review the generated diff alongside
the application's catalog tests before committing the refreshed bundle.

The covers come from the Directory's original vector artwork, with each complete
640-by-420 design fitted into a 640-by-300 frame. Palette-matched side margins
retain every label and illustration without cropping or stretching. The covers
are decorative artwork, not screenshots. Two canonical projects may intentionally
share a cover key, such as the Farwake entries.

The separate `project.svg` is a neutral local fallback for a new or renamed
artwork key that has not yet been bundled. It never borrows another project's
name or identity. Updating metadata can therefore display a new project
immediately; the next reviewed artwork refresh adds its own cover. The helper
preserves the neutral fallback and does not delete unrelated local assets.

## Site integration

`/projects` is the native portfolio directory. It provides server-rendered
category/search/sort results, with browser enhancements for saved projects,
cover/list views, shared filter URLs, and copying launch links. It starts with
all project types and **Recently updated** sorting. Projects without a verified
update date use their original creation date as the sorting fallback and display
an **Added** date, rather than implying a new release. Original newest/oldest
creation-date sorting remains available. Search includes published update notes.

The homepage presents Dayboard, Mayhem Managed, Infierno Liberado and Irish Today
as examples of planning, client work, source handling and information publishing.
HoltsniderTech supplies the service context and project enquiry path; the linked
DFE applications retain their own product experiences. Device guidance and dated
release summaries help visitors choose an appropriate example.

Dayboard's December 12, 2026 release supports browser-local boards and optional
private-account sync across devices. Shared team boards remain disabled in its
deployed configuration. Mayhem Managed consumes the same task and board modules
for client project work; sharing code does not synchronize personal boards with
client records. This catalog integration adds neither a HoltsniderTech account
system nor access to private Dayboard or Mayhem Managed workspaces.

Saved projects are local to this site's browser storage. Each application's
accounts, data permissions and deployments remain its own responsibility.

Run the offline application checks with
`python -m pytest tests/test_project_catalog.py -q`.
