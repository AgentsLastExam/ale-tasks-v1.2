## Business-Line Allocation Policy

`input/business_line_mapping.xlsx` defines the business lines BL1-BL8. Apply those definitions
with the rules below. They follow the Basel II mapping principles (Annex 8): a loss belongs to the
business line of the activity in which it arose, and an ancillary or support function belongs to
the line it supports.

### Rules, in order

1. **Activity.** Assign the line whose Description or Key_Keywords cover the activity in which the
   loss arose, as the event description states it: the product or service, the client segment,
   the premises or channel, or the business that a failure stopped. Clauses A-H settle activities
   that the workbook leaves open. Involved_Department never overrides an activity the description
   states.
2. **Department.** If the description states no activity, or the activity still fits two lines
   after clauses A-H, use the line whose Key_Departments include the Involved_Department.
3. **Bank-wide default.** IT (信息技术部), HR (人力资源部), finance (财务部), operations management
   (运营管理部), compliance, customer service and facilities are support functions, not business
   lines. When rules 1 and 2 give no line (the description names no business or several, or
   speaks only of unspecified customers, employees or business systems), the event is bank-wide:
   assign **BL5**. Annex 8 asks for an objective criterion where support serves several lines and,
   for activity that cannot be mapped, the line with the highest capital charge; BL5 is such a
   line.

### Clauses for rule 1

- **A. Enterprises.** Banking services to an enterprise not described as a large corporate
  (corporate 对公 accounts, loans, trade finance, supply-chain finance) are BL4. BL1 is
  underwriting, IPOs, M&A, advisory and syndicated loans to large corporates. A department name
  such as 公司金融部 is not an activity.
- **B. Letters of credit.** Issuing, checking documents, paying or discounting under a letter of
  credit is trade finance, BL4, also when 国际结算部 handles it.
- **C. Individuals.** Deposits, cash, cards, personal loans and accounts of individuals (tellers'
  transactions, cardholders, elderly or other individual depositors) are BL3. A loan whose
  borrower is not described as an individual or an enterprise (at most "客户") fits BL3 and BL4:
  rule 2 decides.
- **D. Payments.** Processing clients' payments, remittances and transfers (including
  bank-securities transfers 银证转账), clearing and payment interfaces is BL5, and so is
  anti-money-laundering due diligence or monitoring of transfers and transactions on accounts of
  an unstated segment. When the description names an account of a stated segment and transfers
  through it, the account decides (clause A or C).
- **E. Own trading.** Booking, confirming, settling and margining the bank's own trading and
  derivative positions is BL2 (Annex 8: settlement losses on the bank's own activities stay with
  the affected line).
- **F. Securities and funds.** Managing a fund or a client's portfolio under a mandate, and the
  fund manager's own NAV accounting, are BL7 wherever performed. A custodian's valuation of and
  reports on assets held in custody, NAV reports included, are BL6. Retail clients' securities
  and futures orders and the channels that carry them (online trading 网上交易, trading
  channels, exchange links), brokerage accounts and margin financing (融资融券) are BL8.
  Published equity research and analyst recommendations serve securities clients: BL8.
- **G. Investment products for individuals.** Distributing, advising on or servicing funds,
  wealth-management products or structured deposits for individual or unspecified investors
  (subscriptions, redemptions, payouts) fits BL3 and BL7: rule 2 decides.
- **H. Premises, channels and staff.** Branches and outlets (分行, 支行, 分支机构, 营业网点),
  self-service areas and ATMs, including ATM withdrawals and transfers, are BL3, and so is a
  failure that stops branches or ATMs. Data centres, disaster-recovery sites and cloud or core
  infrastructure not tied to a named business are bank-wide (rule 3). An employment or workplace
  event belongs to the line in which the affected staff work (a teller BL3, a trader or the
  trading floor BL2), otherwise to the Involved_Department (rule 2); recruitment, pay and
  benefits run for the bank as a whole are bank-wide.
