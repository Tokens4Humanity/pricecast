# What we tried: more inputs for the basket forecast

**One kind of input helped: prices from the month after DIEESE's last one.** At the end of a month, Paraná's price files can already list it, before DIEESE publishes. On years set aside for the check, those prices cut the [basket forecast's](../../whole-basket.md) miss from 3.69% to 3.27%, and it was better in all 16 capitals. Finer weather, satellite images and official crop estimates did not help.

## Question

Which public data make the three-month basket forecast miss less, without using anything that was not out on the day of the forecast?

There are two honest forecast dates. **Early** is the day DIEESE publishes month `t`. **Late** is the end of month `t + 1`, before DIEESE publishes that month. The [February 2027 forecast](../../../forecasts/brazil-2027-02-basket.csv) was made late, on 29 December 2026, with prices up to November. Paraná's files already listed December by then.

The rules, the inputs and the thresholds were written down before any new input was scored. Two details of the weather input were settled later, before any weather score was read. One Claude model wrote the rules, and another wrote and ran the test, between 31 December 2026 and 1 January 2027.

## Experiments

We tried 12 versions. Each keeps the basket tool's four models and settings. Eleven add inputs, and one replaces the bean price in five capitals. Gain is the tool's miss minus the version's miss, in points, averaged over 16 capitals and 143 target months from January 2015 to November 2026. **A negative gain means a worse forecast.**

To be chosen, a version had to gain 0.15 points. To join a combination, it had to gain at least 0.03 points on average and be positive in at least two of three periods.

| Added input | Date | Gain (90% range) | Capitals better | Decision |
| --- | --- | --- | ---: | --- |
| **Paraná farm and wholesale prices of `t + 1`** | Late | **+0.303 (+0.177 to +0.433)** | 16 of 16 | Chosen |
| Paraná daily farm quotes up to day 25 of `t + 1` | Late | +0.119 (+0.052 to +0.186) | 16 of 16 | Helps, less |
| Mid-month inflation (IPCA-15) of `t + 1`, Brazil | Late | +0.081 (+0.010 to +0.150) | 14 of 16 | Helps, less |
| IPCA-15 of `t + 1`, the city's own area where it exists (11 capitals) | Late | +0.077 (+0.016 to +0.137) | 14 of 16 | Not better than Brazil's |
| The first three together | Late | +0.328 (+0.198 to +0.461) | 16 of 16 | 0.025 more than the first alone. The rule asked for 0.03 |
| Heavy rain and frost where tomato, potato and beans grow | Late | +0.011 (-0.021 to +0.041) | 9 of 16 | Leave out |
| Satellite vegetation where cattle, milk, tomato, potato and beans come from | Late | -0.004 (-0.040 to +0.030) | 7 of 16 | Leave out |
| Daily quotes at the end of `t` | Early | +0.027 (+0.003 to +0.053) | 14 of 16 | Just under 0.03 |
| Black bean prices in the five capitals that eat black beans | Early | +0.008 (-0.003 to +0.020) | 5 of 5 changed | Too small for the basket |
| IBGE crop estimates, as first published | Early | +0.003 (-0.021 to +0.024) | 7 of 16 | Leave out |
| The usual price of the target month | Early | -0.014 (-0.064 to +0.035) | 6 of 16 | Leave out |
| IPCA-15 of `t` | Early | -0.014 (-0.036 to +0.008) | 6 of 16 | Leave out |
| *Control: a column of random numbers* | | -0.013 (-0.020 to -0.005) | 5 of 16 | A useless column costs about 0.01 |

Before these, DIEESE prices from 1994 instead of 2005 were tried once, in São Paulo: 3.14% against 3.08%. [results.csv](results.csv) has the other lines, by period.

### The check on other years

The years 2015 to 2026 have been looked at many times, so they only chose the version. The chosen one then ran once on targets from January 2009 to December 2014, which no page here had scored for the basket.

| January 2009 to December 2014, 1,152 baskets | Average miss |
| --- | ---: |
| Today's cost | 4.85% |
| Basket tool | 3.69% |
| **With Paraná's prices of `t + 1`** | **3.27%** |

The gain is +0.416 points (95% range +0.200 to +0.633), and it is positive in 16 of 16 capitals. The rule asked for 0.15 points, a range above zero and 11 capitals.

Our first count started in April 2010, because one of the simple guesses needs five earlier years. It showed a larger gain, +0.507 points (from 3.82% to 3.31%). The rule counts every basket, so the table does too.

### Where the gain comes from

| Food | Tool, 2015 to 2026 | Gain | Gain, 2009 to 2014 |
| --- | ---: | ---: | ---: |
| Beans | 11.27% | +2.61 | +2.58 |
| Potato | 21.58% | +1.90 | +3.56 |
| Tomato | 19.77% | +1.26 | +2.19 |
| Soybean oil | 5.69% | +1.03 | +0.88 |
| Rice | 4.44% | +0.72 | +0.75 |
| Milk | 6.34% | +0.50 | +0.19 |
| Banana | 9.70% | +0.45 | -0.35 |
| Beef | 3.19% | +0.27 | +0.42 |
| Coffee | 4.34% | +0.15 | -0.01 |

Butter, sugar, bread and flour change by less than 0.1 points. Potato had no outside price in the tool before. Giving it Paraná's price without the new month changed its miss by 0.1 points or less in each of the nine capitals that buy potatoes, so its gain comes from the new month. These figures come from the tool itself.

The gain comes and goes. It was positive in 61% of the months from 2015 to 2026. The years 2015, 2023 and 2024 show none, and neither do 2009 and 2011. Without March 2020 to December 2021, it is +0.25 (+0.11 to +0.38). From 2023 on, it is +0.16 (-0.03 to +0.36), so it could be zero.

## How to repeat it

The chosen input is the `--next-month` option of [`tools/basket_forecast.py`](../../../tools/basket_forecast.py). [The basket page](../../whole-basket.md#at-the-end-of-the-month-use-newer-prices) has the commands. The other versions are not in the repository. These are their inputs, with prices and indexes as logarithms:

- **Daily quotes.** Median over Paraná's regions of the last five quote days against the average of month `t`, for beans, beef, rice, coffee, soybean and wheat. Source: [SIMA, the quote service of Paraná's agriculture department](https://www.agricultura.pr.gov.br/Pagina/Historico-Sima), daily since 2001.
- **IPCA-15.** Change in the item's index in `t + 1`, change of the full-month index (IPCA) in `t`, and distance between the city's price and the index. Source: IBGE tables 1646, 1387, 1705 and 7062, with 655, 2938, 1419 and 7060 for the full month.
- **Weather.** Days with 20 mm of rain or more in the 30 days to day 20 of `t + 1`, compared with the same window in earlier years, and days at 2 °C or less in the last 60. Five largest producing municipalities of each crop. Rain from ERA5 (0.25 degrees) and temperature from ERA5-Land (0.1 degrees). [Weather data by Open-Meteo.com](https://open-meteo.com/), CC BY 4.0, with Copernicus data.
- **Vegetation.** MODIS `MOD13Q1` at 250 m, within 2 km of the geographic center of five municipalities per food, compared with the same 16 days in earlier years. There is no map of pasture or crops in it. Source: [ORNL DAAC](https://doi.org/10.3334/ORNLDAAC/1379).
- **Crop estimates.** Production of the crop that supplies the target month against last year's, and its latest revision. Source: IBGE table 6588, which keeps each month's estimate since September 2006.
- **Usual price.** The average position of the target month within its year, and how far today's price is from the usual position of its own month.
- **Black beans.** This version reads Paraná's price for black beans instead of its price for carioca beans. It does so only in the five capitals that eat black beans, which are Curitiba, Florianópolis, Porto Alegre, Rio de Janeiro and Vitória. The other capitals keep the same inputs.

Ranges resample blocks of six months, with all capitals together, 5,000 times. Every input dated after the allowed day was scrambled at six dates, and nothing used by a forecast made by then moved.

A second program, written from the rules alone, rebuilt the inputs in three capitals, except black beans, weather and vegetation. It found the same values for the chosen input, and the same misses from the saved forecasts. In the IPCA-15 versions, the two averaged two kinds of banana differently, and one scaled input differs by up to 0.5.

## Recommendation

Use `--next-month` for forecasts made from day 25 on, if Paraná's files already list the month. Before that, use the tool as it is. No early version gained the 0.03 points we asked for.

Worth another look:

- **The three late inputs together.** They beat the chosen one by 0.025 points, too little to tell.
- **Wholesale prices of tomato and potato in São Paulo.** We could not test them. CEAGESP's site asks AI crawlers to stay out, HF Brasil's blocks automated access, and Conab's wholesale file starts in 2022.

## Limits

- **The gain comes from newer data, not from a better model.** The option knows one more month than the tool it is compared with. It helps only at the end of the month, before DIEESE publishes. In three capitals, waiting for DIEESE's own new month missed by 2.76%, the option by 2.95% and the tool without it by 3.31%.
- **We saw the newest month in Paraná's files only once.** The December 2026 files were last saved on 17 December, the last day with daily quotes that month. In other months quotes run to the last days, and we do not know when the files are updated. The tool stops if a food has no new price, except potato.
- **The month may be unfinished.** The test used full months. In the daily bean quotes, the average up to day 25 is 0.7% from the full month and the average up to day 17 is 2.2%, against a usual monthly move of 10%. Tomato, potato, milk and banana have no daily quotes to check. So we added random errors of that larger size (27% of each price's usual monthly move, both measured by standard deviation) to every new price on the day of each forecast. In four capitals, the gain stayed at +0.36 points for 2015 to 2026 and went from +0.58 to +0.53 for 2009 to 2014.
- **The sources are today's versions.** Later corrections may be in them.
- **The test misread potato twice.** Paraná moved from 50 kg to 25 kg bags in July 2023, and the test took that as a halved price. For 2026, it read the empty row of 50 kg bags. The tool reads both right, and its figures are the ones on [the basket page](../../whole-basket.md#at-the-end-of-the-month-use-newer-prices). The correction moves the gain over the 16 capitals from +0.303 to +0.302.
- **Two planned steps are missing:** a supporting test on DIEESE's 12 newer capitals, and a comparison of the December prices with the ones Paraná lists in January. The live comparison planned from February 2027 on has not started.
- **Cities move together,** so 16 capitals are far fewer than 16 independent tests.
- **The weather and satellite points are few.** Five municipalities hold 8% to 16% of Brazil's tomato, potato or beans, and 2% to 3% of its cattle or milk. The tomato ones never reached 2 °C in this data.
