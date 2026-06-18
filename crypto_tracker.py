"""
Cryptocurrency Price Tracker
=============================
Scrapes real-time price data for the top N cryptocurrencies from
CoinMarketCap using Selenium, then stores the results in CSV files
(a "latest snapshot" file and an append-only historical log).

Usage:
    python crypto_tracker.py --top 10 --headless
    python crypto_tracker.py --top 20 --min-change 5      # only 24h gainers >= 5%
    python crypto_tracker.py --min-price 1 --max-price 100

Notes:
    - CoinMarketCap frequently changes its page structure and CSS class
      names. If scraping breaks, see the COLUMN INDEX MAP below and
      adjust it to match the current table layout (right-click a row
      on https://coinmarketcap.com/ -> Inspect -> count the <td> cells).
    - Scraping any website should respect that site's Terms of Service
      and robots.txt. For production or high-frequency use, consider
      CoinMarketCap's official API or a provider like CoinGecko, which
      explicitly support programmatic access and are far more stable
      than scraping a JS-rendered page.
"""

import argparse
import os
import time
from datetime import datetime
from typing import List, Optional

import pandas as pd
from selenium import webdriver
from selenium.common.exceptions import (
    NoSuchElementException,
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager

CMC_URL = "https://coinmarketcap.com/"

# ---------------------------------------------------------------------------
# COLUMN INDEX MAP
# ---------------------------------------------------------------------------
# CoinMarketCap's main table columns are typically ordered:
#   0: rank, 1: favorite/star icon, 2: name + symbol, 3: price,
#   4: 1h %, 5: 24h %, 6: 7d %, 7: market cap, 8: volume(24h),
#   9: circulating supply, 10: last-7-days chart
# If the live site's layout has changed, update the indices below.
COL_NAME = 2
COL_PRICE = 3
COL_CHANGE_24H = 5
COL_MARKET_CAP = 7


def build_driver(headless: bool = True) -> webdriver.Chrome:
    """Configure and return a Chrome WebDriver instance."""
    options = Options()
    if headless:
        options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--window-size=1920,1080")
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    )

    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=options)
    driver.set_page_load_timeout(30)
    return driver


def dismiss_popups(driver: webdriver.Chrome) -> None:
    """Best-effort dismissal of cookie-consent / promo modals."""
    possible_selectors = [
        "button[id*='onetrust-accept']",
        "button[class*='cookie']",
        "button[aria-label='Close']",
    ]
    for selector in possible_selectors:
        try:
            btn = driver.find_element(By.CSS_SELECTOR, selector)
            btn.click()
            time.sleep(1)
        except (NoSuchElementException, WebDriverException):
            continue


def scrape_top_coins(driver: webdriver.Chrome, top_n: int = 10) -> List[dict]:
    """Load CoinMarketCap and extract data for the top N coins."""
    driver.get(CMC_URL)

    try:
        WebDriverWait(driver, 20).until(
            EC.presence_of_element_located((By.TAG_NAME, "table"))
        )
    except TimeoutException:
        raise RuntimeError(
            "Timed out waiting for the coin table to load. CoinMarketCap "
            "may have changed its layout, blocked the request, or shown "
            "a CAPTCHA / interstitial page."
        )

    dismiss_popups(driver)
    time.sleep(2)  # let JS-rendered rows finish populating

    table = driver.find_element(By.TAG_NAME, "table")
    rows = table.find_elements(By.TAG_NAME, "tr")[1:]  # skip header row

    coins = []
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    for row in rows[:top_n]:
        cells = row.find_elements(By.TAG_NAME, "td")
        if len(cells) <= max(COL_NAME, COL_PRICE, COL_CHANGE_24H, COL_MARKET_CAP):
            continue  # row doesn't match expected layout; skip safely

        try:
            coins.append(
                {
                    "timestamp": timestamp,
                    "name": cells[COL_NAME].text.strip().replace("\n", " "),
                    "price": cells[COL_PRICE].text.strip(),
                    "change_24h": cells[COL_CHANGE_24H].text.strip(),
                    "market_cap": cells[COL_MARKET_CAP].text.strip(),
                }
            )
        except (NoSuchElementException, IndexError):
            continue

    if not coins:
        raise RuntimeError(
            "No coin data was extracted. The page structure has likely "
            "changed — inspect the table in your browser and update the "
            "COL_* indices at the top of this file."
        )

    return coins


def _clean_numeric_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Add numeric-only helper columns used for filtering/sorting."""
    df["price_numeric"] = (
        df["price"].str.replace(r"[^0-9.]", "", regex=True).astype(float)
    )
    is_negative = df["change_24h"].str.contains("-")
    df["change_24h_numeric"] = df["change_24h"].str.replace(
        r"[^0-9.]", "", regex=True
    ).astype(float) * is_negative.map({True: -1, False: 1})
    return df


def save_to_csv(coins: List[dict], latest_path: str, history_path: str) -> pd.DataFrame:
    """Write the latest snapshot and append a row set to the historical log."""
    df = pd.DataFrame(coins)

    df.to_csv(latest_path, index=False)

    file_exists = os.path.isfile(history_path)
    df.to_csv(history_path, mode="a", header=not file_exists, index=False)

    return df


def apply_filters(
    df: pd.DataFrame,
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    min_change: Optional[float] = None,
) -> pd.DataFrame:
    """Optional filtering by price range or minimum 24h % change (gainers)."""
    filtered = _clean_numeric_columns(df.copy())

    if min_price is not None:
        filtered = filtered[filtered["price_numeric"] >= min_price]
    if max_price is not None:
        filtered = filtered[filtered["price_numeric"] <= max_price]
    if min_change is not None:
        filtered = filtered[filtered["change_24h_numeric"] >= min_change]

    return filtered.drop(columns=["price_numeric", "change_24h_numeric"])


def main():
    parser = argparse.ArgumentParser(description="CoinMar`  ketCap price tracker")
    parser.add_argument("--top", type=int, default=10, help="Number of coins to scrape")
    parser.add_argument("--headless", action="store_true", help="Run Chrome headlessly")
    parser.add_argument(
        "--output-dir", default="data", help="Directory to store CSV output"
    )
    parser.add_argument("--min-price", type=float, default=None)
    parser.add_argument("--max-price", type=float, default=None)
    parser.add_argument(
        "--min-change",
        type=float,
        default=None,
        help="Minimum 24h percent change to keep (e.g. 5 = top gainers >= 5%%)",
    )
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)
    latest_path = os.path.join(args.output_dir, "crypto_latest.csv")
    history_path = os.path.join(args.output_dir, "crypto_history.csv")

    driver = build_driver(headless=args.headless)
    try:
        coins = scrape_top_coins(driver, top_n=args.top)
    finally:
        driver.quit()

    df = save_to_csv(coins, latest_path, history_path)
    print(f"Saved {len(df)} coins to {latest_path} (appended to {history_path})")
    print(df.to_string(index=False))

    if any(v is not None for v in (args.min_price, args.max_price, args.min_change)):
        filtered = apply_filters(
            df,
            min_price=args.min_price,
            max_price=args.max_price,
            min_change=args.min_change,
        )
        print("\nFiltered results:")
        print(filtered.to_string(index=False) if not filtered.empty else "(no matches)")


if __name__ == "__main__":
    main()
