import json
import threading
from pathlib import Path

import pandas as pd
import streamlit as st

from config.generate_queries import generate_queries
from config.scraper import (
    QUERIES_FILE,
    read_queries_with_status,
    scrape_until_limit,
    stop_event,
)
from config.settings import ROOT, load_config, save_config
from pipeline import run_daily_pipeline

st.set_page_config(page_title="Email Scraper + Brevo", layout="wide")

RUN_LOG = ROOT / "logs" / "pipeline.jsonl"
PIPELINE_LOG = ROOT / "logs" / "pipeline.log"
ARCHIVE_DIR = ROOT / "config" / "emails_archive"
HISTORY_FILE = ROOT / "config" / "history.txt"
NOT_FOUND_FILE = ROOT / "config" / "not_found.csv"
EMAILS_FILE = ROOT / "config" / "emails.txt"


def _count_lines(path):
    if not path.exists():
        return 0
    return sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())


def _last_run_stats():
    if not RUN_LOG.exists():
        return {}
    lines = RUN_LOG.read_text(encoding="utf-8").strip().splitlines()
    if not lines:
        return {}
    try:
        return json.loads(lines[-1])
    except json.JSONDecodeError:
        return {}


def _archive_stats():
    if not ARCHIVE_DIR.exists():
        return pd.DataFrame(columns=["date", "count"])
    rows = []
    for f in sorted(ARCHIVE_DIR.glob("*.txt")):
        rows.append({"date": f.stem, "count": _count_lines(f)})
    return pd.DataFrame(rows)


if "running" not in st.session_state:
    st.session_state.running = False
if "last_result" not in st.session_state:
    st.session_state.last_result = None


def _run_in_thread(fn, *args, **kwargs):
    def wrapper():
        stop_event.clear()
        st.session_state.running = True
        try:
            st.session_state.last_result = fn(*args, **kwargs)
        except Exception as e:
            st.session_state.last_result = {"error": str(e)}
        finally:
            st.session_state.running = False

    threading.Thread(target=wrapper, daemon=True).start()


st.title("Email Scraper + Brevo")

tab_dash, tab_run, tab_queries, tab_history, tab_notfound, tab_settings, tab_log = st.tabs(
    ["Dashboard", "Запуск", "Запросы", "История", "Not found", "Настройки", "Лог"]
)

with tab_dash:
    last = _last_run_stats()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Всего в history", _count_lines(HISTORY_FILE))
    c2.metric("В emails.txt", _count_lines(EMAILS_FILE))
    c3.metric("Последний прогон", last.get("emails_found", "—"))
    c4.metric("Кампания ID", last.get("campaign_id") or "—")

    if last:
        st.json(last)

    if st.session_state.running:
        st.warning("Пайплайн выполняется...")

with tab_run:
    st.subheader("Ручной запуск")

    col1, col2, col3 = st.columns(3)

    if col1.button("Полный пайплайн", disabled=st.session_state.running, use_container_width=True):
        _run_in_thread(run_daily_pipeline)

    if col2.button("Только скрап", disabled=st.session_state.running, use_container_width=True):
        _run_in_thread(lambda: run_daily_pipeline(scrape=True, upload=False, campaign=False))

    if col3.button("Только Brevo", disabled=st.session_state.running, use_container_width=True):
        _run_in_thread(lambda: run_daily_pipeline(scrape=False, upload=True, campaign=True))

    if st.button("Стоп", type="secondary"):
        stop_event.set()
        st.info("Сигнал остановки отправлен")

    if st.session_state.last_result:
        st.subheader("Результат")
        st.json(st.session_state.last_result)

with tab_queries:
    if st.button("Сгенерировать запросы"):
        if generate_queries():
            st.success("Запросы обновлены")
        else:
            st.error("Ошибка генерации")

    if Path(QUERIES_FILE).exists():
        queries = read_queries_with_status(QUERIES_FILE)
        df = pd.DataFrame(queries, columns=["query", "status"])
        status_filter = st.selectbox("Фильтр", ["Все", "pending", "done"])
        if status_filter == "pending":
            df = df[df["status"] != "done"]
        elif status_filter == "done":
            df = df[df["status"] == "done"]
        st.dataframe(df, use_container_width=True, height=400)
        st.caption(f"Всего: {len(queries)}, done: {sum(1 for q in queries if q[1] == 'done')}")

with tab_history:
    df = _archive_stats()
    if not df.empty:
        st.line_chart(df.set_index("date")["count"])
        st.dataframe(df, use_container_width=True)
    else:
        st.info("Архив пуст — прогони пайплайн")

with tab_notfound:
    if NOT_FOUND_FILE.exists():
        df = pd.read_csv(NOT_FOUND_FILE, header=None, names=["url"])
        st.dataframe(df, use_container_width=True, height=400)
        st.caption(f"URL без email: {len(df)}")
    else:
        st.info("not_found.csv пуст")

with tab_settings:
    config = load_config()
    st.caption("API-ключ только в .env (BREVO_API_KEY)")

    emails_per_day = st.number_input("emails_per_day", value=int(config.get("emails_per_day", 300)))
    scraper = config.get("scraper", {})
    delay = st.number_input("delay_seconds", value=int(scraper.get("delay_seconds", 2)))
    num_results = st.number_input("num_results", value=int(scraper.get("num_results", 50)))
    retry_days = st.number_input("retry_not_found_days", value=int(scraper.get("retry_not_found_days", 7)))

    brevo = config.get("brevo", {})
    folder_id = st.number_input("brevo.folder_id", value=int(brevo.get("folder_id", 13)))
    template_id = st.number_input("brevo.template_id", value=int(brevo.get("template_id", 0)))
    sender_email = st.text_input("brevo.sender_email", value=brevo.get("sender_email", ""))
    sender_name = st.text_input("brevo.sender_name", value=brevo.get("sender_name", ""))
    campaign_subject = st.text_input("brevo.campaign_subject", value=brevo.get("campaign_subject", ""))
    send_time = st.text_input("brevo.send_time (HH:MM)", value=brevo.get("send_time", "10:00"))

    if st.button("Сохранить настройки"):
        config["emails_per_day"] = emails_per_day
        config["scraper"] = {
            "delay_seconds": delay,
            "num_results": num_results,
            "retry_not_found_days": retry_days,
        }
        config["brevo"] = {
            "folder_id": folder_id,
            "template_id": template_id,
            "sender_email": sender_email,
            "sender_name": sender_name,
            "campaign_subject": campaign_subject,
            "send_time": send_time,
        }
        save_config(config)
        st.success("Сохранено в config.yaml")

with tab_log:
    if PIPELINE_LOG.exists():
        lines = PIPELINE_LOG.read_text(encoding="utf-8").splitlines()
        st.code("\n".join(lines[-100:]), language="log")
    else:
        st.info("Лог пока пуст")

    st.subheader("Task Scheduler")
    st.code(
        f'powershell -ExecutionPolicy Bypass -File "{ROOT / "scripts" / "setup_scheduler.ps1"}"',
        language="powershell",
    )
