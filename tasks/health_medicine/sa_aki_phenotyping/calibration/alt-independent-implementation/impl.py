"""Sepsis-associated AKI (SA-AKI) phenotype on a MIMIC-IV style database.

Definition
  * Sepsis-3 (Seymour et al. 2016, as operationalised in MIT-LCP mimic-code):
      suspected infection = antibiotic + culture pairing
        (culture <= 72 h before the antibiotic, or culture <= 24 h after it);
      suspected-infection (SI) time = culture time if the culture came first,
        else the antibiotic time;
      sepsis = SOFA (24-h rolling worst, baseline assumed 0) >= 2 at any hourly
        row whose end lies in [SI - 48 h, SI + 24 h];
      sepsis onset = SI time of the earliest qualifying SI event of the stay.
  * KDIGO 2012 AKI: serum creatinine (>=0.3 mg/dL within 48 h, >=1.5x lowest
    value of the previous 7 days, 2x, 3x, >=4.0), urine output (<0.5 ml/kg/h
    for 6 h, <0.5 for 12 h, <0.3 for 24 h or anuria 12 h) and initiation of
    RRT (stage 3).
  * SA-AKI = first KDIGO stage >= 1 of the ICU stay occurs at or after sepsis
    onset and no later than 7 days (168 h) after it, in the same ICU stay.

Usage:  python -I impl.py <data_dir> <out_dir>
"""
import sys
import os
import re
import numpy as np
import pandas as pd

H = pd.Timedelta(hours=1)

# ----------------------------------------------------------------------------
# configuration (every convention in one place)
# ----------------------------------------------------------------------------
CFG = dict(
    abx_extra=True,          # add systemic antibacterials missing from mimic-code list
    abx_exclude_base=True,   # mimic-code: drop drug_type == 'BASE'
    abx_stay_window_pre_h=0, # antibiotic must start in [intime - x, outtime)
    culture_before_h=72,
    culture_after_h=24,
    culture_tie_counts=True, # culture charted at the same minute as the antibiotic pairs
    culture_exclude_screen=False,
    sofa_pre_h=48,
    sofa_post_h=24,
    sofa_baseline='zero',    # 'zero' (mimic-code) or 'pre' (delta vs min SOFA before window)
    onset='si',              # 'si' | 'sofa' | 'min' | 'max'
    weight='durations',      # 'durations' (mimic-code weight_durations) | 'admit'
    include_rrt=True,
    aki_rule='first_in_stay',  # or 'first_after_onset'
    aki_window_h=168,
)

# ----------------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------------

def rd(d, sub, name, **kw):
    return pd.read_csv(os.path.join(d, sub, name + '.csv.gz'), **kw)


ABX_PATTERNS = [
    'adoxa', 'ala-tet', 'alodox', 'amikacin', 'amikin', 'amoxicill', 'amphotericin',
    'anidulafungin', 'ancef', 'clavulanate', 'ampicillin', 'augmentin', 'avelox',
    'avidoxy', 'azactam', 'azithromycin', 'aztreonam', 'axetil', 'bactocill',
    'bactrim', 'bactroban', 'bethkis', 'biaxin', 'bicillin l-a', 'cayston',
    'cefazolin', 'cedax', 'cefoxitin', 'ceftazidime', 'cefaclor', 'cefadroxil',
    'cefdinir', 'cefditoren', 'cefepime', 'cefotan', 'cefotetan', 'cefotaxime',
    'ceftaroline', 'cefpodoxime', 'cefpirome', 'cefprozil', 'ceftibuten', 'ceftin',
    'ceftriaxone', 'cefuroxime', 'cephalexin', 'cephalothin', 'cephapririn',
    'chloramphenicol', 'cipro', 'claforan', 'clarithromycin', 'cleocin',
    'clindamycin', 'cubicin', 'dicloxacillin', 'dirithromycin', 'doryx', 'doxycy',
    'duricef', 'dynacin', 'ery-tab', 'eryped', 'eryc', 'erythrocin', 'erythromycin',
    'factive', 'flagyl', 'fortaz', 'furadantin', 'garamycin', 'gentamicin',
    'kanamycin', 'keflex', 'kefzol', 'ketek', 'levaquin', 'levofloxacin',
    'lincocin', 'linezolid', 'macrobid', 'macrodantin', 'maxipime', 'mefoxin',
    'metronidazole', 'meropenem', 'methicillin', 'minocin', 'minocycline',
    'monodox', 'monurol', 'morgidox', 'moxatag', 'moxifloxacin', 'mupirocin',
    'myrac', 'nafcillin', 'neomycin', 'nicazel doxy 30', 'nitrofurantoin',
    'norfloxacin', 'noroxin', 'ocudox', 'ofloxacin', 'omnicef', 'oracea', 'oraxyl',
    'oxacillin', 'pc pen vk', 'pce dispertab', 'penicillin', 'piperacillin',
    'tazobactam', 'primsol', 'proquin', 'raniclor', 'rifadin', 'rifampin',
    'rocephin', 'smz-tmp', 'septra', 'solodyn', 'spectracef', 'streptomycin',
    'sulfadiazine', 'sulfamethoxazole', 'sulfameth', 'trimethoprim', 'sulfatrim',
    'sulfisoxazole', 'suprax', 'synercid', 'tazicef', 'tetracycline', 'timentin',
    'tobramycin', 'unasyn', 'vancocin', 'vancomycin', 'vantin', 'vibativ',
    'vibra-tabs', 'vibramycin', 'zinacef', 'zithromax', 'zosyn', 'zyvox',
]
# systemic antibacterials that the mimic-code list misses
ABX_EXTRA = ['ertapenem', 'invanz', 'imipenem', 'primaxin', 'doripenem', 'daptomycin',
             'tigecycline', 'colistin', 'polymyxin', 'fosfomycin', 'ceftolozane',
             'avibactam', 'cefiderocol', 'telavancin', 'dalbavancin', 'oritavancin',
             'tedizolid']


def antibiotics(d, icu, cfg):
    pr = rd(d, 'hosp', 'prescriptions', parse_dates=['starttime', 'stoptime'])
    drug = pr['drug'].fillna('').str.lower()
    route = pr['route'].fillna('')
    pats = ABX_PATTERNS + (ABX_EXTRA if cfg['abx_extra'] else [])
    is_abx = drug.str.contains('|'.join(re.escape(p) for p in pats))
    keep = is_abx
    if cfg['abx_exclude_base']:
        keep &= pr['drug_type'].fillna('') != 'BASE'
    keep &= ~route.isin(['OU', 'OS', 'OD', 'AU', 'AS', 'AD', 'TP'])
    keep &= ~route.str.lower().str.contains('ear|eye')
    keep &= ~drug.str.contains('cream|desensitization|ophth oint|gel')
    ab = pr.loc[keep, ['subject_id', 'hadm_id', 'drug', 'route', 'drug_type',
                       'starttime', 'stoptime']].copy()
    ab = ab[ab.starttime.notna()]
    # stay attribution: same hospital admission, start within the ICU stay
    m = ab.merge(icu[['hadm_id', 'stay_id', 'intime', 'outtime']], on='hadm_id', how='left')
    pre = pd.Timedelta(hours=cfg['abx_stay_window_pre_h'])
    inside = (m.starttime >= m.intime - pre) & (m.starttime < m.outtime)
    m.loc[~inside, 'stay_id'] = np.nan
    m = m.sort_values(['subject_id', 'starttime', 'stay_id']).drop_duplicates(
        ['subject_id', 'hadm_id', 'drug', 'starttime', 'stoptime'], keep='first')
    return m


SCREEN_SPEC = re.compile(r'MRSA SCREEN|Staph aureus swab|SEROLOGY|EBV|CMV|LYME|Influenza', re.I)


def cultures(d, cfg):
    me = rd(d, 'hosp', 'microbiologyevents', parse_dates=['chartdate', 'charttime'])
    if cfg['culture_exclude_screen']:
        me = me[~me.spec_type_desc.fillna('').str.contains(SCREEN_SPEC)]
    pos = me.org_name.notna() & (me.org_name.astype(str).str.strip() != '') & (me.org_itemid != 90856)
    me = me.assign(pos=pos.astype(int))
    g = me.groupby('micro_specimen_id').agg(
        subject_id=('subject_id', 'max'), hadm_id=('hadm_id', 'max'),
        chartdate=('chartdate', 'max'), charttime=('charttime', 'max'),
        specimen=('spec_type_desc', 'max'), positive=('pos', 'max')).reset_index()
    return g


def suspicion_of_infection(ab, me, cfg):
    """mimic-code suspicion_of_infection: one row per antibiotic."""
    rows = []
    bef = pd.Timedelta(hours=cfg['culture_before_h'])
    aft = pd.Timedelta(hours=cfg['culture_after_h'])
    me_by_subj = {s: g.sort_values(['chartdate', 'charttime']) for s, g in me.groupby('subject_id')}
    for r in ab.itertuples(index=False):
        cand = me_by_subj.get(r.subject_id)
        t = r.starttime
        prior = nxt = None
        if cand is not None:
            ct = cand.charttime
            has = ct.notna()
            if cfg['culture_tie_counts']:
                c1 = has & (ct <= t) & (t <= ct + bef)
            else:
                c1 = has & (ct < t) & (t <= ct + bef)
            # date-only cultures (charttime missing)
            adate = t.normalize()
            c1d = (~has) & (adate >= cand.chartdate) & (adate <= cand.chartdate + pd.Timedelta(days=3))
            collected = ct.fillna(cand.chartdate)
            p = cand[(c1 | c1d) & (collected >= r.intime) & (collected < r.outtime)]
            if len(p):
                prior = p.iloc[0]
            c2 = has & (t < ct) & (ct <= t + aft)
            n = cand[c2]
            if len(n):
                nxt = n.iloc[0]
        if prior is None and nxt is None:
            si = 0; si_time = pd.NaT; ctime = pd.NaT; spec = None
        else:
            si = 1
            if prior is not None:
                ctime = prior.charttime if pd.notna(prior.charttime) else prior.chartdate
                si_time = ctime
                spec = prior.specimen
            else:
                ctime = nxt.charttime
                si_time = t
                spec = nxt.specimen
        rows.append(dict(subject_id=r.subject_id, hadm_id=r.hadm_id, stay_id=r.stay_id,
                         antibiotic=r.drug, antibiotic_time=t, suspected_infection=si,
                         suspected_infection_time=si_time, culture_time=ctime, specimen=spec))
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------
# urine output and weight (mimic-code urine_output, weight_durations, kdigo_uo)
# ----------------------------------------------------------------------------
UO_ITEMS = [226559, 226560, 226561, 226584, 226563, 226564, 226565, 226567,
            226557, 226558, 227488, 227489]


def urine_output(d):
    oe = rd(d, 'icu', 'outputevents', parse_dates=['charttime'])
    oe = oe[oe.itemid.isin(UO_ITEMS)].copy()
    oe['uo'] = np.where((oe.itemid == 227488) & (oe.value > 0), -oe.value, oe.value)
    return oe.groupby(['stay_id', 'charttime'], as_index=False)['uo'].sum()


def weight_durations(ce, icu, mode):
    w = ce[ce.itemid.isin([226512, 224639]) & ce.valuenum.notna() & (ce.valuenum > 0)][
        ['stay_id', 'charttime', 'itemid', 'valuenum']].copy()
    w['wtype'] = np.where(w.itemid == 226512, 'admit', 'daily')
    if mode == 'admit':
        w = w.sort_values('charttime')
        a = w[w.wtype == 'admit'].groupby('stay_id').first()
        f = w.groupby('stay_id').first()
        f.update(a)
        out = icu[['stay_id', 'intime', 'outtime']].merge(f['valuenum'].rename('weight').reset_index(), on='stay_id')
        out['starttime'] = out.intime - 2 * H
        out['endtime'] = out.outtime + 2 * H
        return out[['stay_id', 'starttime', 'endtime', 'weight']]
    w = w.sort_values(['stay_id', 'wtype', 'charttime'])
    w['rn'] = w.groupby(['stay_id', 'wtype']).cumcount() + 1
    w = w.merge(icu[['stay_id', 'intime', 'outtime']], on='stay_id')
    w['starttime'] = np.where((w.wtype == 'admit') & (w.rn == 1), w.intime - 2 * H, w.charttime)
    w['starttime'] = pd.to_datetime(w['starttime'])
    w = w.sort_values(['stay_id', 'starttime'])
    w['endtime'] = w.groupby('stay_id').starttime.shift(-1)
    w['endtime'] = w['endtime'].fillna(w.outtime + 2 * H)
    w = w.rename(columns={'valuenum': 'weight'})
    first = w.groupby('stay_id').first().reset_index()
    fix = first[first.intime < first.starttime].copy()
    fix['endtime'] = fix['starttime']
    fix['starttime'] = fix.intime - 2 * H
    out = pd.concat([w[['stay_id', 'starttime', 'endtime', 'weight']],
                     fix[['stay_id', 'starttime', 'endtime', 'weight']]], ignore_index=True)
    return out


def kdigo_uo(uo, wd, icu):
    out = []
    for sid, g in uo.groupby('stay_id'):
        g = g.sort_values('charttime').reset_index(drop=True)
        intime = icu.loc[icu.stay_id == sid, 'intime'].iloc[0]
        sec = (g.charttime - intime).dt.total_seconds().values
        hprev = np.r_[1.0, np.diff(sec) / 3600.0]
        v = g.uo.values
        res = {}
        for X in (6, 12, 24):
            vol = np.empty(len(g)); tm = np.empty(len(g))
            for i in range(len(g)):
                msk = (sec >= sec[i] - X * 3600) & (sec <= sec[i])
                vol[i] = v[msk].sum(); tm[i] = hprev[msk].sum()
            res[X] = (vol, tm)
        df = pd.DataFrame({'stay_id': sid, 'charttime': g.charttime,
                           'uo_6': res[6][0], 'tm_6': res[6][1],
                           'uo_12': res[12][0], 'tm_12': res[12][1],
                           'uo_24': res[24][0], 'tm_24': res[24][1]})
        # weight in effect: starttime < charttime <= endtime
        ws = wd[wd.stay_id == sid]
        wt = []
        for t in df.charttime:
            m = ws[(ws.starttime < t) & (ws.endtime >= t)]
            wt.append(m.weight.iloc[0] if len(m) else np.nan)
        df['weight'] = wt
        for X in (6, 12, 24):
            df[f'rt_{X}'] = np.where(df[f'tm_{X}'] >= X,
                                     np.round(df[f'uo_{X}'] / df.weight / df[f'tm_{X}'], 4), np.nan)
        df['intime'] = intime
        out.append(df)
    k = pd.concat(out, ignore_index=True)

    def stage(r):
        if pd.isna(r.rt_6):
            return np.nan
        if r.charttime <= r.intime + 6 * H:
            return 0
        if r.tm_24 >= 24 and r.rt_24 < 0.3:
            return 3
        if r.tm_12 >= 12 and r.rt_12 == 0:
            return 3
        if r.tm_12 >= 12 and r.rt_12 < 0.5:
            return 2
        if r.tm_6 >= 6 and r.rt_6 < 0.5:
            return 1
        return 0
    k['stage_uo'] = k.apply(stage, axis=1)
    return k


# ----------------------------------------------------------------------------
# creatinine (mimic-code kdigo_creatinine / kdigo_stages)
# ----------------------------------------------------------------------------

def kdigo_creat(le, icu):
    cr = le[(le.itemid == 50912) & le.valuenum.notna() & (le.valuenum <= 150)]
    out = []
    for s in icu.itertuples(index=False):
        c = cr[(cr.subject_id == s.subject_id) & (cr.charttime >= s.intime - pd.Timedelta(days=7))
               & (cr.charttime <= s.outtime)]
        c = c.groupby('charttime', as_index=False).valuenum.mean().sort_values('charttime')
        for r in c.itertuples(index=False):
            p48 = c[(c.charttime < r.charttime) & (c.charttime >= r.charttime - 48 * H)].valuenum
            p7 = c[(c.charttime < r.charttime) & (c.charttime >= r.charttime - pd.Timedelta(days=7))].valuenum
            out.append(dict(stay_id=s.stay_id, charttime=r.charttime, creat=r.valuenum,
                            low48=p48.min() if len(p48) else np.nan,
                            low7=p7.min() if len(p7) else np.nan))
    k = pd.DataFrame(out)

    def stage(r):
        c, l48, l7 = r.creat, r.low48, r.low7
        if pd.notna(l7) and c >= 3 * l7:
            return 3
        if c >= 4 and ((pd.notna(l48) and l48 <= 3.7) or (pd.notna(l7) and c >= 1.5 * l7)):
            return 3
        if pd.notna(l7) and c >= 2 * l7:
            return 2
        if pd.notna(l48) and c >= l48 + 0.3:
            return 1
        if pd.notna(l7) and c >= 1.5 * l7:
            return 1
        return 0
    k['stage_cr'] = k.apply(stage, axis=1)
    return k


RRT_CE_ACTIVE = [226499, 224154, 225810, 225959, 227639, 225183, 227438, 224191, 225806,
                 225807, 228004, 228005, 228006, 224144, 224149, 224150, 224151, 224152,
                 224153, 224404, 224406, 226457, 227290]
RRT_PE = [225441, 225802, 225803, 225805, 225809, 225955]


def rrt_events(ce, d):
    a = ce[ce.itemid.isin(RRT_CE_ACTIVE) & (ce.valuenum.notna() | ce.value.notna())][['stay_id', 'charttime']]
    pe = rd(d, 'icu', 'procedureevents', parse_dates=['starttime'])
    b = pe[pe.itemid.isin(RRT_PE)][['stay_id', 'starttime']].rename(columns={'starttime': 'charttime'})
    r = pd.concat([a, b]).drop_duplicates()
    r['stage_rrt'] = 3
    return r


# ----------------------------------------------------------------------------
# SOFA (mimic-code sofa.sql, hourly, 24-h rolling worst)
# ----------------------------------------------------------------------------

def ventilation_intervals(ce, d):
    pe = rd(d, 'icu', 'procedureevents', parse_dates=['starttime', 'endtime'])
    iv = pe[pe.itemid == 225792][['stay_id', 'starttime', 'endtime']]
    # charted invasive devices / modes, grouped into episodes (gap > 14 h splits)
    inv_dev = ce[(ce.itemid == 226732) & ce.value.isin(['Endotracheal tube', 'Tracheostomy tube'])]
    inv_mode = ce[ce.itemid.isin([223849, 229314]) & ce.value.notna() &
                  ~ce.value.isin(['Other', 'See Notes', 'Standby', 'CPAP', 'CPAP/PSV', 'CPAP/PPS',
                                  'Spont', 'SPONT', 'NIV', 'NIV-ST', 'DuoPaP', 'nasal CPAP'])]
    ch = pd.concat([inv_dev, inv_mode])[['stay_id', 'charttime']].sort_values(['stay_id', 'charttime'])
    eps = []
    for sid, g in ch.groupby('stay_id'):
        t = g.charttime.tolist()
        st = t[0]; prev = t[0]
        for x in t[1:]:
            if x - prev > 14 * H:
                eps.append((sid, st, prev)); st = x
            prev = x
        eps.append((sid, st, prev))
    ep = pd.DataFrame(eps, columns=['stay_id', 'starttime', 'endtime'])
    return pd.concat([iv, ep], ignore_index=True)


def gcs_table(ce):
    g = ce[ce.itemid.isin([220739, 223900, 223901])][['stay_id', 'charttime', 'itemid', 'value', 'valuenum']]
    p = g.pivot_table(index=['stay_id', 'charttime'], columns='itemid', values='valuenum', aggfunc='max').reset_index()
    for c in (220739, 223900, 223901):
        if c not in p:
            p[c] = np.nan
    ett = g[(g.itemid == 223900) & (g.value == 'No Response-ETT')][['stay_id', 'charttime']].assign(ett=1)
    p = p.merge(ett, on=['stay_id', 'charttime'], how='left')
    out = []
    for sid, s in p.groupby('stay_id'):
        s = s.sort_values('charttime').reset_index(drop=True)
        for i, r in s.iterrows():
            vals = {}
            for c in (220739, 223900, 223901):
                v = r[c]
                if pd.isna(v):
                    prev = s.iloc[:i]
                    prev = prev[(prev.charttime >= r.charttime - 6 * H) & prev[c].notna()]
                    v = prev[c].iloc[-1] if len(prev) else np.nan
                vals[c] = v
            if r.get('ett') == 1:
                tot = 15  # mimic-code: intubated, verbal not assessable -> assume normal
            elif any(pd.isna(x) for x in vals.values()):
                tot = np.nan
            else:
                tot = sum(vals.values())
            out.append((sid, r.charttime, tot))
    return pd.DataFrame(out, columns=['stay_id', 'charttime', 'gcs'])


def sofa_hourly(d, icu, ce, le, kuo):
    ie = rd(d, 'icu', 'inputevents', parse_dates=['starttime', 'endtime'])
    vent = ventilation_intervals(ce, d)
    gcs = gcs_table(ce)
    mbp = ce[ce.itemid.isin([220052, 220181, 225312]) & (ce.valuenum > 0) & (ce.valuenum < 400)][
        ['stay_id', 'charttime', 'valuenum']]
    fio2 = ce[ce.itemid == 223835][['subject_id', 'charttime', 'valuenum']].copy()
    v = fio2.valuenum
    fio2['fio2'] = np.where((v > 0) & (v <= 1), v * 100, np.where((v >= 20) & (v <= 100), v, np.nan))
    fio2 = fio2[fio2.fio2.notna()]
    po2 = le[(le.itemid == 50821) & le.valuenum.notna()][['subject_id', 'charttime', 'valuenum']]
    labs = {k: le[(le.itemid == it) & le.valuenum.notna()][['subject_id', 'charttime', 'valuenum']]
            for k, it in (('plt', 51265), ('bili', 50885), ('cr', 50912))}
    vaso = {k: ie[ie.itemid == it][['stay_id', 'starttime', 'endtime', 'rate', 'rateuom', 'patientweight']]
            for k, it in (('norepi', 221906), ('epi', 221289), ('dopa', 221662), ('dobu', 221653))}
    for k, x in vaso.items():
        r = x.rate.copy()
        r = np.where(x.rateuom == 'mg/kg/min', r * 1000.0, r)
        x['vrate'] = r

    # blood gas P/F (PaO2 has no linked specimen type in this extract: treated as arterial)
    bg = []
    for r in po2.itertuples(index=False):
        f = fio2[(fio2.subject_id == r.subject_id) & (fio2.charttime >= r.charttime - 4 * H) &
                 (fio2.charttime <= r.charttime)].sort_values('charttime')
        if len(f):
            bg.append((r.subject_id, r.charttime, 100 * r.valuenum / f.fio2.iloc[-1]))
    bg = pd.DataFrame(bg, columns=['subject_id', 'charttime', 'pf'])

    rows = []
    for s in icu.itertuples(index=False):
        end0 = (s.intime + pd.Timedelta(minutes=59)).floor('h')
        nh = int(np.ceil((s.outtime - s.intime) / H))
        hrs = np.arange(-24, nh + 1)
        ends = [end0 + int(h) * H for h in hrs]
        bgs = bg[bg.subject_id == s.subject_id].copy()
        vs = vent[vent.stay_id == s.stay_id]
        bgs['vent'] = [bool(((vs.starttime <= t) & (vs.endtime >= t)).any()) for t in bgs.charttime]
        mb = mbp[mbp.stay_id == s.stay_id]
        gc = gcs[gcs.stay_id == s.stay_id]
        lb = {k: x[x.subject_id == s.subject_id] for k, x in labs.items()}
        vz = {k: x[x.stay_id == s.stay_id] for k, x in vaso.items()}
        ku = kuo[kuo.stay_id == s.stay_id] if kuo is not None else None
        for h, e in zip(hrs, ends):
            st = e - H
            def win(df, col='charttime'):
                return df[(df[col] > st) & (df[col] <= e)]
            b = win(bgs)
            pf_v = b[b.vent].pf.min() if len(b) else np.nan
            pf_nv = b[~b.vent].pf.min() if len(b) else np.nan
            m = win(mb).valuenum.min()
            g = win(gc).gcs.min()
            plt_ = win(lb['plt']).valuenum.min()
            bil = win(lb['bili']).valuenum.max()
            crm = win(lb['cr']).valuenum.max()
            rates = {}
            for k, x in vz.items():
                a = x[(e > x.starttime) & (e <= x.endtime)]
                rates[k] = a.vrate.max() if len(a) else np.nan
            uo24 = np.nan
            if ku is not None and len(ku):
                kk = win(ku)
                kk = kk[(kk.tm_24 >= 22) & (kk.tm_24 <= 30)]
                if len(kk):
                    uo24 = (kk.uo_24 / kk.tm_24 * 24).max()
            rows.append(dict(stay_id=s.stay_id, hr=h, starttime=st, endtime=e, pf_vent=pf_v,
                             pf_novent=pf_nv, mbp_min=m, gcs_min=g, plt_min=plt_, bili_max=bil,
                             cr_max=crm, uo_24hr=uo24, **{'rate_' + k: v for k, v in rates.items()}))
    sc = pd.DataFrame(rows)

    def resp(r):
        if r.pf_vent < 100: return 4
        if r.pf_vent < 200: return 3
        if r.pf_novent < 300: return 2
        if r.pf_vent < 300: return 2
        if r.pf_novent < 400: return 1
        if r.pf_vent < 400: return 1
        if pd.isna(r.pf_vent) and pd.isna(r.pf_novent): return np.nan
        return 0

    def coag(x):
        if pd.isna(x): return np.nan
        return 4 if x < 20 else 3 if x < 50 else 2 if x < 100 else 1 if x < 150 else 0

    def liver(x):
        if pd.isna(x): return np.nan
        return 4 if x >= 12 else 3 if x >= 6 else 2 if x >= 2 else 1 if x >= 1.2 else 0

    def cv(r):
        dop, epi, ne, dob = r.rate_dopa, r.rate_epi, r.rate_norepi, r.rate_dobu
        if dop > 15 or epi > 0.1 or ne > 0.1: return 4
        if dop > 5 or epi <= 0.1 or ne <= 0.1: return 3
        if dop > 0 or dob > 0: return 2
        if r.mbp_min < 70: return 1
        if all(pd.isna(v) for v in (r.mbp_min, dop, dob, epi, ne)): return np.nan
        return 0

    def cns(x):
        if pd.isna(x): return np.nan
        return 4 if x < 6 else 3 if x < 10 else 2 if x < 13 else 1 if x < 15 else 0

    def renal(r):
        c, u = r.cr_max, r.uo_24hr
        if c >= 5.0: return 4
        if u < 200: return 4
        if 3.5 <= c < 5.0: return 3
        if u < 500: return 3
        if 2.0 <= c < 3.5: return 2
        if 1.2 <= c < 2.0: return 1
        if pd.isna(c) and pd.isna(u): return np.nan
        return 0

    sc['respiration'] = sc.apply(resp, axis=1)
    sc['coagulation'] = sc.plt_min.map(coag)
    sc['liver'] = sc.bili_max.map(liver)
    sc['cardiovascular'] = sc.apply(cv, axis=1)
    sc['cns'] = sc.gcs_min.map(cns)
    sc['renal'] = sc.apply(renal, axis=1)
    comps = ['respiration', 'coagulation', 'liver', 'cardiovascular', 'cns', 'renal']
    sc = sc.sort_values(['stay_id', 'hr'])
    for c in comps:
        sc[c + '_24h'] = sc.groupby('stay_id')[c].transform(lambda x: x.rolling(24, min_periods=1).max()).fillna(0)
    sc['sofa_24h'] = sc[[c + '_24h' for c in comps]].sum(axis=1)
    return sc


# ----------------------------------------------------------------------------
# main pipeline
# ----------------------------------------------------------------------------

def run(d, cfg=CFG):
    icu = rd(d, 'icu', 'icustays', parse_dates=['intime', 'outtime'])
    ce = rd(d, 'icu', 'chartevents', parse_dates=['charttime'], low_memory=False)
    le = rd(d, 'hosp', 'labevents', parse_dates=['charttime'], low_memory=False)

    ab = antibiotics(d, icu, cfg)
    me = cultures(d, cfg)
    soi = suspicion_of_infection(ab, me, cfg)

    uo = urine_output(d)
    wd = weight_durations(ce, icu, cfg['weight'])
    kuo = kdigo_uo(uo, wd, icu)
    sofa = sofa_hourly(d, icu, ce, le, kuo)
    kcr = kdigo_creat(le, icu)
    rrt = rrt_events(ce, d) if cfg['include_rrt'] else pd.DataFrame(columns=['stay_id', 'charttime', 'stage_rrt'])

    # ---------------- Sepsis-3 per stay
    sep_rows = []
    pre = pd.Timedelta(hours=cfg['sofa_pre_h']); post = pd.Timedelta(hours=cfg['sofa_post_h'])
    for s in icu.itertuples(index=False):
        si = soi[(soi.stay_id == s.stay_id) & (soi.suspected_infection == 1)
                 & (soi.suspected_infection_time >= s.intime) & (soi.suspected_infection_time < s.outtime)].sort_values(
            ['suspected_infection_time', 'antibiotic_time', 'culture_time'])
        sf = sofa[sofa.stay_id == s.stay_id]
        first_si = si.suspected_infection_time.min() if len(si) else pd.NaT
        hit = None
        for r in si.itertuples(index=False):
            w = sf[(sf.endtime >= r.suspected_infection_time - pre) & (sf.endtime <= r.suspected_infection_time + post)]
            if cfg['sofa_baseline'] == 'pre':
                base = sf[sf.endtime < r.suspected_infection_time - pre].sofa_24h
                b0 = base.min() if len(base) else 0
                ok = w[(w.sofa_24h - b0) >= 2]
            else:
                ok = w[w.sofa_24h >= 2]
            if len(ok):
                first_sofa = ok.sort_values('endtime').iloc[0]
                sit, stt = r.suspected_infection_time, first_sofa.endtime
                onset = {'si': sit, 'sofa': stt, 'min': min(sit, stt), 'max': max(sit, stt)}[cfg['onset']]
                if s.intime <= onset < s.outtime:
                    hit = (r, first_sofa, onset)
                    break
        if hit is None:
            sep_rows.append(dict(stay_id=s.stay_id, si_time=first_si, onset=pd.NaT, sofa_time=pd.NaT,
                                 sofa=np.nan, antibiotic=None, antibiotic_time=pd.NaT, culture_time=pd.NaT,
                                 specimen=None))
            continue
        r, srow, onset = hit
        sit = r.suspected_infection_time; stt = srow.endtime
        sep_rows.append(dict(stay_id=s.stay_id, si_time=sit, onset=onset, sofa_time=stt,
                             sofa=srow.sofa_24h, antibiotic=r.antibiotic, antibiotic_time=r.antibiotic_time,
                             culture_time=r.culture_time, specimen=r.specimen))
    sep = pd.DataFrame(sep_rows)

    # ---------------- KDIGO per stay
    st = pd.concat([
        kcr[['stay_id', 'charttime', 'stage_cr']],
        kuo[['stay_id', 'charttime', 'stage_uo']],
        rrt[['stay_id', 'charttime', 'stage_rrt']]], ignore_index=True)
    st = st.groupby(['stay_id', 'charttime'], as_index=False).max()
    for c in ('stage_cr', 'stage_uo', 'stage_rrt'):
        st[c] = st[c].astype(float)
    st['stage'] = st[['stage_cr', 'stage_uo', 'stage_rrt']].fillna(0).max(axis=1)
    st = st.merge(icu[['stay_id', 'intime', 'outtime']], on='stay_id')
    st['in_icu'] = (st.charttime >= st.intime) & (st.charttime < st.outtime)

    out = []
    for s in icu.itertuples(index=False):
        e = sep[sep.stay_id == s.stay_id].iloc[0]
        k = st[(st.stay_id == s.stay_id) & st.in_icu].sort_values('charttime')
        pos = k[k.stage >= 1]
        pre_icu = st[(st.stay_id == s.stay_id) & ~st.in_icu & (st.charttime < s.intime) & (st.stage >= 1)]
        first = pos.iloc[0] if len(pos) else None
        aki_t = first.charttime if first is not None else pd.NaT
        src = ''
        if first is not None:
            src = '+'.join(n for n, c in (('creatinine', 'stage_cr'), ('urine output', 'stage_uo'),
                                           ('RRT', 'stage_rrt')) if first[c] >= 1)
        aki_after = pd.NaT; src_after = ''
        if pd.notna(e.onset):
            pa = pos[pos.charttime >= e.onset]
            if len(pa):
                aki_after = pa.charttime.iloc[0]
                fa = pa.iloc[0]
                src_after = '+'.join(n for n, c in (('creatinine', 'stage_cr'), ('urine output', 'stage_uo'),
                                                     ('RRT', 'stage_rrt')) if fa[c] >= 1)
        use_t = aki_t if cfg['aki_rule'] == 'first_in_stay' else aki_after
        use_src = src if cfg['aki_rule'] == 'first_in_stay' else src_after
        hrs = (use_t - e.onset) / H if pd.notna(use_t) and pd.notna(e.onset) else np.nan
        inc = bool(pd.notna(hrs) and 0 <= hrs <= cfg['aki_window_h'])
        out.append(dict(subject_id=s.subject_id, stay_id=s.stay_id,
                        suspected_infection_time=e.si_time, sepsis_onset=e.onset,
                        aki_time=use_t, aki_source=use_src,
                        hours_onset_to_aki=round(hrs, 2) if pd.notna(hrs) else np.nan,
                        included='yes' if inc else 'no',
                        # diagnostics
                        sofa_time=e.sofa_time, sofa_at_hit=e.sofa, antibiotic=e.antibiotic,
                        antibiotic_time=e.antibiotic_time, culture_time=e.culture_time,
                        specimen=e.specimen, first_aki_in_stay=aki_t, first_aki_source=src,
                        first_aki_after_onset=aki_after, first_aki_after_onset_source=src_after,
                        max_stage=k.stage.max() if len(k) else np.nan,
                        pre_icu_aki=len(pre_icu) > 0))
    res = pd.DataFrame(out)
    return res, dict(ab=ab, me=me, soi=soi, sofa=sofa, kcr=kcr, kuo=kuo, rrt=rrt, stages=st, sep=sep, wd=wd)


def main():
    d = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
    o = sys.argv[2] if len(sys.argv) > 2 else os.path.dirname(os.path.abspath(__file__))
    res, _ = run(d)
    per = res[['subject_id', 'stay_id', 'antibiotic_time', 'culture_time', 'suspected_infection_time', 'sepsis_onset', 'aki_time',
               'aki_source', 'hours_onset_to_aki', 'included']]
    per.to_csv(os.path.join(o, 'per_stay.csv'), index=False)
    subj = sorted(int(v) for v in res.loc[res.included == 'yes', 'subject_id'].unique())
    pd.DataFrame({'subject_id': subj}).to_csv(os.path.join(o, 'sa_aki_patients.csv'), index=False)
    print(per.to_string())
    print('cohort:', subj)


if __name__ == '__main__':
    main()
