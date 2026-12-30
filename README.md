# CoreLift Migration

CoreLift moves synthetic bank transactions into a common ledger schema. This milestone supports SQLite sources and targets. A source profile configures a transaction table or export view.

## Run the demo

Use the project Python interpreter from this directory in PowerShell.

```powershell
$CoreLiftPython = 'C:\Oracle\Softwares\Python312\python.exe'
& $CoreLiftPython -m pip install .
& $CoreLiftPython examples/create_sources.py demo
& $CoreLiftPython -m corelift --profile examples/ledger_a.json --source demo/ledger_a.sqlite --target demo/target.sqlite
& $CoreLiftPython -m corelift --profile examples/ledger_b.json --source demo/ledger_b.sqlite --target demo/target.sqlite
```

The first profile produces 950 INR minor units from two rows. The second produces −425 INR minor units and 700 JPY minor units. Both sources have a transaction called `T001`. The target keys transactions by source system and transaction ID. Rerunning either command reconciles the batch again and inserts zero new rows.

## Add a source

Copy a JSON profile from `examples/` and set a stable `source_system` ID for the feed, the table or view name, and the source column names. Use the same source ID across batches and retries. Preserve leading zeros by storing IDs as text.

- Set `amount_unit` to `minor` for unit counts or `major` for decimal currency amounts. Store exact decimal values as text or integers at the source. SQLite REAL values are rejected.
- Supply the decimal places for each currency in `currency_decimals`.
- For unsigned amounts, set `direction` and map each source code to `1` or `-1` in `direction_signs`. Confirm the convention against the source documentation. Omit both fields for signed amounts.

Call `corelift.migrate(source_path, target_path, profile)` to integrate the loader into another application. The source is opened read-only. The loader validates the whole batch, inserts new IDs, then compares each normalized transaction against the target before committing. A mismatch rolls back the target transaction.

This milestone processes one batch in memory. Source systems with joins can expose a flat view or export to SQLite. Direct database drivers and LangGraph approval are future milestones. The CLI uses an already-reviewed profile.

## Check the code

```powershell
$env:PYTHONPATH = Join-Path (Get-Location) 'src'
& $CoreLiftPython -B -m unittest discover -s tests -v
```
