import os

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from dotenv import load_dotenv
from hydroserverpy import HydroServer
from plotly.subplots import make_subplots

load_dotenv()

WORKSPACE_ID = "01a1362a-52f5-799b-9404-6859faa1fa05"
INTERVAL = "15min"
TZ = "America/Denver"  # Logan, Utah
START_DATE = "2026-10-22"  # plot starts at midnight Logan time on this date
EXTEND_TO_NOW = True  # a stream that stopped reporting counts as down until now

# plot size
FIG_WIDTH = 1000
ROW_HEIGHT = 55  # pixels per bar strip

GREEN, YELLOW, ORANGE, RED, GRAY = "#2da44e", "#dbab09", "#e16f24", "#cf222e", "#d0d7de"
STATUS_NAMES = ["No gaps", "Minor gaps", "Partial outage", "Full outage", "No data"]


def authenticate_hs():
    return HydroServer(
        host="https://playground.hydroserver.org",
        email=os.getenv("EMAIL"),
        password=os.getenv("PASSWORD"),
    )


def now_local():
    """Current time in Logan, Utah (tz-aware)."""
    return pd.Timestamp.now(tz="UTC").tz_convert(TZ)


def floor_local(freq):
    """Floor the current Logan time to freq (done in UTC to avoid DST ambiguity)."""
    return now_local().tz_convert("UTC").floor(freq).tz_convert(TZ)


def get_slots(df):
    if "timestamp" in df.columns:
        raw = df["timestamp"]
    elif "phenomenon_time" in df.columns:
        raw = df["phenomenon_time"]
    else:
        raw = df.index.to_series()
    ts = pd.DatetimeIndex(pd.to_datetime(raw, utc=True))
    # round in UTC (offsets are whole hours, so slots line up), then convert to Logan time
    return ts.round(INTERVAL).drop_duplicates().sort_values().tz_convert(TZ)


def availability_series(slots):
    """True = a reading exists in that 15-min slot."""
    end = slots.max()
    if EXTEND_TO_NOW:
        end = max(end, floor_local(INTERVAL))
    grid = pd.date_range(slots.min(), end, freq=INTERVAL)
    return pd.Series(grid.isin(slots), index=grid)


def find_gaps(s):
    """Runs of consecutive empty 15-min slots -> list of (start, end, n_slots)."""
    missing = ~s
    run_id = (missing != missing.shift()).cumsum()
    return [
        (run.index[0], run.index[-1], len(run))
        for _, run in missing[missing].groupby(run_id[missing])
    ]


def status_code(frac_missing):
    if np.isnan(frac_missing):
        return 4
    if frac_missing == 0:
        return 0
    if frac_missing < 0.5:
        return 1
    if frac_missing < 1:
        return 2
    return 3


def fmt_minutes(m):
    h, mm = divmod(int(m), 60)
    return f"{h}h {mm:02d}m" if h else f"{mm}m"


def build_row(s, gaps, hours):
    step = pd.Timedelta(INTERVAL)
    hour = pd.Timedelta(hours=1)

    # fraction of 15-min slots missing per hour (NaN where the stream has no record)
    frac = (~s).resample("h").mean().reindex(hours)

    # only gaps that touch the plotted window
    win_start, win_end = hours[0], hours[-1] + hour
    gaps = [g for g in gaps if g[0] < win_end and g[1] + step > win_start]

    codes, texts = [], []
    for h, f in zip(hours, frac.values):
        codes.append(status_code(f))
        h_end = h + hour
        if np.isnan(f):
            texts.append(f"<b>{h:%b %d, %Y %H:00}–{h_end:%H:00}</b><br>No data")
            continue

        lines = [
            f"<b>{h:%b %d, %Y %H:00}–{h_end:%H:00}</b>",
            f"{(1 - f) * 100:.0f}% available",
        ]
        if f > 0:
            for g_start, g_end, _ in gaps:
                g_stop = g_end + step  # a gap runs through the end of its last slot
                if g_start < h_end and g_stop > h:
                    a, b = max(g_start, h), min(g_stop, h_end)
                    lines.append(
                        f"Gap {a:%H:%M}–{b:%H:%M} ({fmt_minutes((b - a).total_seconds() / 60)})"
                    )
        texts.append("<br>".join(lines))
    return codes, texts


def collect():
    hs = authenticate_hs()
    datastreams = hs.datastreams.list(workspace=WORKSPACE_ID, fetch_all=True)
    print(f"Total datastreams: {len(datastreams.items)}")

    cr350_uuid = "01a136fc-527c-7fc1-a588-27493d61c79c"
    mayfly_uuid = "01a136fc-9f31-7f1d-93c5-3ea786c3dc9e"

    selected_datastreams = [
        ds for ds in datastreams.items if str(ds.uid) in [cr350_uuid, mayfly_uuid]
    ]
    results = {}
    for ds in selected_datastreams:
        label = f"{ds.name} ({str(ds.uid)[:8]})"
        try:
            df = ds.get_observations(fetch_all=True).dataframe
            if df is None or df.empty:
                print(f"{label}: no observations")
                continue
            s = availability_series(get_slots(df))
            gaps = find_gaps(s)
            results[label] = (s, gaps)
            print(
                f"{label}: {len(gaps)} gaps, {int((~s).sum())} of {len(s)} slots missing"
            )
        except Exception as e:
            print(f"{label}: failed ({type(e).__name__}: {e})")
    return results


def plot_status(results):
    if not results:
        print("No observation data available to plot.")
        return

    start = pd.Timestamp(START_DATE, tz=TZ)
    hours = pd.date_range(start, floor_local("h"), freq="h")
    colors = [GREEN, YELLOW, ORANGE, RED, GRAY]
    n = len(results)

    # plotly draws the wall-clock time it is given, so pass Logan local time without tz info
    x_bars = (hours + pd.Timedelta(minutes=30)).tz_localize(None)
    x_range = [
        start.tz_localize(None),
        (hours[-1] + pd.Timedelta(hours=1)).tz_localize(None),
    ]

    fig = make_subplots(
        rows=n,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.3 / n if n > 1 else 0,
    )

    for i, (label, (s, gaps)) in enumerate(results.items(), start=1):
        codes, texts = build_row(s, gaps, hours)

        # bar centred on the middle of its hour so it covers [h, h + 1h)
        fig.add_trace(
            go.Bar(
                x=x_bars,
                y=[1] * len(hours),
                width=3600 * 1000,
                marker=dict(color=[colors[c] for c in codes], line=dict(width=0)),
                hovertext=texts,
                hoverinfo="text",
                showlegend=False,
            ),
            row=i,
            col=1,
        )
        fig.update_yaxes(visible=False, range=[0, 1], row=i, col=1)

        # header above each strip: name on the left, uptime and gaps on the right
        name = label.rsplit(" (", 1)[0]
        w = s[start:]
        uptime = f"{w.mean() * 100:.2f}% uptime" if len(w) else "no data"
        in_window = [g for g in gaps if g[1] >= start]
        longest = max((g[2] for g in in_window), default=0) * 15
        extra = (
            f"  ·  {len(in_window)} gaps, longest {fmt_minutes(longest)}"
            if in_window
            else ""
        )

        axis = "yaxis" if i == 1 else f"yaxis{i}"
        top = fig.layout[axis].domain[1]
        fig.add_annotation(
            xref="paper",
            yref="paper",
            x=0,
            y=top + 0.015,
            xanchor="left",
            yanchor="bottom",
            showarrow=False,
            text=f"<b>{name}</b>",
            font=dict(size=12, color="#24292f"),
        )
        fig.add_annotation(
            xref="paper",
            yref="paper",
            x=1,
            y=top + 0.015,
            xanchor="right",
            yanchor="bottom",
            showarrow=False,
            text=f"{uptime}{extra}",
            font=dict(size=11, color="#57606a"),
        )

    # legend entries (dummy traces)
    for name, c in zip(STATUS_NAMES, colors):
        fig.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="markers",
                name=name,
                marker=dict(size=9, color=c, symbol="square"),
            ),
            row=1,
            col=1,
        )

    fig.update_xaxes(
        range=x_range,
        showgrid=False,
        zeroline=False,
        showline=False,
        tickformat="%b %d",
        dtick=7 * 86400000,
        tickfont=dict(size=11, color="#57606a"),
    )

    fig.update_layout(
        title=dict(
            text=f"Data availability · hourly · {start:%b %d, %Y} to now (Logan, UT time)",
            x=0,
            font=dict(size=15, color="#24292f"),
        ),
        width=FIG_WIDTH,
        height=ROW_HEIGHT * n + 150,
        bargap=0,
        plot_bgcolor="white",
        paper_bgcolor="white",
        margin=dict(l=20, r=20, t=60, b=70),
        hoverlabel=dict(bgcolor="white", font_size=12, align="left"),
        legend=dict(
            orientation="h",
            yref="container",
            y=0.01,
            yanchor="bottom",
            x=0,
            xanchor="left",
            font=dict(size=11),
        ),
    )
    fig.show()


if __name__ == "__main__":
    plot_status(collect())
