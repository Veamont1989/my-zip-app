import os
import json
from uuid import uuid4

DATA_DIR = 'data'
ARCHIVE_FILE = os.path.join(DATA_DIR, 'archive_log.json')

archive = []
with open(ARCHIVE_FILE, 'r', encoding='utf-8') as f:
    archive = json.load(f)

# Добавляем line_id к записям без него
for record in archive:
    if 'line_id' not in record or not record['line_id']:
        record['line_id'] = str(uuid4())

with open(ARCHIVE_FILE, 'w', encoding='utf-8') as f:
    json.dump(archive, f, ensure_ascii=False, indent=4)

print("✅ Все записи теперь имеют line_id")