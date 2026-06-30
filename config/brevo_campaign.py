import csv
import io
import logging
import time
from datetime import datetime, timedelta

import sib_api_v3_sdk
from sib_api_v3_sdk.rest import ApiException

from config.settings import get_brevo_api_key, load_config

logger = logging.getLogger(__name__)

IMPORT_POLL_INTERVAL = 5
IMPORT_POLL_TIMEOUT = 300


def _api_client():
    configuration = sib_api_v3_sdk.Configuration()
    configuration.api_key["api-key"] = get_brevo_api_key()
    return sib_api_v3_sdk.ApiClient(configuration)


def _contacts_api():
    return sib_api_v3_sdk.ContactsApi(_api_client())


def _campaigns_api():
    return sib_api_v3_sdk.EmailCampaignsApi(_api_client())


def _process_api():
    return sib_api_v3_sdk.ProcessApi(_api_client())


def get_or_create_today_list():
    config = load_config()
    brevo_cfg = config.get("brevo", {})
    folder_id = brevo_cfg.get("folder_id", 13)
    today = datetime.now().strftime("Контакты %d.%m.%Y")

    api = _contacts_api()
    try:
        lists = api.get_lists(limit=50, offset=0)
        for lst in lists.lists or []:
            if lst.name == today:
                logger.info("Используем существующий список: %s (id=%s)", today, lst.id)
                return lst.id
    except ApiException as e:
        logger.warning("Не удалось получить списки: %s", e)

    create_list = sib_api_v3_sdk.CreateList(name=today, folder_id=int(folder_id))
    try:
        response = api.create_list(create_list)
        logger.info("Создан список: %s (id=%s)", today, response.id)
        return response.id
    except ApiException as e:
        logger.error("Ошибка создания списка: %s", e)
        raise


def _emails_to_csv_body(emails):
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";")
    writer.writerow(["EMAIL"])
    for email in emails:
        writer.writerow([email])
    return out.getvalue()


def import_contacts_batch(emails, list_id):
    if not emails:
        return None

    request = sib_api_v3_sdk.RequestContactImport(
        file_body=_emails_to_csv_body(emails),
        list_ids=[int(list_id)],
        update_existing_contacts=True,
        empty_contacts_attributes=False,
    )

    api = _contacts_api()
    try:
        response = api.import_contacts(request)
        logger.info("Импорт запущен, process_id=%s", response.process_id)
        return response.process_id
    except ApiException as e:
        logger.error("Ошибка batch import: %s", e)
        raise


def wait_import_complete(process_id, timeout=IMPORT_POLL_TIMEOUT):
    if not process_id:
        return True

    api = _process_api()
    deadline = time.time() + timeout

    while time.time() < deadline:
        try:
            process = api.get_process(process_id)
            status = process.status
            logger.info("Import status: %s", status)
            if status in ("completed", "finished", "success"):
                return True
            if status in ("failed", "error", "completed_with_error"):
                logger.error("Import failed: %s", process)
                return False
        except ApiException as e:
            logger.warning("Poll error: %s", e)
        time.sleep(IMPORT_POLL_INTERVAL)

    logger.error("Import timeout after %ss", timeout)
    return False


def _local_send_time_to_utc(send_time_str):
    """Convert HH:MM local time to UTC ISO string for Brevo scheduled_at."""
    import datetime as dt

    hour, minute = map(int, send_time_str.split(":"))
    local_dt = dt.datetime.now().astimezone().replace(
        hour=hour, minute=minute, second=0, microsecond=0
    )
    if local_dt <= dt.datetime.now().astimezone():
        local_dt += timedelta(days=1)
    utc_dt = local_dt.astimezone(dt.timezone.utc)
    return utc_dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def create_and_schedule_campaign(list_id):
    config = load_config()
    brevo_cfg = config.get("brevo", {})
    template_id = brevo_cfg.get("template_id")
    sender_email = brevo_cfg.get("sender_email", "")
    sender_name = brevo_cfg.get("sender_name", "")
    subject = brevo_cfg.get("campaign_subject", "")
    send_time = brevo_cfg.get("send_time", "10:00")

    if not template_id:
        logger.warning("template_id не задан — кампания не создаётся")
        return None
    if not sender_email or not subject:
        logger.warning("sender_email или campaign_subject не заданы — кампания не создаётся")
        return None

    today = datetime.now().strftime("%d.%m.%Y")
    scheduled_at = _local_send_time_to_utc(send_time)

    campaign = sib_api_v3_sdk.CreateEmailCampaign(
        name=f"Кампания {today}",
        subject=subject,
        sender={"name": sender_name, "email": sender_email},
        template_id=int(template_id),
        recipients={"listIds": [int(list_id)]},
        scheduled_at=scheduled_at,
    )

    api = _campaigns_api()
    try:
        response = api.create_email_campaign(campaign)
        logger.info("Кампания создана id=%s, отправка %s", response.id, scheduled_at)
        return response.id
    except ApiException as e:
        logger.error("Ошибка создания кампании: %s", e)
        raise
