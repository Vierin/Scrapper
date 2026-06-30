"""
Legacy tkinter GUI. Prefer: streamlit run app.py
"""
import tkinter as tk
from tkinter import messagebox
import threading

from config.scraper import scrape_until_limit, stop_event
from config.generate_queries import generate_queries
from config.brevo_upload import upload_emails_to_brevo, create_brevo_list
from pipeline import run_daily_pipeline


def generate_queries_handler():
    success = generate_queries()
    if success:
        messagebox.showinfo("Готово", "Запросы успешно сгенерированы и сохранены.")
    else:
        messagebox.showerror("Ошибка", "Не удалось сгенерировать запросы.")


def run_scraper():
    status_label.config(text="Сбор данных...")
    try:
        scrape_until_limit()
        status_label.config(text="Готово!")
    except Exception as e:
        status_label.config(text="Ошибка!")
        messagebox.showerror("Ошибка", f"Произошла ошибка: {e}")


def run_full_pipeline():
    status_label.config(text="Полный пайплайн...")
    try:
        run_daily_pipeline()
        status_label.config(text="Готово!")
    except Exception as e:
        status_label.config(text="Ошибка!")
        messagebox.showerror("Ошибка", f"Произошла ошибка: {e}")


def start_scraping():
    threading.Thread(target=run_scraper, daemon=True).start()


def start_pipeline():
    threading.Thread(target=run_full_pipeline, daemon=True).start()


def stop_scraper():
    stop_event.set()
    status_label.config(text="Остановка...")
    messagebox.showinfo("Стоп", "Сигнал остановки отправлен.")


def upload_to_brevo():
    status_label.config(text="Загрузка в Brevo...")
    try:
        list_id = create_brevo_list()
        if list_id:
            upload_emails_to_brevo(list_id=list_id)
            status_label.config(text="Готово!")
            messagebox.showinfo("Успешно", f"Мейлы добавлены в список с ID {list_id}")
        else:
            status_label.config(text="Ошибка создания списка!")
    except Exception as e:
        status_label.config(text="Ошибка!")
        messagebox.showerror("Ошибка", f"Произошла ошибка: {e}")


root = tk.Tk()
root.title("Email Scraper + Brevo (legacy)")

tk.Label(root, text="Рекомендуется: streamlit run app.py", font=("Arial", 9)).pack(pady=5)

search_button = tk.Button(root, text="Поиск мейлов", font=("Arial", 14), command=start_scraping)
search_button.pack(pady=10)

pipeline_button = tk.Button(root, text="Полный пайплайн", font=("Arial", 12), command=start_pipeline)
pipeline_button.pack(pady=5)

generate_button = tk.Button(root, text="Сгенерировать запросы", command=generate_queries_handler, width=25)
generate_button.pack(pady=5)

brevo_button = tk.Button(root, text="Загрузить в Brevo", font=("Arial", 14), command=upload_to_brevo)
brevo_button.pack(pady=10)

stop_button = tk.Button(root, text="Стоп", font=("Arial", 14), command=stop_scraper)
stop_button.pack(pady=10)

status_label = tk.Label(root, text="Ожидание...", font=("Arial", 12))
status_label.pack(pady=15)

root.geometry("320x320")
root.mainloop()
