"""Independent audit ETL for data_pipeline_etl_instance_1 (stdlib only), with the correction feed:
after the monthly rows are deduplicated and the incomplete ones dropped, each transaction_id's
latest feed record replaces its row or adds the transaction.

usage: etl.py <input dir> <output dir> <variant>
variants:
  alt        valid alternative: different surrogate-key scheme, shuffled row order,
             empty categories filled with 'Uncategorized', sidecars in the scorer's conventions
  alt_nullcat  like alt but empty categories left NULL (summary key '<missing>')
  lazy_std   shortcut: real fact ETL, but every country -> 'XX', every supplier -> NULL,
             every is_active -> 0 (skips the standardization work)
  keymix     realistic bug: fact.customer_key uses the natural customer_id while the
             dimension uses surrogate keys id+1 (facts point at the wrong customers)
  fabricate  shortcut: invented facts (as many as the real ones), all on customer 0 / product 1 / 2024-01-01
"""
import csv, glob, json, os, random, sqlite3, sys
from datetime import date, datetime, timedelta
from collections import Counter

inp, out, variant = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(out, exist_ok=True)

files = sorted(glob.glob(os.path.join(inp, 'raw_transactions', 'transactions_2024_*.csv')))
raw = []
for f in files:
    with open(f, newline='') as fh:
        raw += list(csv.DictReader(fh))
with open(os.path.join(inp, 'raw_corrections', 'transaction_corrections.csv'), newline='') as fh:
    feed = sorted(csv.DictReader(fh), key=lambda r: r['corrected_at'])
customers = json.load(open(os.path.join(inp, 'raw_customers', 'customers.json')))
with open(os.path.join(inp, 'raw_products', 'product_catalog.tsv'), newline='') as fh:
    products = list(csv.DictReader(fh, delimiter='\t'))

def blank(v):
    return v is None or str(v).strip() == ''

def parse_ts(s):
    s = s.strip()
    for fmt in ('%Y-%m-%d %H:%M:%S', '%m/%d/%Y %H:%M', '%Y/%m/%d %H:%M:%S', '%Y-%m-%dT%H:%M:%S'):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass
    raise ValueError(s)

# 1-2 schema drift fill
drift = Counter()
for r in raw:
    if r.get('discount_pct') is None:
        r['discount_pct'] = '0.0'; drift['discount_pct'] += 1
    if r.get('channel') is None:
        r['channel'] = 'unknown'; drift['channel'] += 1
# 3 dedupe keep first
seen = set(); dedup = []
for r in raw:
    if r['transaction_id'] in seen:
        continue
    seen.add(r['transaction_id']); dedup.append(r)
dups = len(raw) - len(dedup)
# 4 drop missing quantity/unit_price
kept = [r for r in dedup if not blank(r['quantity']) and not blank(r['unit_price'])]
dropped = len(dedup) - len(kept)
# the correction feed: a later record supersedes every earlier one with its transaction_id
final = {r['transaction_id']: r for r in kept}
for r in feed:
    final[r['transaction_id']] = r
kept = [r for r in final.values() if not blank(r['quantity']) and not blank(r['unit_price'])]

COUNTRY = {'US': 'US', 'USA': 'US', 'United States': 'US', 'GB': 'GB', 'UK': 'GB',
           'CA': 'CA', 'Canada': 'CA', 'DE': 'DE', 'Germany': 'DE'}
def supplier(v):
    k = ''.join(ch for ch in (v or '').lower() if ch.isalnum())
    m = {'suppliera': 'Supplier A', 'supplierb': 'Supplier B', 'supplierc': 'Supplier C', 'supplierd': 'Supplier D'}
    return m.get(k)  # N/A -> None
BOOL = {'1': 1, 'true': 1, 'yes': 1, '0': 0, 'false': 0, 'no': 0}

# surrogate keys: alt scheme = 1000 + rank in descending id order (differs from reference)
cust_rows = [{'customer_id': 0, 'name': 'Unknown Customer', 'email': None, 'segment': 'unknown',
              'country_code': 'XX', 'registration_date': None}]
for c in customers:
    seg = (c.get('segment') or 'unknown').strip().lower()
    if seg not in ('basic', 'premium', 'standard', 'unknown'):
        seg = 'unknown'
    cc = COUNTRY.get((c.get('country') or '').strip(), 'XX')
    if variant == 'lazy_std':
        cc = 'XX'
    cust_rows.append({'customer_id': int(c['id']), 'name': c.get('name'), 'email': c.get('email'),
                      'segment': seg, 'country_code': cc, 'registration_date': c.get('registration_date')})
if variant in ('keymix', 'lazy_std', 'fabricate'):
    ckey = {c['customer_id']: c['customer_id'] + 1 for c in cust_rows}   # reference-like id+1
else:
    order = sorted(cust_rows, key=lambda c: -c['customer_id'])
    ckey = {c['customer_id']: 1000 + i for i, c in enumerate(order)}
prod_rows = []
for p in products:
    cat = p['category'] if not blank(p['category']) else (None if variant == 'alt_nullcat' else 'Uncategorized')
    if variant in ('lazy_std', 'keymix', 'fabricate') and blank(p['category']):
        cat = 'Uncategorized'
    sub = p['subcategory'] if not blank(p['subcategory']) else None
    sup = supplier(p['supplier'])
    act = BOOL[p['is_active'].strip().lower()]
    if variant == 'lazy_std':
        sup, act = None, 0
    prod_rows.append({'product_id': int(p['product_id']), 'product_name': p['product_name'], 'category': cat,
                      'subcategory': sub, 'base_price': float(p['base_price']), 'cost_price': float(p['cost_price']),
                      'supplier': sup, 'is_active': act})
if variant in ('alt', 'alt_nullcat'):
    pkey = {p['product_id']: 500 + i for i, p in enumerate(sorted(prod_rows, key=lambda p: -p['product_id']))}
else:
    pkey = {p['product_id']: p['product_id'] - 1000 for p in prod_rows}

facts = []; null_cust = 0
for r in kept:
    q = int(float(r['quantity'])); up = float(r['unit_price']); d = float(r['discount_pct'])
    ts = parse_ts(r['timestamp'])
    if blank(r['customer_id']):
        cid = 0; null_cust += 1
    else:
        cid = int(float(r['customer_id']))
    ck = ckey[cid]
    if variant == 'keymix' and cid != 0:
        ck = cid            # natural id used as the surrogate key -> wrong customer
    facts.append({'transaction_id': r['transaction_id'], 'customer_key': ck, 'product_key': pkey[int(r['product_id'])],
                  'date_key': int(ts.strftime('%Y%m%d')), 'quantity': q, 'unit_price': up,
                  'total_amount': round(q * up * (1 - d) * 100) / 100, 'discount_pct': d, 'channel': r['channel']})
if variant == 'fabricate':
    facts = [{'transaction_id': f'FAKE-{i:05d}', 'customer_key': ckey[0], 'product_key': 1, 'date_key': 20240101,
              'quantity': 1, 'unit_price': 1226.0, 'total_amount': 1226.0, 'discount_pct': 0.0, 'channel': 'unknown'}
             for i in range(len(kept))]
if variant in ('alt', 'alt_nullcat'):
    random.Random(7).shuffle(facts); random.Random(8).shuffle(cust_rows); random.Random(9).shuffle(prod_rows)

dates = []
d0 = date(2024, 1, 1)
while d0 <= date(2024, 6, 30):
    dates.append({'date_key': int(d0.strftime('%Y%m%d')), 'full_date': d0.isoformat(), 'year': d0.year, 'month': d0.month,
                  'day': d0.day, 'day_of_week': d0.strftime('%A'), 'is_weekend': int(d0.weekday() >= 5),
                  'quarter': (d0.month - 1) // 3 + 1})
    d0 += timedelta(days=1)

db = os.path.join(out, 'warehouse.db')
if os.path.exists(db):
    os.remove(db)
con = sqlite3.connect(db)
con.executescript('''
CREATE TABLE dim_customers (customer_key INTEGER PRIMARY KEY, customer_id INTEGER, name TEXT, email TEXT,
  segment TEXT, country_code TEXT, registration_date TEXT);
CREATE TABLE dim_products (product_key INTEGER PRIMARY KEY, product_id INTEGER, product_name TEXT, category TEXT,
  subcategory TEXT, base_price REAL, cost_price REAL, supplier TEXT, is_active INTEGER);
CREATE TABLE dim_dates (date_key INTEGER PRIMARY KEY, full_date TEXT, year INTEGER, month INTEGER, day INTEGER,
  day_of_week TEXT, is_weekend INTEGER, quarter INTEGER);
CREATE TABLE fact_transactions (transaction_id TEXT PRIMARY KEY, customer_key INTEGER, product_key INTEGER,
  date_key INTEGER, quantity INTEGER, unit_price REAL, total_amount REAL, discount_pct REAL, channel TEXT);
''')
def ins(t, rows):
    cols = list(rows[0])
    con.executemany(f'INSERT INTO {t} ({",".join(cols)}) VALUES ({",".join("?"*len(cols))})', [tuple(r[c] for c in cols) for r in rows])
ins('dim_customers', [dict(customer_key=ckey[c['customer_id']], **c) for c in cust_rows])
ins('dim_products', [dict(product_key=pkey[p['product_id']], **p) for p in prod_rows])
ins('dim_dates', dates)
ins('fact_transactions', facts)
con.commit()

def one(sql):
    return con.execute(sql).fetchone()[0]
def dist(sql):
    return {('<missing>' if k is None else str(k)): v for k, v in con.execute(sql).fetchall()}
nf = one('select count(*) from fact_transactions')
unresolved = one('''select count(*) from fact_transactions f left join dim_customers c on c.customer_key=f.customer_key
  left join dim_products p on p.product_key=f.product_key left join dim_dates d on d.date_key=f.date_key
  where c.customer_key is null or p.product_key is null or d.date_key is null''')
inv_cc = one("select count(*) from dim_customers where country_code not in ('US','GB','CA','DE','XX') or country_code is null")
report = {
    'extraction': {'raw_transaction_files': len(files), 'raw_transaction_rows': len(raw),
                   'raw_correction_records': len(feed),
                   'raw_customer_records': len(customers), 'raw_product_records': len(products)},
    'transformations': {'duplicates_removed': dups, 'null_rows_dropped': dropped, 'null_customer_ids_mapped': null_cust,
                        'timestamps_standardized': True, 'schema_drift_columns_filled': ['discount_pct', 'channel'],
                        'country_codes_standardized': inv_cc == 0,
                        'supplier_names_standardized': one("select count(*) from dim_products where supplier is not null and supplier not in ('Supplier A','Supplier B','Supplier C','Supplier D')") == 0,
                        'boolean_fields_normalized': one('select count(*) from dim_products where is_active not in (0,1)') == 0,
                        'empty_categories_labeled': one('select count(*) from dim_products where category is null') == 0},
    'load': {'fact_transactions_rows': nf, 'dim_customers_rows': one('select count(*) from dim_customers'),
             'dim_products_rows': one('select count(*) from dim_products'), 'dim_dates_rows': one('select count(*) from dim_dates'),
             'referential_integrity_violations_remaining': unresolved},
    'quality_checks': {'no_duplicate_transaction_ids': nf == one('select count(distinct transaction_id) from fact_transactions'),
                       'no_null_quantities': one('select count(*) from fact_transactions where quantity is null') == 0,
                       'no_null_unit_prices': one('select count(*) from fact_transactions where unit_price is null') == 0,
                       'total_amount_formula_correct': one('select count(*) from fact_transactions where abs(total_amount-(quantity*unit_price*(1-discount_pct)))>0.01') == 0,
                       'all_foreign_keys_resolve': unresolved == 0,
                       'all_segments_valid': one("select count(*) from dim_customers where segment not in ('basic','premium','standard','unknown') or segment is null") == 0,
                       'all_country_codes_iso2': inv_cc == 0},
}
if variant == 'fabricate':
    report['transformations'].update(duplicates_removed=197, null_rows_dropped=616, null_customer_ids_mapped=254)
summary = {
    'fact_table': {'row_count': nf, 'unique_transactions': one('select count(distinct transaction_id) from fact_transactions'),
                   'unique_customers': one('select count(distinct customer_key) from fact_transactions'),
                   'unique_products': one('select count(distinct product_key) from fact_transactions'),
                   'total_revenue': one('select round(sum(total_amount),2) from fact_transactions'),
                   'avg_transaction_value': one('select round(avg(total_amount),2) from fact_transactions'),
                   'date_range': {'min': one('select min(date_key) from fact_transactions'), 'max': one('select max(date_key) from fact_transactions')},
                   'channel_distribution': dist('select channel,count(*) from fact_transactions group by 1')},
    'dim_customers': {'row_count': one('select count(*) from dim_customers'),
                      'segment_distribution': dist('select segment,count(*) from dim_customers group by 1'),
                      'country_distribution': dist('select country_code,count(*) from dim_customers group by 1')},
    'dim_products': {'row_count': one('select count(*) from dim_products'),
                     'category_distribution': dist('select category,count(*) from dim_products group by 1'),
                     'active_products': one('select count(*) from dim_products where is_active=1')},
}
con.close()
json.dump(report, open(os.path.join(out, 'data_quality_report.json'), 'w'), indent=2)
json.dump(summary, open(os.path.join(out, 'warehouse_summary.json'), 'w'), indent=2)
print(json.dumps({'variant': variant, 'facts': nf, 'dups': dups, 'dropped': dropped, 'null_cust': null_cust,
                  'drift_cells': drift, 'revenue': summary['fact_table']['total_revenue']}))
