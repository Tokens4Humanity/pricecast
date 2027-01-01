# What will the whole basket cost in three months?

[`tools/basket_forecast.py`](../tools/basket_forecast.py) forecasts the total cost of the basic basket that [DIEESE](https://www.dieese.org.br/cesta/) prices every month in Brazilian capitals. The basket has 13 foods, or 12 in the North and Northeast, where it has no potato.

**In past tests on 15 capitals, the forecast missed the basket's cost by 3.52% on average. Assuming today's cost missed by 5.09%.**

## The forecast on record

[forecasts/brazil-2027-02-basket.csv](../forecasts/brazil-2027-02-basket.csv) has the February 2027 forecast for 16 capitals. It was made on 29 December 2026 with prices up to November 2026, and published here on 30 December 2026. Values are in Brazilian reais.

| City | Nov 2026 | Feb 2027 forecast | 80% range | Chance of a 5% rise |
| --- | ---: | ---: | --- | ---: |
| Aracaju | 682.73 | 669.60 | 634.74 to 724.02 | 14% |
| Belém | 832.18 | 816.49 | 783.01 to 862.17 | 7% |
| Belo Horizonte | 898.12 | 878.50 | 829.54 to 969.68 | 19% |
| Brasília | 875.75 | 873.68 | 822.34 to 969.08 | 26% |
| Curitiba | 921.49 | 909.57 | 868.99 to 976.83 | 14% |
| Florianópolis | 998.47 | 966.94 | 912.18 to 1046.54 | 10% |
| Fortaleza | 879.55 | 866.81 | 816.14 to 929.29 | 13% |
| Goiânia | 898.45 | 904.91 | 859.94 to 979.81 | 28% |
| João Pessoa | 736.85 | 722.62 | 690.82 to 777.26 | 13% |
| Natal | 718.11 | 712.16 | 675.80 to 765.56 | 17% |
| Porto Alegre | 970.48 | 935.88 | 892.04 to 1003.72 | 6% |
| Recife | 758.02 | 739.83 | 705.31 to 801.25 | 12% |
| Rio de Janeiro | 1003.66 | 977.20 | 930.90 to 1067.72 | 17% |
| Salvador | 745.62 | 731.92 | 689.37 to 790.58 | 13% |
| São Paulo | 1018.49 | 1007.18 | 964.60 to 1084.27 | 14% |
| Vitória | 917.27 | 906.50 | 861.61 to 982.93 | 16% |

No city reaches the 30% chance of a 5% rise that counts as a warning in the file.

Most baskets are expected to cost slightly less. Cheaper tomatoes outweigh more expensive beef and bananas. Do not edit the file. DIEESE should publish February 2027 in early March.

## Read it as a receipt

[february-receipt.html](february-receipt.html) prints each capital's forecast as a receipt. A digit is as bold as its chance of being right. On the total, the hundreds should be right about 4 to 8 times in 10, depending on the city. Each digit after them has a chance of 6% to 12%, so it could be almost anything. These counts leave out the 20% of chance outside the range, and the page explains the two assumptions behind them. A range that crosses a hundred has fainter hundreds, so compare capitals by their ranges.

GitHub shows only the source of an HTML page. Download the file and open it in a browser. It works offline.

When DIEESE publishes February:

1. Add one line per capital to [february-receipt-prices.csv](february-receipt-prices.csv), in the format of [the scoring guide](score-forecasts.md#your-files). A revision is a new line. The page keeps the first publication, as the score does. Leave out a capital without a price.
2. Run `python tools/receipt_page.py --images`. It rewrites the page and the README images. The images need `pip install playwright` and `playwright install chromium`. Without `--images`, the tool needs no packages.
3. Update the description of the image in the README, then run `python -m unittest tests.test_receipt_page`.

## How it works

1. **Forecast each food.** The inputs are the food's own past prices and the farm, wholesale and world prices behind it. Fresh and processed foods also use the time of year. Four simple models are averaged.
2. **Add them up.** Each forecast is multiplied by the official monthly quantity for the region.
3. **Estimate the range.** The tool applies the errors of past forecasts to today's forecast. It keeps the errors of all foods from the same month together, because one food's miss often cancels another's.

Each past month was forecast by models trained only on outcomes known by then.

## Results

The method was chosen on São Paulo and then run unchanged on the other 15 capitals. These are the averages for those 15, over 2,139 monthly baskets from January 2015 to November 2026. Lower is better.

| Average miss | All months | Latest year (Dec 2025 to Nov 2026) |
| --- | ---: | ---: |
| **This forecast** | **3.52%** | **4.71%** |
| Today's cost plus the usual seasonal change | 4.21% | 5.31% |
| [v2](brazil-capitals-v2.md) for its five foods, today's price for the rest | 4.67% | 5.88% |
| Today's cost | 5.09% | 6.34% |
| Same month last year | 8.99% | 6.37% |

The usual seasonal change is the city's average change over the same three months in earlier years.

| Gain, in points (90% range) | All months | Latest year |
| --- | --- | --- |
| Over the usual seasonal change | +0.69 (+0.41 to +0.99) | +0.60 (+0.19 to +1.01) |
| Over v2 for its five foods | +1.15 (+0.76 to +1.57) | +1.18 (-0.36 to +2.72) |
| Over today's cost | +1.57 (+1.13 to +2.02) | +1.63 (+0.09 to +3.17) |

Over all months, it beat every one of these guesses in all 15 capitals.

**The gain comes from covering more foods.** On the five foods that v2 already forecasts, this method is about as good as v2, not better.

**Range and warnings, 2017 to 2026.** The 80% range covered 77.7% of 1,779 baskets. The cost rose by 5% or more in 533 of them (30%).

| Warn when the chance of a 5% rise is | Warnings | Right | Rises caught |
| --- | ---: | ---: | ---: |
| 30% or more | 901 | 439 (49%) | 82% |
| 50% or more | 489 | 296 (61%) | 56% |

## At the end of the month, use newer prices

DIEESE publishes a month in the first days of the next one. In late December, its last prices were from November, but Paraná's price files already listed December. **With those newer prices, the forecast missed by 3.23% instead of 3.52%** on the same 2,139 baskets, and it was better in all 15 capitals.

| Average miss, 15 capitals | All months | Latest year |
| --- | ---: | ---: |
| **With `--next-month`** | **3.23%** | **4.27%** |
| Without it | 3.52% | 4.71% |
| Gain, in points (90% range) | +0.29 (+0.16 to +0.41) | +0.43 (-0.04 to +0.90) |

We chose this option among 12 versions on these same years, so the numbers flatter it a little. We then checked it once on 2009 to 2014, years no page here had scored for the basket: 3.27% instead of 3.69%, and better in all 16 capitals. Most of the gain comes from beans, potato and tomato. [See everything we tried](experiments/new-inputs/llm-thought-process.md), including weather and satellite images.

Warnings improve too. At a 50% chance of a 5% rise, 342 of 520 were right (66%) and they caught 64% of the rises.

From day 25 on, download the files again as in [Repeat it](#repeat-it), but without `--through`. With it, the tool would ignore the months DIEESE has published since. Then run:

```sh
python tools/basket_forecast.py backtest prices/dieese-v2/natal.html --next-month
python tools/basket_forecast.py forecast prices/dieese-v2/natal.html --next-month
```

The option is off by default, so the forecast on record does not change. It has two limits:

- **The prices may not be there yet.** We saw the newest month in Paraná's files only once, in December 2026. The tool stops if a food has no new price. Only potato may lack one, because it often has none from August to October.
- **The month may be unfinished.** The tests used full months. On day 25 the average is close, but not final. In four capitals, errors larger than that left almost all of the gain.

## What did not work

These were tried on São Paulo, where the chosen method missed by 3.04% from January 2015 to November 2025.

- **Forecasting the total directly**, without looking at each food: 3.38%.
- **Mixing both methods**: 3.11% to 3.13%.
- **Adding up each food's own range.** The result was far too wide. It covered 99% of outcomes instead of 80%.

A later test [trained the five fresh foods on all 16 capitals together](experiments/pooled-capitals/llm-thought-process.md). It did not improve the basket forecast either.

## Limits

- **The 15 capitals were not entirely unseen.** v2 had already been tested on five of these foods in the same cities. The other foods and the total were new.
- **The latest year is short.** The forecast lost to today's cost in 4 of its 12 months. For São Paulo alone, the gain in that year could be zero.
- **Flour is not the same food everywhere.** DIEESE prices cassava flour in the North and Northeast (Aracaju, Belém, Fortaleza, João Pessoa, Natal, Recife and Salvador) and wheat flour elsewhere. This method uses wheat prices as the early signal in all cities. Paraná also publishes cassava prices, which could be tried next for those seven.
- **The results are not independent.** Cities move together, and forecasts for consecutive months overlap. The ranges above resample blocks of six months to allow for this.
- **Later revisions remain.** The sources are used as published in December 2026. A forecast made at the time may have seen different numbers.
- **Only February 2027 is a real test.** Everything else replays the past.

## Repeat it

```sh
pip install -r requirements-v2.txt
python tools/dieese_forecast.py fetch natal --through 2026-11
# Save the World Bank monthly file as prices/dieese-v2/worldbank-pink-sheet-2026-12.xlsx
python tools/basket_forecast.py backtest prices/dieese-v2/natal.html
python tools/basket_forecast.py forecast prices/dieese-v2/natal.html --made 2026-12-29
```

These commands repeat the February 2027 forecast. For a new one, leave out `--through` and `--made`. The World Bank file and the exchange rates must then reach the last month DIEESE has published, or the tool stops.

Each city takes about 45 seconds on 8 cores. You can pass several files at once, and `--out` saves the forecasts. The file name must be the city name, as `fetch` saves it. The World Bank file is on its [commodity markets page](https://www.worldbank.org/en/research/commodity-markets). Run with Python 3.12, scikit-learn 1.10.0 and pandas 3.1.2. Other versions may move a value slightly.

To [score the forecast](score-forecasts.md) in March, add `--jump 5` to count rises of 5%. Product names contain a comma, so quote them in your prices file:

```csv
product,month,published,price
"Basic basket, Natal",2026-11,2026-12-05,718.11
```

Sources: DIEESE, Paraná's agriculture department (Deral), World Bank and Banco Central do Brasil. Their price files are not included. The quantities come from Decree-Law 399 of 1938, as DIEESE applies them.
