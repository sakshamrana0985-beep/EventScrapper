"""Excel/CSV export: Leads, Priority leads, Industry breakdown."""

import csv
import logging
from dataclasses import asdict
from pathlib import Path

import pandas as pd

from src.enrich import Exhibitor
from src.scoring import PRIORITY_THRESHOLD

log = logging.getLogger("exhibitor_intel")


def export(exhibitors: list[Exhibitor], basename: str) -> None:
    Path(basename).parent.mkdir(parents=True, exist_ok=True)

    df = pd.DataFrame([asdict(e) for e in exhibitors])
    df = df.sort_values("icp_fit_score", ascending=False)

    csv_path = f"{basename}.csv"
    xlsx_path = f"{basename}.xlsx"
    df.to_csv(csv_path, index=False, quoting=csv.QUOTE_MINIMAL)

    with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Leads")
        hot = df[df["icp_fit_score"] >= PRIORITY_THRESHOLD]
        if not hot.empty:
            hot.to_excel(writer, index=False, sheet_name="Priority leads")
        summary = (df.groupby("industry")
                     .agg(companies=("name", "count"),
                          avg_fit=("icp_fit_score", "mean"))
                     .round(1)
                     .sort_values("companies", ascending=False))
        summary.to_excel(writer, sheet_name="Industry breakdown")

    log.info("wrote %s and %s", csv_path, xlsx_path)
    log.info("%d companies | %d priority leads",
              len(df), len(df[df["icp_fit_score"] >= PRIORITY_THRESHOLD]))
    print(f"\nWrote {csv_path} and {xlsx_path}")
    print(f"{len(df)} companies | {len(hot)} priority leads")
