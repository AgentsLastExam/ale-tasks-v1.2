"""Local subset of the original session contract for the v1.1 Odoo code."""
from pathlib import Path
import subprocess


class LocalSession:
    def __init__(self):
        self.interface = self

    async def create_dir(self, path):
        Path(path).mkdir(parents=True, exist_ok=True)

    async def write_file(self, path, content):
        Path(path).write_text(content, encoding='utf-8')

    async def run_command(self, command, *, check=False):
        result = subprocess.run(command, shell=True, capture_output=True, text=True, errors='replace')
        if check and result.returncode:
            raise RuntimeError(f'Command failed with return code {result.returncode}: {result.stderr}')
        return {'return_code': result.returncode, 'stdout': result.stdout, 'stderr': result.stderr}


def metadata():
    return {
        'variant_name': 'odoo_compact',
        'run_tag': 'odoo_compact',
        'db_name': 'odoo_compact',
        'template_db': 'AgentService',
        'remote_output_dir': r'C:\Users\User\odoo\odoo_compact\output',
        # v1.1 computes the reward solely from SQL. Screenshot judgments are
        # optional report diagnostics, not inputs to the original final score.
        'reference_dir': None,
        'psql_path': r'C:\Program Files\PostgreSQL\17\bin\psql.exe',
        'dropdb_path': r'C:\Program Files\PostgreSQL\17\bin\dropdb.exe',
        'createdb_path': r'C:\Program Files\PostgreSQL\17\bin\createdb.exe',
        'pg_dump_path': r'C:\Program Files\PostgreSQL\17\bin\pg_dump.exe',
        'pg_restore_path': r'C:\Program Files\PostgreSQL\17\bin\pg_restore.exe',
        'psql_args': '-h 127.0.0.1 -p 5432 -U openpg',
        'pg_password': 'openpgpwd',
        'odoo_service_name': 'odoo-server-19.0',
        'odoo_python_path': r'C:\Program Files\Odoo 19.0.20260416\python\python.exe',
        'odoo_admin_login': 'admin@example.com',
        'odoo_admin_password': 'admin',
    }
