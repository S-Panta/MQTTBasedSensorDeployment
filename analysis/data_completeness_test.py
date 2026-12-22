import os
from datetime import datetime, timezone

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
from dotenv import load_dotenv
from hydroserverpy import HydroServer

load_dotenv()

HOST = "https://playground.hydroserver.org"
workspace_id = "01a1362a-52f5-799b-9404-6859faa1fa05"
gaugeheight_datastream_id = "01a136f6-f1f4-75b2-a801-f384b3570144"

LOGGER_FILE = "CR350Series_Station_Log.dat"
LOGGER_TZ = "UTC"

INTERVAL = pd.Timedelta(minutes=15)  # logging interval
SLACK = pd.Timedelta(seconds=30)  # tolerance for timestamp jitter


def authenticate_hs():
    return HydroServer(
        host=HOST,
        email=os.getenv("EMAIL"),
        password=os.getenv("PASSWORD"),
    )


def get_datastream_from_hydroserver(workspace_id, datastream_id):
    hs = authenticate_hs()
    datastreams = hs.datastreams.list(workspace=workspace_id, fetch_all=True)
    matches = [ds for ds in datastreams.items if str(ds.uid) == datastream_id]
    if not matches:
        raise ValueError(
            f"Datastream {datastream_id} not found in workspace {workspace_id}"
        )
    return matches[0]


def load_hydroserver(start=None, end=None):
    datastream = get_datastream_from_hydroserver(
        workspace_id, gaugeheight_datastream_id
    )
    kwargs = {}
    if start is not None:
        kwargs["phenomenon_time_min"] = start
    if end is not None:
        kwargs["phenomenon_time_max"] = end

    df = datastream.get_observations(fetch_all=True, **kwargs).dataframe

    # Column names can vary by hydroserverpy version; check print(df.columns) if this fails
    time_col = "phenomenon_time" if "phenomenon_time" in df.columns else "timestamp"
    value_col = "result" if "result" in df.columns else "value"

    out = pd.DataFrame(
        {
            "time": pd.to_datetime(df[time_col], utc=True),
            "value": df[value_col],
        }
    )
    return out.sort_values("time").reset_index(drop=True), datastream


def load_logger(path, start=None, end=None):
    # TOA5: row 0 = file info, row 1 = column names, rows 2-3 = units/processing
    df = pd.read_csv(path, skiprows=[0, 2, 3], na_values=["NAN", "-9999"])
    out = pd.DataFrame(
        {
            "time": pd.to_datetime(df["TIMESTAMP"])
            .dt.tz_localize(LOGGER_TZ)
            .dt.tz_convert("UTC"),
            "value": df["Stage_cm"],
        }
    )
    if start is not None:
        out = out[out["time"] >= start]
    if end is not None:
        out = out[out["time"] <= end]
    return out.sort_values("time").reset_index(drop=True)


def with_gap_breaks(df):
    """Insert a NaN row after any point followed by a gap > INTERVAL so the line breaks."""
    df = df.dropna(subset=["value"]).reset_index(drop=True)
    gap_after = df["time"].diff().shift(-1) > INTERVAL + SLACK
    breaks = pd.DataFrame(
        {"time": df.loc[gap_after, "time"] + INTERVAL, "value": float("nan")}
    )
    return pd.concat([df, breaks]).sort_values("time")


def plot_timeseries(start=None, end=None):
    hs_df, datastream = load_hydroserver(start, end)
    logger_df = load_logger(LOGGER_FILE, start, end)

    unit = getattr(datastream, "unit_name", "") or ""
    logger_plot = with_gap_breaks(logger_df)
    hs_plot = with_gap_breaks(hs_df)

    fig, ax = plt.subplots(figsize=(13, 6))

    # Logger: thick, semi-transparent line underneath.
    # HydroServer: thinner line on top, so both stay visible where they overlap.
    ax.plot(
        logger_plot["time"],
        logger_plot["value"],
        alpha=0.55,
        label="Logger Stage_cm (internal storage)",
    )
    ax.plot(
        hs_plot["time"],
        hs_plot["value"],
        label=f"HydroServer ({unit})" if unit else "HydroServer",
    )

    ax.set_title("Gauge height: logger vs HydroServer")
    ax.set_xlabel("Time (UTC)")
    ax.set_ylabel("Stage / gauge height")
    ax.grid(True, alpha=0.3)
    ax.legend(loc="upper right")
    ax.xaxis.set_major_formatter(
        mdates.ConciseDateFormatter(ax.xaxis.get_major_locator())
    )
    fig.tight_layout()
    plt.show()

    return hs_df, logger_df


hs_df, logger_df = plot_timeseries(start=datetime(2026, 12, 14, tzinfo=timezone.utc))
