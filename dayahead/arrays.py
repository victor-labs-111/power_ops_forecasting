"""Dense hourly arrays for a set of meters (and their sites' weather), with
the hour each value becomes available, so a run can see the data "as of" a
moment."""
import numpy as np

from . import config as C


class Feeds:
    def __init__(self, tel, wx, meters):
        """meters: DataFrame with meter_id, site_id (one row per meter, in order)."""
        self.meters = meters.reset_index(drop=True)
        self.sites = sorted(self.meters.site_id.unique())
        self.site_pos = {s: i for i, s in enumerate(self.sites)}
        self.meter_site = self.meters.site_id.map(self.site_pos).values
        M, S = len(self.meters), len(self.sites)
        self.Y = np.full((M, C.N_HOURS), np.nan, np.float32)
        self.Ya = np.full((M, C.N_HOURS), np.iinfo(np.int32).max, np.int64)   # available_at (hour index)
        pos = {m: i for i, m in enumerate(self.meters.meter_id)}
        t = tel[tel.meter_id.isin(pos)]
        r = t.meter_id.map(pos).values
        self.Y[r, t.hour.values] = t.kwh.values
        self.Ya[r, t.hour.values] = t.available_at.values
        self.T = np.full((S, C.N_HOURS), np.nan, np.float32)
        self.Ta = np.full((S, C.N_HOURS), np.iinfo(np.int32).max, np.int64)
        w = wx[wx.site_id.isin(self.site_pos)]
        r = w.site_id.map(self.site_pos).values
        self.T[r, w.hour.values] = w.air_temp.values
        self.Ta[r, w.hour.values] = w.available_at.values

    def as_of(self, hour, start=0, end=C.N_HOURS, rows=None):
        """Meter and weather arrays for hours [start, end) with everything
        that had not arrived by `hour` set to NaN. Returns (Y, T, meter_site)
        where meter_site maps the returned meter rows to rows of T."""
        rows = np.arange(len(self.meters)) if rows is None else np.asarray(rows)
        Y = np.where(self.Ya[rows, start:end] <= hour, self.Y[rows, start:end], np.nan)
        T = np.where(self.Ta[:, start:end] <= hour, self.T[:, start:end], np.nan)
        return Y, T, self.meter_site[rows]
