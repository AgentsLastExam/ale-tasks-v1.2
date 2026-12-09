Goal:
Complete the recovered end-to-end Odoo supply-chain workflow and leave the final business state inside the task database.

Variant:
- odoo_compact
- Recovered compact legacy variant. The shared Odoo workflow is preserved, with this variant using its own DB and searchable run tag.

Recovered prompt:
Recovered compact legacy variant. The shared Odoo workflow is preserved, with this variant using its own DB and searchable run tag.

Inputs / Environment:
- The benchmark data for this variant is staged under /media/user/data/agenthle/business_finance/odoo/odoo_compact.
- The local Odoo web server is at http://localhost:8069/web; open it in Firefox to work in the database.
- Database "odoo_compact" is prepared with the required apps and the two warehouses.
- You must work ONLY inside database "odoo_compact".
- Use the run tag "odoo_compact" in searchable fields such as Reference / Notes / Customer Ref / Vendor Ref on key documents you create manually.
- The agent-visible task prompt is staged at /media/user/data/agenthle/business_finance/odoo/odoo_compact/input/prompt.txt.
- Odoo web login: admin@example.com / admin.
- Odoo 19 Community and PostgreSQL 16 run as services on this machine; Odoo's configuration, with its database role and password, is /etc/odoo/odoo.conf, which the odoo command (odoo shell, ...) reads by default. There is no network and no administrator access.

Warehouses:
- Inbound warehouse code: "WH" (location tree rooted at "WH/Stock")
- Production & Shipping warehouse code: "My Co" (rooted at "My Co/Stock")

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
