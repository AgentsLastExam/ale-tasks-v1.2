$ErrorActionPreference = 'Stop'
# Reproduce a complete Odoo business workflow through the normal ORM.
$server = 'C:\Program Files\Odoo 19.0.20260522\server'
$python = 'C:\Program Files\Odoo 19.0.20260522\python\python.exe'
foreach ($name in @('run_odoo.py', 'workflow_common.py', '01_master.py', '02_procurement.py', '03_manufacturing.py', '04_delivery_full.py', '05_accounting_return_full.py', 'inspect_final.py')) {
    if (-not (Test-Path -LiteralPath ".\assets\$name")) { throw "Missing oracle asset: $name" }
}
& $python "$server\odoo-bin" -c "$server\odoo.conf" -d odoo_compact '--db-filter=^odoo_compact$' -i 'base,sale_management,purchase_stock,sale_mrp,mrp_subcontracting_purchase,mrp_subcontracting_dropshipping,stock_landed_costs,hr_expense,l10n_us' '--without-demo=all' --stop-after-init '--http-port=8070' '--max-cron-threads=0' '--log-level=error'
if ($LASTEXITCODE -ne 0) { throw 'Odoo module initialization failed' }
foreach ($name in @('01_master.py', '02_procurement.py', '03_manufacturing.py', '04_delivery_full.py', '05_accounting_return_full.py', 'inspect_final.py')) {
    & $python (Resolve-Path '.\assets\run_odoo.py') (Resolve-Path ".\assets\$name")
    if ($LASTEXITCODE -ne 0) { throw "Odoo oracle workflow failed: $name" }
}
