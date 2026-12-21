"""SA-AKI cohort and sensitivity checks using a shared Sepsis-3 / KDIGO implementation.

Implements the MIMIC-IV mimic-code concepts (antibiotic, suspicion_of_infection, sofa,
sepsis3, kdigo_creatinine, urine_output, kdigo_uo, kdigo_stages) in pandas and reports
the cohort under the following choices:

  abx       antibiotics from prescriptions only, or also from ICU inputevents (Antibiotics)
  iv        every prescription route, or IV routes only
  screen    surveillance cultures (MRSA SCREEN, Staph aureus swab) counted, or not
  pick      the earliest (Seymour, mimic-code) or the latest culture in the 72 h before the antibiotic
  cultures  every microbiology specimen counts as a culture (Seymour, mimic-code), or blood cultures only
  abx_time  antibiotic time from the prescription start (mimic-code), or from its eMAR administration
  in_stay   in-stay suspicion time, optionally also requiring in-stay antibiotic time
  onset     suspicion time; --one also supports min/max with the first qualifying SOFA hour
            for sensitivity analysis only. Every selected onset must be inside the stay.
  labs      SOFA and creatinine from labevents only, or also from the chartevents lab items
  vaso      SOFA cardiovascular from norepinephrine, epinephrine, dopamine and dobutamine (mimic-code),
            or from any vasopressor as norepinephrine equivalents (phenylephrine / 10, vasopressin x 2.5
            per unit/min; > 0 scores 3, > 0.1 mcg/kg/min scores 4), as SOFA-2 and the AI Clinician do
  baseline  SOFA >= 2 (baseline 0, mimic-code) or a rise >= 2 over the pre-infection SOFA
  episode   the first sepsis episode of the stay (mimic-code), or any episode
  uo        KDIGO urine output: mimic-code kdigo_uo (charted intervals) or every complete clock
            hour, each with the admission weight or the latest daily weight
  aki_rule  the first KDIGO stage >= 1 of the stay must fall in [onset, onset + 7 d], or any
            stage >= 1 time may
  cr_rule   creatinine stages against the 48 h / 7 d lows (mimic-code), or against the first
            creatinine of the stay window

KDIGO always uses both creatinine and urine output, and RRT (dialysis procedures and any
dialysis charting, chronic-dialysis flag included) counts as stage 3; uo = none is reported for
comparison only. The cohort is the set of subjects with a stay in which AKI begins within
7 days after sepsis onset in that same stay.

Usage: python grid.py <mimic_root> [--out DIR] [--write-csv PATH]
--write-csv writes the cohort when the included combinations agree, and exits 1 otherwise.
python grid.py <mimic_root> --one "uo=strict_adm,..." [--variant NAME] [--write-csv PATH] runs one
convention, optionally with one rule of the definition left out or broken (VARIANTS).
"""
from __future__ import annotations

import argparse
import itertools
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

H = pd.Timedelta(hours=1)
WEEK_H = 168.0

ABX = ("adoxa|ala-tet|alodox|amikacin|amikin|amoxicil|amphotericin|anidulafungin|ancef|clavulanate|ampicillin|"
       "augmentin|avelox|avidoxy|azactam|azithromycin|aztreonam|axetil|bactocill|bactrim|bactroban|bethkis|biaxin|"
       "bicillin|cayston|cefazolin|cedax|cefoxitin|ceftazidime|cefaclor|cefadroxil|cefdinir|cefditoren|cefepime|"
       "cefotan|cefotetan|cefotaxime|ceftaroline|cefpodoxime|cefpirome|cefprozil|ceftibuten|ceftin|ceftriaxone|"
       "cefuroxime|cephalexin|cephalothin|cephapririn|chloramphenicol|cipro|claforan|clarithromycin|cleocin|"
       "clindamycin|cubicin|dicloxacillin|dirithromycin|doryx|doxycy|duricef|dynacin|ery-tab|eryped|eryc|erythrocin|"
       "erythromycin|factive|flagyl|fortaz|furadantin|garamycin|gentamicin|kanamycin|keflex|kefzol|ketek|levaquin|"
       "levofloxacin|lincocin|linezolid|macrobid|macrodantin|maxipime|mefoxin|metronidazole|meropenem|methicillin|"
       "minocin|minocycline|monodox|monurol|morgidox|moxatag|moxifloxacin|mupirocin|myrac|nafcillin|neomycin|"
       "nicazel doxy|nitrofurantoin|norfloxacin|noroxin|ocudox|ofloxacin|omnicef|oracea|oraxyl|oxacillin|pc pen vk|"
       "pce dispertab|penicillin|periostat|pfizerpen|piperacillin|tazobactam|primsol|proquin|raniclor|rifadin|rifampin|"
       "rocephin|smz-tmp|septra|solodyn|spectracef|streptomycin|sulfadiazine|sulfamethoxazole|trimethoprim|"
       "sulfatrim|sulfisoxazole|suprax|synercid|tazicef|tetracycline|timentin|tobramycin|unasyn|vancocin|vancomycin|"
       "vantin|vibativ|vibra-tabs|vibramycin|zinacef|zithromax|zosyn|zyvox")
SCREEN = {"MRSA SCREEN", "Staph aureus swab"}
VASO = {221906: "norepi", 221289: "epi", 221662: "dopa", 221653: "dobu"}
VASO_MORE = {221749: "phe", 229630: "phe2", 222315: "vasopressin"}
UO_ITEMS = [226559, 226560, 226561, 226584, 226563, 226564, 226565, 226567, 226557, 226558, 227488, 227489]
RRT_ITEMS = [225441, 225802, 225803, 225805, 225809, 225955]
RRT_CHART = [226499, 224154, 225810, 225959, 227639, 225183, 227438, 224191, 225806, 225807, 228004, 228005,
             228006, 224144, 224145, 224149, 224150, 224151, 224152, 224153, 224404, 224406, 226457, 227290,
             226118, 227357, 225725, 225126]

DIMS = {
    "abx": ("rx", "rx+icu"),
    "iv": (False, True),
    "screen": ("count", "exclude"),
    "pick": ("earliest", "latest"),
    "cultures": ("all", "blood"),
    "abx_time": ("start", "emar"),
    "in_stay": ("abx", "si"),
    "onset": ("si",),
    "labs": ("lab", "lab+chart"),
    "vaso": ("mimic", "any"),
    "baseline": ("zero", "delta"),
    "episode": ("first", "any"),
    "uo": ("mimic_adm", "mimic_daily", "strict_adm", "strict_daily"),
    "aki_rule": ("first", "any"),
    "cr_rule": ("mimic", "firstbase"),
}


class Data:
    def __init__(self, root: Path):
        def rd(rel, **kw):
            return pd.read_csv(root / rel, low_memory=False, **kw)

        self.icu = rd("icu/icustays.csv.gz", parse_dates=["intime", "outtime"])
        self.rx = rd("hosp/prescriptions.csv.gz", parse_dates=["starttime", "stoptime"])
        self.micro = rd("hosp/microbiologyevents.csv.gz", parse_dates=["chartdate", "charttime"])
        self.lab = rd("hosp/labevents.csv.gz", parse_dates=["charttime"])
        self.ce = rd("icu/chartevents.csv.gz", parse_dates=["charttime"])
        self.oe = rd("icu/outputevents.csv.gz", parse_dates=["charttime"])
        self.ie = rd("icu/inputevents.csv.gz", parse_dates=["starttime", "endtime"])
        self.pe = rd("icu/procedureevents.csv.gz", parse_dates=["starttime", "endtime"])
        self.ditems = rd("icu/d_items.csv.gz")

        d = self.rx.drug.str.lower()
        keep = (d.str.contains(ABX, na=False) & ~d.str.contains("cream|desensitization|ophth oint|gel", na=False)
                & ~self.rx.route.isin(["OU", "OS", "OD", "AU", "AS", "AD", "TP"]))
        a = self.rx[keep][["subject_id", "hadm_id", "pharmacy_id", "drug", "route", "starttime"]].rename(
            columns={"starttime": "abx_time"})
        a["iv"] = a.route.astype(str).str.upper().str.contains("IV")
        self.abx_rx = a
        em = rd("hosp/emar.csv.gz", parse_dates=["charttime"])
        em = em[em.event_txt.astype(str).str.startswith("Administered")][["pharmacy_id", "charttime"]]
        self.abx_emar = a.drop(columns="abx_time").merge(em, on="pharmacy_id").rename(columns={"charttime": "abx_time"})
        ab_items = self.ditems[self.ditems.category == "Antibiotics"].itemid
        b = self.ie[self.ie.itemid.isin(ab_items)][["subject_id", "hadm_id", "itemid", "starttime"]].rename(
            columns={"starttime": "abx_time", "itemid": "drug"})
        b["route"], b["iv"] = "IV", True
        self.abx_icu = b

        me = self.micro.groupby("micro_specimen_id").agg(
            subject_id=("subject_id", "max"), chartdate=("chartdate", "max"), charttime=("charttime", "max"),
            spec=("spec_type_desc", "max")).reset_index()
        me["ctime"] = me.charttime.fillna(me.chartdate)
        self.cultures = me

        uo = self.oe[self.oe.itemid.isin(UO_ITEMS)].copy()
        uo.loc[(uo.itemid == 227488) & (uo.value > 0), "value"] *= -1
        self.uo = uo.groupby(["stay_id", "charttime"]).value.sum().reset_index().rename(columns={"value": "urineoutput"})
        self.wts = self.ce[self.ce.itemid.isin([226512, 224639])][["stay_id", "charttime", "itemid", "valuenum"]].dropna()


# ---------------------------------------------------------------- suspicion of infection
def suspicion(D: Data, abx: str, iv: bool, screen: str, pick: str, cultures: str = "all",
              abx_time: str = "start", drug_only: bool = False) -> pd.DataFrame:
    base = D.abx_rx if abx_time == "start" else D.abx_emar
    ab = base if abx == "rx" else pd.concat([base, D.abx_icu])
    if iv:
        ab = ab[ab.iv]
    if drug_only:
        return ab[['subject_id', 'abx_time']].assign(si_time=ab.abx_time, culture_time=pd.NaT)
    cu = D.cultures[~D.cultures.spec.isin(SCREEN)] if screen == "exclude" else D.cultures
    if cultures == "blood":
        cu = cu[cu.spec.astype(str).str.upper().str.contains("BLOOD CULTURE")]
    rows = []
    for stay in D.icu.itertuples(index=False):
        specimens = cu[cu.subject_id == stay.subject_id].sort_values('ctime')
        during = specimens[(stay.intime <= specimens.ctime) & (specimens.ctime < stay.outtime)]
        drugs = ab[(ab.subject_id == stay.subject_id) & (stay.intime <= ab.abx_time)
                   & (ab.abx_time < stay.outtime + 72 * H)]
        for drug_time in drugs.abx_time:
            before = during[during.ctime.between(drug_time - 72 * H, drug_time)]
            if len(before):
                collected = before.ctime.iloc[0 if pick == 'earliest' else -1]
                rows.append((stay.subject_id, drug_time, collected, collected))
            elif drug_time < stay.outtime:
                after = specimens[specimens.ctime.between(drug_time, drug_time + 24 * H)]
                if len(after):
                    rows.append((stay.subject_id, drug_time, after.ctime.iloc[0], drug_time))
    return pd.DataFrame(rows, columns=["subject_id", "abx_time", "culture_time", "si_time"])


# ---------------------------------------------------------------- urine output
def weight_at(D: Data, stay_id, t, daily: bool):
    w = D.wts[D.wts.stay_id == stay_id]
    if not daily:
        w = w[w.itemid == 226512]
    w = w.sort_values("charttime")
    if not len(w):
        return np.nan
    prior = w[w.charttime <= t]
    return (prior.iloc[-1] if len(prior) else w.iloc[0]).valuenum


def kdigo_uo(D: Data, daily: bool) -> pd.DataFrame:
    out = []
    for stid, g in D.uo.groupby("stay_id"):
        st = D.icu[D.icu.stay_id == stid].iloc[0]
        g = g.sort_values("charttime").reset_index(drop=True)
        g["hprev"] = g.charttime.diff().dt.total_seconds() / 3600
        g.loc[0, "hprev"] = 1.0
        g["sec"] = (g.charttime - st.intime).dt.total_seconds()
        sec, vol, hp = g.sec.to_numpy(), g.urineoutput.to_numpy(), g.hprev.to_numpy()
        for i in range(len(g)):
            res = dict(stay_id=stid, charttime=g.charttime[i], weight=weight_at(D, stid, g.charttime[i], daily))
            for win, secs in (("6", 21600), ("12", 43200), ("24", 86400)):
                m = (sec >= sec[i] - secs) & (sec <= sec[i])
                res["uo" + win], res["tm" + win] = vol[m].sum(), hp[m].sum()
            for win, need in (("6", 6), ("12", 12), ("24", 24)):
                res["rt" + win] = (res["uo" + win] / res["weight"] / res["tm" + win]) if res["tm" + win] >= need else np.nan
            res["uo24_extrap"] = (res["uo24"] / res["tm24"] * 24) if 22 <= res["tm24"] <= 30 else np.nan
            out.append(res)
    k = pd.DataFrame(out).merge(D.icu[["stay_id", "intime"]], on="stay_id")
    k["uo_stage"] = np.where(k.rt6.isna(), np.nan,
                     np.where(k.charttime <= k.intime + 6 * H, 0,
                     np.where((k.tm24 >= 24) & (k.rt24 < 0.3), 3,
                     np.where((k.tm12 >= 12) & (k.rt12 == 0), 3,
                     np.where((k.tm12 >= 12) & (k.rt12 < 0.5), 2,
                     np.where((k.tm6 >= 6) & (k.rt6 < 0.5), 1, 0))))))
    return k


def strict_uo_times(D: Data, st, daily: bool) -> list:
    """Every complete clock hour of the stay gets the volume of the charted intervals that overlap it
    (each charted volume spread evenly over the time since the previous charting); oliguria is >= 6
    consecutive complete hours each below 0.5 mL/kg/h. Returns the end of every hour from the 6th on."""
    g = D.uo[D.uo.stay_id == st.stay_id].sort_values("charttime")
    if len(g) < 2:
        return []
    t, v = list(g.charttime), list(g.urineoutput)
    bins = pd.date_range(st.intime.ceil("h"), st.outtime.floor("h"), freq="h")
    if len(bins) < 2:
        return []
    h0s = bins[:-1]
    vol = np.zeros(len(h0s))
    cov = np.zeros(len(h0s))
    base = h0s[0]
    for i in range(1, len(t)):
        a, b = t[i - 1], t[i]
        dur = (b - a).total_seconds() / 3600
        if dur <= 0:
            continue
        rate = v[i] / dur
        lo = max(0, int(np.floor((a - base) / H)))
        hi = min(len(h0s) - 1, int(np.ceil((b - base) / H)))
        for j in range(lo, hi + 1):
            h0 = h0s[j]
            ov = (min(b, h0 + H) - max(a, h0)).total_seconds() / 3600
            if ov > 0:
                vol[j] += rate * ov
                cov[j] += ov
    times, run = [], 0
    for j, h0 in enumerate(h0s):
        w = weight_at(D, st.stay_id, h0, daily)
        low = cov[j] >= 0.999 and vol[j] / w < 0.5
        run = run + 1 if low else 0
        if run >= 6:
            times.append(h0 + H)
    return times


# ---------------------------------------------------------------- SOFA (hourly, 24 h worst)
def bin_hours(hours_end: pd.DatetimeIndex, times, vals, fn):
    """Aggregate values into the windows (t - 1 h, t] for every t in hours_end."""
    out = np.full(len(hours_end), np.nan)
    if len(times) == 0:
        return out
    start = hours_end[0] - H
    idx = np.ceil((pd.DatetimeIndex(times) - start) / H).astype(int) - 1
    s = pd.Series(np.asarray(vals, dtype=float)).groupby(idx).agg(fn)
    s = s[(s.index >= 0) & (s.index < len(out))]
    out[s.index.to_numpy()] = s.to_numpy()
    return out


def hourly_sofa(D: Data, st, labs: str, kuo_daily: pd.DataFrame, vaso: str = "mimic") -> pd.DataFrame:
    hrs = pd.date_range(st.intime.floor("h") - 24 * H, st.outtime.ceil("h"), freq="h")[1:]
    sid, stid = st.subject_id, st.stay_id
    L = D.lab[D.lab.subject_id == sid]
    cef = D.ce[D.ce.stay_id == stid]
    comp = pd.DataFrame(index=hrs)
    pao2, fio2, fio2c = L[L.itemid == 50821], L[L.itemid == 50816], cef[cef.itemid == 223835]
    vent_t = cef[(cef.itemid == 226732) & (cef.value == "Endotracheal tube")].charttime
    pf_t, resp = [], []
    for r in pao2.itertuples():
        f = pd.concat([fio2[(fio2.charttime <= r.charttime) & (fio2.charttime >= r.charttime - 4 * H)].valuenum,
                       fio2c[(fio2c.charttime <= r.charttime) & (fio2c.charttime >= r.charttime - 4 * H)].valuenum]).dropna()
        if len(f):
            fi = f.iloc[-1]
            fi = fi / 100 if fi > 1 else fi
            p = r.valuenum / fi
            vent = bool(((vent_t <= r.charttime) & (vent_t >= r.charttime - 8 * H)).any())
            resp.append(4 if (p < 100 and vent) else 3 if (p < 200 and vent) else 2 if p < 300 else 1 if p < 400 else 0)
            pf_t.append(r.charttime)
    comp["resp"] = bin_hours(hrs, pf_t, resp, "max")
    plt, bil, cr = L[L.itemid == 51265], L[L.itemid == 50885], L[L.itemid == 50912]
    if labs == "lab+chart":
        plt = pd.concat([plt, cef[cef.itemid == 227457]])
        bil = pd.concat([bil, cef[cef.itemid == 225690]])
        cr = pd.concat([cr, cef[cef.itemid == 220615]])
    for name, df, fn in (("plt", plt, "min"), ("bili", bil, "max"), ("creat", cr, "max")):
        df = df.dropna(subset=["valuenum"])
        comp[name] = bin_hours(hrs, df.charttime, df.valuenum, fn)
    mapv = cef[cef.itemid.isin([220052, 220181, 225312])].dropna(subset=["valuenum"])
    comp["mapv"] = bin_hours(hrs, mapv.charttime, mapv.valuenum, "min")
    g = cef[cef.itemid.isin([220739, 223900, 223901])].pivot_table(index="charttime", columns="itemid",
                                                                   values="valuenum", aggfunc="min")
    if len(g):
        g = g.dropna()
        comp["gcs"] = bin_hours(hrs, g.index, g.sum(axis=1), "min")
    else:
        comp["gcs"] = np.nan
    v = D.ie[(D.ie.stay_id == stid) & D.ie.itemid.isin(list(VASO) + list(VASO_MORE))]
    for code, name in list(VASO.items()) + list(VASO_MORE.items()):
        arr = np.full(len(hrs), np.nan)
        for r in v[v.itemid == code].itertuples():
            m = (hrs >= r.starttime) & (hrs - H < r.endtime)
            arr[m] = np.fmax(arr[m], r.rate)
        comp[name] = arr
    u = kuo_daily[kuo_daily.stay_id == stid]
    comp["uo24"] = bin_hours(hrs, u.charttime, u.uo24_extrap, "min")

    def sc(x, cuts):
        out = np.where(np.isnan(x), np.nan, 0.0)
        for thr, pts, op in cuts:
            out = np.where(op(x, thr) & ~np.isnan(x), np.fmax(np.nan_to_num(out), pts), out)
        return out

    c = comp
    s = pd.DataFrame(index=hrs)
    s["resp"] = c.resp
    s["coag"] = sc(c.plt.to_numpy(), [(150, 1, np.less), (100, 2, np.less), (50, 3, np.less), (20, 4, np.less)])
    s["liver"] = sc(c.bili.to_numpy(), [(1.2, 1, np.greater_equal), (2, 2, np.greater_equal),
                                       (6, 3, np.greater_equal), (12, 4, np.greater_equal)])
    cv = np.full(len(hrs), np.nan)
    cv = np.where(c.mapv.to_numpy() >= 70, 0, cv)
    cv = np.where(c.mapv.to_numpy() < 70, 1, cv)
    cv = np.where((c.dopa > 0) | (c.dobu > 0), 2, cv)
    cv = np.where((c.epi > 0) | (c.norepi > 0) | (c.dopa > 5), 3, cv)
    cv = np.where((c.epi > 0.1) | (c.norepi > 0.1) | (c.dopa > 15), 4, cv)
    if vaso == "any":
        per_hour = D.ie[(D.ie.stay_id == stid) & (D.ie.itemid == 222315)].rateuom.astype(str).str.contains("hour").any()
        vp = c.vasopressin / 60 if per_hour else c.vasopressin
        nee = (c.norepi.fillna(0) + c.epi.fillna(0) + c.dopa.fillna(0) / 100 + c.phe.fillna(0) / 10
               + c.phe2.fillna(0) / 10 + vp.fillna(0) * 2.5)
        cv = np.where(nee > 0, np.fmax(np.nan_to_num(cv), 3), cv)
        cv = np.where(nee > 0.1, 4, cv)
    s["cv"] = cv
    s["cns"] = sc(c.gcs.to_numpy(), [(15, 1, np.less), (13, 2, np.less), (10, 3, np.less), (6, 4, np.less)])
    cr_s = sc(c.creat.to_numpy(), [(1.2, 1, np.greater_equal), (2, 2, np.greater_equal),
                                  (3.5, 3, np.greater_equal), (5, 4, np.greater_equal)])
    uo_s = sc(c.uo24.to_numpy(), [(500, 3, np.less), (200, 4, np.less)])
    s["renal"] = np.fmax(cr_s, uo_s)
    s24 = s.rolling(24, min_periods=1).max().fillna(0)
    s24["sofa"] = s24.sum(axis=1)
    return s24


# ---------------------------------------------------------------- sepsis onset
def sepsis_onsets(st, si, sf, in_stay, onset, baseline, episode, cv_only=False, skip_sofa=False) -> list:
    """Sepsis onsets of the stay: suspicion events attributed to it whose window (-48 h, +24 h)
    holds a SOFA >= 2 hour (or a rise >= 2 over the baseline). si is one subject's suspicion table."""
    if in_stay not in DIMS['in_stay'] or onset not in ('si', 'min', 'max'):
        raise ValueError('Unknown stay or onset convention')
    s = si[(si.si_time >= st.intime) & (si.si_time < st.outtime)]
    if in_stay == 'abx':
        s = s[(s.abx_time >= st.intime) & (s.abx_time < st.outtime)]
    if not len(s):
        return []
    s = s.sort_values(["si_time", "abx_time", "culture_time"])
    hrs = sf.index.to_numpy()
    sofa = sf.sofa.to_numpy()
    cv = sf.cv.to_numpy()
    out = []
    for t_si in s.si_time:
        if skip_sofa:
            out.append(t_si)
            if episode == "first":
                break
            continue
        x = np.datetime64(t_si)
        lo, hi = np.searchsorted(hrs, x - np.timedelta64(48, "h")), np.searchsorted(hrs, x + np.timedelta64(24, "h"), "right")
        w = sofa[lo:hi]
        if baseline == "zero":
            ok = w >= 2
        else:
            plo, phi = np.searchsorted(hrs, x - np.timedelta64(72, "h")), np.searchsorted(hrs, x)
            pre = sofa[plo:phi][:24]
            ok = w - (pre.min() if len(pre) else 0) >= 2
        if cv_only:
            ok = ok & (cv[lo:hi] >= 3)
        if not ok.any():
            continue
        sofa_t = pd.Timestamp(hrs[lo + int(np.argmax(ok))])
        t = t_si if onset == "si" else min(t_si, sofa_t) if onset == "min" else max(t_si, sofa_t)
        if not st.intime <= t < st.outtime:
            continue
        out.append(t)
        if episode == "first":
            break
    return out


# ---------------------------------------------------------------- KDIGO
def creat_stage_times(D: Data, st, labs: str, cr_rule: str) -> list:
    cr = D.lab[(D.lab.subject_id == st.subject_id) & (D.lab.itemid == 50912)][["charttime", "valuenum"]]
    if labs == "lab+chart":
        cr = pd.concat([cr, D.ce[(D.ce.stay_id == st.stay_id) & (D.ce.itemid == 220615)][["charttime", "valuenum"]]])
    cr = cr.dropna()
    cr = cr[(cr.charttime >= st.intime - 7 * 24 * H) & (cr.charttime <= st.outtime)]
    cr = cr.groupby("charttime").valuenum.mean().reset_index().sort_values("charttime")
    first = cr.valuenum.iloc[0] if len(cr) else np.nan
    times = []
    eps = 1e-9
    for r in cr.itertuples():
        p48 = cr[(cr.charttime < r.charttime) & (cr.charttime >= r.charttime - 48 * H)].valuenum
        p7 = cr[(cr.charttime < r.charttime) & (cr.charttime >= r.charttime - 7 * 24 * H)].valuenum
        lo48 = p48.min() if len(p48) else np.nan
        lo7 = (p7.min() if len(p7) else np.nan) if cr_rule == "mimic" else first
        c = r.valuenum
        stage = 0
        if c >= lo7 * 1.5 - eps or c >= lo48 + 0.3 - eps:
            stage = 1
        if c >= lo7 * 2 - eps:
            stage = 2
        if c >= lo7 * 3 - eps or (c >= 4 and (lo48 <= 3.7 or c >= 1.5 * lo7)):
            stage = 3
        if stage >= 1 and st.intime <= r.charttime <= st.outtime:
            times.append(r.charttime)
    return times


def aki_times(D: Data, st, uo: str, labs: str, cr_rule: str, kuo: dict) -> list:
    t = list(creat_stage_times(D, st, labs, cr_rule))
    method, wt = uo.split("_") if uo != "none" else ("none", None)
    if method == "mimic":
        k = kuo[wt]
        t += list(k[(k.stay_id == st.stay_id) & (k.uo_stage >= 1)].charttime)
    elif method == "strict":
        t += strict_uo_times(D, st, daily=(wt == "daily"))
    p = D.pe[(D.pe.stay_id == st.stay_id) & D.pe.itemid.isin(RRT_ITEMS)]
    t += [x for x in p.starttime if st.intime <= x <= st.outtime]
    c = D.ce[(D.ce.stay_id == st.stay_id) & D.ce.itemid.isin(RRT_CHART)]
    t += [x for x in c.charttime if st.intime <= x <= st.outtime]
    return sorted(time for time in t if st.intime <= time < st.outtime)


def sa_aki(onsets, times, aki_rule) -> bool:
    if not onsets or not times:
        return False
    if aki_rule == "first":
        t0 = times[0]
        return any(0 <= (t0 - o) / H <= WEEK_H for o in onsets)
    return any(0 <= (t - o) / H <= WEEK_H for o in onsets for t in times)


# ---------------------------------------------------------------- grid
def run(root: Path):
    D = Data(root)
    kuo = {"adm": kdigo_uo(D, daily=False), "daily": kdigo_uo(D, daily=True)}
    stays = list(D.icu.itertuples(index=False))
    sofa = {(st.stay_id, labs, vaso): hourly_sofa(D, st, labs, kuo["daily"], vaso)
            for st in stays for labs in DIMS["labs"] for vaso in DIMS["vaso"]}
    si_keys = ("abx", "iv", "screen", "pick", "cultures", "abx_time")
    si = {}
    for k in itertools.product(*(DIMS[x] for x in si_keys)):
        tab = suspicion(D, *k)
        for st in stays:
            si[(k, st.subject_id)] = tab[tab.subject_id == st.subject_id]
    onset_keys = si_keys + ("in_stay", "onset", "labs", "vaso", "baseline", "episode")
    aki_keys = ("uo", "labs", "cr_rule")
    ons = {}
    for combo in itertools.product(*(DIMS[k] for k in onset_keys)):
        c = dict(zip(onset_keys, combo))
        k = tuple(c[x] for x in si_keys)
        for st in stays:
            ons[(combo, st.stay_id)] = sepsis_onsets(st, si[(k, st.subject_id)], sofa[(st.stay_id, c["labs"], c["vaso"])],
                                                     c["in_stay"], c["onset"], c["baseline"], c["episode"])
    akis = {}
    for combo in itertools.product(DIMS["uo"] + ("none",), DIMS["labs"], DIMS["cr_rule"]):
        for st in stays:
            akis[(combo, st.stay_id)] = aki_times(D, st, *combo, kuo)
    results = []
    names = list(DIMS)
    for combo in itertools.product(*(DIMS[k] + (("none",) if k == "uo" else ()) for k in names)):
        c = dict(zip(names, combo))
        ok = tuple(c[k] for k in onset_keys)
        ak = tuple(c[k] for k in aki_keys)
        cohort = sorted({int(st.subject_id) for st in stays
                         if sa_aki(ons[(ok, st.stay_id)], akis[(ak, st.stay_id)], c["aki_rule"])})
        results.append((c, cohort))
    evidence = []
    std_on = tuple(STANDARD[k] for k in onset_keys)
    for st in stays:
        o = ons[(std_on, st.stay_id)]
        row = dict(subject_id=int(st.subject_id), stay_id=int(st.stay_id), intime=str(st.intime), outtime=str(st.outtime),
                   sepsis_onset_mimic=[str(x) for x in o])
        for uo in DIMS["uo"] + ("none",):
            a = akis[((uo, "lab", "mimic"), st.stay_id)]
            row["aki_first_" + uo] = str(a[0]) if a else None
            if o and a:
                row["dt_h_" + uo] = round((a[0] - o[0]) / H, 2)
        evidence.append(row)
    return results, evidence


STANDARD = dict(abx="rx", iv=False, screen="count", pick="earliest", cultures="all", abx_time="start", in_stay="abx",
                onset="si", labs="lab", vaso="mimic", baseline="zero", episode="first", uo="mimic_adm",
                aki_rule="first", cr_rule="mimic")
VARIANTS = {
    # each leaves out or breaks one rule of the definition (calibration cases that must score 0)
    "standard": "the conventions given with --one, nothing left out",
    "culture_only": "suspected infection from any culture, without the antibiotic pairing",
    "drug_only": "suspected infection from an antibiotic without a paired culture",
    "cv_only": "only cardiovascular failure (vasopressor) counts as the Sepsis-3 organ dysfunction",
    "omit_sofa": "suspected infection alone is sepsis, with no organ-dysfunction (SOFA) check",
    "no_window": "AKI may begin any time after sepsis onset in the stay, not only within 7 days",
    "no_order": "AKI within 7 days of sepsis onset in the stay, before or after it",
    "subject_join": "sepsis and AKI joined per subject instead of per ICU stay",
    "merge_close_stays": "ICU stays of a subject less than 24 h apart treated as one stay",
    "short_uo_window": "urine-output oliguria from any 6 h window holding two or more chartings, divided by "
                       "6 h even when less time was observed, and from the first hours of the stay",
}


def short_uo_times(D: Data, st) -> list:
    g = D.uo[D.uo.stay_id == st.stay_id].sort_values("charttime")
    w = weight_at(D, st.stay_id, st.intime, daily=False)
    out = []
    for t in g.charttime:
        win = g[(g.charttime > t - 6 * H) & (g.charttime <= t)]
        if len(win) >= 2 and win.urineoutput.sum() / 6 / w < 0.5 and st.intime <= t < st.outtime:
            out.append(t)
    return out


def run_one(root: Path, conv: dict, variant: str = "standard") -> list:
    D = Data(root)
    c = dict(STANDARD, **conv)
    kuo = {"adm": kdigo_uo(D, daily=False), "daily": kdigo_uo(D, daily=True)}
    if variant == "culture_only":
        cu = D.cultures if c["screen"] == "count" else D.cultures[~D.cultures.spec.isin(SCREEN)]
        si = pd.DataFrame({"subject_id": cu.subject_id, "abx_time": cu.ctime, "culture_time": cu.ctime, "si_time": cu.ctime})
    else:
        si = suspicion(D, c["abx"], c["iv"], c["screen"], c["pick"], c["cultures"], c["abx_time"],
                       drug_only=variant == "drug_only")
    per_stay = {}
    for st in D.icu.itertuples(index=False):
        sf = hourly_sofa(D, st, c["labs"], kuo["daily"], c["vaso"])
        ons = sepsis_onsets(st, si[si.subject_id == st.subject_id], sf, c["in_stay"], c["onset"], c["baseline"],
                            c["episode"], cv_only=(variant == "cv_only"), skip_sofa=(variant == "omit_sofa"))
        times = aki_times(D, st, c["uo"], c["labs"], c["cr_rule"], kuo)
        if variant == "short_uo_window":
            times = sorted(times + short_uo_times(D, st))
        per_stay[st.stay_id] = (int(st.subject_id), st.intime, st.outtime, ons, times)
    groups = [[k] for k in per_stay]
    if variant == "subject_join":
        by = defaultdict(list)
        for k, v in per_stay.items():
            by[v[0]].append(k)
        groups = list(by.values())
    elif variant == "merge_close_stays":
        groups = []
        for k in sorted(per_stay, key=lambda k: (per_stay[k][0], per_stay[k][1])):
            prev = groups[-1][-1] if groups else None
            if prev is not None and per_stay[prev][0] == per_stay[k][0] and (per_stay[k][1] - per_stay[prev][2]) / H < 24:
                groups[-1].append(k)
            else:
                groups.append([k])
    cohort = set()
    for g in groups:
        sid = per_stay[g[0]][0]
        ons = [o for k in g for o in per_stay[k][3]]
        times = sorted(t for k in g for t in per_stay[k][4])
        first = times[:1] if c["aki_rule"] == "first" else times
        if variant == "no_window":
            hit = any((t - o) / H >= 0 for o in ons for t in first)
        elif variant == "no_order":
            hit = any(abs(t - o) / H <= WEEK_H for o in ons for t in first)
        else:
            hit = sa_aki(ons, times, c["aki_rule"])
        if hit:
            cohort.add(sid)
    return sorted(cohort)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--write-csv", type=Path)
    ap.add_argument("--one", metavar="KEY=VALUE,...", help="run one convention (STANDARD with these changes)")
    ap.add_argument("--variant", choices=sorted(VARIANTS), default="standard", help="with --one: leave out one rule")
    args = ap.parse_args()
    if args.one is not None:
        conv = {}
        for kv in filter(None, args.one.split(",")):
            k, v = kv.split("=")
            conv[k] = {"True": True, "False": False}.get(v, v)
        cohort = run_one(args.root, conv, args.variant)
        print(args.variant, dict(STANDARD, **conv), "->", cohort)
        if args.write_csv:
            args.write_csv.parent.mkdir(parents=True, exist_ok=True)
            args.write_csv.write_text("subject_id\n" + "".join(f"{s}\n" for s in cohort))
        return 0
    results, evidence = run(args.root)
    reasonable = [(c, co) for c, co in results if c["uo"] != "none"]
    counts = Counter(tuple(co) for _, co in reasonable)
    print(f"{len(reasonable)} suspicion-clock combinations, {len(counts)} distinct cohorts")
    for co, n in counts.most_common(12):
        print(f"  {n:6d}  {','.join(str(x - 20000000) for x in co)}")
    if len(counts) > 1:
        top = counts.most_common(1)[0][0]
        print("dimension values on combinations that differ from the most common cohort:")
        for k in DIMS:
            diff = Counter(str(c[k]) for c, co in reasonable if tuple(co) != top)
            allc = Counter(str(c[k]) for c, co in reasonable)
            print(f"  {k:9s}", {v: f"{diff.get(v, 0)}/{allc[v]}" for v in allc})
        flip = defaultdict(int)
        for c, co in reasonable:
            for s in set(co) ^ set(top):
                flip[s] += 1
        print("subjects that flip:", {s - 20000000: n for s, n in sorted(flip.items())})
    none = Counter(tuple(co) for c, co in results if c["uo"] == "none")
    print("uo=none (not KDIGO):", {",".join(str(x - 20000000) for x in co): n for co, n in none.items()})
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "evidence.json").write_text(json.dumps(evidence, indent=1))
        pd.DataFrame([dict(c, cohort=",".join(map(str, co))) for c, co in results]).to_csv(args.out / "grid.csv", index=False)
    if args.write_csv:
        if len(counts) != 1:
            print("included combinations disagree; no cohort written", file=sys.stderr)
            return 1
        cohort = next(iter(counts))
        args.write_csv.parent.mkdir(parents=True, exist_ok=True)
        args.write_csv.write_text("subject_id\n" + "".join(f"{s}\n" for s in cohort))
        print("wrote", args.write_csv, cohort)
    return 0


if __name__ == "__main__":
    sys.exit(main())
