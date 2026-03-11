import os
import sys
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

try:
    from selenium.webdriver.chrome.service import Service as ChromeService
    from webdriver_manager.chrome import ChromeDriverManager
    _WDM_AVAILABLE = True
except ImportError:
    _WDM_AVAILABLE = False


# ── Output directory (cross-platform) ─────────────────────────────────────────
# Priority:
#   1. OUTPUT_DIR env var  (absolute path you provide)
#   2. /output             (Docker mounted volume — only if it exists)
#   3. <project_root>/output  (local dev on Windows/macOS/Linux)

def _resolve_output_root() -> Path:
    env = os.environ.get("OUTPUT_DIR")
    if env:
        return Path(env)
    if sys.platform != "win32" and Path("/output").exists():
        return Path("/output")
    # src/crawl.py  ->  project_root = parent of src/
    script_dir = Path(__file__).resolve().parent
    project_root = script_dir.parent if script_dir.name == "src" else script_dir
    return project_root / "output"

OUTPUT_ROOT = _resolve_output_root()
OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)


# ── Logging ───────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(
            stream=open(sys.stdout.fileno(), mode="w", encoding="utf-8", closefd=False)
        ),
        logging.FileHandler(OUTPUT_ROOT / "crawler.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger(__name__)
logger.info(f"Output root: {OUTPUT_ROOT.resolve()}")


# ── Config ────────────────────────────────────────────────────────────────────

BASE_URL          = "https://www.carzone.ie/used-cars"
SORT_PARAM        = "Content"
OUTPUT_DIR        = OUTPUT_ROOT / "pages"
MAX_PAGES         = 200
PAGE_LOAD_TIMEOUT = 30
IMPLICIT_WAIT     = 10
MIN_DELAY         = 2.0
MAX_DELAY         = 5.0
MAX_RETRIES       = 3
RETRY_DELAY       = 8


# ── ChromeDriver resolver ─────────────────────────────────────────────────────

def _get_chrome_service() -> Service:
    explicit = os.environ.get("CHROMEDRIVER_PATH")
    if explicit:
        logger.info(f"ChromeDriver: CHROMEDRIVER_PATH={explicit}")
        return Service(explicit)

    linux_path = "/usr/bin/chromedriver"
    if sys.platform != "win32" and os.path.isfile(linux_path):
        logger.info(f"ChromeDriver: {linux_path}")
        return Service(linux_path)

    if _WDM_AVAILABLE:
        logger.info("ChromeDriver: webdriver-manager (auto-download)")
        return ChromeService(ChromeDriverManager().install())

    logger.info("ChromeDriver: Selenium Manager (built-in)")
    return Service()


# ── Driver factory ────────────────────────────────────────────────────────────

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
        logger.info(f"Using proxy: {proxy}")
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


# ── URL builder ───────────────────────────────────────────────────────────────

def build_page_url(page_number: int) -> str:
    return f"{BASE_URL}?{urlencode({'page': page_number, 'sort': SORT_PARAM})}"


# ── Page fetcher ──────────────────────────────────────────────────────────────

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


# ── Save HTML ─────────────────────────────────────────────────────────────────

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


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="CarZone listing page crawler")
    parser.add_argument(
        "--proxy",
        default=os.environ.get("PROXY_URL"),
    )
    parser.add_argument(
        "--pages",
        type=int,
        default=int(os.environ.get("MAX_PAGES", MAX_PAGES)),
        help=f"Pages to crawl (default: {MAX_PAGES})",
    )
    args = parser.parse_args()
    run_crawler(proxy=args.proxy, max_pages=args.pages)