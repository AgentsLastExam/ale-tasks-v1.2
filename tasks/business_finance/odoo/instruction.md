Goal:
Complete the recovered end-to-end Odoo supply-chain workflow and leave the final business state inside the task database.

Variant:
- odoo_compact
- Recovered compact legacy variant. The shared Odoo workflow is preserved, with this variant using its own DB and searchable run tag.

Recovered prompt:
Recovered compact legacy variant. The shared Odoo workflow is preserved, with this variant using its own DB and searchable run tag.

Inputs / Environment:
- The benchmark data for this variant is staged under C:\Users\User\odoo\odoo_compact.
- The VM is expected to provide a working local Odoo web server at http://localhost:8069/web.
- If the Odoo service is available, use C:\Users\User\odoo\odoo_compact\software\launch_odoo.cmd to open the correct database in a browser.
- Task setup resets database "odoo_compact" from template "AgentService" when the PostgreSQL tools are available.
- You must work ONLY inside database "odoo_compact".
- Use the run tag "odoo_compact" in searchable fields such as Reference / Notes / Customer Ref / Vendor Ref on key documents you create manually.
- The agent-visible task prompt is staged at C:\Users\User\odoo\odoo_compact\input\prompt.txt.
- Odoo web login: admin@example.com / admin (credentials are set by task setup).

Warehouses:
- Inbound warehouse code: "WH" (location tree rooted at "WH/Stock")
- Production & Shipping warehouse code: "My Co" (rooted at "My Co/Stock")

Output:
Save these files into C:\Users\User\odoo\odoo_compact\output
1. lc_split.png
2. invoices.png
3. return_credit.png
4. stock_wh.png
5. submission.txt
