# Validate a delivery and trace its impact

Use Data Engineering Studio to work with metadata, bounded local samples and a documented pipeline. You can run the sample checks below without connecting any provider or database.

## Register the source and dataset

1. Create a project using the Data engineering template. Use Sources to record the source owner, system, classification and refresh policy. Keep passwords, access keys and connection strings out of the catalog.
2. In Datasets, choose **Import files**. Select up to 100 CSV, JSON, JSONL and Parquet files in one batch. Each valid file becomes a separate dataset. Errors identify skipped files. Closing the progress dialog stops the remaining queue. Use **New version** for a single existing dataset. Inspect the sample, then edit the dataset to associate the catalog source, project and technical owner. A candidate key is unique and nonempty in this sample. Verify the whole dataset before adopting it as a primary key.
3. Set the model type, grain, history strategy and dictionary. **New version** compares the next profile with the previous name and type pairs. The registered validation rules stay unchanged until the next deliberate **Save schema**.

## Define and run checks

In **Quality**, select **Quality checks** beside a CSV, JSONL or JSON profile. Set the expected type, required and uniqueness switches and optional inclusive numeric bounds for each field. For a shipment feed, a typical rule might require a unique shipment identifier and a nonnegative amount. Use text for identifiers whose leading zeros matter. Set the minimum percent of populated cells and maximum age of the input file. Choose whether additional columns should fail.

Save the schema and choose an input file. **Run checks** evaluates a sample locally and records the result. Failed checks appear first. Use **History** to inspect a run, **Review rules** to register a new version and **Export JSON** to keep the exact run and rules. The scorecard counts passed checks. It does not estimate the percentage of valid rows in the full delivery.

|Check|Meaning|
|---|---|
|Schema|All registered names must be present somewhere in the sample. Extra names follow the configured policy. Column order is ignored.|
|Completeness|Nonempty registered cells divided by sampled rows times registered columns. Empty strings, JSON nulls and absent cells count as missing. Whitespace is preserved.|
|Types|Text, integer, number, boolean, ISO date, ISO timestamp, JSON object, JSON array or any value. Type checks use populated cells. Use Required to fail missing cells.|
|Bounds and uniqueness|Ranges apply to valid numbers. Invalid numbers fail the type check. Uniqueness ignores empty cells. Numeric comparisons treat 20, 20.0 and 2e1 as equal when typed as numbers.|
|Duplicate rows|Repeated complete records count as duplicates regardless of JSON property ordering.|
|Freshness|The browser supplies the local file modification time. A future time fails. This does not measure a cloud warehouse load or the age of an individual business event.|

Sampling is limited to 500 rows within the first 1,000,000 bytes. Large JSON arrays must be sampled or converted to JSONL first. Duplicate JSON member names, non-finite JSON numbers and invalid UTF-8 are rejected. Parquet reads a limited footer for schema and row counts only. It cannot produce row-level results here. For a foreign key check, **Reconcile** compares up to 500 rows within 500 KB of each text file. Review missing keys in the full sources before concluding a relationship is broken.

Only profile metadata, schema rules and result summaries persist from validation. Column names, filenames, rules and manually entered notes can contain sensitive information. Keep reports private. A dataset's recent 30 runs are shown, up to 100 are retained and permanent dataset deletion cascades to its validation history. Backups can still contain deleted records.

## Full delivery and foreign key checks

Use **Quality checks → Check every row** for one to ten CSV or JSONL deliveries sharing the registered schema. Results are separate per file. If you need to check links, choose **Check foreign keys**, select a reference CSV or JSONL and pair one to three source columns with their exact reference field names. For example, match (store, order_id) against (store_code, order_number). Empty key components fail. Text keys keep spaces and leading zeros. Non-string JSON scalars use their parsed string representation. Normalize decimal and date representations at source for matching. Reference keys must be unique. Many source rows may refer to the same reference key.

Reports distinguish missing key components, duplicate reference keys, unmatched source rows and unused reference keys. Unused keys are informational. The same sample rules apply to required fields, types, uniqueness, numeric ranges, duplicates and freshness. Reports identify the scan scope. **Stop scan** cancels outstanding work, leaving already completed reports intact. A failed scan saves no partial counts. [Example report](verification/full-report.png)

The combined input per full scan may be up to 128 MiB, one million data rows and six million cells within five minutes. Only one scan runs per server. Each record must fit 131,072 characters. CSV must have a header and consistent field counts. JSONL must contain one object per line. Convert larger JSON arrays to JSONL for this mode. JSON numeric literals that would lose decimal precision are rejected. Export precise values as strings where appropriate. Parquet supports metadata only. These are local checks on selected files. No SQL engine or upstream data pipeline is invoked.

## Review lineage

Model suggests possible links from column names, types and sample keys. Review a suggestion or select upstream dependencies in Edit. Add a pipeline, assign its stages a parent and connect each stage to its upstream datasets or stages. Under **Lineage**, select a record and switch between **Inputs**, **Impact** and **Both**. Arrows go from source to consumer. The diagram follows declared catalog sources and dependencies. Confirm relationships with samples and project owners.

The diagram renders up to 80 nodes and 260 incoming links per trace. Choose a particular dataset to narrow larger graphs. The accompanying list shows 30 records at a time. Export SVG saves the displayed graph with abbreviated labels. The graph contains project metadata. Treat it as private.

Runs are manual observations. SQL, Python, dbt references and PySpark snippets remain documentation. The diagram cannot establish runtime success or prove that a pipeline processed a particular file.

![Example trace from a test dataset to a downstream stage](verification/vs-lineage.png)

## Ask Chat

Choose **Ask Chat** beside a profile under Quality. The editable draft includes observed column statistics and rule-based checks for missing fields, key conflicts, duplicate events and schema changes. The draft can include the dataset name and technical metadata. Inspect it before sharing. The **+** menu can insert pipeline, stage or run context. [Chat](CHAT.md) can request an explanation, SQL checks and a replay plan from your chosen model.
