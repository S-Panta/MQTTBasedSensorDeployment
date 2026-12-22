import pandas as pd

FILE_PATH = "CR350Series_Station_Log.dat"
TIME_COL = None
INTERVAL = "15min"
MISSING_CODES = ["", "NAN", "NaN", "NULL", "-999", "-9999", "-7999"]


def read_dat(path):
    """Read a .dat file (Campbell TOA5 or ordinary delimited text)."""
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        first_line = f.readline()

    options = {"na_values": MISSING_CODES, "encoding": "utf-8-sig"}

    if first_line.strip().strip('"').startswith("TOA5"):
        return pd.read_csv(path, skiprows=[0, 2, 3], **options)

    return pd.read_csv(path, sep=None, engine="python", **options)


def main():
    df = read_dat(FILE_PATH)
    time_col = TIME_COL or df.columns[0]
    df[time_col] = pd.to_datetime(df[time_col], errors="coerce")
    df.insert(0, "data_row", range(1, len(df) + 1))

    print(f"Rows read: {len(df)}")

    value_cols = df.columns.drop("data_row")
    bad = df[df[value_cols].isna().any(axis=1)]
    print(f"\n=== Rows with missing values: {len(bad)} ===")
    for _, row in bad.iterrows():
        empty = [str(c) for c in value_cols if pd.isna(row[c])]
        print(
            f"Data row {row['data_row']} | {row[time_col]} | missing: {', '.join(empty)}"
        )

    times = df[time_col].dropna()
    if times.empty:
        print("\nNo valid timestamps found. Check TIME_COL and the date format.")
        return

    duplicates = times[times.duplicated()]
    print(f"\n=== Duplicate timestamps: {len(duplicates)} ===")
    for t in duplicates:
        print(t)

    off_grid = times[times != times.dt.floor(INTERVAL)]
    print(f"\n=== Off-interval timestamps: {len(off_grid)} ===")
    for t in off_grid:
        print(t)

    expected = pd.date_range(
        times.min().ceil(INTERVAL), times.max().floor(INTERVAL), freq=INTERVAL
    )
    missing = expected.difference(pd.DatetimeIndex(times))
    print(f"\n=== Missing timestamps: {len(missing)} of {len(expected)} expected ===")
    for t in missing:
        print(t)


if __name__ == "__main__":
    main()
