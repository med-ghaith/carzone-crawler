## Project Structure

```
carzone-crawler/
├── Dockerfile           # Builds Chrome + ChromeDriver + Python image
├── docker-compose.yml   # Optional convenience wrapper
├── requirements.txt     # Python dependencies
├── README.md            # This file
└── src/
    └── crawler.py       # Selenium crawler (class-based)
```

---

## Prerequisites

## Run with Docker (recommended)

This is the cleanest approach. Everything (Chrome, ChromeDriver, Python) is bundled inside the image.

### Step 1 — Clone or download the project

```bash
git clone https://github.com/med-ghaith/carzone-crawler.git
cd carzone-crawler
```

### Step 2 — Build the Docker image

```bash
docker build -t carzone-crawler .
```

> The build takes 2–5 minutes the first time as it downloads Chrome and ChromeDriver.

### Step 3 — Create the output folder

```bash
mkdir output
```

### Step 4 — Run the crawler

**Without a proxy:**

```bash
docker run --rm \
  -v "$(pwd)/output:/output" \
  carzone-crawler
```

**With a proxy:**

```bash
docker run --rm \
  -e PROXY_URL="http://user:pass@proxyhost:8080" \
  -v "$(pwd)/output:/output" \
  carzone-crawler
```

**With custom settings:**

```bash
docker run --rm \
  -e PROXY_URL="http://user:pass@proxyhost:8080" \
  -e MAX_PAGES=50 \
  -e DELAY_BETWEEN_REQUESTS=2.0 \
  -v "$(pwd)/output:/output" \
  carzone-crawler
```

### Step 5 — Check your output

HTML files will appear in the `output/` folder on your machine as the crawler runs:

```
output/
├── crawler.log
├── 0001__cars__ab12cd34.html
├── 0002__cars__page-2__ef56gh78.html
├── ...
└── 0200__used-cars__zz99yy88.html
```

---

## Environment Variables

All settings can be overridden at runtime without rebuilding the image.

| Variable                 | Default                  | Description                                                                     |
| ------------------------ | ------------------------ | ------------------------------------------------------------------------------- |
| `PROXY_URL`              | _(empty)_                | Proxy URL — e.g. `http://user:pass@host:port`. Leave empty to connect directly. |
| `OUTPUT_DIR`             | `/output`                | Directory where HTML files are saved. Mount this from your host in Docker.      |
| `MAX_PAGES`              | `200`                    | Number of listing pages to crawl and save.                                      |
| `BASE_URL`               | `https://www.carzone.ie` | Root URL of the site to crawl.                                                  |
| `PAGE_LOAD_TIMEOUT`      | `30`                     | Seconds to wait for a page to load before timing out.                           |
| `IMPLICIT_WAIT`          | `10`                     | Seconds Selenium waits when searching for elements.                             |
| `DELAY_BETWEEN_REQUESTS` | `1.5`                    | Polite pause between requests in seconds. Increase if getting blocked.          |
| `MAX_RETRIES`            | `3`                      | How many times to retry a failed page before skipping it.                       |

---

## Output

Each saved file is named with a zero-padded index, a URL-derived slug, and a short hash for uniqueness:

```
output/
├── crawler.log                          ← full log of the crawl session
├── 0001__cars__ab12cd34.html
├── 0002__cars__page-2__ef56gh78.html
├── 0003__used-cars__toyota__cc44bb22.html
├── ...
└── 0200__cars__page-20__zz99yy88.html
```

---

**Anti-detection measures included:**

- Headless Chrome with `--disable-blink-features=AutomationControlled`
- Realistic Windows user-agent string
- `navigator.webdriver` patched to `undefined` via JavaScript
- Automation extension and switches suppressed

---

## Troubleshooting

| Problem                              | Solution                                                                                       |
| ------------------------------------ | ---------------------------------------------------------------------------------------------- |
| `No such file: chromedriver`         | On Windows/macOS, Selenium Manager auto-downloads it. Ensure you have Chrome installed.        |
| Pages saved but mostly empty         | The site may require cookies/JS interaction. Try increasing `DELAY_BETWEEN_REQUESTS`.          |
| `TimeoutException` on every page     | Increase `PAGE_LOAD_TIMEOUT` (e.g. `-e PAGE_LOAD_TIMEOUT=60`).                                 |
| Fewer than 200 pages saved           | carzone.ie may have fewer listing pages than the target. Check `crawler.log` for details.      |
| Docker build fails on Chrome install | Ensure your machine has internet access and Docker has enough disk space (at least 2 GB free). |
| `UnicodeEncodeError` on Windows      | This is fixed in the current version — all log output uses ASCII-safe characters.              |
