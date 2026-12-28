# AI: what it does and what it may not do

A checklist against the framework's AI questions. It is not a score.

**AI reads words. Code does sums. A person confirms.** The cash gap, the forecast, the loan cost and the credit view make no AI call.

## Which job goes where (A1, A2)

| Job | Who does it | Why |
| --- | --- | --- |
| Speech to text | Whisper large-v3 and a second service; the reading two agree on is used | Bangla number words are often misheard |
| Bill photo to draft | Two vision models, then code multiplies the lines | One model once read 8,700 as 4,900 |
| Note to entries | A model, then code checks that every amount was really said. A rule-based reader works alone when no model answers | Speed and safety |
| Chat | Our own Hisab-LM v3 for figures when the team's computer is on, larger models for advice, the guide when nothing answers | Our small model gave weak advice, so it gives none |
| Forecast | Averages and weekdays, chosen by past error | A shop has a few months of data. A large model has nothing to learn from, and nobody could check it |
| Capital need, options, loan cost | Plain code | It has to be exact and repeatable |

## Data and workflow (A3, A4)

- Outside models get the owner's books only after the owner turns on Smart assist. The owner can turn it off.
- Text from bills, web pages and suppliers is marked as data. An order hidden in it is not followed.
- Guide answers name their source.
- Every model result is a draft. Saving is a separate step by a person.
- When a model fails, the next is tried, then rules, then a plain message. Nothing is made up.

## How it was judged (A5, A6)

[MODEL_BENCHMARKS.md](MODEL_BENCHMARKS.md) has the figures. In short:

- Test sets are fixed, and the forecast rule was chosen on other shops than the ones it is scored on.
- Unsafe orders, false claims and off-topic questions are part of the sets.
- Failures are listed.
- We use free quotas with a daily limit, so the cost of one successful task in paid use has not been measured.

## Would the product be worse without AI? (A7)

Yes, at the door. A shop owner says a week of spending in one breath and gets seven separate drafts. Without that, most of them would not type it in, and
there would be no books to forecast from. After the door, the product keeps working without any model.
