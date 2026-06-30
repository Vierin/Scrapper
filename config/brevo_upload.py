import datetime
import logging

import sib_api_v3_sdk
from sib_api_v3_sdk.rest import ApiException

from config.brevo_campaign import get_or_create_today_list, import_contacts_batch
from config.settings import load_config

logger = logging.getLogger(__name__)


def read_emails(file_path="config/emails.txt"):
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            return list({line.strip() for line in f if line.strip()})
    except FileNotFoundError:
        return []


def create_brevo_list():
    """Backward-compatible wrapper."""
    return get_or_create_today_list()


def upload_emails_to_brevo(list_id=None, emails=None):
    if not list_id:
        logger.error("Нет ID списка — отмена загрузки")
        return 0

    if emails is None:
        emails = read_emails()

    if not emails:
        logger.warning("Нет email для загрузки")
        return 0

    process_id = import_contacts_batch(emails, list_id)
    logger.info("Batch import started, process_id=%s", process_id)
    return len(emails)
