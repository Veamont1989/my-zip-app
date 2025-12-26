import os
import json
import pandas as pd
from datetime import datetime

# Настройки
EXCEL_FILE = 'Архив_операций_импорт.xlsx'  # ← ваш файл
DATA_DIR = 'data'
ARCHIVE_FILE = os.path.join(DATA_DIR, 'archive_log.json')
STOCK_FILE = os.path.join(DATA_DIR, 'stock_qty.json')

os.makedirs(DATA_DIR, exist_ok=True)

def parse_datetime(dt_str):
    """Пробуем разные форматы даты"""
    if pd.isna(dt_str):
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        return pd.to_datetime(dt_str).strftime("%Y-%m-%d %H:%M:%S")
    except:
        return str(dt_str)

def main():
    if not os.path.exists(EXCEL_FILE):
        print(f"❌ Файл '{EXCEL_FILE}' не найден!")
        print("Поместите файл рядом с этим скриптом.")
        return

    try:
        # Читаем Excel (все колонки)
        df = pd.read_excel(EXCEL_FILE, header=None)
        expected_cols = 11
        if len(df.columns) < expected_cols:
            raise ValueError(f"Ожидается минимум {expected_cols} столбцов, найдено: {len(df.columns)}")

        # Присваиваем имена
        df.columns = [
            'timestamp', 'action', 'article', 'quantity',
            'from_location', 'to_location', 'comment',
            'request_number', 'condition',
            'name', 'equipment'
        ]

        archive = []
        for _, row in df.iterrows():
            action = str(row['action']).strip().lower()
            if action not in ['приход', 'перемещение']:
                continue

            archive.append({
                "timestamp": parse_datetime(row['timestamp']),
                "action": action,
                "article": str(row['article']).strip(),
                "quantity": int(row['quantity']),
                "from_location": str(row['from_location']).strip(),
                "to_location": str(row['to_location']).strip(),
                "comment": str(row['comment']).strip(),
                "request_number": str(row['request_number']).strip(),
                "is_used": str(row['condition']).strip().lower() == 'б/у'
            })

        # Сохраняем архив
        with open(ARCHIVE_FILE, 'w', encoding='utf-8') as f:
            json.dump(archive, f, ensure_ascii=False, indent=4)

        # Пересчитываем остатки
        qty_data = {}
        for rec in archive:
            art = rec['article']
            if art not in qty_data:
                qty_data[art] = {
                    "incoming_new": 0, "incoming_used": 0,
                    "consumption_new": 0, "consumption_used": 0,
                    "stock_new": 0, "stock_used": 0
                }

            if rec['action'] == 'приход':
                if rec['is_used']:
                    qty_data[art]['incoming_used'] += rec['quantity']
                    qty_data[art]['stock_used'] += rec['quantity']
                else:
                    qty_data[art]['incoming_new'] += rec['quantity']
                    qty_data[art]['stock_new'] += rec['quantity']
            elif rec['action'] == 'перемещение':
                if rec['is_used']:
                    qty_data[art]['consumption_used'] += rec['quantity']
                    qty_data[art]['stock_used'] -= rec['quantity']
                else:
                    qty_data[art]['consumption_new'] += rec['quantity']
                    qty_data[art]['stock_new'] -= rec['quantity']

        with open(STOCK_FILE, 'w', encoding='utf-8') as f:
            json.dump(qty_data, f, ensure_ascii=False, indent=4)

        print(f"✅ Импортировано {len(archive)} операций")
        print(f"✅ Архив сохранён в: {ARCHIVE_FILE}")
        print(f"✅ Остатки пересчитаны в: {STOCK_FILE}")

    except Exception as e:
        print(f"❌ Ошибка: {e}")

if __name__ == '__main__':
    main()