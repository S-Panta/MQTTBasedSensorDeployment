import os

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from dotenv import load_dotenv
from hydroserverpy import HydroServer

load_dotenv()

WORKSPACE_ID = "01a1362a-52f5-799b-9404-6859faa1fa05"
INTERVAL = "15min"


def authenticate_hs():
    return HydroServer(
        host="https://playground.hydroserver.org",
        email=os.getenv("EMAIL"),
        password=os.getenv("PASSWORD"),
    )


cr350_uuid = "01a136fc-527c-7fc1-a588-27493d61c79c"
mayfly_uuid = "01a136fc-9f31-7f1d-93c5-3ea786c3dc9e"

hs = authenticate_hs()
datastreams = hs.datastreams.list(workspace=WORKSPACE_ID, fetch_all=True)
print(f"Total datastreams: {len(datastreams.items)}")


target_uuids = {cr350_uuid, mayfly_uuid}

selected_datastreams = [
    ds for ds in datastreams.items if str(ds.uid) in [cr350_uuid, mayfly_uuid]
]

print(f"Selected: {len(selected_datastreams)}")

for ds in selected_datastreams:
    print(ds.name)

    df = ds.get_observations(fetch_all=True).dataframe
    print(f"Observations: {len(df)}")


# for ds in selected_datastreams:
#     print(type(ds))
# df = ds.get_observations(fetch_all=True).dataframe
# print(len(df))
