import datetime
import json
import logging
import os
from pathlib import Path

from config.brevo_campaign import (
    create_and_schedule_campaign,
    get_or_create_today_list,
    import_contacts_batch,
    wait_import_complete,
)
from config.generate_queries import generate_queries
from config.scraper import scrape_until_limit
from config.settings import ROOT

LOG_DIR = ROOT / "logs"
ARCHIVE_DIR = ROOT / "config" / "emails_archive"
EMAILS_FILE = ROOT / "config" / "emails.txt"
RUN_LOG = LOG_DIR / "pipeline.jsonl"


def setup_logging():
    LOG_DIR.mkdir(exist_ok=True)
    log_file = LOG_DIR / "pipeline.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )


def archive_emails(emails):
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    today = datetime.date.today().isoformat()
    archive_path = ARCHIVE_DIR / f"{today}.txt"

    with open(archive_path, "w", encoding="utf-8") as f:
        for email in sorted(emails):
            f.write(email + "\n")

    if EMAILS_FILE.exists():
        EMAILS_FILE.write_text("", encoding="utf-8")

    logging.info("Архив: %s (%s email)", archive_path, len(emails))


def write_run_log(stats):
    LOG_DIR.mkdir(exist_ok=True)
    stats["timestamp"] = datetime.datetime.now().isoformat()
    with open(RUN_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(stats, ensure_ascii=False) + "\n")


def run_daily_pipeline(scrape=True, upload=True, campaign=True):
    setup_logging()
    stats = {
        "emails_found": 0,
        "list_id": None,
        "process_id": None,
        "campaign_id": None,
        "import_ok": False,
        "errors": [],
    }

    logging.info("=== Pipeline start ===")

    try:
        generate_queries()
    except Exception as e:
        logging.warning("generate_queries: %s", e)
        stats["errors"].append(f"generate_queries: {e}")

    new_emails = set()
    if scrape:
        try:
            new_emails = scrape_until_limit()
            stats["emails_found"] = len(new_emails)
        except Exception as e:
            logging.error("scrape: %s", e)
            stats["errors"].append(f"scrape: {e}")

    if not new_emails and EMAILS_FILE.exists():
        with open(EMAILS_FILE, "r", encoding="utf-8") as f:
            new_emails = {line.strip() for line in f if line.strip()}

    if not new_emails:
        logging.info("Нет новых адресов — кампанию не создаём")
        write_run_log(stats)
        return stats

    if not upload and not campaign:
        write_run_log(stats)
        return stats

    try:
        list_id = get_or_create_today_list()
        stats["list_id"] = list_id

        if upload:
            process_id = import_contacts_batch(list(new_emails), list_id)
            stats["process_id"] = process_id
            stats["import_ok"] = wait_import_complete(process_id)
        else:
            stats["import_ok"] = True

        if campaign and stats["import_ok"]:
            campaign_id = create_and_schedule_campaign(list_id)
            stats["campaign_id"] = campaign_id

        if stats["import_ok"]:
            archive_emails(new_emails)

    except Exception as e:
        logging.error("Brevo pipeline: %s", e)
        stats["errors"].append(f"brevo: {e}")

    logging.info("=== Pipeline done ===")
    write_run_log(stats)
    return stats


if __name__ == "__main__":
    run_daily_pipeline()
