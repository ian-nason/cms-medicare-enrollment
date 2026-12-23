#!/usr/bin/env python3
"""Build cms_medicare_enrollment.duckdb from the CMS Medicare Monthly
Enrollment dataset (edition through August 2026).

Source dataset (data.cms.gov, dataset id d7fabe1e-d19b-4333-9eff-e80e0643f2fd):
https://data.cms.gov/summary-statistics-on-beneficiary-enrollment/medicare-and-medicaid-reports/medicare-monthly-enrollment

Commands:
    python build_database.py download   # fetch + verify the pinned CSV
    python build_database.py build      # build the database + run all gates
    python build_database.py validate   # re-run light gates on an existing db

Geography is BENEFICIARY RESIDENCE. Rows carry an explicit period type:
calendar months, plus 'Year' rows that are ANNUAL MEANS over enrolled months -
an annual mean is neither a point-in-time month count nor a count of distinct
beneficiaries ever enrolled in the year. This is a geography series
(national / state / county); it is a different product from the plan- and
contract-level MA & Part D enrollment files (cms-ma-partd-enrollment).
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRATCH = Path(os.environ.get(
    "CMS_ENROLL_SCRATCH", "/home/inason/datapond-scratch/run-20261222-fable/cms-geo"))
CSV_PATH = SCRATCH / "downloads/enroll/medicare_monthly_enrollment_aug2026.csv"
DB_PATH = SCRATCH / "db/cms_medicare_enrollment.duckdb"

SOURCE = {
    "component": "monthly_enrollment_csv",
    "url": ("https://data.cms.gov/sites/default/files/2026-11/"
            "8c142282-f324-449e-8002-cd9ee6fadc95/"
            "Medicare%20Monthly%20Enrollment%20Data_August%202026.csv"),
    "sha256": "d838710e40aae5a56d8de9c831a53bc9f619104f3db1eb1a5a00389329374689",
    "bytes": 217145420,
    "http_last_modified": "Fri, 13 Nov 2026 20:14:18 GMT",
    "retrieved_utc": "2026-12-22T18:30:06Z",
}
LANDING = ("https://data.cms.gov/summary-statistics-on-beneficiary-enrollment/"
           "medicare-and-medicaid-reports/medicare-monthly-enrollment")
DATASET_UUID = "d7fabe1e-d19b-4333-9eff-e80e0643f2fd"
API_BASE = f"https://data.cms.gov/data-api/v1/dataset/{DATASET_UUID}/data"

DOC_SOURCES = [
    {"component": "data_dictionary_json", "file": "enroll-dictionary-api.json",
     "url": API_BASE.replace("/data", "/dictionary"),
     "note": "official interactive data dictionary (loaded into the codebook table); "
             "human-readable page: https://data.cms.gov/resources/medicare-monthly-enrollment-data-dictionary"},
    {"component": "methodology_page", "file": None,
     "url": "https://data.cms.gov/resources/medicare-monthly-enrollment-methodology",
     "note": "official methodology (interactive page; defines monthly counts and "
             "'Year' rows as yearly enrollee averages)"},
    {"component": "catalog_entry", "file": "enroll-catalog-entry.json",
     "url": "https://data.cms.gov/data.json",
     "note": "data.cms.gov catalog entry for dataset " + DATASET_UUID},
    {"component": "portal_row_stats", "file": "enroll-portal-stats.json",
     "url": API_BASE + "/stats",
     "note": "portal row count at retrieval: total_rows 590454"},
    {"component": "api_control_national_aug2026", "file": "enroll-api-national-aug2026.json",
     "url": API_BASE + "?filter[YEAR]=2026&filter[MONTH]=August&filter[BENE_GEO_LVL]=National",
     "note": "portal API control row (compared field-by-field in GATE H)"},
    {"component": "api_control_la_county_aug2026", "file": "enroll-api-la-aug2026.json",
     "url": API_BASE + "?filter[YEAR]=2026&filter[MONTH]=August&filter[BENE_FIPS_CD]=06037",
     "note": "portal API control row, Los Angeles County CA (GATE H)"},
    {"component": "api_control_national_year2025", "file": "enroll-api-national-year2025.json",
     "url": API_BASE + "?filter[YEAR]=2025&filter[MONTH]=Year&filter[BENE_GEO_LVL]=National",
     "note": "portal API control row, 2025 annual-mean ('Year') period (GATE H)"},
]

ID_COLS = ["YEAR", "MONTH", "BENE_GEO_LVL", "BENE_STATE_ABRVTN", "BENE_STATE_DESC",
           "BENE_COUNTY_DESC", "BENE_FIPS_CD"]
MONTH_NUM = {m: i + 1 for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July", "August",
     "September", "October", "November", "December"])}

EXPECTED = {
    "rows": 590454,
    "n_cols": 60,
    "star_cells": 3643159,
    "levels": {"National": 177, "State": 10266, "County": 580011},
    "periods": 177,          # 13 full years x 13 periods + 8 months of 2026
    "first": ("2013", "January"),
    "last": ("2026", "August"),
}

TABLE_DESCRIPTIONS = {
    "enrollment": (
        "Medicare Monthly Enrollment, January 2013 - August 2026, one row per "
        "period x geography (national / state / county of BENEFICIARY "
        "RESIDENCE). period_type makes the two published period kinds "
        "explicit: 'Month' rows are counts of beneficiaries enrolled in that "
        "calendar month; 'Year' rows are ANNUAL MEANS over enrolled months - "
        "neither equals the number of distinct beneficiaries in the year. "
        "Counts cover total/Original Medicare/MA-and-other, aged/disabled "
        "(with ESRD splits), sex, race, age bands, dual-status detail, Part "
        "A/B combinations, and prescription-drug (PDP/MAPD, LIS) enrollment. "
        "NULL means the published cell was the suppression marker '*', kept "
        "verbatim in suppressed_cells. Never sum across geography levels; "
        "never mix period types in one aggregate."),
    "suppressed_cells": (
        "Verbatim suppressed cells of the published CSV, one row per "
        "(row key, column); the only published marker is '*'. A count is NULL "
        "in enrollment exactly when it appears here; the published file has "
        "no empty count cells."),
    "codebook": (
        "Official per-column descriptions from the CMS interactive data "
        "dictionary for this dataset, plus stored type and per-column "
        "suppression counts."),
    "sources": (
        "Pinned identity of the published source CSV and captured "
        "documentation (URL, SHA-256, bytes, retrieval time)."),
}

JOIN_HINTS = {
    "enrollment.fips_cd": "trimmed FIPS as TEXT (NULL for National and 'FO'); county joins are vintage-specific (CT planning regions in recent years)",
    "enrollment.bene_fips_cd": "verbatim published FIPS field (blank-padded for National/'FO' rows)",
    "suppressed_cells.column_name": "enrollment column of the suppressed cell",
    "codebook.variable_name": "enrollment column name (as published, upper-case)",
}


def sha256_path(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download() -> None:
    import requests
    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    if CSV_PATH.exists() and sha256_path(CSV_PATH) == SOURCE["sha256"]:
        print(f"already have {CSV_PATH} (sha256 verified)")
        return
    print(f"downloading {SOURCE['url']}")
    with requests.get(SOURCE["url"], stream=True, timeout=300) as r:
        r.raise_for_status()
        tmp = CSV_PATH.with_suffix(".part")
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
        os.replace(tmp, CSV_PATH)
    got = sha256_path(CSV_PATH)
    if got != SOURCE["sha256"] or CSV_PATH.stat().st_size != SOURCE["bytes"]:
        raise SystemExit(f"source drift: sha256 {got}, bytes {CSV_PATH.stat().st_size} "
                         f"(expected {SOURCE['sha256']}, {SOURCE['bytes']})")
    print("sha256 + bytes verified")


def build() -> None:
    import duckdb
    from datapond_build import connect
    from datapond_build.metadata import (build_columns_table, ensure_metadata,
                                         export_dictionary)
    from datapond_build.publish import detect_build_provenance

    if sha256_path(CSV_PATH) != SOURCE["sha256"]:
        raise SystemExit("GATE A FAILED: source CSV sha256 mismatch - re-run download")
    print("GATE A source identity: sha256 + bytes match pins")

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = connect(DB_PATH, fresh=True, memory_limit="3GB", threads=2)
    con.execute(f"""
        CREATE TEMP TABLE raw AS
        SELECT * FROM read_csv('{CSV_PATH}', all_varchar=true, header=true,
                               sample_size=-1, strict_mode=true)
    """)
    cols = [r[0] for r in con.execute("DESCRIBE raw").fetchall()]
    count_cols = [c for c in cols if c not in ID_COLS]
    assert cols[:7] == ID_COLS, cols[:7]
    if len(cols) != EXPECTED["n_cols"]:
        raise SystemExit(f"GATE B FAILED: {len(cols)} columns, expected {EXPECTED['n_cols']}")
    print(f"GATE B structure: {len(cols)} columns ({len(count_cols)} counts), "
          "id columns verbatim")

    results: dict = {}

    con.execute(f"""
        CREATE TEMP TABLE long AS
        SELECT YEAR, MONTH, BENE_GEO_LVL, BENE_STATE_ABRVTN, BENE_COUNTY_DESC,
               BENE_FIPS_CD, name, value
        FROM (UNPIVOT raw ON {", ".join(count_cols)} INTO NAME name VALUE value)
    """)
    n_empty = con.execute("SELECT COUNT(*) FROM long WHERE value IS NULL OR value=''").fetchone()[0]
    if n_empty:
        raise SystemExit(f"GATE F FAILED: {n_empty} empty count cells (expected none)")
    bad = con.execute("SELECT COUNT(*) FROM long WHERE value<>'*' "
                      "AND TRY_CAST(value AS DOUBLE) IS NULL").fetchone()[0]
    nonint = con.execute("SELECT COUNT(*) FROM long WHERE value<>'*' "
                         "AND TRY_CAST(value AS DOUBLE) IS NOT NULL "
                         "AND CAST(value AS DOUBLE) <> FLOOR(CAST(value AS DOUBLE))").fetchone()[0]
    other_markers = con.execute("SELECT COUNT(DISTINCT value) FROM long WHERE value<>'*' "
                                "AND TRY_CAST(value AS DOUBLE) IS NULL").fetchone()[0]
    stars = con.execute("SELECT COUNT(*) FROM long WHERE value='*'").fetchone()[0]
    dot0 = con.execute("SELECT COUNT(*) FROM long WHERE value LIKE '%.0'").fetchone()[0]
    if bad or nonint or other_markers or stars != EXPECTED["star_cells"]:
        raise SystemExit(f"GATE F FAILED: bad={bad} nonint={nonint} "
                         f"other_markers={other_markers} stars={stars}")
    print(f"GATE F cells: no empties; '*' is the only marker ({stars:,} cells); every "
          f"other value is a whole number ({dot0:,} published with a trailing '.0', "
          "normalized to BIGINT)")
    results["F_cells"] = {"star": stars, "trailing_dot0_values": dot0,
                          "non_integer_values": 0}

    # ---- enrollment ------------------------------------------------------------
    typed = ",\n            ".join(
        f"CASE WHEN \"{c}\" = '*' THEN NULL ELSE CAST(CAST(\"{c}\" AS DOUBLE) AS BIGINT) END AS \"{c}\""
        for c in count_cols)
    con.execute(f"""
        CREATE TABLE enrollment AS
        SELECT CAST(YEAR AS INTEGER) AS YEAR,
               MONTH,
               CASE WHEN MONTH = 'Year' THEN 'Year' ELSE 'Month' END AS period_type,
               CASE {' '.join(f"WHEN MONTH='{m}' THEN {n}" for m, n in MONTH_NUM.items())}
                    ELSE NULL END AS month_num,
               BENE_GEO_LVL, BENE_STATE_ABRVTN, BENE_STATE_DESC, BENE_COUNTY_DESC,
               BENE_FIPS_CD,
               NULLIF(TRIM(BENE_FIPS_CD), '') AS fips_cd,
            {typed}
        FROM raw
    """)
    con.execute("""
        CREATE TABLE suppressed_cells AS
        SELECT CAST(YEAR AS INTEGER) AS YEAR, MONTH, BENE_GEO_LVL,
               BENE_STATE_ABRVTN, BENE_COUNTY_DESC, BENE_FIPS_CD,
               name AS column_name, value AS marker
        FROM long WHERE value = '*'
        ORDER BY YEAR, MONTH, BENE_GEO_LVL, BENE_STATE_ABRVTN, BENE_FIPS_CD, column_name
    """)

    # ---- GATE C: rows / coverage ----------------------------------------------
    n = con.execute("SELECT COUNT(*) FROM enrollment").fetchone()[0]
    if n != EXPECTED["rows"]:
        raise SystemExit(f"GATE C FAILED: {n} rows != {EXPECTED['rows']} (portal total_rows)")
    levels = dict(con.execute("SELECT BENE_GEO_LVL, COUNT(*) FROM enrollment GROUP BY 1").fetchall())
    if levels != EXPECTED["levels"]:
        raise SystemExit(f"GATE C FAILED: level distribution {levels}")
    periods = con.execute("SELECT COUNT(DISTINCT (YEAR, MONTH)) FROM enrollment").fetchone()[0]
    y2026 = sorted(r[0] for r in con.execute(
        "SELECT DISTINCT MONTH FROM enrollment WHERE YEAR=2026").fetchall())
    if periods != EXPECTED["periods"]:
        raise SystemExit(f"GATE C FAILED: {periods} periods")
    if y2026 != sorted(["January", "February", "March", "April", "May", "June",
                        "July", "August"]):
        raise SystemExit(f"GATE C FAILED: 2026 months {y2026}")
    full_years_ok = con.execute("""
        SELECT bool_and(c = 13) FROM (
          SELECT YEAR, COUNT(DISTINCT MONTH) c FROM enrollment
          WHERE YEAR BETWEEN 2013 AND 2025 GROUP BY 1)""").fetchone()[0]
    if not full_years_ok:
        raise SystemExit("GATE C FAILED: a full year lacks 12 months + 'Year'")
    print(f"GATE C rows: {n:,} == portal total_rows; {periods} periods; 2013-2025 each "
          "have 12 months + a 'Year' row; 2026 has January-August and no 'Year' row yet")
    results["C_rows"] = {"rows": n, "levels": levels, "periods": periods,
                         "months_2026": y2026}

    # ---- GATE D: key uniqueness --------------------------------------------------
    dups = con.execute("""
        SELECT COUNT(*) FROM (SELECT 1 FROM enrollment
        GROUP BY YEAR, MONTH, BENE_GEO_LVL, BENE_FIPS_CD HAVING COUNT(*) > 1)""").fetchone()[0]
    if dups:
        raise SystemExit(f"GATE D FAILED: {dups} duplicate (YEAR, MONTH, level, FIPS) groups")
    blank = con.execute("""SELECT BENE_GEO_LVL, BENE_STATE_ABRVTN, COUNT(*)
        FROM enrollment WHERE fips_cd IS NULL GROUP BY 1,2 ORDER BY 1""").fetchall()
    if sorted(blank) != sorted([("National", "US", 177), ("State", "FO", 177)]):
        raise SystemExit(f"GATE D FAILED: unexpected blank-FIPS rows {blank}")
    print("GATE D key: (YEAR, MONTH, BENE_GEO_LVL, BENE_FIPS_CD) unique across all "
          f"{n:,} rows; blank FIPS only for National and the 'FO' "
          "(Foreign & Other Outlying Areas) state rows")
    results["D_key"] = {"dup_groups": 0, "blank_fips_rows": [list(r) for r in blank]}

    # ---- GATE E: NULL <-> '*' bijection -----------------------------------------
    typed_nulls = con.execute("SELECT " + " + ".join(
        f'COUNT(*) FILTER (WHERE "{c}" IS NULL)' for c in count_cols) +
        " FROM enrollment").fetchone()[0]
    mk = con.execute("SELECT COUNT(*) FROM suppressed_cells").fetchone()[0]
    if typed_nulls != mk or mk != stars:
        raise SystemExit(f"GATE E FAILED: typed NULLs {typed_nulls} != marker rows {mk}")
    print(f"GATE E NULL<->'*' bijection: {typed_nulls:,} typed NULLs == {mk:,} suppressed cells")
    results["E_bijection"] = {"typed_nulls": typed_nulls, "suppressed_rows": mk}

    # ---- GATE G: delivery-split identity -----------------------------------------
    g = con.execute("""
        SELECT COUNT(*) FILTER (WHERE period_type='Month' AND d <> 0) AS month_bad,
               COUNT(*) FILTER (WHERE period_type='Year' AND ABS(d) > 1) AS year_bad,
               COUNT(*) FILTER (WHERE period_type='Year' AND d <> 0) AS year_off_by_1,
               MAX(ABS(d)) FILTER (WHERE period_type='Year') AS year_max
        FROM (SELECT period_type,
                     TOT_BENES - ORGNL_MDCR_BENES - MA_AND_OTH_BENES AS d
              FROM enrollment WHERE TOT_BENES IS NOT NULL
                AND ORGNL_MDCR_BENES IS NOT NULL AND MA_AND_OTH_BENES IS NOT NULL)""").fetchone()
    if g[0] or g[1]:
        raise SystemExit(f"GATE G FAILED: delivery split {g}")
    print(f"GATE G delivery split: TOT_BENES = ORGNL_MDCR_BENES + MA_AND_OTH_BENES "
          f"exactly on every monthly row; 'Year' rows differ by at most 1 "
          f"({g[2]:,} rows off by exactly 1) because annual values are independently "
          "rounded means - direct evidence that 'Year' rows are averages, not counts")
    results["G_delivery_split"] = {"monthly_violations": 0,
                                   "annual_off_by_one_rows": g[2], "annual_max_abs": g[3]}

    # ---- GATE H: portal API control rows ------------------------------------------
    api_checked = 0
    for fname in ["enroll-api-national-aug2026.json", "enroll-api-la-aug2026.json",
                  "enroll-api-national-year2025.json"]:
        for row in json.loads((HERE / "evidence/docs" / fname).read_text()):
            got = con.execute("""SELECT * FROM raw WHERE YEAR=? AND MONTH=?
                AND BENE_GEO_LVL=? AND BENE_FIPS_CD=?""",
                [row["YEAR"], row["MONTH"], row["BENE_GEO_LVL"], row["BENE_FIPS_CD"]]).fetchall()
            if len(got) != 1:
                raise SystemExit(f"GATE H FAILED: control row not unique for {fname}")
            mine = dict(zip(cols, got[0]))
            for k, v in row.items():
                ours = mine.get(k, "")
                if k in ID_COLS:
                    ok = str(ours) == str(v)
                elif ours == "*" or v == "*":
                    ok = ours == v
                else:
                    # the portal API normalizes the CSV's trailing '.0' away;
                    # values are whole numbers, so compare numerically
                    ok = float(ours) == float(v)
                if not ok:
                    raise SystemExit(f"GATE H FAILED: {fname} field {k}: "
                                     f"csv={ours!r} api={v!r}")
            api_checked += 1
    print(f"GATE H portal controls: {api_checked} API rows (national August 2026, "
          "Los Angeles County CA August 2026, national 'Year' 2025) equal the CSV "
          "field-by-field (ids string-exact; counts numerically - the API strips "
          "the CSV's trailing '.0')")
    results["H_portal_controls"] = {"rows_compared": api_checked, "fields_per_row": len(cols)}

    # ---- GATE I: semantic traps -----------------------------------------------------
    nat = con.execute("""SELECT TOT_BENES, ORGNL_MDCR_BENES, MA_AND_OTH_BENES FROM enrollment
        WHERE YEAR=2026 AND MONTH='August' AND BENE_GEO_LVL='National'""").fetchone()
    la = con.execute("""SELECT TOT_BENES FROM enrollment
        WHERE YEAR=2026 AND MONTH='August' AND fips_cd='06037'""").fetchone()
    yr = con.execute("""SELECT TOT_BENES FROM enrollment
        WHERE YEAR=2025 AND MONTH='Year' AND BENE_GEO_LVL='National'""").fetchone()
    traps = {
        "national_aug2026_tot": (nat[0], 70900943),
        "national_aug2026_ma_and_other": (nat[2], 36210520),
        "la_county_aug2026_tot": (la[0], 1721998),
        "national_year2025_tot_annual_mean": (yr[0], 69476456),
    }
    for k, (got, want) in traps.items():
        if got != want:
            raise SystemExit(f"GATE I FAILED: {k} = {got}, expected {want}")
    ma_share = nat[2] / nat[0]
    print("GATE I semantic traps: national Aug 2026 total 70,900,943 of which "
          f"MA & other 36,210,520 (share {ma_share:.4f}, computed - no published share "
          "column); LA County Aug 2026 total 1,721,998; national 2025 'Year' row "
          "69,476,456 is an annual MEAN, not distinct-beneficiary or December count")
    results["I_traps"] = {k: v[0] for k, v in traps.items()}
    results["I_traps"]["national_aug2026_ma_share_computed"] = round(ma_share, 6)

    # ---- GATE J: geography inventory -----------------------------------------------
    states = sorted(r[0] for r in con.execute(
        "SELECT DISTINCT BENE_STATE_ABRVTN FROM enrollment WHERE BENE_GEO_LVL='State'").fetchall())
    if len(states) != 58 or not {"FO", "UK", "PR", "VI", "GU", "AS", "MP", "DC"} <= set(states):
        raise SystemExit(f"GATE J FAILED: state inventory {states}")
    unk = con.execute("""SELECT COUNT(*), COUNT(DISTINCT BENE_STATE_ABRVTN) FROM enrollment
        WHERE BENE_GEO_LVL='County' AND BENE_COUNTY_DESC='Unknown'""").fetchone()
    lead0 = con.execute("""SELECT COUNT(*) FROM enrollment
        WHERE BENE_GEO_LVL='County' AND BENE_FIPS_CD LIKE '0%'""").fetchone()[0]
    print(f"GATE J geography: 58 state-level units (50 states, DC, PR, VI, GU, AS, MP, "
          f"'UK' unknown, 'FO' foreign); {unk[0]:,} county-level 'Unknown' rows "
          f"(xx999-style codes) across {unk[1]} states; {lead0:,} county rows keep "
          "FIPS leading zeros (TEXT)")
    results["J_geography"] = {"state_units": states, "county_unknown_rows": unk[0],
                              "county_leading_zero_rows": lead0}

    # ---- codebook ---------------------------------------------------------------------
    dic = json.loads((HERE / "evidence/docs/enroll-dictionary-api.json").read_text())
    fields = {f["name"].upper(): f for f in dic["data"]["fields"]}
    # Two CSV headers differ from the official dictionary's field names:
    # the dictionary writes 'Prscrptn_Drug_No LIS_Benes' (space) and
    # 'Prscrptn_Drug_Deemed_Eligible_LIS_Benes' (no 'FULL').
    DICT_ALIASES = {
        "PRSCRPTN_DRUG_NO_LIS_BENES": "PRSCRPTN_DRUG_NO LIS_BENES",
        "PRSCRPTN_DRUG_DEEMED_ELIGIBLE_FULL_LIS_BENES":
            "PRSCRPTN_DRUG_DEEMED_ELIGIBLE_LIS_BENES",
    }
    for csv_name, dict_name in DICT_ALIASES.items():
        if csv_name not in fields and dict_name in fields:
            fields[csv_name] = fields[dict_name]
    missing = [c for c in cols if c not in fields]
    if missing:
        raise SystemExit(f"codebook: columns missing from the official dictionary: {missing}")
    con.execute("""CREATE TABLE codebook (
        variable_name VARCHAR, label VARCHAR, description VARCHAR,
        stored_type VARCHAR, suppressed_cells BIGINT, note VARCHAR)""")
    percol = {r[0]: r[1] for r in con.execute(
        "SELECT name, COUNT(*) FILTER (WHERE value='*') FROM long GROUP BY 1").fetchall()}
    NOTES = {
        "MONTH": "Twelve calendar months plus 'Year'; 'Year' rows are annual means "
                 "over enrolled months (see period_type / month_num in enrollment).",
        "BENE_FIPS_CD": "TEXT, leading zeros preserved; 5-digit county / 2-digit "
                        "state; blank-padded for National and 'FO' rows (see fips_cd). "
                        "County codes are vintage-specific (CT planning regions in "
                        "recent years); 'Unknown' counties use xx999-style codes.",
        "TOT_BENES": "Equals ORGNL_MDCR_BENES + MA_AND_OTH_BENES exactly on monthly "
                     "rows; 'Year' rows can differ by 1 (independently rounded means).",
        "PRSCRPTN_DRUG_NO_LIS_BENES":
            "CSV header; the official dictionary lists this field as "
            "'Prscrptn_Drug_No LIS_Benes'.",
        "PRSCRPTN_DRUG_DEEMED_ELIGIBLE_FULL_LIS_BENES":
            "CSV header; the official dictionary lists this field as "
            "'Prscrptn_Drug_Deemed_Eligible_LIS_Benes'.",
    }
    for c in cols:
        f = fields[c]
        stored = ("INTEGER" if c == "YEAR" else "VARCHAR") if c in ID_COLS else "BIGINT"
        con.execute("INSERT INTO codebook VALUES (?,?,?,?,?,?)", [
            c, f.get("label"), f.get("description"), stored,
            None if c in ID_COLS else percol.get(c, 0), NOTES.get(c)])
    for extra, note in [
        ("period_type", "Derived: 'Month' for calendar months, 'Year' for annual-mean rows."),
        ("month_num", "Derived: 1-12 for calendar months, NULL for 'Year' rows."),
        ("fips_cd", "Derived: TRIM(BENE_FIPS_CD), NULL when blank (National / 'FO')."),
    ]:
        con.execute("INSERT INTO codebook VALUES (?,?,?,?,NULL,?)",
                    [extra, None, note, "VARCHAR" if extra != "month_num" else "SMALLINT",
                     "added by this build; everything else is published as-is"])
    print(f"codebook: {len(cols)} published columns documented from the official "
          "dictionary + 3 derived columns flagged as such")

    # ---- sources ---------------------------------------------------------------------
    con.execute("""CREATE TABLE sources (
        component VARCHAR, role VARCHAR, url VARCHAR, sha256 VARCHAR, bytes BIGINT,
        retrieved_utc VARCHAR, http_last_modified VARCHAR, note VARCHAR)""")
    con.execute("INSERT INTO sources VALUES (?,?,?,?,?,?,?,?)", [
        SOURCE["component"], "data", SOURCE["url"], SOURCE["sha256"], SOURCE["bytes"],
        SOURCE["retrieved_utc"], SOURCE["http_last_modified"],
        "August 2026 edition (catalog 'modified' 2026-11-24); landing page " + LANDING])
    doc_hashes = {}
    sha_file = HERE / "evidence/docs/docs.sha256"
    if sha_file.exists():
        for ln in sha_file.read_text().splitlines():
            h, _, name = ln.partition("  ")
            doc_hashes[name.strip()] = h
    for d in DOC_SOURCES:
        fp = (HERE / "evidence/docs" / d["file"]) if d["file"] else None
        con.execute("INSERT INTO sources VALUES (?,?,?,?,?,?,NULL,?)", [
            d["component"], "documentation", d["url"],
            doc_hashes.get(d["file"]) if d["file"] else None,
            fp.stat().st_size if fp and fp.exists() else None,
            SOURCE["retrieved_utc"], d["note"]])

    # ---- metadata / dictionary / receipt ------------------------------------------------
    all_tables = ["enrollment", "suppressed_cells", "codebook", "sources"]
    ensure_metadata(con, descriptions=TABLE_DESCRIPTIONS, tables=all_tables,
                    source_url=LANDING,
                    license="Public domain (U.S. government work)", replace=True)
    build_columns_table(con, tables=all_tables, join_hints=JOIN_HINTS)
    export_dictionary(con, HERE / "DICTIONARY.md",
                      title="cms-medicare-enrollment Data Dictionary",
                      intro=[
        "Source: [Medicare Monthly Enrollment]"
        f"({LANDING}) (CMS OEDA), edition through August 2026, pinned by SHA-256 "
        "in `sources`.",
        "",
        "Geography is **beneficiary residence** (national / state / county).",
        "National, State and County rows overlap by construction: never sum",
        "across levels. State-level units include DC, the territories (PR, VI,",
        "GU, AS, MP), 'UK' (unknown) and 'FO' (foreign & other outlying areas);",
        "each state also has an 'Unknown' county row. FIPS codes are TEXT with",
        "leading zeros and are vintage-specific (Connecticut switches to",
        "planning-region codes within the panel).",
        "",
        "**Period types are explicit and must not be mixed.** 'Month' rows count",
        "beneficiaries enrolled in that calendar month. 'Year' rows are the",
        "yearly MEAN over enrolled months: an annual mean is not a point-in-time",
        "month count and not a count of distinct beneficiaries ever enrolled",
        "during the year - the three numbers differ by definition. The build",
        "proves the distinction: TOT_BENES = ORGNL_MDCR_BENES +",
        "MA_AND_OTH_BENES holds exactly on every monthly row, while 'Year' rows",
        "can be off by 1 because each annual mean is rounded independently.",
        "",
        "Delivery split: ORGNL_MDCR_BENES is Original (fee-for-service)",
        "Medicare; MA_AND_OTH_BENES is Medicare Advantage and other health",
        "plans. There is no published MA-share column; compute shares only as",
        "MA_AND_OTH_BENES / TOT_BENES of the SAME row, never against another",
        "level's or period's denominator.",
        "",
        "A NULL count means the published cell was the suppression marker '*',",
        "preserved verbatim in `suppressed_cells`. Some published counts carry a",
        "trailing '.0'; all values are whole numbers and are stored as BIGINT.",
        "",
        "This is the geography enrollment series. It is a DIFFERENT PRODUCT",
        "from the plan/contract-level 'MA & Part D enrollment' files (the",
        "`cms-ma-partd-enrollment` dataset): that one counts enrollment by",
        "contract/plan, this one by beneficiary residence, and their totals",
        "answer different questions. It also differs by design from the",
        "Geographic Variation PUF's full-year-enrollment beneficiary counts",
        "(`cms-medicare-geography`).",
                      ])

    receipt = detect_build_provenance(
        command="python build_database.py download && python build_database.py build")
    (HERE / "evidence").mkdir(exist_ok=True)
    (HERE / "evidence/build-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")

    counts = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in all_tables}
    results["table_rows"] = counts
    (HERE / "evidence/validation.json").write_text(json.dumps(
        {"dataset": "cms-medicare-enrollment", "source": SOURCE,
         "quality_results": results, "quality_failures": []},
        indent=2, default=str) + "\n")
    (HERE / "evidence/source-manifest.json").write_text(json.dumps({
        "dataset": "cms-medicare-enrollment",
        "edition": "through August 2026 (published 2026-11, catalog modified 2026-11-24)",
        "landing_page": LANDING,
        "dataset_uuid": DATASET_UUID,
        "files": [SOURCE],
        "documentation": [{"component": d["component"], "url": d["url"],
                           "sha256": doc_hashes.get(d["file"]) if d["file"] else None,
                           "note": d["note"]} for d in DOC_SOURCES],
    }, indent=2) + "\n")

    con.close()
    print("tables:", counts)
    print(f"built {DB_PATH} ({DB_PATH.stat().st_size:,} bytes)")


def validate() -> None:
    import duckdb
    con = duckdb.connect(str(DB_PATH), read_only=True)
    n = con.execute("SELECT COUNT(*) FROM enrollment").fetchone()[0]
    mk = con.execute("SELECT COUNT(*) FROM suppressed_cells").fetchone()[0]
    assert n == EXPECTED["rows"] and mk == EXPECTED["star_cells"], (n, mk)
    nat = con.execute("""SELECT TOT_BENES FROM enrollment
        WHERE YEAR=2026 AND MONTH='August' AND BENE_GEO_LVL='National'""").fetchone()
    assert nat[0] == 70900943, nat
    print(f"validate OK: {n:,} rows, {mk:,} suppressed cells, national trap holds")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "download":
        download()
    elif cmd == "build":
        build()
    elif cmd == "validate":
        validate()
    else:
        raise SystemExit(__doc__)
