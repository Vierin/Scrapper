import csv
import logging
import os
import re
import threading
import time
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from googlesearch import search

from config.settings import load_config

logger = logging.getLogger(__name__)

stop_event = threading.Event()

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
]

EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
CONTACT_LINK_RE = re.compile(
    r"kontakt|contact|impressum|o[\s-]?nas|about|kontakty|napisz",
    re.IGNORECASE,
)
JUNK_PATTERNS = re.compile(
    r"noreply|no-reply|donotreply|example\.com|sentry|wixpress|\.png|\.jpg|\.jpeg|\.gif|\.svg|wordpress|sentry\.io",
    re.IGNORECASE,
)

QUERIES_FILE = "config/queries.csv"
EMAILS_FILE = "config/emails.txt"
HISTORY_FILE = "config/history.txt"
NOT_FOUND_FILE = "config/not_found.csv"


def _session():
    s = requests.Session()
    s.headers.update({"User-Agent": USER_AGENTS[int(time.time()) % len(USER_AGENTS)]})
    return s


def _is_valid_email(email):
    email = email.strip().lower()
    if not email or re.search(r"\d", email):
        return False
    if JUNK_PATTERNS.search(email):
        return False
    if len(email) > 254:
        return False
    return True


def _extract_emails_from_soup(soup, priority_set=None):
    found = set()
    priority = priority_set if priority_set is not None else set()

    for link in soup.select("a[href^=mailto]"):
        email = link.get("href", "").replace("mailto:", "").split("?")[0].strip().lower()
        if _is_valid_email(email):
            found.add(email)
            priority.add(email)

    contact_blocks = soup.find_all(
        ["footer", "address"],
        attrs={"class": re.compile(r"contact|footer|kontakt", re.I)},
    )
    for block in contact_blocks:
        for email in EMAIL_RE.findall(block.get_text(separator=" ", strip=True)):
            email = email.lower()
            if _is_valid_email(email):
                found.add(email)
                priority.add(email)

    for block in soup.find_all(["p", "span", "div", "li", "td"]):
        for email in EMAIL_RE.findall(block.get_text(separator=" ", strip=True)):
            email = email.lower()
            if _is_valid_email(email):
                found.add(email)

    for email in EMAIL_RE.findall(soup.get_text()):
        email = email.lower()
        if _is_valid_email(email):
            found.add(email)

    return found, priority


def _resolve_url(base_url, href):
    if not href or href.startswith("mailto:") or href.startswith("#"):
        return None
    return urljoin(base_url, href)


def _find_contact_links(soup, page_url):
    links = []
    seen = set()
    for a in soup.find_all("a", href=True):
        href = a.get("href", "")
        text = a.get_text(strip=True)
        if CONTACT_LINK_RE.search(href) or CONTACT_LINK_RE.search(text):
            full = _resolve_url(page_url, href)
            if full and full not in seen:
                seen.add(full)
                links.append(full)
    return links[:5]


def _pick_best_email(emails, priority):
    if not emails:
        return set()
    if priority:
        return {sorted(priority)[0]}
    return {sorted(emails)[0]}


def find_emails(page_url, session=None):
    session = session or _session()
    try:
        response = session.get(page_url, timeout=10)
        if response.status_code != 200:
            return set(), False

        soup = BeautifulSoup(response.text, "html.parser")
        all_emails, priority = _extract_emails_from_soup(soup)

        if all_emails:
            return _pick_best_email(all_emails, priority), True

        for contact_url in _find_contact_links(soup, page_url):
            try:
                sub = session.get(contact_url, timeout=10)
                if sub.status_code != 200:
                    continue
                sub_soup = BeautifulSoup(sub.text, "html.parser")
                sub_emails, sub_priority = _extract_emails_from_soup(sub_soup)
                if sub_emails:
                    return _pick_best_email(sub_emails, sub_priority), True
            except requests.exceptions.RequestException:
                continue

    except requests.exceptions.RequestException as e:
        logger.warning("Ошибка запроса %s: %s", page_url, e)
    except Exception as e:
        logger.warning("Ошибка на %s: %s", page_url, e)

    return set(), False


def read_history_emails(file_path=HISTORY_FILE):
    try:
        with open(file_path, "r", encoding="utf-8") as file:
            return {line.strip().lower() for line in file if line.strip()}
    except FileNotFoundError:
        return set()


def save_emails_to_history(emails, history_file=HISTORY_FILE):
    with open(history_file, "a", encoding="utf-8") as file:
        for email in emails:
            file.write(email + "\n")


def save_not_found_urls(url, file_path=NOT_FOUND_FILE):
    with open(file_path, "a", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow([url])


def read_queries_with_status(file_path=QUERIES_FILE):
    queries = []
    with open(file_path, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        for row in reader:
            if row and row[0].strip():
                query = row[0].strip()
                status = row[1].strip() if len(row) > 1 else ""
                queries.append([query, status])
    return queries


def write_queries_with_status(file_path, queries):
    with open(file_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerows(queries)


def _google_search_with_backoff(query, num_results, max_retries=3):
    for attempt in range(max_retries):
        try:
            return list(search(query, num_results=num_results))
        except Exception as e:
            wait = 2 ** (attempt + 1)
            logger.warning("Google search error (attempt %s): %s, wait %ss", attempt + 1, e, wait)
            if attempt == max_retries - 1:
                raise
            time.sleep(wait)
    return []


def retry_not_found_urls(existing_emails, emails_per_day, delay, session):
    """Second pass over not_found.csv URLs."""
    if not os.path.exists(NOT_FOUND_FILE):
        return set(), 0

    new_emails = set()
    found_count = 0

    with open(NOT_FOUND_FILE, "r", encoding="utf-8") as f:
        urls = [row[0].strip() for row in csv.reader(f) if row and row[0].strip()]

    for url in urls:
        if stop_event.is_set() or found_count >= emails_per_day:
            break

        emails, found = find_emails(url, session)
        if found:
            fresh = {e for e in emails if e not in existing_emails}
            if fresh:
                new_emails.update(fresh)
                existing_emails.update(fresh)
                found_count += len(fresh)
                logger.info("Retry found: %s from %s", fresh, url)

        time.sleep(delay)

    return new_emails, found_count


def scrape_until_limit(stop=None):
    """Scrape emails up to daily limit. Returns set of new emails."""
    global stop_event
    if stop is not None:
        stop_event = stop
    else:
        stop_event.clear()

    config = load_config()
    emails_per_day = config.get("emails_per_day", 300)
    scraper_cfg = config.get("scraper", {})
    delay = scraper_cfg.get("delay_seconds", 2)
    num_results = scraper_cfg.get("num_results", 50)

    if not os.path.exists(QUERIES_FILE):
        logger.error("Файл запросов не найден: %s", QUERIES_FILE)
        return set()

    queries = read_queries_with_status(QUERIES_FILE)
    emails_found_today = 0
    all_new_emails = set()
    existing_emails = read_history_emails()
    session = _session()
    limit_reached = False

    for i, (query, status) in enumerate(queries):
        if stop_event.is_set():
            logger.info("Остановка по запросу пользователя")
            break

        if status == "done":
            continue

        if emails_found_today >= emails_per_day:
            logger.info("Достигнут дневной лимит (%s)", emails_per_day)
            limit_reached = True
            break

        logger.info("Запрос %s/%s: %s", i + 1, len(queries), query)
        query_completed = True

        try:
            urls = _google_search_with_backoff(query, num_results)
            for url in urls:
                if stop_event.is_set() or emails_found_today >= emails_per_day:
                    if emails_found_today >= emails_per_day:
                        limit_reached = True
                        query_completed = False
                    break

                logger.info("  Проверка: %s", url)
                emails, found = find_emails(url, session)

                if found:
                    new_emails = {e for e in emails if e not in existing_emails}
                    if new_emails:
                        logger.info("  Найдены: %s", ", ".join(new_emails))
                        all_new_emails.update(new_emails)
                        existing_emails.update(new_emails)
                        emails_found_today += len(new_emails)
                    else:
                        logger.info("  Уже в истории")
                else:
                    logger.info("  Email не найден")
                    save_not_found_urls(url)

                time.sleep(delay)

            if query_completed:
                queries[i][1] = "done"
                write_queries_with_status(QUERIES_FILE, queries)

        except Exception as e:
            logger.error("Ошибка запроса '%s': %s", query, e)
            continue

    if not limit_reached and emails_found_today < emails_per_day:
        retry_days = scraper_cfg.get("retry_not_found_days", 7)
        if retry_days > 0:
            retry_emails, retry_count = retry_not_found_urls(
                existing_emails,
                emails_per_day - emails_found_today,
                delay,
                session,
            )
            all_new_emails.update(retry_emails)
            emails_found_today += retry_count

    if all_new_emails:
        with open(EMAILS_FILE, "a", encoding="utf-8") as file:
            for email in sorted(all_new_emails):
                file.write(email + "\n")
        save_emails_to_history(all_new_emails)

    logger.info("Скрап завершён: %s новых email", len(all_new_emails))
    return all_new_emails


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    scrape_until_limit()


if __name__ == "__main__":
    main()
