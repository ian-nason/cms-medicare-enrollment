# cms-medicare-enrollment

The complete CMS **Medicare Monthly Enrollment** dataset (January 2013 through
August 2026) as one typed DuckDB database.

* Source: [Medicare Monthly Enrollment](https://data.cms.gov/summary-statistics-on-beneficiary-enrollment/medicare-and-medicaid-reports/medicare-monthly-enrollment)
  (CMS Office of Enterprise Data and Analytics, dataset id
  `d7fabe1e-d19b-4333-9eff-e80e0643f2fd`), pinned by SHA-256 in the `sources`
  table.
* Published database: https://huggingface.co/datasets/Nason/cms-medicare-enrollment-database
* Data dictionary: [DICTIONARY.md](DICTIONARY.md)

## What is in it

| table | rows | contents |
|---|---|---|
| `enrollment` | 590,454 | one row per period x geography (national / state / county of beneficiary residence), all 53 published counts, typed |
| `suppressed_cells` | 3,643,159 | every published `*` cell verbatim |
| `codebook` | 63 | official CMS dictionary descriptions for all 60 published columns + the 3 derived columns, flagged |
| `sources` | 8 | pinned identity of the source CSV and captured documentation |

**Period types are explicit and must not be mixed.** `period_type` is
`'Month'` for the twelve calendar months (counts of beneficiaries enrolled in
that month) and `'Year'` for the annual rows, which are **yearly means over
enrolled months**. An annual mean is neither a point-in-time month count nor a
count of distinct beneficiaries ever enrolled during the year - the three
numbers differ by definition. The build proves the distinction:
`TOT_BENES = ORGNL_MDCR_BENES + MA_AND_OTH_BENES` holds exactly on every
monthly row, while `Year` rows can be off by 1 because each annual mean is
rounded independently. 2026 has January-August and no `Year` row yet.

Geography is **beneficiary residence**. Levels overlap - never sum across
them. State-level units include DC, PR, VI, GU, AS, MP, `UK` (unknown) and
`FO` (foreign & other outlying areas); every state has an `Unknown` county
row (xx999-style codes). FIPS codes are TEXT with leading zeros and are
vintage-specific (Connecticut uses planning-region codes in recent years).
A NULL count means the published cell was `*`, preserved verbatim in
`suppressed_cells`; some published counts carry a trailing `.0` and all are
stored as BIGINT.

There is no published MA-share column: compute shares only within one row
(same period, same geography). This geography series is a **different
product** from the plan/contract-level MA & Part D enrollment files (the
`cms-ma-partd-enrollment` dataset) - that one counts enrollment by
contract/plan and its totals answer different questions - and its monthly
point-in-time counts differ by design from the Geographic Variation PUF's
full-year-enrollment beneficiary counts (`cms-medicare-geography`).

## Use it

```python
import datapond
con = datapond.connect("cms-medicare-enrollment")
con.sql("""
    SELECT YEAR, MONTH, TOT_BENES, ORGNL_MDCR_BENES, MA_AND_OTH_BENES
    FROM db.enrollment
    WHERE BENE_GEO_LVL = 'National' AND period_type = 'Month'
    ORDER BY YEAR DESC, month_num DESC LIMIT 12
""").show()
```

## Build it yourself

```bash
uv sync
uv run python build_database.py download   # 217 MB, fetches + verifies the pinned CSV
uv run python build_database.py build      # builds the db and runs all QA gates
uv run pytest tests/                        # acceptance tests on the built db
```

QA gates (all must pass for the build to complete): pinned source identity
(SHA-256 + bytes); structure (60 columns verbatim); row count equal to the
data.cms.gov portal row count; period inventory (2013-2025 complete with
`Year` rows, 2026 through August without one); key uniqueness on
`(YEAR, MONTH, BENE_GEO_LVL, BENE_FIPS_CD)`; NULL <-> `*` bijection with a
pinned suppression census; whole-number verification for every non-suppressed
cell; the delivery-split identity; field-by-field equality against captured
portal API control rows (national August 2026, Los Angeles County CA August
2026, national `Year` 2025); pinned semantic traps; geography inventory.
Evidence lands in `evidence/`.

## Checking for new editions

CMS updates this dataset monthly (each edition replaces the whole file at a
new URL). Check the landing page or
`https://data.cms.gov/data-api/v1/dataset/d7fabe1e-d19b-4333-9eff-e80e0643f2fd/data/stats`
against `sources`; a byte or row-count change means a new edition, which gets
a fresh build and a new pinned revision. No scheduler is installed.

## License

The data is a U.S. government work (public domain). Cite: Centers for
Medicare & Medicaid Services, Office of Enterprise Data and Analytics,
"Medicare Monthly Enrollment".
