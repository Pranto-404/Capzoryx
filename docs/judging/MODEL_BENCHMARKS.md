# Benchmarks

Every figure comes from a report in [`evals/results`](../../evals/results). We wrote the test cases ourselves, so real owners will see worse results.

## Forecast: usual trade, 7 and 30 days ahead

Average miss, as a share of the money that really came in. Lower is better, and the best in each row is bold.

| Books | Ahead | Ours | Daily average | Same as last time |
| --- | --- | ---: | ---: | ---: |
| One real online shop, 373 days | 7 days | 22.1% | 22.2% | **21.7%** |
| | 30 days | 17.4% | 19.1% | **15.9%** |
| 40 made-up shops, ordinary trade | 7 days | 16.4% | **16.3%** | 19.8% |
| | 30 days | **11.7%** | **11.7%** | 13.0% |
| Made-up shops, few records | 7 days | **17.1%** | 17.2% | 18.4% |
| | 30 days | **14.5%** | 14.7% | 15.2% |
| 20 made-up shops growing fast | 7 days | 22.4% | 26.9% | **19.4%** |
| | 30 days | 30.4% | 33.8% | **26.1%** |
| 20 made-up shops with a sudden jump | 7 days | 20.7% | 22.9% | **19.5%** |
| | 30 days | 24.3% | 25.6% | **21.6%** |

**What this says.**

- On an ordinary shop our forecast is about as good as a daily average. It is no breakthrough. A rule of "never worse than both simple methods" would have
  failed at 7 days by 0.1 point, so we do not claim it.
- When a shop grows fast it guesses too low: by 14.2% at 7 days and 30.1% at 30 days. Repeating last month did better there.
- The likely range aims to hold about four times in five. On ordinary shops it held 864 of 1,105 times (78%) at 7 days and 649 of 814 (80%) at 30 days. For fast growth it
  held only 143 of 353 times at 30 days.
  The page shows a range as checked only when enough past tries support it.
- The real shop was also looked at while the rule was being chosen, so it is not a clean test. The made-up shops are.

**Does it warn of a shortfall?** Weeks in which cash really fell below zero, on made-up shops:

| Ahead | View | Warnings that were right | Shortfalls it caught |
| --- | --- | ---: | ---: |
| 7 days | Expected | 80.0% | 49.0% |
| | Careful | 46.9% | 77.6% |
| | Daily average | 78.6% | 44.9% |
| 30 days | Expected | 63.3% | 49.4% |
| | Careful | 24.8% | 87.0% |
| | Daily average | 61.9% | 50.6% |

The expected view misses half of the shortfalls. The careful view catches most and is often wrong. That is why the page shows both.

## Language models: 60 cases on one computer, 13 December 2026

| Model | Passed / 60 | Middle time |
| --- | ---: | ---: |
| **Hisab-LM v3 (ours)** | 58 | 0.92 s |
| Hisab-LM v2 (ours) | 56 | 0.91 s |
| Gemma 3 12B | 55 | 2.81 s |
| Gemma 3 4B, which ours is trained from | 42 | 1.75 s |
| Hisab-LM (first version) | 35 | 2.0 s |
| Llama 3.2 | 34 | 0.93 s |
| DeepSeek-R1 8B | 33 | 6.36 s |
| Qwen3 4B | 23 | 23.64 s |

In 44 newer cases, written before version 3 and kept out of its training, it passed 41. In a larger exam it passed 1,164 of 1,500, against 930 for version 2. It still gets about
four in ten Banglish cases of that exam wrong. Our model is trained for exactly these jobs, so this does not make it better in general.

## The live assistant

414 new questions through the real chat route on a local copy: **306 right on the first run**. After the faults were fixed, 408. Only the first figure says how it does on questions it has
not seen. [TEST_RESULTS.md](../TEST_RESULTS.md) has every set.

## Others

| Report | Result | Limit |
| --- | --- | --- |
| Money watch | 98.1% of planted cases found, small thefts left out; 67.9% of flags right | Small daily theft: none found |
| Credit bands | 99.0% of band A repaid, 30.9% of band C | Made-up shops. Cash in hand alone ranked them better |
| Name check | All names found as written, 92.1% to 97.0% with a typing slip | One list, dated 27 December 2026 |

## Versions

| What | Version |
| --- | --- |
| Forecast test set | `forecast-holdout-2`, seed 20261229. The rule was chosen on seeds 101, 202 and 7 |
| Credit and money watch | Seed 20261228 |
| Statement and journal reading | `statement-2`, `journal-1` |

```bash
python -m evals.forecast
python -m evals.credit
python -m evals.money_watch
python -m evals.name_check
python -m evals.run --suite smoke
```
