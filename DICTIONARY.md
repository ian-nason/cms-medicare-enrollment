# cms-medicare-enrollment Data Dictionary

Source: [Medicare Monthly Enrollment](https://data.cms.gov/summary-statistics-on-beneficiary-enrollment/medicare-and-medicaid-reports/medicare-monthly-enrollment) (CMS OEDA), edition through August 2026, pinned by SHA-256 in `sources`.

Geography is **beneficiary residence** (national / state / county).
National, State and County rows overlap by construction: never sum
across levels. State-level units include DC, the territories (PR, VI,
GU, AS, MP), 'UK' (unknown) and 'FO' (foreign & other outlying areas);
each state also has an 'Unknown' county row. FIPS codes are TEXT with
leading zeros and are vintage-specific (Connecticut switches to
planning-region codes within the panel).

**Period types are explicit and must not be mixed.** 'Month' rows count
beneficiaries enrolled in that calendar month. 'Year' rows are the
yearly MEAN over enrolled months: an annual mean is not a point-in-time
month count and not a count of distinct beneficiaries ever enrolled
during the year - the three numbers differ by definition. The build
proves the distinction: TOT_BENES = ORGNL_MDCR_BENES +
MA_AND_OTH_BENES holds exactly on every monthly row, while 'Year' rows
can be off by 1 because each annual mean is rounded independently.

Delivery split: ORGNL_MDCR_BENES is Original (fee-for-service)
Medicare; MA_AND_OTH_BENES is Medicare Advantage and other health
plans. There is no published MA-share column; compute shares only as
MA_AND_OTH_BENES / TOT_BENES of the SAME row, never against another
level's or period's denominator.

A NULL count means the published cell was the suppression marker '*',
preserved verbatim in `suppressed_cells`. Some published counts carry a
trailing '.0'; all values are whole numbers and are stored as BIGINT.

This is the geography enrollment series. It is a DIFFERENT PRODUCT
from the plan/contract-level 'MA & Part D enrollment' files (the
`cms-ma-partd-enrollment` dataset): that one counts enrollment by
contract/plan, this one by beneficiary residence, and their totals
answer different questions. It also differs by design from the
Geographic Variation PUF's full-year-enrollment beneficiary counts
(`cms-medicare-geography`).

## codebook

Official per-column descriptions from the CMS interactive data dictionary for this dataset, plus stored type and per-column suppression counts.

Rows: 63

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| variable_name | VARCHAR | 0.0% | AGED_ESRD_BENES |  |
| label | VARCHAR | 4.8% | Aged Beneficiaries Without ESRD |  |
| description | VARCHAR | 0.0% | Area of beneficiary residence |  |
| stored_type | VARCHAR | 0.0% | BIGINT |  |
| suppressed_cells | BIGINT | 15.9% | 100791 |  |
| note | VARCHAR | 87.3% | CSV header; the official dictionary lists this field as 'Prscrptn_Drug_Deemed... |  |

## enrollment

Medicare Monthly Enrollment, January 2013 - August 2026, one row per period x geography (national / state / county of BENEFICIARY RESIDENCE). period_type makes the two published period kinds explicit: 'Month' rows are counts of beneficiaries enrolled in that calendar month; 'Year' rows are ANNUAL MEANS over enrolled months - neither equals the number of distinct beneficiaries in the year. Counts cover total/Original Medicare/MA-and-other, aged/disabled (with ESRD splits), sex, race, age bands, dual-status detail, Part A/B combinations, and prescription-drug (PDP/MAPD, LIS) enrollment. NULL means the published cell was the suppression marker '*', kept verbatim in suppressed_cells. Never sum across geography levels; never mix period types in one aggregate.

Rows: 590,454

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| YEAR | INTEGER | 0.0% | 2013 |  |
| MONTH | VARCHAR | 0.0% | April |  |
| period_type | VARCHAR | 0.0% | Month |  |
| month_num | INTEGER | 7.3% | 1 |  |
| BENE_GEO_LVL | VARCHAR | 0.0% | County |  |
| BENE_STATE_ABRVTN | VARCHAR | 0.0% | AK |  |
| BENE_STATE_DESC | VARCHAR | 0.0% | Alabama |  |
| BENE_COUNTY_DESC | VARCHAR | 0.0% | Abbeville County |  |
| BENE_FIPS_CD | VARCHAR | 0.0% |       |  |
| fips_cd | VARCHAR | 0.1% | 01 |  |
| TOT_BENES | BIGINT | 1.6% | 0 |  |
| ORGNL_MDCR_BENES | BIGINT | 3.1% | 0 |  |
| MA_AND_OTH_BENES | BIGINT | 3.1% | 0 |  |
| AGED_TOT_BENES | BIGINT | 2.3% | 0 |  |
| AGED_ESRD_BENES | BIGINT | 27.4% | 0 |  |
| AGED_NO_ESRD_BENES | BIGINT | 27.4% | 0 |  |
| DSBLD_TOT_BENES | BIGINT | 2.3% | 0 |  |
| DSBLD_ESRD_AND_ESRD_ONLY_BENES | BIGINT | 31.3% | 0 |  |
| DSBLD_NO_ESRD_BENES | BIGINT | 31.3% | 0 |  |
| MALE_TOT_BENES | BIGINT | 1.7% | 0 |  |
| FEMALE_TOT_BENES | BIGINT | 1.7% | 0 |  |
| WHITE_TOT_BENES | BIGINT | 2.6% | 0 |  |
| BLACK_TOT_BENES | BIGINT | 23.1% | 0 |  |
| API_TOT_BENES | BIGINT | 34.9% | 0 |  |
| HSPNC_TOT_BENES | BIGINT | 15.9% | 0 |  |
| NATIND_TOT_BENES | BIGINT | 48.8% | 0 |  |
| OTHR_TOT_BENES | BIGINT | 39.3% | 0 |  |
| AGE_LT_25_BENES | BIGINT | 44.8% | 0 |  |
| AGE_25_TO_44_BENES | BIGINT | 47.7% | 0 |  |
| AGE_45_TO_64_BENES | BIGINT | 5.3% | 0 |  |
| AGE_65_TO_69_BENES | BIGINT | 2.3% | 0 |  |
| AGE_70_TO_74_BENES | BIGINT | 2.3% | 0 |  |
| AGE_75_TO_79_BENES | BIGINT | 2.3% | 0 |  |
| AGE_80_TO_84_BENES | BIGINT | 2.4% | 0 |  |
| AGE_85_TO_89_BENES | BIGINT | 2.8% | 0 |  |
| AGE_90_TO_94_BENES | BIGINT | 10.0% | 0 |  |
| AGE_GT_94_BENES | BIGINT | 9.9% | 0 |  |
| DUAL_TOT_BENES | BIGINT | 2.1% | 0 |  |
| FULL_DUAL_TOT_BENES | BIGINT | 4.6% | 0 |  |
| PART_DUAL_TOT_BENES | BIGINT | 4.6% | 0 |  |
| NODUAL_TOT_BENES | BIGINT | 2.1% | 0 |  |
| QMB_ONLY_BENES | BIGINT | 14.1% | 0 |  |
| QMB_PLUS_BENES | BIGINT | 7.7% | 0 |  |
| SLMB_ONLY_BENES | BIGINT | 17.1% | 0 |  |
| SLMB_PLUS_BENES | BIGINT | 22.3% | 0 |  |
| QDWI_QI_BENES | BIGINT | 21.8% | 0 |  |
| OTHR_FULL_DUAL_MDCD_BENES | BIGINT | 22.0% | 0 |  |
| A_B_TOT_BENES | BIGINT | 1.6% | 0 |  |
| A_B_ORGNL_MDCR_BENES | BIGINT | 3.1% | 0 |  |
| A_B_MA_AND_OTH_BENES | BIGINT | 3.1% | 0 |  |
| A_TOT_BENES | BIGINT | 1.6% | 0 |  |
| A_ORGNL_MDCR_BENES | BIGINT | 3.1% | 0 |  |
| A_MA_AND_OTH_BENES | BIGINT | 3.1% | 0 |  |
| B_TOT_BENES | BIGINT | 1.6% | 0 |  |
| B_ORGNL_MDCR_BENES | BIGINT | 3.1% | 0 |  |
| B_MA_AND_OTH_BENES | BIGINT | 3.1% | 0 |  |
| PRSCRPTN_DRUG_TOT_BENES | BIGINT | 1.7% | 0 |  |
| PRSCRPTN_DRUG_PDP_BENES | BIGINT | 4.4% | 0 |  |
| PRSCRPTN_DRUG_MAPD_BENES | BIGINT | 4.4% | 0 |  |
| PRSCRPTN_DRUG_DEEMED_ELIGIBLE_FULL_LIS_BENES | BIGINT | 3.6% | 0 |  |
| PRSCRPTN_DRUG_FULL_LIS_BENES | BIGINT | 16.1% | 0 |  |
| PRSCRPTN_DRUG_PARTIAL_LIS_BENES | BIGINT | 15.1% | 0 |  |
| PRSCRPTN_DRUG_NO_LIS_BENES | BIGINT | 1.9% | 0 |  |

## sources

Pinned identity of the published source CSV and captured documentation (URL, SHA-256, bytes, retrieval time).

Rows: 8

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| component | VARCHAR | 0.0% | api_control_la_county_aug2026 |  |
| role | VARCHAR | 0.0% | data |  |
| url | VARCHAR | 0.0% | https://data.cms.gov/data-api/v1/dataset/d7fabe1e-d19b-4333-9eff-e80e0643f2fd... |  |
| sha256 | VARCHAR | 12.5% | 17d7a5f7934e69f1b3eba201a03a2ffba957834a23fd2f5ea463becd607e2eae |  |
| bytes | BIGINT | 12.5% | 12924 |  |
| retrieved_utc | VARCHAR | 0.0% | 2026-12-22T18:30:06Z |  |
| http_last_modified | VARCHAR | 87.5% | Fri, 13 Nov 2026 20:14:18 GMT |  |
| note | VARCHAR | 0.0% | August 2026 edition (catalog 'modified' 2026-11-24); landing page https://dat... |  |

## suppressed_cells

Verbatim suppressed cells of the published CSV, one row per (row key, column); the only published marker is '*'. A count is NULL in enrollment exactly when it appears here; the published file has no empty count cells.

Rows: 3,643,159

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| YEAR | INTEGER | 0.0% | 2013 |  |
| MONTH | VARCHAR | 0.0% | April |  |
| BENE_GEO_LVL | VARCHAR | 0.0% | County |  |
| BENE_STATE_ABRVTN | VARCHAR | 0.0% | AK |  |
| BENE_COUNTY_DESC | VARCHAR | 0.0% | Abbeville County |  |
| BENE_FIPS_CD | VARCHAR | 0.0% |       |  |
| column_name | VARCHAR | 0.0% | AGED_ESRD_BENES |  |
| marker | VARCHAR | 0.0% | * |  |
