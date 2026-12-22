"""Acceptance tests against the built cms_medicare_enrollment.duckdb."""
import os
from pathlib import Path

import duckdb
import pytest

DB = Path(os.environ.get(
    "CMS_ENROLL_DB",
    "/home/inason/datapond-scratch/run-20261222-fable/cms-geo/db/cms_medicare_enrollment.duckdb"))

pytestmark = pytest.mark.skipif(not DB.exists(), reason="database not built")


@pytest.fixture(scope="module")
def con():
    c = duckdb.connect(str(DB), read_only=True)
    yield c
    c.close()


def test_tables_present(con):
    tables = {r[0] for r in con.execute(
        "SELECT table_name FROM information_schema.tables").fetchall()}
    assert {"enrollment", "suppressed_cells", "codebook", "sources",
            "_metadata", "_columns"} <= tables


def test_row_counts(con):
    assert con.execute("SELECT COUNT(*) FROM enrollment").fetchone()[0] == 590454
    assert con.execute("SELECT COUNT(*) FROM suppressed_cells").fetchone()[0] == 3643159


def test_coverage(con):
    first, last = con.execute("""
        SELECT MIN(YEAR), MAX(YEAR) FROM enrollment""").fetchone()
    assert (first, last) == (2013, 2026)
    m2026 = {r[0] for r in con.execute(
        "SELECT DISTINCT MONTH FROM enrollment WHERE YEAR=2026").fetchall()}
    assert m2026 == {"January", "February", "March", "April", "May", "June",
                     "July", "August"}  # no 'Year' row for 2026 yet


def test_key_unique(con):
    dups = con.execute("""
        SELECT COUNT(*) FROM (SELECT 1 FROM enrollment
        GROUP BY YEAR, MONTH, BENE_GEO_LVL, BENE_FIPS_CD HAVING COUNT(*) > 1)""").fetchone()[0]
    assert dups == 0


def test_period_type_explicit(con):
    kinds = dict(con.execute(
        "SELECT period_type, COUNT(*) FROM enrollment GROUP BY 1").fetchall())
    assert set(kinds) == {"Month", "Year"}
    assert con.execute("""SELECT COUNT(*) FROM enrollment
        WHERE (period_type='Year') <> (MONTH='Year')""").fetchone()[0] == 0
    assert con.execute("""SELECT COUNT(*) FROM enrollment
        WHERE period_type='Year' AND month_num IS NOT NULL""").fetchone()[0] == 0


def test_semantic_traps(con):
    nat = con.execute("""SELECT TOT_BENES, ORGNL_MDCR_BENES, MA_AND_OTH_BENES
        FROM enrollment WHERE YEAR=2026 AND MONTH='August'
        AND BENE_GEO_LVL='National'""").fetchone()
    assert nat[0] == 70900943               # US total, August 2026
    assert nat[2] == 36210520               # MA & other (share has no published column)
    la = con.execute("""SELECT TOT_BENES FROM enrollment
        WHERE YEAR=2026 AND MONTH='August' AND fips_cd='06037'""").fetchone()
    assert la[0] == 1721998                 # Los Angeles County, CA
    yr = con.execute("""SELECT TOT_BENES FROM enrollment
        WHERE YEAR=2025 AND MONTH='Year' AND BENE_GEO_LVL='National'""").fetchone()
    assert yr[0] == 69476456                # annual MEAN, not a point-in-time count


def test_delivery_split_identity(con):
    bad = con.execute("""SELECT COUNT(*) FROM enrollment
        WHERE period_type='Month' AND TOT_BENES IS NOT NULL
          AND ORGNL_MDCR_BENES IS NOT NULL AND MA_AND_OTH_BENES IS NOT NULL
          AND TOT_BENES <> ORGNL_MDCR_BENES + MA_AND_OTH_BENES""").fetchone()[0]
    assert bad == 0
    worst = con.execute("""SELECT MAX(ABS(TOT_BENES - ORGNL_MDCR_BENES - MA_AND_OTH_BENES))
        FROM enrollment WHERE period_type='Year' AND TOT_BENES IS NOT NULL
          AND ORGNL_MDCR_BENES IS NOT NULL AND MA_AND_OTH_BENES IS NOT NULL""").fetchone()[0]
    assert worst <= 1                       # independently rounded annual means


def test_suppression_bijection_sample(con):
    mismatch = con.execute("""
        WITH nulls AS (
          SELECT YEAR, MONTH, BENE_GEO_LVL, BENE_FIPS_CD,
                 COUNT(*) FILTER (WHERE AGED_ESRD_BENES IS NULL) AS n
          FROM enrollment GROUP BY ALL),
        marks AS (
          SELECT YEAR, MONTH, BENE_GEO_LVL, BENE_FIPS_CD, COUNT(*) AS m
          FROM suppressed_cells WHERE column_name='AGED_ESRD_BENES' GROUP BY ALL)
        SELECT COUNT(*) FROM nulls
        FULL JOIN marks USING (YEAR, MONTH, BENE_GEO_LVL, BENE_FIPS_CD)
        WHERE COALESCE(n, 0) <> COALESCE(m, 0)""").fetchone()[0]
    assert mismatch == 0
    only = con.execute(
        "SELECT DISTINCT marker FROM suppressed_cells").fetchall()
    assert only == [("*",)]


def test_geography(con):
    states = con.execute("""SELECT COUNT(DISTINCT BENE_STATE_ABRVTN) FROM enrollment
        WHERE BENE_GEO_LVL='State'""").fetchone()[0]
    assert states == 58
    fo = con.execute("""SELECT DISTINCT fips_cd FROM enrollment
        WHERE BENE_STATE_ABRVTN='FO'""").fetchall()
    assert fo == [(None,)]
    lead0 = con.execute("""SELECT COUNT(*) FROM enrollment
        WHERE BENE_GEO_LVL='County' AND BENE_FIPS_CD LIKE '0%'""").fetchone()[0]
    assert lead0 == 57330


def test_codebook_covers_all_columns(con):
    cols = {r[0] for r in con.execute("""
        SELECT column_name FROM information_schema.columns
        WHERE table_name='enrollment'""").fetchall()}
    cb = {r[0] for r in con.execute("SELECT variable_name FROM codebook").fetchall()}
    assert cols == cb


def test_sources_pinned(con):
    row = con.execute("""SELECT sha256, bytes FROM sources
        WHERE component='monthly_enrollment_csv'""").fetchone()
    assert row == ("d838710e40aae5a56d8de9c831a53bc9f619104f3db1eb1a5a00389329374689",
                   217145420)
