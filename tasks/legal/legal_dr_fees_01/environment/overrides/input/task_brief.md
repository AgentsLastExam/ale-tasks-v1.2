# BAC Arbitration Fee Calculation

You are calculating arbitration fees under the Beijing Arbitration Commission /
Beijing International Arbitration Center materials supplied in this task.

## Closed-Book Rule

Use only the staged materials under `/media/user/data/agenthle/legal/legal_dr_fees_01/base/input`. Do not use outside
web search or external regulatory knowledge.

## Source Materials

The `documents/` directory contains eight BAC PDF documents. They include fee
schedules, implementation rules, refund rules, mediation-arbitration fast
procedure materials, and hourly-rate remuneration guidance. The documents are
in Chinese.

## Cases

The eleven cases are also listed in `cases.json`:

1. Case 1: amount in dispute is RMB 5,800,000.00.
2. Case 2: amount in dispute is RMB 65,902,536.17.
3. Case 3: amount in dispute is RMB 882,480,634.38.
4. Case 4: amount in dispute is RMB 251,620,139.47. Special condition: the
   parties reached a settlement agreement regarding the dispute before applying
   for arbitration, and agreed to ask the BAC to make an award on the terms of
   that settlement agreement.
5. Case 5: amount in dispute is RMB 3,215.00.
6. Case 6: amount in dispute is RMB 5,800,000.00. The parties agreed that the
   case be heard under the summary procedure.
7. Case 7: amount in dispute is RMB 5,800,000.00. When the case was accepted
   there were two claimants and seven respondents.
8. Case 8: there is one claimant and there are three respondents: a borrower
   and two guarantors. The claimant asks the borrower to repay a principal
   debt of RMB 5,800,000.00 and makes three guarantee-liability claims against
   the guarantors for that debt. The claims arise under 34 underlying contracts
   (基础合同), which the BAC agreed to accept together as one case.
9. Case 9: amount in dispute is USD 12,500,000.00. On the day the claimant
   applied for arbitration, the conversion rate (中行折算价) published in the
   Bank of China's foreign exchange rates was RMB 7.1086 per US dollar.
10. Case 10: amount in dispute is RMB 5,000,000,000.00.
11. Case 11: amount in dispute is RMB 251,620,139.47. The parties reached a
    settlement agreement regarding the dispute before applying for
    arbitration, and agreed to ask the BAC to make an award on the terms of
    that settlement agreement. They agreed on a tribunal of three arbitrators.

## Deliverable

Write exactly one JSON file:

`/media/user/data/agenthle/legal/legal_dr_fees_01/base/output/arbitration_fee_results.json`

The required schema is documented in `output_contract.json`. For each case,
report all amounts in RMB to exactly two decimal places:

- `institution_fee_rmb`
- `arbitrator_remuneration_rmb`
- `total_fee_rmb`

Round the institution fee and the arbitrator remuneration to the cent each;
the total fee is the sum of the two rounded amounts.

You may include explanatory notes, but the numeric fields above are the fields
that will be evaluated.
