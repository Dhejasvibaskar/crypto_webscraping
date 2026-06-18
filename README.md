# Cryptocurrency Price Tracker

A Selenium-powered Python tool that scrapes real-time cryptocurrency
prices, 24-hour change, and market cap for the top coins on
CoinMarketCap, and stores the results in CSV files for analysis or
dashboard integration.

## Setup

1. Install Google Chrome on your machine (the script controls it via
   ChromeDriver, which `webdriver-manager` downloads automatically).
2. Install the Python dependencies:

   ```bash
   pip install -r requirements.txt
   ```

## Usage

Basic run (visible browser window, top 10 coins):

```bash
python crypto_tracker.py
```

Headless run (no browser window, good for servers/cron jobs):

```bash
python crypto_tracker.py --headless
```

Scrape the top 20 coins:

```bash
python crypto_tracker.py --top 20 --headless
```

Filter for coins priced between $1 and $100 that gained 5%+ in 24h:

```bash
python crypto_tracker.py --min-price 1 --max-price 100 --min-change 5
```

## Output

Two CSV files are written to the `data/` folder by default:

- `crypto_latest.csv` — overwritten each run with the most recent snapshot.
- `crypto_history.csv` — append-only log with a `timestamp` column on
  every row, so repeated runs (e.g. via a scheduled task or cron job)
  build up a historical dataset for trend analysis.

Each row includes: `timestamp`, `name`, `price`, `change_24h`, `market_cap`.

## Scheduling historical logging

To build a time series automatically, schedule repeated runs, e.g. on
Linux/macOS with cron (every 30 minutes):

```
*/30 * * * * cd /path/to/crypto_tracker && /usr/bin/python3 crypto_tracker.py --headless
```

On Windows, use Task Scheduler to run the same command periodically.

## Important notes & limitations

- **Page structure changes.** CoinMarketCap can change its HTML layout
  or CSS class names at any time, which will break the column-index
  mapping at the top of `crypto_tracker.py` (`COL_NAME`, `COL_PRICE`,
  etc.). If the script raises an error about "no coin data extracted,"
  open CoinMarketCap in a browser, right-click a row → Inspect, count
  the `<td>` cells, and update the indices accordingly.
- **Terms of Service.** Automated scraping should respect a site's
  Terms of Service and `robots.txt`. For frequent or production use,
  consider CoinMarketCap's official API, or an alternative like the
  CoinGecko API, both of which are built for programmatic access and
  are far more stable than scraping a JavaScript-rendered page.
- **Anti-bot measures.** Sites like this may show CAPTCHAs or block
  requests that look automated. The script sets a realistic user
  agent, but persistent blocking may require additional measures
  (slower request rates, residential proxies, or — better — switching
  to an official API).
- **Rate limiting.** Avoid running the script too frequently; add
  delays between runs to reduce load on the target site and lower the
  chance of being blocked.

## Possible extensions

- Add email/SMS/webhook alerts when a coin crosses a price threshold.
- Feed `crypto_history.csv` into a charting library (matplotlib,
  Plotly, or a BI tool) for a live dashboard.
- Track a custom watchlist instead of just the top N coins by symbol.
