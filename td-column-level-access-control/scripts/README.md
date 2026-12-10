# Offline audit tools (Python standard library only)

These tools never authenticate, make network calls, execute SQL, apply tags/policies,
or retain raw sample values. Python 3.9+; no installation or third-party packages.
Run with `-B -I`: no bytecode files, isolated interpreter. Paths below are relative
to this skill directory. Keep audit inputs/outputs private.

## Commands

```sh
python3 -B -I scripts/audit_state.py init --state /tmp/demo-audit.json --account fictitious-account --region fictitious-region
python3 -B -I scripts/audit_state.py import-inventory --state /tmp/demo-audit.json --account fictitious-account --region fictitious-region --input examples/inventory.json
python3 -B -I scripts/audit_state.py pending --state /tmp/demo-audit.json --account fictitious-account --region fictitious-region --database demo_alpha
python3 -B -I scripts/audit_state.py update --state /tmp/demo-audit.json --account fictitious-account --region fictitious-region --input examples/sample-update.json
python3 -B -I scripts/audit_state.py update --state /tmp/demo-audit.json --account fictitious-account --region fictitious-region --input examples/metadata-update.json
python3 -B -I scripts/audit_state.py validate --state /tmp/demo-audit.json --account fictitious-account --region fictitious-region
python3 -B -I scripts/audit_state.py report --state /tmp/demo-audit.json --account fictitious-account --region fictitious-region
python3 -B -I scripts/export_report.py --snapshot examples/demo_snapshot.json --output /tmp/demo-audit.xlsx
python3 -B -I scripts/export_report.py --snapshot examples/demo_snapshot.json --output /tmp/demo-audit.xlsx --version
python3 -B -I -m unittest discover -s tests -v
```

`audit_state.py COMMAND --state PATH --account TEXT --region TEXT`

- `init`: create a new empty ledger; never overwrite an existing file.
- `import-inventory --input PATH`: import the inventory contract below.
- `update --input PATH`: apply one table-stage patch OR an account collection patch.
- `pending [--stage STAGE]`: return incomplete known present tables, next incomplete
  stage, identity/fingerprint, and each column's sample status. `--stage` filters
  rows by that stage's incompleteness; `stage` in each result remains the next
  incomplete prerequisite.
- `validate`: reject inconsistent/falsely completed ledgers; print counts.
- `report`: validate and print the same JSON coverage/count summary, not an XLSX.
- Repeat `--database DB` to filter inventory imports, table updates, pending rows,
  and summary counts. Account collection updates reject DB filters. `init` is
  account-bound, not a persistent DB filter; supply filters on later commands.

All commands require the account and region; payloads must contain the identical
`target`. CLI errors exit 1 without persisting an invalid change. CLI usage errors
exit 2. The exporter takes the ledger JSON itself as `--snapshot` (not `report`
stdout or arbitrary TD API JSON). It also accepts a reviewed copy of a ledger.

`export_report.py --snapshot PATH --output NEW.xlsx [--version]`

Existing output is never changed. With `--version`, an occupied `demo.xlsx` becomes
`demo_v002.xlsx`, then `_v003`, etc.; the first unoccupied name is chosen atomically.
Parent directories must exist. Both tools use private temporary files in the output
directory; atomic publication uses local filesystem rename/hard-link operations.
The ledger writer uses `PATH.lock` to reject simultaneous writers. After a crash,
remove a stale lock only after confirming no writer is active; no automatic unlock.

## Exact JSON contracts (format version 1)

UTF-8 JSON objects; IDs, account IDs, regions, types and names are **strings**.
Unknown object keys are rejected rather than silently retaining raw payloads.
Do not embed raw records in identifiers, reasons, evidence or other text fields.
There is no raw-value field and no automated PII detector for free text.

An **evidence** field is an array of nonempty reference strings, e.g.
`["synthetic:review-001"]`; use redacted artifact references/job IDs in actual audits,
not result rows, query output, secrets or unredacted error messages.

A **stage marker** is `{"status":"unknown","evidence":[]}`. Stage and collection
statuses: `unknown | pending | in_progress | complete | error`. `complete` requires
nonempty evidence. Unknown/uncollected is never equivalent to clear, empty, denied
or complete.

### Inventory input

```json
{
  "target": {"account_id":"fictitious-account","region":"fictitious-region"},
  "status":"complete",
  "evidence":["synthetic:inventory-001"],
  "tables":[
    {"database":"demo_alpha","name":"members","table_id":"fictitious-table-a",
     "columns":[{"name":"time","type":"long"},
                {"name":"contact_token","type":"string"}]}
  ]
}
```

Required fields are exactly those above. Inventory status is
`complete | partial | error`; evidence must be nonempty for every import. Partial
and error imports may contain individually collected tables and never remove missing
tables. Only `complete` marks omitted tables absent, within the requested DB filter
(or all DBs if no filter). Use `partial` unless that inventory scope was exhaustive.
A filtered complete import means only that scope, not the whole account.

Identity is `(database, name)` plus **table_id and schema_fingerprint**. The fingerprint
is lowercase SHA-256 of UTF-8 JSON from `[[name,type],...]`, using
`ensure_ascii=True, separators=(',', ':')`, retaining column order and exact type
text. Obtain it from `pending` instead of calculating manually. Unchanged ID/schema
preserves all progress. Changed ID, changed schema, removal or reappearance resets
all downstream stages, column sample/classification/tag metadata and table lineage,
remediation/verification. Associated engine observations become `not_run` (evidence
is retained). Changing back to the old schema cannot revive a previous observation.

### Table-stage update input

```json
{
  "target":{"account_id":"fictitious-account","region":"fictitious-region"},
  "database":"demo_alpha", "name":"members",
  "table_id":"fictitious-table-a", "schema_fingerprint":"COPY_FROM_PENDING",
  "stage":"sample", "status":"complete",
  "evidence":["synthetic:sampling-reviewed"],
  "columns":[
    {"name":"time","sample":{"status":"complete","evidence":["synthetic:no-values"]}},
    {"name":"contact_token","sample":{"status":"empty","evidence":["synthetic:empty-result"]}}
  ]
}
```

Required: `target,database,name,table_id,schema_fingerprint,stage,status,evidence`.
Optional: `columns` or `items`, as allowed below. Stale ID/fingerprint is rejected.
Columns are merged by name, enabling per-column retries; an unknown column is an
error. `items` replaces that stage's entire metadata list.

Stages, in prerequisite order:
`inventory → sample → classification → lineage → remediation → tagging → verification`.
Use inventory import for the first stage. Marking any stage complete requires all
prior stages complete and evidence. Updating a stage invalidates every later stage
and its stage-specific records. Updates before verification also invalidate engine
observations for that table; a verification checklist update preserves them. Updating
sampling clears classifications and tags; updating classification clears tags.
Other existing column metadata remains a last observation, not fresh verification.

- **sample**: `columns:[{name,sample:{status,evidence}}]`. Column sample statuses:
  `unknown | pending | complete | empty | error`; complete/empty require evidence.
  Table sample complete requires all columns complete/empty. No values are stored.
- **classification**:
  `columns:[{name,classification:{status,evidence,candidates:[...]}}]`.
  Statuses: `unknown | candidate | clear | error`. Each candidate allows exactly
  `{tag,reason,confidence,evidence}`; `tag` is required, optional reason/confidence
  are strings, evidence is a reference array. Classification evidence is required
  for candidate/clear; candidate requires a nonempty candidates list. Clear requires
  completed/empty sampling and zero candidates. Table classification complete
  requires every column candidate/clear, not unknown. Clear is a reviewed result for
  the checked scope, not a guarantee that PII does not exist.
- **lineage**: `items:[{source,destination,kind,status,evidence}]`.
- **remediation**: `items:[{column,action,status,evidence}]`.
  Both item statuses: `unknown | pending | complete | error | not_applicable`.
  Complete/not_applicable items require evidence. Empty lists are allowed with
  complete stage evidence explaining no observed lineage/no required remediation.
- **tagging**: `columns:[{name,tags:["demo-contact"]}]`. These are observed tag names,
  separate from classification candidates. Stage evidence must explain review.
- **verification**: `items:[{column,scenario,expected,actual,status,evidence}]`.
  Item statuses: `unknown | not_run | pass | fail | error | not_applicable`.
  Complete stage requires at least one item, all pass/not_applicable with evidence.
  These checks do not establish account-wide effective permissions. Record actual
  user/engine observations in `collections.engine_tests` below.

### Account collection update input

```json
{
  "target":{"account_id":"fictitious-account","region":"fictitious-region"},
  "collections":{
    "tags":{"status":"complete","evidence":["synthetic:tags"],"items":[
      {"tag_id":"fictitious-tag-a","name":"demo-contact","evidence":["synthetic:tag"]}
    ]}
  },
  "unresolved":["Synthetic unresolved item"]
}
```

`target,collections` required; `unresolved` is an optional array of nonempty strings
that replaces the prior list. Include only the collections being updated. Each
collection has exactly `status,evidence,items`, and replaces its previous contents.
Updating collections other than engine_tests resets table verification stages and
invalidates earlier engine observations unless engine_tests is supplied in the same
patch (a coherent reviewed snapshot). Record collection inputs and engine observations
first, then complete table verification checklists. Failed/incomplete engine observations
reset affected table verification; bound non-pass tests prevent verification completion.
Do not mix account and table patches.

Allowed collection item fields (only listed fields are accepted):

| Collection | Item fields |
|---|---|
| `tags` | `tag_id,name,evidence` |
| `users` | `user_id,name,user_type,roles,admin,owner,direct_permissions_status,evidence` |
| `assignments` | `user_id,policy_id,evidence` |
| `database_permissions` | `user_id,database,permission,evidence` |
| `policies` | `policy_id,name,rules_status,rules,evidence` |
| `engine_tests` | `user_id,tag,database,table,column,table_id,schema_fingerprint,engine,result,status,checked_at,evidence` |

Required identities: tags `tag_id,name`; users `user_id`; assignments
`user_id,policy_id`; database_permissions `user_id,database,permission`; policies
`policy_id`. Duplicate collection identities are rejected. Other item fields are
optional, but missing information must not be treated as a known permission.
`roles` is a string array, admin/owner are booleans if known; omit unknown booleans.
`database_permissions.permission` is `query | edit | none | unknown`; known values
require item evidence. One record per user+DB. These are explicitly collected DB
access facts, never derived from column rules. Database-level collection status
must be complete for a permission to be considered known.

Policy `rules_status` is `unknown | collected | error`. `collected` requires an
explicit `rules` array (including `[]` for a collected empty rule set). Each rule
allows exactly:

```json
{
  "rule_id":"fictitious-rule-a", "tags":["demo-contact"],
  "except":false, "masking":"hash",
  "scope":{"type":"database","names":["demo_alpha"]},
  "stated_access":"Masked", "evidence":["synthetic:policy-rule"]
}
```

`tags` is a string array (defaults empty); `except` is boolean (defaults false).
`masking` is text (omitted/empty means unmasked, `hash` means masked in the
expectation calculation). Unknown masking modes make matching expectations Unknown.
`scope` omitted means **unscoped**, i.e. all DBs. Explicit scope is
`{"type":"database","names":[nonempty DB names]}` or
`{"type":"unscoped","names":[]}`. Scope is represented explicitly in the rules
sheet; omission is not an unknown DB filter. Optional `stated_access` is a
source-supplied label (`View | Masked | None | unknown`) shown as a statement, not
used in the expectation calculation and never treated as verified access.
`rule_id` is optional; calculation evidence always includes the policy ID and
1-based rule array index, even when rule IDs were not collected.

Engine observation `result`: `View | Masked | None | unknown`;
`status`: `pass | fail | not_run | error` (required). To appear as a current-identity
observation, it must have nonempty evidence, engine and checked_at, status pass,
matching present table database/name/ID/schema fingerprint, and a matching observed
column tag. Otherwise it is displayed as stale/incomplete/not_pass. There is no
clock-based expiry check; show the recorded timestamp and retest after relevant
changes. Observations cover only the tested column/engine/time, never every column
with the same tag in a DB. Raw returned values must not be included.

### Ledger/snapshot structure

Created and maintained by `audit_state.py`; `examples/demo_snapshot.json` is a
complete, entirely fictitious example. Root fields are exactly:

- `format_version:1`, `target:{account_id,region}`, `revision`, `updated_at`.
- `inventory:{status,evidence,databases}`: status is unknown/complete/partial/error;
  databases is the last import filter or `["*"]`. Not cumulative coverage history.
- `tables`: each `{database,name,table_id,schema_fingerprint,present,columns,stages,
  lineage,remediation,verification}`. `present` is boolean; columns have exactly
  `{name,type,sample,classification,tags}`. `stages` has all seven stage markers.
- `collections`: all six named collections above, including unknown/empty ones.
- `evidence`, `unresolved`: reference/text arrays, respectively.

Every saved state is validated; saves increment revision and UTC updated_at.
Completed table counts require all seven stages complete and consistent column/item
statuses. Counts cover **known present tables only**; partial/scoped/unknown
inventory cannot prove account-wide completion. Collection complete means collection
finished, not that every engine test passed. Failed tests cannot complete a table's
verification stage. The tools do not retain historical snapshots automatically.

## Workbook semantics and safety

Ten tabs: 概要, 列・候補, タグ, リネージ, 是正, ポリシールール,
利用者・割当, 利用者×タグ×DB, 検証, 未解決・証跡.

The user×tag×DB sheet includes each collected/designed tag plus **未タグ** and a
separate **time exception** row, for each known user and DB (from current inventory,
explicit DB permission records and scoped rule names). Unknown collections and
missing/empty lists are called out; absent rows never prove denied access.

**設定上の見込み** is a stated-rule expectation, separate from **DB権限**,
**実機検証** and **実効権限**:

1. Admin or owner → `要確認(Admin/Owner)`; unknown admin/owner → `Unknown`.
   The time exception is always separately marked `要確認(time例外)`.
2. Users/tags/policies/assignments/DB-permissions collection must all be complete,
   every assigned policy must exist with rules_status collected, and the user's DB
   permission must be explicit/known. Otherwise `Unknown` with its reason.
3. Scope limits a rule to the listed DBs; unscoped applies to all known DBs.
   Except false/omitted applies to listed tags only; except true applies to other
   tags and includes 未タグ. Hash masking grants a Masked expectation; otherwise a
   matching unmasked rule grants View. No matching rule grants None.
4. Across matching assigned policies take maximum `None < Masked < View`.
   Explicit DB permission none limits the displayed expectation to None, while the
   reason preserves the column-rule-only expectation. This does not derive DB
   permissions from tag rules.
5. Evidence gives policy ID/rule index, match status and evidence references.
   Roles, direct grants, multiple policies, Admin/Owner and runtime behavior may
   supersede this simplified stated-rule expectation. **実効権限 remains unknown**;
   the separate engine observation column is limited to tested targets.

The exporter uses stdlib ZIP/XML, fixed Japanese tab names and inline-string cells
(no formula elements, macros, or executable links). Formula-like strings beginning
with `= + - @` or whitespace are still text. XML 1.0-invalid control/surrogate
characters are removed; text is truncated to Excel's 32,767-character cell limit.
Only allowlisted metadata is projected; unsupported objects are never stringified
into cells. Unexpected raw/sample-value fields cause validation failure instead of
being copied. Metadata/evidence text still requires human redaction.

All fixtures use fictitious account/region/IDs, no emails, no actual samples, and
synthetic evidence references. The demo has one fully completed table and one
simulated sampling error; it is not evidence that any real environment was tested.
