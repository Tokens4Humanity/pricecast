# Record the Brazil forecasts every month

**One command records the next Brazil forecasts, once DIEESE publishes a new month of prices.**

## Why

All Brazil price forecasts on record are for February 2027. The one other forecast for Brazil is about [a sales tax](icms-pass-through.md) from March to June 2027.

One month cannot judge a model. The [scoreboard](scoreboard-guide.md) gives no verdict on ranges, or on which guess is better, before 24 target months. If February 2027 is followed by every month from March on, the 24th is January 2029.

The command continues two models on the scoreboard: [the whole basket](whole-basket.md) and [v2](brazil-capitals-v2.md). It does not repeat the v1 São Paulo forecast or the Vitória rule.

## The command

```sh
pip install -r requirements-v2.txt
python tools/monthly_brazil.py
```

[`tools/monthly_brazil.py`](../tools/monthly_brazil.py) downloads the data from [DIEESE](https://www.dieese.org.br/cesta/), Paraná's agriculture department (Deral), Banco Central do Brasil and the World Bank. It saves the data in `prices/monthly-brazil`, which git ignores.

To try it without touching `forecasts/`, write to another folder:

```sh
python tools/monthly_brazil.py --rehearse /tmp/rehearsal
```

A rehearsal can run on any day. Add `--through 2026-11`, or another past month, to stop the DIEESE prices at that month. It works only with `--rehearse`.

## What it writes

The target is three months after the last month of DIEESE prices. Prices up to December 2026 give a forecast for March 2027.

| File | What is in it |
| --- | --- |
| `forecasts/brazil-<target>-basket.csv` | The cost of the basic basket in 16 capitals |
| `forecasts/brazil-<target>/<city>.csv` | Rice, beef, soybean oil, sugar and coffee, one file for each of the 16 capitals |

Commit the new files soon. [The scoreboard](scoreboard-guide.md#what-it-checks) finds them by their names. It does not count a forecast that is not committed, or one committed after a newer price came out.

## When it writes nothing

- **The month is already recorded.** It ends without an error. Running it again is safe.
- **Only half of the record is there,** the basket file or the folder. It ends with an error. A run stopped while saving can leave this. If it was never committed, remove it and run again.
- **The 16 capitals do not share a latest month.** It ends with an error.
- **Another source has no price for that month yet.** It may publish after DIEESE. The run ends with an error, and a later run can try again.
- **It is too early.** Before the 12th of the month after the last month of data, it ends with an error. The scoreboard counts DIEESE's prices as published on the 12th. A forecast made earlier and committed on or after that day is not counted, and a record is never changed.
- **It is too late.** The forecast must be made by the end of the month after the last month of data. After that it ends with an error, so a missed month stays missed.
- **Anything else fails,** such as a download. It ends with an error.

All days are in UTC. For prices up to December 2026, the command works from 12 to 31 January 2027. It never overwrites a forecast.

## Switch on the workflow

[`brazil-forecasts.yml`](../.github/workflows/brazil-forecasts.yml) runs the command on GitHub, then commits and pushes only the new forecasts. It needs no secrets. **It has not been run on GitHub.**

As written, it runs only when a maintainer starts it from the Actions tab. To run it on a schedule, remove `# ` (hash and space) from the two schedule lines. Removing only `#` leaves them indented wrongly. It then runs every day from the 12th to the 31st at 14:23 UTC, so a late release from DIEESE is still picked up. Days with nothing new write nothing.

Before it pushes, it takes in what was merged while it ran.

If the branch does not accept pushes from GitHub Actions, the last step fails and nothing is recorded.

## Refresh the scoreboard

The workflow does not rebuild the scoreboard. To do it by hand:

```sh
git pull
python tools/scoreboard.py build --fetch
```

Then commit `docs/scoreboard.md` and `docs/scoreboard.html`.

**No saved price copy is needed for these forecasts.** DIEESE's price table has no publication date, so the scoreboard assumes the 12th of the next month unless it saw the price earlier. The command does not record before that day. The scoreboard therefore starts from the same month as the forecast, whenever it first downloads the prices.

## Limits

- **More months, same methods.** This does not make a forecast better. It only adds forecasts to check.
- **24 months is the earliest, not a promise.** Cities move together and three-month forecasts overlap. The [scoreboard's own test](scoreboard-guide.md#does-it-work) shows how often a short record misses a bad range.
- **The sources can change.** If a page or file moves or changes its format, the run fails until someone fixes the tool.
- **Deral's files must keep up.** Its history files end in 2025, and the files with recent months hold about 13. If the recent files drop a month of 2026 before the history files have it, the forecasters fill up to two such months with an older price and say nothing. A third stops the run. A test that hid months showed both.
- **A partial month can pass.** Deral lists a month before it ends. The tool only checks that the month has a price, so it cannot tell a partial average from a final one.
- **Later revisions remain.** Each run uses the numbers as published that day.
- **Versions can move a value.** The workflow installs the newest packages that [`requirements-v2.txt`](../requirements-v2.txt) allows. Another machine may get slightly different numbers.

## Checked

The command was run with live downloads as a rehearsal of the February 2027 record (`--through 2026-11`), on 1 January 2027 (UTC).

- **It took 30 minutes** on a machine with 4 processor cores.
- **450 of 464 numbers matched** the forecasts on file, and all 96 warnings.
- **The other 14 differ by 0.01 reais.** All are in the five-food files outside São Paulo. The manual `dieese_forecast.py forecast` command gave the same Vitória values on that machine, so the monthly command is probably not the cause. We could not rule out a revised source.
