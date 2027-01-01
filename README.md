<p align="center">
  <img src="assets/pricecast.png" width="420" alt="PriceCast">
</p>

# What will your groceries cost in 90 days?

Imagine keeping today's receipt and predicting the total for the same basket three months from now. Would a forecast using public data beat a simple guess that prices will stay the same?

PriceCast is an open [Tokens4Humanity](https://tokens4humanity.com/) research project on the cost of living. We're starting with groceries so anyone can check a forecast against the prices in their city.

**Outside Brazil:** a 90-day warning beat the usual rate of price jumps in 33 of 53 countries, by a modest margin. [See where it works, where it does not, and 7,787 forecasts for March 2027](docs/world-warnings.md). [The scoreboard](docs/scoreboard.md) lists every forecast this project has on record and shows whether anyone changed it. [Estimating today's price first](docs/current-price.md) did not make these warnings better than simply retraining the model.

## Five foods in São Paulo, Brazil

In [the first community experiment](https://github.com/orgs/Tokens4Humanity/discussions/7#discussioncomment-20811347), [@veidt-bubastis](https://github.com/veidt-bubastis) tested whether public price data could give advance warning of a rise of at least 10% in rice, beef, soybean oil, sugar or coffee.

The historical test caught **56 of 74** price jumps (decimal scoring in [`tools/score_forecasts.py`](tools/score_forecasts.py) includes one exact 10% rise in sugar that floating-point rounding had missed). It also raised **93 false alarms**. Several jumps happened during the same period, so the results tell us less than 74 independent events would.

The next test is on record below, made on 2026-12-27 from public data through November 2026 (São Paulo average shelf prices from [DIEESE](https://www.dieese.org.br/cesta/), Paraná farm and wholesale prices from Deral, and World Bank commodity prices in reais). Once DIEESE publishes February 2027 prices in early March, we can fill in the last column and score [`forecasts/sao-paulo-2027-02.csv`](forecasts/sao-paulo-2027-02.csv) with [`tools/score_forecasts.py`](tools/score_forecasts.py).

| Food | Unit | Nov 2026 (R$) | Feb 2027 forecast (R$) | Warning (10%+ rise) | Feb 2027 actual (R$) |
| --- | --- | --- | --- | --- | --- |
| Rice | kg | 5.14 | 5.40 | yes | Pending (March 2027) |
| Beef | kg | 59.03 | 62.13 | yes | Pending (March 2027) |
| Soybean oil | 900 ml bottle | 8.11 | 8.55 | yes | Pending (March 2027) |
| Sugar | kg | 3.85 | 4.08 | no | Pending (March 2027) |
| Coffee | kg | 56.26 | 55.87 | no | Pending (March 2027) |

The newer v2 model disagrees. It gives no warning for any of the five foods. [Compare both São Paulo forecasts and repeat the v2 test](docs/sao-paulo-v2.md).

[Which city sees a grocery price spike first?](docs/city-routes.md) Among 16 Brazilian capitals, none stood out as an early warning for another. Together they helped, but mostly after the price had jumped in one of them.

[How much of a state sales tax increase reaches grocery prices?](docs/icms-pass-through.md) A study of 16 areas failed a check designed to rule out other explanations. The team recorded a forecast for Campo Grande to test the idea in 2027.

[How much of Brazil’s 2022 gasoline tax cut reached the pump?](docs/fuel-tax-pass-through.md) Across 27 states, larger cuts went with larger price drops. The size of the effect depends on how the study accounts for starting prices.

[When coffee jumps in price, how long does it stay expensive?](docs/coffee-spikes.md) In 16 capitals since 1995, only 16 of 180 jumps were over within six months. That is about as rare as luck would make it.

[Can we catch a price rise when the sticker price never changes?](docs/shrinkflation.md) Two chocolate boxes shrank in São Paulo shops in 2026. The 10% rule saw the rise in 11 of 17 shops when counting the price per kilo, and in 2 when counting the price of the box.

[Did the war at Hormuz reach food prices in Brazil?](docs/war-to-plate.md) From 1 March 2026, ships almost stopped at the Strait of Hormuz, the way out for about a fifth of the world's oil. The shock reached the diesel pump in Brazil in about a week. Whether it reached the plate, we cannot tell. If it did, it was less than 7.9 cents of a real per kilo for each 1,000 km of road by April to June 2026. A slow arrival would look like no arrival.

<p align="center">
  <a href="docs/war-to-plate.md"><picture><source media="(max-width: 600px)" srcset="assets/war-to-plate-phone.png"><img src="assets/war-to-plate.png" width="100%" alt="One time line from December 2025 to December 2026 with five lanes. Ships through Hormuz almost stop from 1 March: 78 a day in February, 3 in March. Oil and fertilizer rise in March. Diesel in Brazil rises one week after the ships, from R$ 6.15 to 6.89 a litre. Food in the shop has two hatched boxes with a question mark, because &quot;nothing arrived&quot; and &quot;all the fuel cost arrived&quot; both fit inside them."></picture></a>
</p>

## Try it in your city

1. **Choose a basket.** List five staples, their quantities, currency, location and public price sources. Keep the product sizes and units consistent.
2. **Publish a dated forecast.** Record the target month, your method and what data was available when you made the prediction. Keep the original estimate visible.
3. **Compare three guesses.** Score your forecast against today's price and the price in the same month last year. Report the error for each food and the whole basket.
4. **Count misses and false alarms.** If you predict a jump, define the threshold in advance. Publish every outcome.

The whole basket has a forecast too. [See what it should cost in 16 capitals in February 2027](docs/whole-basket.md).

<p align="center">
  <a href="docs/whole-basket.md#read-it-as-a-receipt"><picture><source media="(max-width: 600px)" srcset="assets/february-receipt-phone.png"><img src="assets/february-receipt.png" width="100%" alt="A receipt for São Paulo's basic basket in February 2027, marked as a forecast and not a price. The total, R$ 1007.18, fades after the hundreds, which should be right 5 times in 10. The likely range is R$ 965 to 1084. November's published price was R$ 1018.49. Shorter receipts for 15 other capitals hang beside it."></picture></a>
</p>

[Open the receipt for your capital](docs/whole-basket.md#read-it-as-a-receipt).

A second question comes from [@victorrennan1](https://github.com/orgs/Tokens4Humanity/discussions/7#discussioncomment-20823804). When less food goes to waste on its way to the store, how much of the saving reaches the shopper? A first measurement in 11 Brazilian cities looks at the last step: [does a cheaper tomato at the wholesale market reach the shopper?](docs/pass-through.md)

[Who feels a food price rise most?](docs/regional-impact.md) A poor family in the North or Northeast spends about 22% of its budget on food at home. In the Southeast, the richest spend 5%.

Would following the rice warnings save a family money? [In São Paulo, about R$2.40 a year](docs/rice-alerts.md).
Buying ahead after any price rise, with no model, saved as much.

Not every idea works. Before adding weather data to a forecast, see [what we tried and why we left it out](docs/experiments/weather/llm-thought-process.md).

[Read the contribution guide](CONTRIBUTING.md) · [Join the cost of living discussion](https://github.com/orgs/Tokens4Humanity/discussions/7) · [Contributors](CONTRIBUTORS.md) · [Apache 2.0 license](LICENSE)
