import os
import csv

def generate_queries(
    ideas_path="ideas.csv",
    cities_path=os.path.join("config", "cities.csv"),
    output_path=os.path.join("config", "queries.csv")
):
    try:
        # Читаем идеи (первый столбец)
        with open(ideas_path, 'r', encoding='utf-8') as f:
            reader = csv.reader(f)
            ideas = [row[0].strip() for row in reader if row and row[0].strip()]

        # Читаем города (первый столбец)
        with open(cities_path, 'r', encoding='utf-8') as f:
            reader = csv.reader(f)
            cities = [row[0].strip() for row in reader if row and row[0].strip()]

        # Генерируем новые запросы
        new_queries = [f"{idea} {city}" for idea in ideas for city in cities]

        # Считываем уже существующие запросы, если файл есть
        existing_queries = set()
        if os.path.exists(output_path):
            with open(output_path, 'r', encoding='utf-8') as f:
                reader = csv.reader(f)
                existing_queries = {row[0].strip() for row in reader if row}

        # Отфильтровываем только уникальные
        unique_queries = [q for q in new_queries if q not in existing_queries]

        # Добавляем новые строки
        with open(output_path, 'a', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            for query in unique_queries:
                writer.writerow([query, ""])  # добавляем пустую вторую колонку для галочек

        print(f"✅ Добавлено {len(unique_queries)} новых запросов в {output_path}")
        return True

    except Exception as e:
        print(f"❌ Ошибка генерации запросов: {e}")
        return False
