# Business model

Shop owners use Capzoryx free. Organisations that serve small shops pay for a desk where shops, with their owner's
consent, share a cash-flow summary. The desk is built and works at [/partner](https://capzoryx.vercel.app/partner).
Prices, the pilot and every figure marked *assumption* are plans. Capzoryx has no paying customer yet.

## The problem on the lender's side

Bangladesh asks its lenders to do more small-business lending while that lending is getting riskier.

| Fact | Figure | Source |
| --- | --- | --- |
| Outstanding loans to cottage, micro, small and medium enterprises | Tk 2,98,088.83 crore | [Bangladesh Bank, Jan–Mar 2026](https://www.bb.org.bd/pub/quaterly/cmsme/cmsme_jan_mar%202026.pdf) |
| Their share of all loans, against the target | 15.87%, target 25.50% | same report |
| Target for 2029 | 27% | [The Financial Express](https://thefinancialexpress.com.bd/economy/bb-sets-27pc-loan-target-for-cmsme-by-2029) |
| Classified (bad) loans in this group, end of March 2026 | 26.04%, up from 24.03% | [The Financial Express](https://thefinancialexpress.com.bd/trade/cmsme-asset-quality-worsens-with-26pc-classified-loan-ratio) |
| New refinance fund; the lending bank carries the recovery risk | Tk 5,000 crore | [Dhaka Tribune, June 2026](https://www.dhakatribune.com/business/banks/412072/bb-unveils-5-000c-refinancing-fund-for-cmsmes) |
| SME Foundation credit wholesaling since it began | more than Tk 1,250 crore to nearly 13,000 entrepreneurs | [The Business Standard](https://www.tbsnews.net/node/1465636) |

A loan officer who must lend more and lose less needs to see a shop's cash. Most small shops have no papers that show it.

## Who pays, and for what

| Who | What they get | Pays? |
| --- | --- | --- |
| Shop owner | The whole app: books, forecast, bills, dues, stock, salaries, assistant | No |
| Bank, finance company, microfinance institution | One request link, a desk of the shops that agreed, a team with roles, a log of who looked at what | Yes, after the pilot |
| SME foundation, chamber, training programme | The same desk, to see which participants still keep records and whose cash is about to run short | Yes, after the pilot |

What is never for sale:

- **Shop data.** An organisation sees one shop only after that shop's owner says yes, for the days the owner chose. It
  sees totals, never customer names, supplier names or single entries. The owner can stop it at any time.
- **A place in a list.** There is no ranking a lender or a shop can buy.
- **A credit decision.** The desk is a screening aid. The organisation decides.

## Price plan (*assumption*, to be tested in the pilot)

| Stage | Price | Why |
| --- | --- | --- |
| Pilot, up to 50 shops, three months | Free | We need to learn whether officers use the desk before asking for money |
| After the pilot | Tk 60 for each active shop a month | "Active" means the shop recorded something that month and its sharing is on. An organisation does not pay for shops that stopped |
| Larger organisations | A yearly agreement | Their own security review and support |

At that price an organisation with 500 active shops pays Tk 30,000 a month (500 × 60). Ten such organisations make
Tk 3,00,000 a month. These sums show the size of the plan. They are not a forecast.

We charge by active shop, not by loan. A fee on each loan would reward us for more debt, which is the wrong reason to
advise a shop owner.

## What USD 100 million a year would take

The judging framework asks for this sum. It is arithmetic, not a forecast. Active shops needed = 100,000,000 ÷ yearly revenue from one
shop, rounded up. We assume Tk 120 to the dollar.

| Case | Assumption | Revenue a shop a year | Active shops needed |
| --- | --- | ---: | ---: |
| Conservative | Only the desk fee we plan: Tk 60 a shop a month | $6 | 16,666,667 |
| Base | Desk fee plus Tk 90 a month on average from extras owners may buy. Not built, not priced | $15 | 6,666,667 |
| Upside | $4 a shop a month in other countries. Not tested | $48 | 2,083,334 |

Bangladesh has [11.72 million economic units of every kind](https://unb.com.bd/category/bangladesh/economic-census-2024-report-released-economic-units-grew-nearly-50-in-a-decade/183102).
So **our planned price cannot reach this figure in Bangladesh, even if every one of them joined.** It would need a second product owners
gladly pay for, other countries, or both. We would rather say this now than hide it in a growth curve.

Three cases for the first three years, and a pilot protocol, are in [judging/COMMERCIAL_READINESS.md](judging/COMMERCIAL_READINESS.md).

### What one shop costs us

| Item | Today |
| --- | --- |
| Forecast, credit view, money watch, savings plan, payment routes | No AI call. A few milliseconds of computing each |
| Voice notes, bill photos and open questions | Free AI quotas, with a daily limit for each workspace. Paid use at scale has not been measured |
| Hosting | Two small services. The cost for each shop has not been measured under real use |
| Support and sales | Not known. The pilot must measure hours for each shop |

At Tk 60 a month a shop brings in Tk 720 a year. One hour of support a year would take Tk 300 of that, before anything else. That is why the organisation, not our
team, brings the shops and answers their first questions.

### How sure is the revenue?

Nobody has paid and nobody has signed. The desk, the price and the pilot plan exist. The next real step is a written yes from one
organisation, and we will not count any revenue before that.

## Why a shop owner says yes

The owner already uses Capzoryx for daily work. Sharing costs nothing, takes one page, and shows exactly what will be
seen before they agree. The owner also sees where the request stands: new, being looked at, agreed or declined.

## Reaching shops

1. **Through the organisation.** It sends one request link to the shops that ask it for a loan or a programme place.
   Each shop that joins keeps a free app after the request ends.
2. **Through the app itself.** It works by voice, by photo and in Bangla, on a cheap phone and without internet.

## Alternatives

| Alternative | What it does well | What is missing for this use |
| --- | --- | --- |
| Paper khata | Free, familiar | Cannot warn of a shortfall; a bank cannot read it |
| Free ledger apps such as TallyKhata, OkCredit and Khatabook | Simple record of dues | We found no public description of an owner-approved summary with a daily cash forecast for a lender |
| Bank statements | Trusted | Miss cash sales, and many small shops have little in the bank |

## What would prove us wrong

| Question | Pilot measure | We change course if |
| --- | --- | --- |
| Do owners agree to share? | Share of invited owners who say yes | Fewer than 3 in 10 agree |
| Do officers use it? | Officers who open the desk weekly | Fewer than half |
| Does it help a decision? | Requests decided with the desk against those without | No difference in time or in follow-up questions |
| Will anyone pay? | Written yes to the price at the end of the pilot | None of three organisations says yes |

## Risks

- **Self-reported records.** An owner can write wrong figures. The report says that records are self-reported, shows for
  how many days they were kept, and flags possible duplicates.
- **Consent under pressure.** A lender could make sharing a condition. The page tells the owner they can decline and what
  is seen, and a pilot agreement must forbid it.
- **Regulation.** Credit information is regulated in Bangladesh. The desk passes a summary from owner to lender and
  keeps no credit register. A lawyer must confirm this before the paid stage.
