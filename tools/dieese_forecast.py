"""Forecast 90-day grocery prices and calibrated jump probabilities for Brazilian capitals.

Uses public DIEESE monthly shelf prices, Paraná (Deral) farm and wholesale prices,
World Bank Pink Sheet commodity prices (including Robusta for Brazilian coffee blends),
and Banco Central USD/BRL exchange rates.

Core parsing, exact decimal jump scoring, causal rolling z-scores and CSV export use
only the Python standard library so offline tests run without extra packages.
The `backtest` and `forecast` subcommands require `requirements-v2.txt`.
See `docs/brazil-capitals-v2.md` for sources, methodology, results and limits.
"""

import argparse
import csv
from datetime import datetime, timezone
from decimal import Decimal
from html import unescape
from http.cookiejar import CookieJar
import json
import math
from pathlib import Path
import random
import re
import statistics
import subprocess
import sys
import unicodedata
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, build_opener
import warnings

DIEESE_URL = "https://www.dieese.org.br/cesta/"
DERAL_URL = "https://www.agricultura.pr.gov.br/system/files/publico/Precos/"
BCB_FX_URL = (
    "https://api.bcb.gov.br/dados/serie/bcdata.sgs.3698/dados"
    "?formato=json&dataInicial=01/01/2004"
)

COLS = [
    "Cesta",
    "Carne",
    "Leite",
    "Feijão",
    "Arroz",
    "Farinha",
    "Batata",
    "Tomate",
    "Pão",
    "Café",
    "Banana",
    "Açúcar",
    "Óleo",
    "Manteiga",
]
MAIN = ["Café", "Óleo", "Carne", "Arroz", "Açúcar"]
ENGLISH = {
    "Arroz": "Rice",
    "Carne": "Beef",
    "Óleo": "Soybean oil",
    "Açúcar": "Sugar",
    "Café": "Coffee",
}
WORLD_BANK = {
    "Café": "Coffee, Arabica",
    "Óleo": "Soybean oil",
    "Carne": "Beef **",
    "Arroz": "Rice, Thai 5%",
    "Açúcar": "Sugar, world",
}
CHAIN = {
    "Café": ("CAFÉ EM COCO", "Cafe em coco", None, None),
    "Óleo": ("SOJA", "Soja", "ÓLEO REFINADO DE SOJA", "Oleo refinado soja"),
    "Carne": ("BOI GORDO", "Boi gordo", "BOV CARCAÇA TRAS", "Bov carcaca - tras"),
    "Arroz": ("ARROZ IRRIGADO", "Arroz em casca irrig", "ARROZ POLIDO TIPO 1", "Arroz polido tipo 1"),
    "Açúcar": ("CANA-DE-AÇÚCAR", "Cana de acucar", None, None),
}
MES = ["JAN", "FEV", "MAR", "ABR", "MAI", "JUN", "JUL", "AGO", "SET", "OUT", "NOV", "DEZ"]
MOVES = ["farm1", "farm3", "whole1", "whole3", "com3", "rob3"]
PROB_COLS = [
    "own1",
    "own3",
    "farm1",
    "farm3",
    "farmgap",
    "whole1",
    "whole3",
    "wholegap",
    "com3",
    "gap",
    "own_vol12",
    "farm_vol12",
    "pred_ret",
    "pred_std",
]
H = 3
LAMBDA = 10.0
JUMP_LOG = math.log(1.10)
WATCH_THRESHOLD = 0.25
WARN_THRESHOLD = 0.40


# ---------------------------------------------------------------------------
# Pure standard-library core helpers (tested offline without extra packages)
# ---------------------------------------------------------------------------

def slugify(name):
    """Convert a city name to an ASCII lowercase slug."""
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def exact_jump(actual, today, pct="10"):
    """Return True if actual is at least `pct`% above today, using exact Decimal arithmetic."""
    a = Decimal(str(actual)) if isinstance(actual, (str, Decimal)) else Decimal(f"{float(actual):.6f}")
    t = Decimal(str(today)) if isinstance(today, (str, Decimal)) else Decimal(f"{float(today):.6f}")
    if t <= 0:
        raise ValueError(f"today price must be positive, got {today}")
    return a * Decimal(100) >= t * (Decimal(100) + Decimal(str(pct)))


def parse_dieese_number(token):
    """Parse a Brazilian formatted number ('1.234,56') or '-' as None."""
    token = token.strip()
    if token == "-" or token == "":
        return None
    return float(token.replace(".", "").replace(",", "."))


def parse_dieese_html(html_text):
    """Parse DIEESE city price HTML into a dict mapping 'YYYY-MM' -> {col: float|None}.

    Handles '-' entries used in regional baskets (for example, Batata in North/Northeast).
    DIEESE lists a month before publishing it, with '-' in every column. Those months are
    left out, so the last month returned always has a price.
    """
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html_text))
    matches = re.findall(r"(\d\d)-(\d{4}) ((?:(?:[\d.,]+|-) ){14})", text)
    out = {}
    for mm, yyyy, raw_vals in matches:
        ym = f"{yyyy}-{mm}"
        if ym in out:
            continue
        vals = raw_vals.split()
        if len(vals) != len(COLS):
            continue
        prices = {col: parse_dieese_number(tok) for col, tok in zip(COLS, vals)}
        if any(price is not None for price in prices.values()):
            out[ym] = prices
    return dict(sorted(out.items()))


def causal_rolling_z(values, win=60, min_p=24, expand_min=12, clip=5.0):
    """Strictly causal rolling z-score (with expanding fallback for early observations).

    Unit-invariant for log-margin series `log(shelf) - log(upstream)`: adding any constant
    offset leaves every output unchanged. Never looks at indices > i.
    """
    out = []
    for i, val in enumerate(values):
        if val is None or (isinstance(val, float) and math.isnan(val)):
            out.append(None)
            continue
        window_slice = [x for x in values[max(0, i - win + 1) : i + 1] if x is not None and not math.isnan(x)]
        if len(window_slice) >= min_p:
            sample = window_slice
        else:
            exp_slice = [x for x in values[: i + 1] if x is not None and not math.isnan(x)]
            sample = exp_slice if len(exp_slice) >= expand_min else None
        if sample is None or len(sample) < 2:
            out.append(None)
            continue
        mu = statistics.fmean(sample)
        sd = statistics.stdev(sample)
        if sd <= 1e-12:
            out.append(None)
            continue
        z = (val - mu) / sd
        out.append(max(-clip, min(clip, z)))
    return out


def write_score_csv(path, rows):
    """Write dated forecasts in `tools/score_forecasts.py` format with optional probability/quantiles."""
    fields = ["made", "month", "product", "price", "warning", "prob_jump_10pct", "q10", "q50", "q90"]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row[k] for k in fields})


def summarize_backtest(rows, label):
    """Compare methods on the same observations, keeping the full sample visible."""
    def format_row(sample, name, include_year):
        def miss(key):
            return statistics.fmean(abs(r[key] / r["actual"] - 1) for r in sample) * 100

        year = f"{miss('year_ago'):.2f}%" if include_year else "n/a"
        return f"| {name} | {len(sample)} | {miss('forecast'):.2f}% | {miss('today'):.2f}% | {year} |"

    matched = [r for r in rows if r["year_ago"] is not None]
    result = format_row(rows, label, len(matched) == len(rows))
    if 0 < len(matched) < len(rows):
        result += "\n" + format_row(matched, f"{label}, with last year's price", True)
    return result


def summarize_warnings(rows, threshold):
    """Count warnings, right warnings and jumps for one probability threshold."""
    warned = [r for r in rows if r["prob"] >= threshold]
    return len(warned), sum(r["jump"] for r in warned), sum(r["jump"] for r in rows)


def bootstrap_gain(rows, draws=5000, block=6, seed=0):
    """90% interval for the gain over today's price, in points, resampling blocks of months.

    Blocks wrap from the last month to the first, so every month is drawn equally often.
    """
    months = {}
    for r in rows:
        gain = abs(r["today"] / r["actual"] - 1) - abs(r["forecast"] / r["actual"] - 1)
        months.setdefault(r["target"], []).append(gain * 100)
    series = [months[m] for m in sorted(months)]
    n = len(series)
    block = min(block, n)
    rng = random.Random(seed)
    means = []
    for _ in range(draws):
        sample = []
        while len(sample) < n:
            start = rng.randrange(n)
            sample += (series + series)[start : start + block]
        means.append(statistics.fmean(g for month in sample[:n] for g in month))
    means.sort()
    return means[int(0.05 * draws)], means[int(0.95 * draws)]


def list_dieese_capitals(only_pre2005=True):
    """Query DIEESE's city dropdown and return [(city_id, name, start_ym)], products."""
    web = build_opener(HTTPCookieProcessor(CookieJar()))
    page = web.open(DIEESE_URL, timeout=30).read().decode("utf-8", "replace")
    form = page[page.index('id="cidadeForm"') :].split("</form>")[0]
    opts = lambda name: re.findall(
        r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)',
        re.search(rf'<select name="{name}".*?</select>', form, re.S)[0],
    )
    prods = [v for v, _ in opts("produtos")]
    cities = []
    for cid, label in opts("cidades"):
        label = unescape(label).strip()
        m = re.match(r"\((\d\d)/(\d{4})\)\s*(.+)", label)
        if not m:
            continue
        mm, yyyy, name = int(m[1]), int(m[2]), m[3].strip()
        if not only_pre2005 or yyyy < 2005:
            cities.append((cid, name, f"{yyyy}-{mm:02d}"))
    return sorted(cities, key=lambda item: item[1]), prods


def dieese_month(text):
    """Turn '2026-11' into '112026', the format of DIEESE's search form."""
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", text):
        raise argparse.ArgumentTypeError(f"{text!r} is not a month such as 2026-11")
    return text[5:] + text[:4]


def fetch_city_html(city_id, prods, out_path, start="012005", end=None):
    """Download a single city's DIEESE average monthly price table, up to this month by default."""
    end = end or f"{datetime.now(timezone.utc):%m%Y}"
    web = build_opener(HTTPCookieProcessor(CookieJar()))
    web.open(DIEESE_URL, timeout=30).read()
    query = [("farinha", "true"), ("cidades", city_id), ("tipoDado", "4")]
    query += [("produtos", p) for p in prods]
    query += [("dataInicial", start), ("dataFinal", end)]
    html = web.open(DIEESE_URL + "cidade", data=urlencode(query).encode(), timeout=60).read()
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(html)
    return out_path


def fetch_upstream(data_dir):
    """Download Paraná Deral farm/wholesale files and Banco Central USD/BRL exchange rates."""
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    web = build_opener(HTTPCookieProcessor(CookieJar()))
    for fname in ("sh95recebido.xls", "sh95atacado.xls", "pmrp.xls", "pmva.xls"):
        (data_dir / fname).write_bytes(web.open(DERAL_URL + fname, timeout=60).read())
    fx = subprocess.run(
        ["curl", "-sSfg", "--retry", "3", "-m", "60", BCB_FX_URL],
        check=True,
        capture_output=True,
    ).stdout.decode("utf-8")
    (data_dir / "bcb-3698-usdbrl.json").write_text(fx, encoding="utf-8")


# ---------------------------------------------------------------------------
# Frozen v2 ML pipeline (requires `requirements-v2.txt`)
# ---------------------------------------------------------------------------

def _require_ml():
    try:
        import joblib
        import numpy as np
        import pandas as pd
        from scipy.stats import norm
        from sklearn.cross_decomposition import PLSRegression
        from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
        from sklearn.gaussian_process import GaussianProcessRegressor
        from sklearn.gaussian_process.kernels import RBF, WhiteKernel
        from sklearn.linear_model import LassoLarsIC, LogisticRegression, QuantileRegressor
        from sklearn.neighbors import KNeighborsRegressor
        from sklearn.neural_network import MLPRegressor
        from sklearn.svm import SVR
        from statsmodels.tsa.holtwinters import ExponentialSmoothing
    except ImportError as exc:
        raise SystemExit(
            f"Missing ML dependency ({exc.name}). Install with: pip install -r requirements-v2.txt"
        ) from exc
    return locals()


def _load_upstream_ml(data_dir, idx, ml, world_bank=WORLD_BANK, chain=CHAIN, fill_last=True):
    np, pd = ml["np"], ml["pd"]
    data_dir = Path(data_dir)
    pink_files = sorted(data_dir.glob("worldbank-pink-sheet-*.xlsx"))
    if not pink_files:
        raise SystemExit(f"World Bank Pink Sheet .xlsx not found in {data_dir}")
    wb = pd.read_excel(pink_files[-1], sheet_name="Monthly Prices", header=None)
    names = wb.iloc[4].astype(str).str.strip()
    body = wb.iloc[6:]
    w_idx = pd.PeriodIndex(body[0].str.replace("M", "-"), freq="M")
    fx_raw = json.loads((data_dir / "bcb-3698-usdbrl.json").read_text(encoding="utf-8"))
    fx = pd.Series(
        [float(r["valor"]) for r in fx_raw],
        index=pd.PeriodIndex([r["data"][6:] + "-" + r["data"][3:5] for r in fx_raw], freq="M"),
    )

    com = {}
    for food, prefix in world_bank.items():
        hits = [k for k, n in names.items() if str(n).startswith(prefix)]
        assert len(hits) == 1, (prefix, hits)
        com[food] = (pd.Series(pd.to_numeric(body[hits[0]], errors="coerce").values, index=w_idx) * fx).reindex(idx)
    rob_hits = [k for k, n in names.items() if str(n) == "Coffee, Robusta"]
    assert len(rob_hits) == 1, rob_hits
    rob = (pd.Series(pd.to_numeric(body[rob_hits[0]], errors="coerce").values, index=w_idx) * fx).reindex(idx)

    def _hist(book, sheet):
        d = book[[k for k in book if k.strip() == sheet][0]]
        out = {}
        i, j = next(
            (r, c) for r in range(len(d)) for c in range(d.shape[1]) if str(d.iat[r, c]).strip().upper() == "ANO"
        )
        for r in range(i + 1, len(d)):
            y = pd.to_numeric(d.iat[r, j], errors="coerce")
            if not y > 1900:
                break
            for m in range(12):
                v = pd.to_numeric(d.iat[r, j + 1 + m], errors="coerce")
                if v > 0:
                    out[pd.Period(f"{int(y)}-{m+1:02}", "M")] = float(v)
        return pd.Series(out)

    def _recent(d, row_prefix):
        h = next(i for i in range(len(d)) if "Produto" in [str(x).strip() for x in d.iloc[i]])
        hit = [i for i in range(len(d)) if any(str(x).strip().startswith(row_prefix) for x in d.iloc[i, :3])]
        if row_prefix == "Batata lisa":  # one row per package size: take the one of the history's last years
            hit = [i for i in hit if "25 kg" in [str(x).strip().lower() for x in d.iloc[i]]]
        assert len(hit) == 1, (row_prefix, hit)
        out = {}
        for j in range(d.shape[1]):
            m = re.fullmatch(r"([A-Z]{3})/(\d\d)", str(d.iat[h, j]).strip())
            v = pd.to_numeric(d.iat[hit[0], j], errors="coerce")
            if m and v > 0:
                out[pd.Period(f"20{m[2]}-{MES.index(m[1])+1:02}", "M")] = float(v)
        return pd.Series(out)

    hf = {k: pd.read_excel(data_dir / f"{f}.xls", sheet_name=None, header=None) for k, f in (("f", "sh95recebido"), ("w", "sh95atacado"))}
    rf = {k: next(iter(pd.read_excel(data_dir / f"{f}.xls", sheet_name=None, header=None).values())) for k, f in (("f", "pmrp"), ("w", "pmva"))}
    farm, whole = {}, {}
    for food, (fs, fr, ws, wr) in chain.items():
        for dst, k, s, r in ((farm, "f", fs, fr), (whole, "w", ws, wr)):
            if s is None:
                continue
            a, b = _hist(hf[k], s), _recent(rf[k], r)
            x = pd.concat([a, b[~b.index.isin(a.index)]]).sort_index()
            if s == "CAFÉ EM COCO":
                x = x.drop(pd.Period("2017-04", "M"), errors="ignore")
            if s == "BATATA LISA":  # priced per 50 kg until June 2023 and per 25 kg since
                x[x.index < pd.Period("2023-07", "M")] /= 2
            dst[food] = x.reindex(pd.period_range("1995-01", idx[-1], freq="M")).ffill(limit=2).reindex(idx)
            if not fill_last and idx[-1] not in x.index:
                dst[food].iloc[-1] = float("nan")
        whole.setdefault(food, farm[food])
    return pd.DataFrame(com), farm, whole, rob


def _rolling_z_series(s):
    rm = s.rolling(60, min_periods=24).mean()
    rs = s.rolling(60, min_periods=24).std()
    em = s.expanding(min_periods=12).mean()
    es = s.expanding(min_periods=12).std()
    return ((s - rm.fillna(em)) / rs.fillna(es).replace(0, float("nan"))).clip(-5.0, 5.0)


def _ridge(X, y, x0, np):
    m, s = X.mean(0), np.maximum(X.std(0), 1e-12)
    Z = (X - m) / s
    b = np.linalg.solve(Z.T @ Z + LAMBDA * np.eye(Z.shape[1]), Z.T @ (y - y.mean()))
    return y.mean() + ((x0 - m) / s) @ b


def _run_point_month(i, shelf_feat, F, extra_pf, Y, ml):
    warnings.filterwarnings("ignore")
    np, pd = ml["np"], ml["pd"]
    idx = shelf_feat.index
    rows, tr_pool = [], []
    for food in MAIN:
        X_base = F[food]
        X_pf = X_base.join(extra_pf[food]) if len(extra_pf[food].columns) else X_base
        t_pf = X_pf.assign(y=Y[food]).iloc[: i - H + 1].dropna()
        t_pl = X_base.assign(y=Y[food]).iloc[: i - H + 1].dropna()
        p = shelf_feat[food]
        r = {"made": idx[i], "target": idx[i + H], "food": food, "today's price": p.iloc[i]}
        cols = [c for c in X_pf.columns if not (c.startswith("whole") and CHAIN[food][2] is None)]
        X_tr, y_tr, x_now = t_pf[cols].values, t_pf.y.values, X_pf[cols].iloc[i].values
        mu, sd = X_tr.mean(0), np.maximum(X_tr.std(0), 1e-12)
        Z, z = (X_tr - mu) / sd, (x_now - mu) / sd
        up = [k for k, c in enumerate(cols) if c in MOVES]
        split = lambda A: np.hstack([np.delete(A, up, 1), A[:, up].clip(min=0), A[:, up].clip(max=0)])
        pf_preds = {
            "ridge per food": _ridge(X_tr, y_tr, x_now, np),
            "lasso": ml["LassoLarsIC"](criterion="bic").fit(Z, y_tr).predict(z[None])[0],
            "median regression": ml["QuantileRegressor"](alpha=0.01, solver="highs").fit(Z, y_tr).predict(z[None])[0],
            "partial least squares": ml["PLSRegression"](2).fit(X_tr, y_tr).predict(x_now[None]).ravel()[0],
            "pass-through": _ridge(split(X_tr), y_tr, split(x_now[None])[0], np),
        }
        for k, val in pf_preds.items():
            r[k] = p.iloc[i] * math.exp(float(val))
        ets = ml["ExponentialSmoothing"](
            np.log(p.iloc[: i + 1].values), trend="add", damped_trend=True, initialization_method="estimated"
        ).fit()
        r["exponential smoothing"] = float(np.exp(ets.forecast(H)[-1]))
        rows.append(r)
        tr_pool.append(t_pl)

    T = pd.concat(tr_pool)
    X_p, y_p = T.drop(columns="y").values, T.y.values
    x_p = np.array([F[k].iloc[i].values for k in MAIN])
    mu, sd = X_p.mean(0), np.maximum(X_p.std(0), 1e-12)
    Z, z = (X_p - mu) / sd, (x_p - mu) / sd
    sy = max(float(y_p.std()), 1e-6)
    vy = y_p / sy
    pl_preds = {
        "ridge pooled": np.array([_ridge(X_p, y_p, q, np) for q in x_p]),
        "knn15": ml["KNeighborsRegressor"](15).fit(Z, y_p).predict(z),
        "random forest": ml["RandomForestRegressor"](200, min_samples_leaf=5, max_features=1 / 3, random_state=0).fit(X_p, y_p).predict(x_p),
        "boosted trees": ml["HistGradientBoostingRegressor"](max_iter=100, learning_rate=0.05, max_leaf_nodes=8, min_samples_leaf=30, random_state=0).fit(X_p, y_p).predict(x_p),
        "svr": ml["SVR"]().fit(Z, vy).predict(z) * sy,
        "gp": ml["GaussianProcessRegressor"](ml["RBF"](4.0) + ml["WhiteKernel"](1.0), optimizer=None, normalize_y=True).fit(Z, y_p).predict(z),
        "mlp": np.mean(
            [
                ml["MLPRegressor"](hidden_layer_sizes=(16,), alpha=1.0, early_stopping=True, max_iter=300, random_state=s).fit(Z, vy).predict(z)
                for s in range(5)
            ],
            axis=0,
        ) * sy,
    }
    for k, vals in pl_preds.items():
        for r, q in zip(rows, vals):
            r[k] = r["today's price"] * math.exp(float(q))

    methods = [k for k in rows[0] if k not in ("made", "target", "food", "today's price")]
    for r in rows:
        logs = np.array([math.log(r[m] / r["today's price"]) for m in methods])
        r["forecast"] = r["today's price"] * math.exp(float(logs.mean()))
        r["pred_ret"] = float(logs.mean())
        r["pred_std"] = float(logs.std())
    return rows


def _prepare_city(city_html, data_dir, ml, n_jobs=-1):
    """Build features and the causal point forecasts from 2009 on for one DIEESE HTML file."""
    np, pd = ml["np"], ml["pd"]
    parsed = parse_dieese_html(Path(city_html).read_text(encoding="utf-8", errors="replace"))
    if not parsed:
        raise SystemExit(f"No DIEESE price rows found in {city_html}")
    shelf_raw = pd.DataFrame.from_dict(parsed, orient="index")
    shelf_raw.index = pd.PeriodIndex(shelf_raw.index, freq="M")
    full = pd.period_range(shelf_raw.index[0], shelf_raw.index[-1], freq="M")
    shelf_raw = shelf_raw.reindex(full)
    shelf_feat = shelf_raw[MAIN].ffill(limit=2)

    com, farm, whole, rob = _load_upstream_ml(data_dir, full, ml)
    F, extra_pf, Y = {}, {}, {}
    for food in MAIN:
        pf = np.log(shelf_feat[food])
        pr = np.log(shelf_raw[food])
        lf, lw, lc = np.log(farm[food]), np.log(whole[food]), np.log(com[food])
        lr = np.log(rob) if food == "Café" else None
        lc_pool = (0.5 * lc + 0.5 * lr) if food == "Café" else lc
        F[food] = pd.DataFrame(
            {
                "own1": pf.diff(),
                "own3": pf.diff(3),
                "farm1": lf.diff(),
                "farm3": lf.diff(3),
                "farmgap": _rolling_z_series(pf - lf),
                "whole1": lw.diff(),
                "whole3": lw.diff(3),
                "wholegap": _rolling_z_series(pf - lw),
                "com3": lc_pool.diff(3),
                "gap": _rolling_z_series(pf - lc_pool),
            },
            index=full,
        )
        extra_pf[food] = (
            pd.DataFrame({"rob3": lr.diff(3), "robgap": _rolling_z_series(pf - lr)}, index=full)
            if food == "Café"
            else pd.DataFrame(index=full)
        )
        Y[food] = pr.shift(-H) - pr

    # Historical causal forecasts (2009+) to train the probabilistic jump layer
    todo = [i for i in range(len(full) - H) if full[i + H].year >= 2009]
    hist_nested = ml["joblib"].Parallel(n_jobs=n_jobs)(
        ml["joblib"].delayed(_run_point_month)(i, shelf_feat, F, extra_pf, Y, ml) for i in todo
    )
    hist = pd.DataFrame([r for m in hist_nested for r in m])
    hist["actual"] = [shelf_raw.at[t, f] for t, f in zip(hist["target"], hist["food"])]
    hist["today's price"] = [shelf_raw.at[m, f] for m, f in zip(hist["made"], hist["food"])]

    # Features of the probabilistic jump layer
    parts = []
    for food in MAIN:
        df = F[food].copy()
        df["own_vol12"] = np.log(shelf_feat[food]).diff().rolling(12).std()
        df["farm_vol12"] = np.log(farm[food]).diff().rolling(12).std()
        df["food"] = food
        df["made"] = df.index
        parts.append(df.reset_index(drop=True))
    feat = pd.concat(parts, ignore_index=True)

    tr = hist.merge(feat, on=["food", "made"], how="left")
    tr["y_ret"] = np.log(tr["actual"] / tr["today's price"])
    tr = tr.dropna(subset=PROB_COLS + ["y_ret"])
    tr["jump"] = [int(exact_jump(a, t)) for a, t in zip(tr["actual"], tr["today's price"])]
    return shelf_raw, shelf_feat, F, extra_pf, Y, feat, tr


def _jump_probabilities(tr, te, ml):
    """Fit the 50/50 LogisticRegression + QuantileRegressor layer on `tr` and apply it to `te`."""
    np = ml["np"]
    X_tr, y_bin, y_ret = tr[PROB_COLS].values, tr["jump"].values, tr["y_ret"].values
    X_te = te[PROB_COLS].values
    mu, sd = X_tr.mean(0), np.maximum(X_tr.std(0), 1e-12)
    Z_tr, Z_te = (X_tr - mu) / sd, (X_te - mu) / sd

    p_lr = ml["LogisticRegression"](C=0.5, max_iter=500).fit(Z_tr, y_bin).predict_proba(Z_te)[:, 1]
    q_preds = {
        q: ml["QuantileRegressor"](quantile=q, alpha=0.01, solver="highs").fit(Z_tr, y_ret).predict(Z_te)
        for q in (0.10, 0.50, 0.80, 0.90)
    }
    sigma = np.maximum((q_preds[0.80] - q_preds[0.50]) / 0.84162123, 0.015)
    p_q = 1.0 - ml["norm"].cdf((JUMP_LOG - q_preds[0.50]) / sigma)
    return 0.5 * (p_lr + p_q), q_preds


def backtest_city_v2(city_html, data_dir, first="2015-01", first_prob="2017-01", n_jobs=-1):
    """Repeat past v2 forecasts for one city. Each month is trained only on earlier outcomes.

    Months are target months. Upstream series are as published today, so later revisions
    to them are not undone. `prob` is None before `first_prob`.
    """
    ml = _require_ml()
    pd = ml["pd"]
    shelf_raw, *_, tr = _prepare_city(city_html, data_dir, ml, n_jobs)
    rows = []
    for made, te in tr[tr["target"] >= pd.Period(first, "M")].groupby("made"):
        probs, quantiles = [None] * len(te), None
        if te["target"].iloc[0] >= pd.Period(first_prob, "M"):
            probs, quantiles = _jump_probabilities(tr[tr["target"] <= made], te, ml)
        for k, (_, row) in enumerate(te.iterrows()):
            food, today, target = row["food"], float(row["today's price"]), row["target"]
            year_ago = shelf_raw[food].get(target - 12)
            rows.append(
                {
                    "made": str(made),
                    "target": str(target),
                    "product": ENGLISH[food],
                    "today": today,
                    "year_ago": float(year_ago) if pd.notna(year_ago) else None,
                    "forecast": float(row["forecast"]),
                    "actual": float(row["actual"]),
                    "jump": int(row["jump"]),
                    "prob": None if quantiles is None else float(probs[k]),
                    "q10": None if quantiles is None else today * math.exp(float(quantiles[0.10][k])),
                    "q90": None if quantiles is None else today * math.exp(float(quantiles[0.90][k])),
                }
            )
    return rows


def backtest_report(rows):
    """Format `backtest_city_v2` rows as Markdown tables."""
    out = ["| Average miss | Forecasts | v2 | Today's price | Same month last year |", "| --- | ---: | ---: | ---: | ---: |"]
    last_year = sorted({r["target"] for r in rows})[-12:]
    recent = [r for r in rows if r["target"] in last_year]
    out.append(summarize_backtest(rows, f"All ({rows[0]['target']} to {last_year[-1]})"))
    out.append(summarize_backtest(recent, f"Latest year ({last_year[0]} to {last_year[-1]})"))
    for food in ENGLISH.values():
        out.append(summarize_backtest([r for r in rows if r["product"] == food], food))
        out.append(summarize_backtest([r for r in recent if r["product"] == food], f"{food}, latest year"))
    out.append("")
    for label, part in (("All", rows), ("Latest year", recent)):
        low, high = bootstrap_gain(part)
        out.append(f"{label}: gain over today's price, 90% interval {low:+.2f} to {high:+.2f} points.")
    scored = [r for r in rows if r["prob"] is not None]
    inside = statistics.fmean(r["q10"] <= r["actual"] <= r["q90"] for r in scored) * 100
    out.append(f"80% interval covered {inside:.1f}% of {len(scored)} prices.")
    out += ["", "| Warning rule | Period | Warnings | Right | Jumps in period |", "| --- | --- | ---: | ---: | ---: |"]
    for threshold in (WATCH_THRESHOLD, WARN_THRESHOLD):
        for label, part in (("All", scored), ("Latest year", [r for r in recent if r["prob"] is not None])):
            warned, right, jumps = summarize_warnings(part, threshold)
            out.append(f"| P >= {threshold:.0%} | {label} | {warned} | {right} | {jumps} |")
    return "\n".join(out)


def forecast_city_v2(city_html, data_dir, made_date, out_csv=None, n_jobs=-1):
    """Run frozen v2 end-to-end on one DIEESE HTML file and emit the next-3-months forecast."""
    ml = _require_ml()
    np, pd = ml["np"], ml["pd"]
    shelf_raw, shelf_feat, F, extra_pf, Y, feat, tr = _prepare_city(city_html, data_dir, ml, n_jobs)
    full = shelf_raw.index

    # Prospective t+3 forecast from last month of data
    ext = pd.period_range(full[0], full[-1] + H, freq="M")
    ahead = pd.DataFrame(
        _run_point_month(
            len(full) - 1,
            shelf_feat.reindex(ext),
            {k: v.reindex(ext) for k, v in F.items()},
            {k: v.reindex(ext) for k, v in extra_pf.items()},
            {k: v.reindex(ext) for k, v in Y.items()},
            ml,
        )
    )
    ahead["actual"] = float("nan")
    ahead["today's price"] = [shelf_raw.at[m, f] for m, f in zip(ahead["made"], ahead["food"])]

    te = ahead[["made", "target", "food", "today's price", "forecast", "pred_ret", "pred_std"]].merge(feat, on=["food", "made"], how="left")
    p_v2, q_preds = _jump_probabilities(tr, te, ml)

    out_rows = []
    for idx_r, row in te.iterrows():
        prob = float(p_v2[idx_r])
        today = float(row["today's price"])
        out_rows.append(
            {
                "made": made_date,
                "month": str(row["target"]),
                "product": ENGLISH[row["food"]],
                "price": f"{float(row['forecast']):.2f}",
                "warning": "yes" if prob >= WATCH_THRESHOLD else "no",
                "prob_jump_10pct": f"{prob:.3f}",
                "q10": f"{today * math.exp(float(q_preds[0.10][idx_r])):.2f}",
                "q50": f"{today * math.exp(float(q_preds[0.50][idx_r])):.2f}",
                "q90": f"{today * math.exp(float(q_preds[0.90][idx_r])):.2f}",
            }
        )
    if out_csv:
        write_score_csv(out_csv, out_rows)
    return out_rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("capitals", help="List DIEESE capitals with pre-2005 price series")
    p_list.add_argument("--all", action="store_true", help="Include post-2005 capitals")

    p_fetch = sub.add_parser("fetch", help="Download DIEESE city table and upstream Deral/BCB files")
    p_fetch.add_argument("city", help="City name or slug (e.g. 'vitoria' or 'Porto Alegre')")
    p_fetch.add_argument("--data-dir", default="prices/dieese-v2", help="Local folder (gitignored)")
    p_fetch.add_argument(
        "--through", type=dieese_month, help="Last month of shelf prices (YYYY-MM). Default: the latest published"
    )

    p_fc = sub.add_parser("forecast", help="Run frozen v2 forecast for one downloaded DIEESE HTML file")
    p_fc.add_argument("city_html", help="Downloaded DIEESE HTML file")
    p_fc.add_argument("--data-dir", default="prices/dieese-v2", help="Folder with Deral/BCB/World Bank files")
    p_fc.add_argument(
        "--made",
        default=f"{datetime.now(timezone.utc):%Y-%m-%d}",
        help="Date the forecast is recorded (YYYY-MM-DD). Default: today in UTC",
    )
    p_fc.add_argument("--out", help="Optional output CSV readable by tools/score_forecasts.py")

    p_bt = sub.add_parser("backtest", help="Repeat past v2 forecasts for one city and compare simple guesses")
    p_bt.add_argument("city_html", help="Downloaded DIEESE HTML file")
    p_bt.add_argument("--data-dir", default="prices/dieese-v2", help="Folder with Deral/BCB/World Bank files")
    p_bt.add_argument("--out", help="Optional CSV with every past forecast (keep it in prices/, it holds source prices)")

    args = parser.parse_args(argv)
    if args.cmd == "capitals":
        cities, _ = list_dieese_capitals(only_pre2005=not args.all)
        for cid, name, start in cities:
            print(f"{cid:>2s}  {start}  {slugify(name):18s}  {name}")
        return 0

    if args.cmd == "fetch":
        cities, prods = list_dieese_capitals(only_pre2005=False)
        target = slugify(args.city)
        hit = [c for c in cities if slugify(c[1]) == target]
        if not hit:
            sys.exit(f"error: unknown DIEESE city {args.city!r}. Run 'capitals --all' to list options.")
        cid, name, _ = hit[0]
        data_dir = Path(args.data_dir)
        out_html = fetch_city_html(cid, prods, data_dir / f"{slugify(name)}.html", end=args.through)
        fetch_upstream(data_dir)
        print(f"Downloaded {name} -> {out_html} and upstream files in {data_dir}")
        return 0

    if args.cmd == "backtest":
        rows = backtest_city_v2(args.city_html, args.data_dir)
        print(backtest_report(rows))
        if args.out:
            with open(args.out, "w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
        return 0

    if args.cmd == "forecast":
        rows = forecast_city_v2(args.city_html, args.data_dir, made_date=args.made, out_csv=args.out)
        for r in rows:
            print(
                f"{r['month']}  {r['product']:12s}  forecast=R$ {r['price']:>6s}  [q10={r['q10']}, q90={r['q90']}]  "
                f"P(>=10%)={float(r['prob_jump_10pct'])*100:4.1f}%  warning={r['warning']}"
            )
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
