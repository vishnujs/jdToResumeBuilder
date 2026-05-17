import logging
import re
from datetime import datetime
from typing import Optional
from urllib.parse import urlparse
from playwright.async_api import async_playwright, Playwright, Browser
from bs4 import BeautifulSoup
from app.models import JobPosting

logger = logging.getLogger(__name__)

SITE_PATTERNS = {
    "linkedin": r"linkedin\.com/jobs/view",
    "indeed": r"indeed\.com/viewjob|indeed\.com/q",
    "greenhouse": r"boards\.greenhouse\.io",
    "lever": r"jobs\.lever\.co",
    "workday": r"myworkdayjobs\.com",
}

# Module-level shared browser (initialized via init_browser / close_browser)
_playwright_instance: Optional[Playwright] = None
_browser: Optional[Browser] = None


async def init_browser():
    global _playwright_instance, _browser
    _playwright_instance = await async_playwright().start()
    _browser = await _playwright_instance.chromium.launch(headless=True)
    logger.info("Playwright browser pool initialized")


async def close_browser():
    global _playwright_instance, _browser
    if _browser:
        await _browser.close()
    if _playwright_instance:
        await _playwright_instance.stop()
    _browser = None
    _playwright_instance = None
    logger.info("Playwright browser pool closed")


def detect_site_type(url: str) -> str:
    url_lower = url.lower()
    for site, pattern in SITE_PATTERNS.items():
        if re.search(pattern, url_lower):
            return site
    return "generic"


async def fetch_html_with_playwright(url: str, timeout: int = 15000) -> str:
    browser = _browser
    if browser is not None:
        # Reuse shared browser — only create a new context+page per request
        context = await browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1280, "height": 800},
        )
        page = await context.new_page()
        try:
            await page.goto(url, wait_until="networkidle", timeout=timeout)
            await page.wait_for_timeout(2000)
            html = await page.content()
        finally:
            await context.close()
        return html

    # Fallback: spin up a temporary browser (e.g., during tests or cold start)
    logger.warning("Browser pool not initialized — using temporary browser for %s", url)
    async with async_playwright() as p:
        tmp_browser = await p.chromium.launch(headless=True)
        context = await tmp_browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1280, "height": 800},
        )
        page = await context.new_page()
        try:
            await page.goto(url, wait_until="networkidle", timeout=timeout)
            await page.wait_for_timeout(2000)
            html = await page.content()
        finally:
            await tmp_browser.close()
    return html


def extract_generic(soup: BeautifulSoup, url: str) -> dict:
    data = {
        "job_title": None,
        "company_name": None,
        "job_id": None,
        "posted_date": None,
        "location": None,
        "description": None,
    }

    for sel in ["h1", "h2", ".job-title", "[data-testid='job-title']", ".posting-header h2"]:
        el = soup.select_one(sel)
        if el and len(el.get_text(strip=True)) < 200:
            data["job_title"] = el.get_text(strip=True)
            break

    for sel in [".company-name", "[data-testid='company-name']", ".employer-name", ".org-name", "a[href*='company']"]:
        el = soup.select_one(sel)
        if el:
            txt = el.get_text(strip=True)
            if txt and len(txt) < 200:
                data["company_name"] = txt
                break

    for sel in [".location", "[data-testid='job-location']", ".job-location", ".posting-category"]:
        el = soup.select_one(sel)
        if el:
            txt = el.get_text(strip=True)
            if txt and len(txt) < 200:
                data["location"] = txt
                break

    candidates = []
    for sel in ["[data-testid='job-description']", ".job-description", "#job-description", ".description", ".posting"]:
        el = soup.select_one(sel)
        if el:
            candidates.append(el)
    if not candidates:
        for tag in soup.find_all(["div", "article", "section"]):
            text = tag.get_text(separator="\n", strip=True)
            if len(text) > 500:
                candidates.append(tag)
        candidates.sort(key=lambda t: len(t.get_text()), reverse=True)

    if candidates:
        desc = candidates[0].get_text(separator="\n", strip=True)
        data["description"] = desc[:8000]

    job_id_match = re.search(r"(?:job|jid|jobId)[/=_-]?([a-zA-Z0-9-]{3,50})", url)
    if job_id_match:
        data["job_id"] = job_id_match.group(1)

    date_match = re.search(r"(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})", soup.get_text())
    if date_match:
        data["posted_date"] = date_match.group(1)

    return data


def extract_linkedin(soup: BeautifulSoup, url: str) -> dict:
    data = extract_generic(soup, url)
    title_el = soup.select_one("h1")
    if title_el:
        data["job_title"] = title_el.get_text(strip=True)
    company_el = soup.select_one("a[href*='/company/']")
    if company_el:
        data["company_name"] = company_el.get_text(strip=True)
    loc_el = soup.select_one(".top-card-layout__metadata-item")
    if loc_el:
        data["location"] = loc_el.get_text(strip=True)
    desc_el = soup.select_one(".show-more-less-html__markup")
    if desc_el:
        data["description"] = desc_el.get_text(separator="\n", strip=True)[:8000]
    return data


def extract_indeed(soup: BeautifulSoup, url: str) -> dict:
    data = extract_generic(soup, url)
    title_el = soup.select_one("h1[data-testid='jobsearch-JobInfoHeader-title']")
    if title_el:
        data["job_title"] = title_el.get_text(strip=True)
    company_el = soup.select_one("[data-testid='company-name'], .jobsearch-InlineCompanyRating div:first-child")
    if company_el:
        data["company_name"] = company_el.get_text(strip=True)
    desc_el = soup.select_one("#jobDescriptionText")
    if desc_el:
        data["description"] = desc_el.get_text(separator="\n", strip=True)[:8000]
    return data


def extract_greenhouse(soup: BeautifulSoup, url: str) -> dict:
    data = extract_generic(soup, url)
    title_el = soup.select_one(".app-title")
    if title_el:
        data["job_title"] = title_el.get_text(strip=True)
    company_el = soup.select_one(".company-name")
    if company_el:
        data["company_name"] = company_el.get_text(strip=True)
    loc_el = soup.select_one(".location")
    if loc_el:
        data["location"] = loc_el.get_text(strip=True)
    desc_el = soup.select_one("#content")
    if desc_el:
        data["description"] = desc_el.get_text(separator="\n", strip=True)[:8000]
    return data


def extract_lever(soup: BeautifulSoup, url: str) -> dict:
    data = extract_generic(soup, url)
    title_el = soup.select_one(".posting-headline h2")
    if title_el:
        data["job_title"] = title_el.get_text(strip=True)
    company_match = re.search(r"at\s+(.+?)\s*[\|\-–]", soup.title.string if soup.title else "")
    if company_match:
        data["company_name"] = company_match.group(1).strip()
    desc_el = soup.select_one(".section.page-centered")
    if desc_el:
        data["description"] = desc_el.get_text(separator="\n", strip=True)[:8000]
    return data


def extract_workday(soup: BeautifulSoup, url: str) -> dict:
    data = extract_generic(soup, url)
    title_el = soup.select_one("[data-automation-id='jobPostingHeader']")
    if title_el:
        data["job_title"] = title_el.get_text(strip=True)
    desc_el = soup.select_one("[data-automation-id='jobPostingDescription']")
    if desc_el:
        data["description"] = desc_el.get_text(separator="\n", strip=True)[:8000]
    return data


async def fetch_job_from_url(url: str) -> JobPosting:
    site_type = detect_site_type(url)
    logger.info("Scraping %s (detected: %s)", url, site_type)
    raw_html = await fetch_html_with_playwright(url)
    soup = BeautifulSoup(raw_html, "lxml")

    extractors = {
        "linkedin": extract_linkedin,
        "indeed": extract_indeed,
        "greenhouse": extract_greenhouse,
        "lever": extract_lever,
        "workday": extract_workday,
        "generic": extract_generic,
    }

    extractor = extractors.get(site_type, extract_generic)
    data = extractor(soup, url)

    if not data.get("job_title"):
        if soup.title:
            data["job_title"] = soup.title.string.strip()[:200]
        else:
            data["job_title"] = "Unknown Title"
    if not data.get("company_name"):
        domain = urlparse(url).netloc.replace("www.", "").split(".")[0]
        data["company_name"] = domain.capitalize()
    if not data.get("description"):
        body = soup.find("body")
        data["description"] = body.get_text(separator="\n", strip=True)[:8000] if body else ""

    logger.info("Extracted job: %s @ %s", data.get("job_title"), data.get("company_name"))
    return JobPosting(
        source_url=url,
        site_type=site_type,
        job_title=data["job_title"],
        company_name=data["company_name"],
        job_id=data.get("job_id"),
        posted_date=data.get("posted_date"),
        location=data.get("location"),
        description=data["description"],
        raw_html=raw_html,
    )
