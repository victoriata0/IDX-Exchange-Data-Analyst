"""
Weeks 8–10 – Tableau data prep
------------------------------
Makes two small, Tableau-ready CSVs from the cleaned pipeline output so the
dashboards load fast and every required field is ready to drag in.

Inputs:  output/sold_flagged.csv     (Week 7: all sold rows + outlier flags)
         output/listings_cleaned.csv (Weeks 4–5)
Outputs: output/tableau/tableau_sold.csv
         output/tableau/tableau_listings.csv
         output/tableau/prep_report.txt

What it does
  - Keeps one row per listing (drops older duplicate copies, Weeks 4–5 flag)
  - ZIP codes cut to 5 digits as text (ZIP+4 like 94401-1234 -> 94401) so
    Tableau can place them on a map; leading zeros are kept
  - Adds a month field (first day of the month) for monthly charts:
      sold:     close_month_date   from CloseDate
      listings: list_month_date    from ListingContractDate (new listings)
  - Blanks price ratios that are list-price typos (Week 7
    ratio_entry_error_flag), so averages aren't wrecked by a ratio of 9,000,000
  - Keeps the Week 7 outlier flag as a column (key_outlier_flag) and adds
    in_filtered_dataset, so each dashboard can show all sales or only the
    filtered ones with one filter
  - Keeps only the columns the dashboards use
"""
from pathlib import Path
import sys
import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parent.parent

# If this is a copy (e.g. github_upload/scripts), the data is one folder further up
if not any(BASE.glob("CRMLS*.csv")) and any(BASE.parent.glob("CRMLS*.csv")):
    BASE = BASE.parent
OUT = BASE / "output"
TAB = OUT / "tableau"
TAB.mkdir(parents=True, exist_ok=True)


class Tee:
    """Print to the console and to prep_report.txt at the same time."""
    def __init__(self, path):
        # buffering=1 writes each line right away, so the report is complete
        # even when IDLE keeps the program running after it finishes
        self.file = open(path, "w", buffering=1)
        self.stdout = sys.stdout
    def write(self, s):
        self.stdout.write(s); self.file.write(s)
    def flush(self):
        self.stdout.flush(); self.file.flush()

sys.stdout = Tee(TAB / "prep_report.txt")


def zip5(s):
    """First 5 digits of a ZIP code, as text; anything else -> blank."""
    z = s.astype(str).str.extract(r"(\d{5})")[0]
    return z


def as_bool(s):
    return s.astype(str).str.strip().str.lower().isin(["true", "1", "1.0"])


# SOLD -------------------------------------------------------------------------
sold = pd.read_csv(OUT / "sold_flagged.csv", low_memory=False,
                   parse_dates=["CloseDate"], dtype={"PostalCode": str})
n0 = len(sold)
sold = sold[~as_bool(sold["duplicate_listingkey_flag"])].copy()
print(f"SOLD: {n0:,} rows -> {len(sold):,} after dropping older duplicate copies")

sold["PostalCode"] = zip5(sold["PostalCode"])
sold["close_month_date"] = sold["CloseDate"].dt.to_period("M").dt.to_timestamp()
bad = as_bool(sold["ratio_entry_error_flag"])
for c in ("price_ratio", "close_to_original_list_ratio"):
    sold.loc[bad, c] = np.nan
sold["key_outlier_flag"] = as_bool(sold["key_outlier_flag"])
sold["in_filtered_dataset"] = ~sold["key_outlier_flag"]

SOLD_COLS = ["ListingKey", "CloseDate", "close_month_date", "close_yrmo",
             "ClosePrice", "ListPrice", "OriginalListPrice",
             "price_ratio", "close_to_original_list_ratio", "price_per_sqft",
             "DaysOnMarket", "LivingArea", "BedroomsTotal", "BathroomsTotalInteger",
             "City", "CountyOrParish", "PostalCode", "PropertySubType",
             "school_district", "Latitude", "Longitude", "rate_30yr_fixed",
             "ListAgentFullName", "ListOfficeName", "BuyerOfficeName",
             "key_outlier_flag", "in_filtered_dataset"]
sold = sold[[c for c in SOLD_COLS if c in sold]]
sold.to_csv(TAB / "tableau_sold.csv", index=False, date_format="%Y-%m-%d")
print(f"   saved tableau_sold.csv: {len(sold):,} rows x {sold.shape[1]} columns")
print(f"   months: {sold['close_month_date'].min():%Y-%m} to {sold['close_month_date'].max():%Y-%m}")
print(f"   in_filtered_dataset: {sold['in_filtered_dataset'].sum():,} "
      f"(outliers: {sold['key_outlier_flag'].sum():,})")
print(f"   missing ZIP: {sold['PostalCode'].isna().sum():,}   "
      f"distinct ZIPs: {sold['PostalCode'].nunique():,}")
print(f"   missing ListAgentFullName: {sold['ListAgentFullName'].isna().sum():,}   "
      f"missing ListOfficeName: {sold['ListOfficeName'].isna().sum():,}")

# LISTINGS ---------------------------------------------------------------------
lst = pd.read_csv(OUT / "listings_cleaned.csv", low_memory=False,
                  parse_dates=["ListingContractDate"], dtype={"PostalCode": str})
n0 = len(lst)
lst = lst[~as_bool(lst["duplicate_listingkey_flag"])].copy()
print(f"\nLISTINGS: {n0:,} rows -> {len(lst):,} after dropping older duplicate copies")
lst["PostalCode"] = zip5(lst["PostalCode"])
lst["list_month_date"] = lst["ListingContractDate"].dt.to_period("M").dt.to_timestamp()
LIST_COLS = ["ListingKey", "ListingContractDate", "list_month_date",
             "ListPrice", "OriginalListPrice", "LivingArea",
             "City", "CountyOrParish", "PostalCode", "PropertySubType",
             "ListAgentFullName", "ListOfficeName"]
lst = lst[[c for c in LIST_COLS if c in lst]]
lst.to_csv(TAB / "tableau_listings.csv", index=False, date_format="%Y-%m-%d")
print(f"   saved tableau_listings.csv: {len(lst):,} rows x {lst.shape[1]} columns")
print(f"   months: {lst['list_month_date'].min():%Y-%m} to {lst['list_month_date'].max():%Y-%m}")
print(f"   missing ZIP: {lst['PostalCode'].isna().sum():,}")

# Reference numbers to check the dashboards against ----------------------------
print("\nCHECK NUMBERS (your Tableau charts should match these)")
chk = sold.groupby("close_month_date").agg(
    closed_sales=("ListingKey", "size"),
    median_close_price=("ClosePrice", "median"),
    avg_days_on_market=("DaysOnMarket", "mean"),
    avg_close_to_original=("close_to_original_list_ratio", "mean"))
f = sold[sold["in_filtered_dataset"]]
chk["avg_dom_filtered"] = f.groupby("close_month_date")["DaysOnMarket"].mean()
chk["avg_close_to_original_filtered"] = f.groupby("close_month_date")["close_to_original_list_ratio"].mean()
chk["new_listings"] = lst.groupby("list_month_date").size()
chk.index = chk.index.strftime("%Y-%m")
chk.to_csv(TAB / "check_numbers_by_month.csv")
print(chk.round({"median_close_price": 0, "avg_days_on_market": 1,
                 "avg_close_to_original": 3, "avg_dom_filtered": 1,
                 "avg_close_to_original_filtered": 3}).to_string())
