FROM python:3.12-slim

# -----------------------------------------------------------------------------
# 1. System dependencies required by Chrome
# -----------------------------------------------------------------------------
RUN apt-get update && apt-get install -y --no-install-recommends \
    wget \
    curl \
    gnupg \
    ca-certificates \
    unzip \
    fonts-liberation \
    libasound2 \
    libatk-bridge2.0-0 \
    libatk1.0-0 \
    libcups2 \
    libdbus-1-3 \
    libdrm2 \
    libgbm1 \
    libgtk-3-0 \
    libnspr4 \
    libnss3 \
    libx11-xcb1 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    xdg-utils \
    && rm -rf /var/lib/apt/lists/*

# -----------------------------------------------------------------------------
# 2. Install Google Chrome stable
# -----------------------------------------------------------------------------
RUN wget -q -O /tmp/google-chrome.deb \
        https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb \
    && apt-get update \
    && apt-get install -y --no-install-recommends /tmp/google-chrome.deb \
    && rm /tmp/google-chrome.deb \
    && rm -rf /var/lib/apt/lists/*

# -----------------------------------------------------------------------------
# 3. Install ChromeDriver — version matched automatically to installed Chrome
# -----------------------------------------------------------------------------
RUN CHROME_MAJOR=$(google-chrome --version | grep -oP '\d+' | head -1) \
    && echo "Chrome major version: $CHROME_MAJOR" \
    && DRIVER_URL=$(curl -sf \
        "https://googlechromelabs.github.io/chrome-for-testing/known-good-versions-with-downloads.json" \
        | python3 -c "
import sys, json
data = json.load(sys.stdin)
versions = [v for v in data['versions'] if v['version'].startswith('$CHROME_MAJOR.')]
versions.sort(key=lambda v: list(map(int, v['version'].split('.'))))
for dl in versions[-1]['downloads'].get('chromedriver', []):
    if dl['platform'] == 'linux64':
        print(dl['url'])
        break
") \
    && echo "ChromeDriver URL: $DRIVER_URL" \
    && wget -q -O /tmp/chromedriver.zip "$DRIVER_URL" \
    && unzip -q /tmp/chromedriver.zip -d /tmp/chromedriver_extracted \
    && find /tmp/chromedriver_extracted -name "chromedriver" -exec mv {} /usr/bin/chromedriver \; \
    && chmod +x /usr/bin/chromedriver \
    && rm -rf /tmp/chromedriver.zip /tmp/chromedriver_extracted \
    && chromedriver --version

# -----------------------------------------------------------------------------
# 4. Python dependencies
# -----------------------------------------------------------------------------
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# -----------------------------------------------------------------------------
# 5. Application source
# -----------------------------------------------------------------------------
COPY src/ ./src/

# -----------------------------------------------------------------------------
# 6. Output directory — bind-mount from host to retrieve HTML files
#    docker run -v $(pwd)/output:/output ...
# -----------------------------------------------------------------------------
RUN mkdir -p /output

# -----------------------------------------------------------------------------
# 7. Environment variables (all overridable at runtime with -e)
# -----------------------------------------------------------------------------
ENV OUTPUT_DIR="/output" \
    MAX_PAGES="200" \
    PAGE_LOAD_TIMEOUT="30" \
    PROXY_URL=""

# -----------------------------------------------------------------------------
# 8. Non-root user for security
# -----------------------------------------------------------------------------
RUN useradd --create-home crawler \
    && chown -R crawler:crawler /app /output
USER crawler

# -----------------------------------------------------------------------------
# 9. Entrypoint — -u for unbuffered real-time logs
# -----------------------------------------------------------------------------
CMD ["python", "-u", "src/crawler.py"]