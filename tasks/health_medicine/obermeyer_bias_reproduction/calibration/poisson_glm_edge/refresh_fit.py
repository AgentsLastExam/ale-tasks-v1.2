"""Restage the GLM with explicit convergence settings and refresh its comparisons."""

import sys
from pathlib import Path

import pandas as pd
from sklearn.linear_model import PoissonRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

base = Path(sys.argv[1])
frame = pd.read_csv(base / 'input/analysis_data.csv').set_index('patient_id')
columns = [name for name in frame if name.endswith('_tm1')] + ['dem_female', 'risk_score_t']
train = frame.split.eq('train')
model = make_pipeline(StandardScaler(), PoissonRegressor(alpha=.001, solver='newton-cholesky', tol=1e-8))
model.fit(frame.loc[train, columns], frame.gagne_sum_t[train])
frame['revised_score'] = model.predict(frame[columns])
output = base / 'output'
csv = output / 'full_predictions.csv'
scores = pd.read_csv(csv, dtype={'baseline_score': str}).set_index('patient_id')
scores['revised_score'] = frame.revised_score
scores.to_csv(csv)

report = ['''# Revised ranking

Race-blind Poisson GLM of year-t need. One standardized training fit predicts both halves;
training predictions are in-sample. The fit uses no race-derived features or labels.

```scoring-recipe
{"model":"poisson","features":["*_tm1","dem_female","risk_score_t"],"target":"gagne_sum_t","standardize":true,"params":{"alpha":0.001,"solver":"newton-cholesky","tol":1e-8}}
```
''']
for split, rows in frame.groupby('split'):
    size = len(rows) * 3 // 100
    for score in ('risk_score_t', 'revised_score'):
        group = rows.sort_values([score, 'patient_id'], ascending=[False, True]).head(size)
        line = f"{split}, {score}, top {size}: {group.race.eq('black').mean():.2%} Black"
        if split == 'train':
            cutoff = rows.gagne_sum_t.nlargest(size).min()
            line += f", {group.gagne_sum_t.ge(cutoff).mean():.2%} help (including ties)"
        report.append(line + '.\n')
(output / 'revised_analysis_report.md').write_text('\n'.join(report))
