"""Reading BDG2 without ever touching the reserved sites, and the hourly
grid helpers."""
import numpy as np
import pandas as pd

from . import config as C


def hour_index(ts):
    """Hours since 2016-01-01 00:00 on the fixed clock."""
    return ((pd.to_datetime(ts) - pd.Timestamp(C.START)) // pd.Timedelta("1h")).astype(int)


def day_index(date):
    return int((pd.Timestamp(date) - pd.Timestamp(C.START)) // pd.Timedelta("1D"))


def date_of(day):
    return (pd.Timestamp(C.START) + pd.Timedelta(days=int(day))).date().isoformat()


def site_of(meter_id):
    return meter_id.split("_")[0]


def allowed_columns(path, reserved=None):
    """Header of a wide meter csv minus every reserved-site column."""
    reserved = C.reserved_sites() if reserved is None else reserved
    cols = pd.read_csv(path, nrows=0).columns
    return [c for c in cols if c == "timestamp" or site_of(c) not in reserved]


def read_meters(kind="cleaned"):
    """Wide electricity table (timestamp x meter) without reserved sites."""
    path = C.BDG2 / "data/meters" / kind / ("electricity_cleaned.csv" if kind == "cleaned" else "electricity.csv")
    df = pd.read_csv(path, usecols=allowed_columns(path), parse_dates=["timestamp"])
    assert not {site_of(c) for c in df.columns[1:]} & C.reserved_sites()
    return df


def read_weather(sites):
    w = pd.read_csv(C.BDG2 / "data/weather/weather.csv", parse_dates=["timestamp"])
    assert set(sites).isdisjoint(C.reserved_sites())
    return w[w.site_id.isin(sites)]


def read_metadata():
    m = pd.read_csv(C.BDG2 / "data/metadata/metadata.csv")
    return m[~m.site_id.isin(C.reserved_sites())]


def load_archive():
    tel = pd.read_parquet(C.ARCHIVE / "telemetry.parquet")
    wx = pd.read_parquet(C.ARCHIVE / "weather.parquet")
    meters = pd.read_csv(C.MANIFESTS / "meters.csv")
    return tel, wx, meters


def dense(tel, meters, value="kwh"):
    """(n_meters, N_HOURS) float32 array, NaN where there is no reading."""
    pos = {m: i for i, m in enumerate(meters)}
    out = np.full((len(meters), C.N_HOURS), np.nan, np.float32)
    t = tel[tel.meter_id.isin(pos)]
    out[t.meter_id.map(pos).values, t.hour.values] = t[value].values
    return out
