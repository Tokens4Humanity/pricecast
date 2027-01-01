# Can we catch a price rise when the sticker price never changes?

A pack that shrinks at the same price is a price rise per kilo. This page asks whether the project's 10% jump rule sees it ([issue #15](https://github.com/Tokens4Humanity/pricecast/issues/15)).

**Only if the price is counted per kilo.** Two chocolate boxes shrank in São Paulo between December 2025 and December 2026: Garoto's Caixa Amarela went from 250 g to 220 g, and Nestlé's Especialidades from 251 g to 220 g. We compared the same box in the same shop, one year apart. At Bergamini and Sonda, and at Mambo for the Nestlé box, the sticker price did not move at all. Per kilo, it rose 13.6% to 14.1%. On the pack price, the 10% rule warned in 2 of 17 shop pairs. On the price per kilo, it warned in 11.

**An average across shops hid it.** Some shops cut the price of the smaller box. Averaged over the shops, the price per kilo rose 9.4% for Garoto and 9.1% for Nestlé, just under the 10% line.

## Run it

```sh
python tools/shrinkflation.py
python -m unittest tests.test_shrinkflation
```

The prices are in [`shrinkflation-prices.csv`](shrinkflation-prices.csv), one row per box, shop and year, with the net weight, the shelf price, the price per kilo and a link to the report it came from. The tool checks the price per kilo in each row, matches the same product in the same shop at the same address, and runs `exact_jump` from [`tools/dieese_forecast.py`](../tools/dieese_forecast.py) on both prices.

## Results

| Product | Shop | Weight | Pack price | Price per kilo | Jump on pack | Jump per kilo |
| --- | --- | --- | --- | --- | --- | --- |
| Caixa Amarela Sortidos (Garoto) | Andorinha | 250 g to 220 g | -20.0% | -9.1% | no | no |
| Caixa Amarela Sortidos (Garoto) | Atacadão | 250 g to 220 g | +5.7% | +20.1% | no | yes |
| Caixa Amarela Sortidos (Garoto) | Bergamini | 250 g to 220 g | 0.0% | +13.6% | no | yes |
| Caixa Amarela Sortidos (Garoto) | Chama | 250 g to 220 g | -7.1% | +5.5% | no | no |
| Caixa Amarela Sortidos (Garoto) | Nagumo | 250 g to 220 g | +13.4% | +28.8% | yes | yes |
| Caixa Amarela Sortidos (Garoto) | Pastorinho | 250 g to 220 g | -17.7% | -6.4% | no | no |
| Caixa Amarela Sortidos (Garoto) | Sonda | 250 g to 220 g | 0.0% | +13.6% | no | yes |
| Caixa Amarela Sortidos (Garoto) | Zaffari | 250 g to 220 g | -2.6% | +10.7% | no | yes |
| Especialidades Caixa (Nestlé) | Andorinha | 251 g to 220 g | -11.7% | +0.7% | no | no |
| Especialidades Caixa (Nestlé) | Atacadão | 251 g to 220 g | +5.6% | +20.4% | no | yes |
| Especialidades Caixa (Nestlé) | Bergamini | 251 g to 220 g | 0.0% | +14.1% | no | yes |
| Especialidades Caixa (Nestlé) | Chama | 251 g to 220 g | -3.6% | +10.0% | no | yes |
| Especialidades Caixa (Nestlé) | Mambo | 251 g to 220 g | 0.0% | +14.1% | no | yes |
| Especialidades Caixa (Nestlé) | Nagumo | 251 g to 220 g | +16.1% | +32.4% | yes | yes |
| Especialidades Caixa (Nestlé) | Pastorinho | 251 g to 220 g | -12.2% | +0.1% | no | no |
| Especialidades Caixa (Nestlé) | Sonda | 251 g to 220 g | 0.0% | +14.1% | no | yes |
| Especialidades Caixa (Nestlé) | Zaffari | 251 g to 220 g | -29.3% | -19.4% | no | no |

Garoto: 8 shops, price unchanged in 2. Nestlé: 9 shops, price unchanged in 3. Pão de Açúcar is left out: the report surveyed a different Pão de Açúcar shop in each year. Mambo had no Garoto box in 2025.

## Do the series we forecast already count per kilo?

Mostly, but not all of them, and we cannot see how.

- **DIEESE.** The [São Paulo forecast](../README.md) quotes rice, beef, sugar and coffee per kilo, but soybean oil per 900 ml bottle. If the bottle shrank at the same price, the oil series would not move. The [DIEESE method](https://www.dieese.org.br/metodologia/metodologiaCestaBasica2025/5.html) tells its surveyors to watch the quantity on each pack, because shops often change it without changing the price. It gives no rule for adjusting the price when that happens.
- **Conab.** Every price is labelled per kilo, but [the label is not always right](conab-prices.md#limits). Soybean oil fits a price per litre.

So the rule already sees a smaller pack of rice, beans, sugar or coffee if the surveyors work out the price per kilo from the new weight. We could not check that they do. We found no documented pack change in those foods to test it on.

## Limits

- **One year, not 90 days.** The Procon-SP survey runs once a year, in the same week of December. The change happened somewhere in between. A 90-day warning would only see it if its two prices fall on either side of the change.
- **Chocolate, not staples.** These boxes are not in any series we forecast. We chose them because a public body recorded the same product in the same shops before and after the change.
- **Not checked.** The reports give no barcodes, so we could not confirm a new barcode. We did not check the recipe. Prices are as found on the shelf and may include offers, which could explain the large falls at Zaffari and Andorinha.
- **The boxes shrank before.** Procon-SP lists both at 300 g in 2018. We only used the 2025 to 2026 change, where both years use the same shops.

## Sources

- Procon-SP, [Pesquisa comparativa de preços de produtos para Ceia de Natal 2025](https://www.procon.sp.gov.br/wp-content/uploads/2025/12/Ceia-de-Natal-2025-Capital.pdf), prices collected on 8 and 9 December 2025, and [2026](https://www.procon.sp.gov.br/wp-content/uploads/2026/12/Pesquisa-de-Produtos-para-Ceia-de-Natal-2026-Sao-Paulo.pdf), collected on 8 and 9 December 2026. Both reports allow reproduction with the source cited, and forbid use in advertising. The 2026 report lists the weight changes since 2018.
- Brazil's Ministry of Justice, [Portaria 392/2021](https://www.in.gov.br/web/dou/-/portaria-n-392-de-29-de-setembro-de-2021-349267216): a pack that shrinks must say so on its front for at least six months.
