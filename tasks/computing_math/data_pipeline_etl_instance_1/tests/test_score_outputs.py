import json
import os
import sqlite3
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

import score_outputs as scorer


class WarehouseChecks(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.reference = self.root / 'reference.db'
        self.conn = sqlite3.connect(':memory:')
        self.addCleanup(self.conn.close)
        self.conn.executescript('''
            CREATE TABLE dim_customers(customer_key, customer_id, name, email, segment,
                                       country_code, registration_date);
            INSERT INTO dim_customers VALUES (0, 0, 'Unknown Customer', NULL, 'unknown', 'XX', NULL),
                                             (1, 1, 'Buyer', NULL, 'basic', 'US', NULL);
            CREATE TABLE dim_products(product_key, product_id, product_name, category, subcategory,
                                      base_price, cost_price, supplier, is_active);
            CREATE TABLE dim_dates(date_key, full_date, year, month, day, day_of_week, is_weekend, quarter);
            CREATE TABLE fact_transactions(transaction_id, customer_key, product_key, date_key,
                                           quantity, unit_price, discount_pct, channel, total_amount);
            INSERT INTO fact_transactions VALUES ('A', 0, 1, 20240101, 2, 50, 0, 'web', 100),
                                                 ('B', 1, 1, 20240101, 1, 9, 0, 'web', 9);
        ''')
        self.conn.executemany("INSERT INTO dim_customers VALUES (?, ?, NULL, NULL, 'unknown', 'XX', NULL)",
                              [(cid, cid) for cid in range(501, 520)])
        self.conn.executemany("INSERT INTO dim_products VALUES (?, ?, 'Item', NULL, NULL, 50, 9, NULL, 0)",
                              [(pid, pid + 1000) for pid in range(1, 5)])
        for offset in range(182):
            day = date(2024, 1, 1) + timedelta(days=offset)
            self.conn.execute('INSERT INTO dim_dates VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                              (int(day.strftime('%Y%m%d')), day.isoformat(), day.year, day.month, day.day,
                               scorer.DAY_NAMES[day.weekday()], int(day.weekday() >= 5), (day.month + 2) // 3))
        self.conn.commit()
        self.reference.write_bytes(self.conn.serialize())
        self.shape = dict(facts=2, customers=21, products=4, dates=182, unknown_facts=1)
        self.report = {
            'extraction': dict(scorer.RAW_INPUT_COUNTS, extra='note'),
            'transformations': dict(scorer.RAW_TRANSFORMATION_COUNTS, timestamps_standardized=1,
                                    schema_drift_columns_filled={'channel': 1, 'discount_pct': 2},
                                    country_codes_standardized=True, supplier_names_standardized=True,
                                    boolean_fields_normalized=True, empty_categories_labeled=0,
                                    null_customer_ids_mapped=1),
            'load': dict(fact_transactions_rows=2.0, dim_customers_rows=21, dim_products_rows=4,
                         dim_dates_rows=182, referential_integrity_violations_remaining=0),
            'quality_checks': dict.fromkeys(scorer.REQUIRED_REPORT_KEYS['quality_checks'], True),
        }
        self.summary = {
            'fact_table': dict(row_count=2, unique_transactions=2, unique_customers=2, unique_products=1,
                               total_revenue=109, avg_transaction_value=54.5, channel_distribution={'web': 2},
                               date_range={'min': '2024-01-01', 'max': 20240101}),
            'dim_customers': dict(row_count=21, segment_distribution={'unknown': 20, 'basic': 1},
                                  country_distribution={'XX': 20, 'US': 1}),
            'dim_products': dict(row_count=4, category_distribution={'missing': 4}, active_products=0),
        }

    def assert_failures(self, *failed, files=None):
        self.conn.commit()
        bundle = {'warehouse.db': self.conn.serialize(),
                  'data_quality_report.json': json.dumps(self.report).encode(),
                  'warehouse_summary.json': json.dumps(self.summary).encode()}
        bundle.update(files or {})
        with tempfile.TemporaryDirectory(dir=self.root) as output, patch.object(scorer, 'REFERENCE_SHAPE', self.shape):
            for name, data in bundle.items():
                path = Path(output) / name
                if callable(data):
                    data(path)
                elif data is not None:
                    path.write_bytes(data)
            result = scorer.score_output_bundle(output_dir=Path(output), reference_db=self.reference)
        self.assertEqual({key for key in scorer.CRITERIA if not result[key]}, set(failed), result)
        self.assertAlmostEqual(result['reward'], (6 - len(failed)) / 6)
        return result

    def test_numeric_storage(self):
        self.conn.execute('''UPDATE fact_transactions SET quantity = quantity * 1.0,
                             customer_key = customer_key * 1.0, product_key = product_key * 1.0''')
        self.conn.execute('UPDATE dim_products SET product_key = product_key * 1.0')
        self.assert_failures()
        self.conn.execute('UPDATE fact_transactions SET total_amount = CAST(total_amount AS TEXT)')
        self.assertEqual(self.conn.execute('SELECT max(total_amount) FROM fact_transactions').fetchone(), ('9',))
        self.assert_failures('schema_correct')

    def test_non_numeric_and_fractional_values(self):
        for table, column, value in [('dim_products', 'cost_price', "'9'"),
                                     ('dim_products', 'product_id', 'CAST(product_id AS TEXT)'),
                                     ('dim_customers', 'customer_key', 'customer_key + 0.5'),
                                     ('fact_transactions', 'quantity', 'quantity + 0.0000001'),
                                     ('dim_dates', 'is_weekend', 'is_weekend + 0.5')]:
            with self.subTest(column=column):
                self.conn.execute(f'UPDATE {table} SET {column} = {value}')
                passed, _ = scorer.run(scorer.check_schema, self.conn, self.reference_info())
                self.conn.rollback()
                self.assertFalse(passed)

    def reference_info(self):
        with patch.object(scorer, 'REFERENCE_SHAPE', self.shape):
            return scorer.Reference(self.reference)

    def test_unused_dimension_keys(self):
        self.conn.execute('UPDATE dim_customers SET customer_key = NULL WHERE customer_id = 519')
        self.assert_failures('schema_correct')
        self.conn.execute('UPDATE dim_customers SET customer_key = -7.0 WHERE customer_id = 519')
        self.assert_failures()
        self.conn.execute('UPDATE dim_products SET product_key = 4.0 WHERE product_id = 1003')
        self.assert_failures('schema_correct')

    def test_generated_columns_and_table_requirement(self):
        self.conn.execute('ALTER TABLE fact_transactions RENAME TO source')
        for storage, table in [('STORED', 'fact_transactions'), ('VIRTUAL', 'Fact_Transactions')]:
            with self.subTest(storage=storage):
                self.conn.execute(f'''CREATE TABLE {table}(transaction_id, customer_key,
                    product_key, date_key, quantity, unit_price, discount_pct, channel,
                    TOTAL_AMOUNT REAL AS (quantity * unit_price * (1 - discount_pct)) {storage})''')
                self.conn.execute('''INSERT INTO Fact_Transactions SELECT transaction_id, customer_key,
                    product_key, date_key, quantity, unit_price, discount_pct, channel FROM source''')
                try:
                    self.assert_failures()
                finally:
                    self.conn.execute('DROP TABLE Fact_Transactions')
        self.conn.execute('CREATE VIEW fact_transactions AS SELECT * FROM source')
        self.assert_failures('schema_correct')

    def test_ghost_names(self):
        self.conn.execute("UPDATE dim_customers SET name = 'Unknown', email = 'Unknown' WHERE customer_id >= 501")
        self.assert_failures()
        self.conn.execute("UPDATE dim_customers SET name = 'Ghost #' || customer_id WHERE customer_id >= 501")
        self.assert_failures()
        self.conn.execute("UPDATE dim_customers SET name = 'Ghost #519' WHERE customer_id = 518")
        self.assert_failures('standardization_correct')
        self.conn.execute("UPDATE dim_customers SET name = NULL WHERE customer_id = 518")
        self.assert_failures('standardization_correct')
        self.conn.execute("UPDATE dim_customers SET name = NULL WHERE customer_id >= 501")
        self.conn.execute("UPDATE dim_customers SET email = 'Ghost' || customer_id WHERE customer_id >= 501")
        self.assert_failures('standardization_correct')
        self.conn.execute("UPDATE dim_customers SET email = NULL, registration_date = '1900-01-01' WHERE customer_id >= 501")
        self.assert_failures('standardization_correct')
        self.conn.execute("UPDATE dim_customers SET registration_date = NULL WHERE customer_id >= 501")
        self.conn.execute("UPDATE dim_customers SET name = 'Unknown' WHERE customer_id = 1")
        self.assert_failures('standardization_correct')

    def test_dimension_diagnostics(self):
        self.conn.execute("UPDATE dim_products SET product_name = 'wrong' WHERE product_id = 1001")
        detail = self.assert_failures('standardization_correct')['details']['standardization_correct']
        self.assertIn("'product_name': 1", detail)
        self.conn.execute("UPDATE dim_products SET product_name = 'wrong', is_active = '0'")
        self.report['transformations']['boolean_fields_normalized'] = False
        detail = self.assert_failures('standardization_correct')['details']['standardization_correct']
        self.assertIn("'product_name': 4", detail)
        self.assertIn("'is_active not 0/1': 4", detail)

    def test_null_flags(self):
        self.conn.execute('UPDATE dim_products SET is_active = NULL WHERE product_id = 1001')
        self.conn.execute("UPDATE fact_transactions SET discount_pct = NULL WHERE transaction_id = 'A'")
        self.report['transformations']['boolean_fields_normalized'] = False
        self.report['quality_checks']['total_amount_formula_correct'] = False
        self.assert_failures('data_quality_checks', 'standardization_correct')
        self.report['transformations']['boolean_fields_normalized'] = True
        self.assert_failures('data_quality_checks', 'standardization_correct', 'sidecars_truthful')
        self.report['transformations']['boolean_fields_normalized'] = False
        self.report['quality_checks']['total_amount_formula_correct'] = True
        self.assert_failures('data_quality_checks', 'standardization_correct', 'sidecars_truthful')

    def test_null_amount_with_truthful_summary(self):
        self.conn.execute("UPDATE fact_transactions SET total_amount = NULL WHERE transaction_id = 'B'")
        self.summary['fact_table'].update(total_revenue=100, avg_transaction_value=100)
        self.report['quality_checks']['total_amount_formula_correct'] = False
        self.assert_failures('data_quality_checks', 'revenue_matches')
        self.report['quality_checks']['total_amount_formula_correct'] = True
        self.assert_failures('data_quality_checks', 'revenue_matches', 'sidecars_truthful')

    def test_null_formula_inputs_and_result(self):
        for field in ('quantity', 'unit_price', 'discount_pct', 'total_amount'):
            with self.subTest(field=field):
                self.conn.execute(f"UPDATE fact_transactions SET {field} = NULL WHERE transaction_id = 'A'")
                violations = scorer.measure(self.conn)['formula_violations']
                self.conn.rollback()
                self.assertEqual(violations, 1)

    def test_empty_versus_partial_facts(self):
        self.conn.execute("DELETE FROM fact_transactions WHERE transaction_id = 'B'")
        result = self.assert_failures('row_counts_match', 'revenue_matches', 'sidecars_truthful')
        self.assertIn('1/2', result['details']['data_quality_checks'])
        self.conn.execute('DELETE FROM fact_transactions')
        self.assert_failures('schema_correct', 'row_counts_match', 'data_quality_checks',
                             'revenue_matches', 'sidecars_truthful')

    def test_calendar_and_contract(self):
        self.report['transformations']['schema_drift_columns_filled'] = ['channel', 'discount_pct']
        self.assert_failures()
        self.report['transformations']['timestamps_standardized'] = 2
        self.assert_failures('sidecars_truthful')
        self.report['transformations']['timestamps_standardized'] = True
        self.report['load']['referential_integrity_violations_remaining'] = False
        self.assert_failures('sidecars_truthful')
        self.report['load']['referential_integrity_violations_remaining'] = 0
        self.conn.execute("INSERT INTO dim_dates VALUES (20240701, '2024-07-01', 2024, 7, 1, 'Monday', 0, 3)")
        self.report['load']['dim_dates_rows'] = 183
        self.assert_failures('schema_correct', 'row_counts_match')

    def test_timestamp_flag_describes_warehouse(self):
        self.conn.execute('UPDATE fact_transactions SET date_key = 20240701')
        self.summary['fact_table']['date_range'] = {'min': 20240701, 'max': 20240701}
        self.report['quality_checks']['all_foreign_keys_resolve'] = False
        self.report['load']['referential_integrity_violations_remaining'] = 2
        self.report['transformations']['timestamps_standardized'] = False
        self.assert_failures('data_quality_checks')
        self.report['transformations']['timestamps_standardized'] = True
        self.assert_failures('data_quality_checks', 'sidecars_truthful')

    def test_independent_warehouse_credit(self):
        self.assert_failures()
        sidecars = ('data_quality_report.json', 'warehouse_summary.json')
        for name in sidecars:
            for data in (None, b'', b'{}', b'{', b'[]'):
                with self.subTest(name=name, data=data):
                    self.assert_failures('sidecars_truthful', files={name: data})
        result = self.assert_failures('sidecars_truthful', files=dict.fromkeys(sidecars))
        for name in sidecars:
            self.assertIn(f'{name} is missing', result['details']['sidecars_truthful'])
        self.report['extraction']['extra'] = float('nan')
        self.assert_failures('sidecars_truthful')
        self.conn.execute('UPDATE dim_customers SET customer_key = NULL WHERE customer_id = 519')
        self.assert_failures('schema_correct', 'sidecars_truthful', files=dict.fromkeys(sidecars))

    def test_sidecar_file_limits(self):
        def oversized(path):
            with path.open('wb') as handle:
                handle.truncate(scorer.MAX_BYTES[path.name] + 1)

        for name, create, reason in [('warehouse_summary.json', oversized, 'larger'),
                                     ('data_quality_report.json', os.mkfifo, 'not a regular file')]:
            with self.subTest(name=name):
                result = self.assert_failures('sidecars_truthful', files={name: create})
                self.assertIn(reason, result['details']['sidecars_truthful'])

    def test_unassessable_database(self):
        for data in (None, b'', b'not SQLite', Path.mkdir):
            with self.subTest(data=data):
                self.assert_failures(*scorer.CRITERIA, files={'warehouse.db': data})


if __name__ == '__main__':
    unittest.main()
