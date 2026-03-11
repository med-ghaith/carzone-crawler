import os
import time
import logging
import argparse
import random
from pathlib import Path
from datetime import datetime
from urllib.parse import urlencode

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, WebDriverException



OUTPUT_ROOT = Path(os.environ.get("OUTPUT_DIR", Path(__file__).resolve().parent.parent / "output"))
OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)


#logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(OUTPUT_ROOT / "crawler.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger(__name__)


#config

BASE_URL          = "https://www.carzone.ie/used-cars"
SORT_PARAM        = "Content"
OUTPUT_DIR        = OUTPUT_ROOT / "pages"
MAX_PAGES         = int(os.environ.get("MAX_PAGES", 200))
PAGE_LOAD_TIMEOUT = int(os.environ.get("PAGE_LOAD_TIMEOUT", 30))
IMPLICIT_WAIT     = 10
MIN_DELAY         = 2.0
MAX_DELAY         = 5.0
MAX_RETRIES       = 3
RETRY_DELAY       = 8

CHROMEDRIVER_PATH = "/usr/bin/chromedriver"   # installed by Dockerfile


#chromeDriver

def _get_chrome_service() -> Service:
    """Use the system chromedriver installed by the Dockerfile."""
    override = os.environ.get("CHROMEDRIVER_PATH")
    path = override if override else CHROMEDRIVER_PATH
    logger.info(f"ChromeDriver: {path}")
    return Service(path)


#Driver factory

def build_driver(proxy: str | None = None) -> webdriver.Chrome:
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    options.add_argument(
        "user-agent=Mozilla/5.0 (X11; Linux x86_64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )

    if proxy:
        logger.info(f"Proxy: {proxy}")
        options.add_argument(f"--proxy-server={proxy}")
    else:
        logger.info("No proxy configured - connecting directly.")

    driver = webdriver.Chrome(service=_get_chrome_service(), options=options)
    driver.execute_cdp_cmd(
        "Page.addScriptToEvaluateOnNewDocument",
        {"source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"},
    )
    driver.set_page_load_timeout(PAGE_LOAD_TIMEOUT)
    driver.implicitly_wait(IMPLICIT_WAIT)
    return driver


# URL builder

def build_page_url(page_number: int) -> str:
    return f"{BASE_URL}?{urlencode({'page': page_number, 'sort': SORT_PARAM})}"


# page fetcher

def fetch_page(driver: webdriver.Chrome, url: str) -> str | None:
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            logger.info(f"  Fetching (attempt {attempt}): {url}")
            driver.get(url)
            WebDriverWait(driver, PAGE_LOAD_TIMEOUT).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )
            time.sleep(random.uniform(1.5, 3.0))
            html = driver.page_source
            if html and len(html) > 500:
                return html
            logger.warning(f"  Page source too short ({len(html)} chars), retrying...")
        except TimeoutException:
            logger.warning(f"  Timeout on attempt {attempt}")
        except WebDriverException as exc:
            logger.warning(f"  WebDriver error on attempt {attempt}: {exc}")

        if attempt < MAX_RETRIES:
            logger.info(f"  Waiting {RETRY_DELAY}s before retry...")
            time.sleep(RETRY_DELAY)

    logger.error(f"  Failed to fetch {url} after {MAX_RETRIES} attempts.")
    return None


# save HTML

def save_html(html: str, page_number: int) -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    filepath = OUTPUT_DIR / f"page_{page_number:04d}.html"
    filepath.write_text(html, encoding="utf-8")
    return filepath


# ── Main crawler ──────────────────────────────────────────────────────────────

def run_crawler(proxy: str | None, max_pages: int = MAX_PAGES) -> None:
    start_time = datetime.now()
    logger.info("=" * 60)
    logger.info(f"CarZone Crawler starting - {start_time.isoformat()}")
    logger.info(f"Target : {max_pages} pages")
    logger.info(f"Output : {OUTPUT_DIR.resolve()}")
    logger.info("=" * 60)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    driver = build_driver(proxy)
    pages_saved = pages_failed = 0

    try:
        for page_num in range(1, max_pages + 1):
            url = build_page_url(page_num)
            logger.info(f"[{page_num}/{max_pages}] {url}")

            html = fetch_page(driver, url)
            if html:
                filepath = save_html(html, page_num)
                pages_saved += 1
                logger.info(f"  [OK] Saved -> {filepath.name}  ({len(html):,} bytes)")
            else:
                pages_failed += 1
                logger.error(f"  [FAIL] Skipped page {page_num}")

            if page_num < max_pages:
                time.sleep(random.uniform(MIN_DELAY, MAX_DELAY))

    except KeyboardInterrupt:
        logger.info("Interrupted by user.")
    finally:
        driver.quit()

    elapsed = datetime.now() - start_time
    logger.info("=" * 60)
    logger.info(f"Done in {elapsed}")
    logger.info(f"  Saved : {pages_saved}")
    logger.info(f"  Failed: {pages_failed}")
    logger.info(f"  Dir   : {OUTPUT_DIR.resolve()}")
    logger.info("=" * 60)

    if pages_failed:
        raise SystemExit(f"Crawler finished with {pages_failed} failed page(s).")



if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="CarZone listing page crawler")
    parser.add_argument(
        "--proxy",
        default=os.environ.get("PROXY_URL"),
        help="Proxy URL",
    )
    parser.add_argument(
        "--pages",
        type=int,
        default=MAX_PAGES,
        help=f"Pages to crawl (default: {MAX_PAGES})",
    )
    args = parser.parse_args()
    run_crawler(proxy=args.proxy, max_pages=args.pages)