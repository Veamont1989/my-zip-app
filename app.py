import os
import json
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, jsonify, send_file, session
import uuid

app = Flask(__name__)
app.secret_key = 'zip_secret_key_2025'

DATA_DIR = 'data'
STOCK_QTY_FILE = os.path.join(DATA_DIR, 'stock_qty.json')
EQUIPMENT_REF_FILE = os.path.join(DATA_DIR, 'equipment_ref.json')
RESTAURANTS_REF_FILE = os.path.join(DATA_DIR, 'restaurants_ref.json')
ARCHIVE_FILE = os.path.join(DATA_DIR, 'archive_log.json')

os.makedirs(DATA_DIR, exist_ok=True)

def load_json_file(filepath, default=None):
    if os.path.exists(filepath):
        with open(filepath, 'r', encoding='utf-8') as f:
            return json.load(f)
    return default if default is not None else {}

def save_json_file(filepath, data):
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

def get_equipment_by_article(article):
    equipment_list = load_json_file(EQUIPMENT_REF_FILE, [])
    for item in equipment_list:
        if item['article'] == article:
            return item
    return None

@app.route('/')
def index():
    equipment_list = load_json_file(EQUIPMENT_REF_FILE, [])
    qty_data = load_json_file(STOCK_QTY_FILE, {})
    
    search_query = request.args.get('q', '').strip().lower()
    equipment_filter = request.args.get('equipment', '').strip()

    all_records = []
    for item in equipment_list:
        article = item['article']
        qty = qty_data.get(article, {})
        stock_new = qty.get('stock_new', 0)
        stock_used = qty.get('stock_used', 0)
        all_records.append({
            "equipment": item['equipment'],
            "article": article,
            "name": item['name'],
            "incoming_new": qty.get('incoming_new', 0),
            "incoming_used": qty.get('incoming_used', 0),
            "consumption_new": qty.get('consumption_new', 0),
            "consumption_used": qty.get('consumption_used', 0),
            "stock_new": stock_new,
            "stock_used": stock_used,
            "stock_total": stock_new + stock_used
        })

    if equipment_filter:
        all_records = [r for r in all_records if r['equipment'] == equipment_filter]

    if search_query:
        filtered = []
        for r in all_records:
            if (search_query in str(r['article']).lower() or 
                search_query in str(r['name']).lower()):
                filtered.append(r)
        records = filtered
    else:
        records = all_records

    all_equipment = sorted(set(r['equipment'] for r in all_records if r['equipment']))

    return render_template(
        'index.html',
        records=records,
        search_query=search_query,
        equipment_filter=equipment_filter,
        all_equipment=all_equipment
    )

@app.route('/api/add_to_move_cart', methods=['POST'])
def add_to_move_cart():
    article = request.json.get('article')
    cart = session.get('cart_move_lines', [])
    new_line = {"line_id": str(uuid.uuid4()), "article": article}
    cart.append(new_line)
    session['cart_move_lines'] = cart
    return jsonify({"count": len(cart)})

@app.route('/api/add_to_incoming_cart', methods=['POST'])
def add_to_incoming_cart():
    article = request.json.get('article')
    cart = session.get('cart_incoming_lines', [])
    new_line = {"line_id": str(uuid.uuid4()), "article": article}
    cart.append(new_line)
    session['cart_incoming_lines'] = cart
    return jsonify({"count": len(cart)})

@app.route('/api/remove_line', methods=['POST'])
def remove_line():
    line_id = request.json.get('line_id')
    cart_type = request.json.get('type')

    if cart_type == 'move':
        cart = session.get('cart_move_lines', [])
        cart = [line for line in cart if line['line_id'] != line_id]
        session['cart_move_lines'] = cart
        draft = session.get('draft_move', {})
        draft.pop(line_id, None)
        session['draft_move'] = draft

    elif cart_type == 'incoming':
        cart = session.get('cart_incoming_lines', [])
        cart = [line for line in cart if line['line_id'] != line_id]
        session['cart_incoming_lines'] = cart
        draft = session.get('draft_incoming', {})
        draft.pop(line_id, None)
        session['draft_incoming'] = draft

    return jsonify({"status": "removed"})

@app.route('/api/save_draft', methods=['POST'])
def save_draft():
    data = request.json
    draft_type = data.get('type')
    draft_data = data.get('data', {})
    session[f'draft_{draft_type}'] = draft_data
    return jsonify({"status": "saved"})

@app.route('/move', methods=['GET', 'POST'])
def move():
    restaurants = load_json_file(RESTAURANTS_REF_FILE, [])
    
    if request.method == 'POST':
        draft = session.get('draft_move', {})
        cart_lines = session.get('cart_move_lines', [])
        if not cart_lines:
            return "Корзина пуста", 400

        items = []
        errors = []
        for line in cart_lines:
            line_id = line['line_id']
            article = line['article']
            item_data = draft.get(line_id, {})
            quantity = item_data.get('quantity', 1)
            is_used = item_data.get('is_used', False)
            from_location = item_data.get('from_location', '')
            to_location = item_data.get('to_location', '')
            request_number = item_data.get('request_number', '').strip()
            comment = item_data.get('comment', '').strip()

            try:
                quantity = int(quantity)
            except:
                quantity = 1

            qty_data = load_json_file(STOCK_QTY_FILE, {})
            if article not in qty_data:
                qty_data[article] = {
                    "incoming_new": 0, "incoming_used": 0,
                    "consumption_new": 0, "consumption_used": 0,
                    "stock_new": 0, "stock_used": 0
                }

            stock_available = qty_data[article]['stock_used'] if is_used else qty_data[article]['stock_new']
            if stock_available < quantity:
                errors.append(article)
                continue

            items.append({
                "article": article,
                "quantity": quantity,
                "is_used": is_used,
                "from_location": from_location,
                "to_location": to_location,
                "request_number": request_number,
                "comment": comment
            })

        if errors:
            selected_lines = []
            for line in cart_lines:
                equip = get_equipment_by_article(line['article'])
                if equip:
                    selected_lines.append({**line, **equip})
            return render_template('move.html', 
                                   selected_lines=selected_lines,
                                   restaurants=restaurants,
                                   error=f"Недостаточно остатка для артикулов: {', '.join(set(errors))}",
                                   draft=draft)

        qty_data = load_json_file(STOCK_QTY_FILE, {})
        archive = load_json_file(ARCHIVE_FILE, {})

        for item in items:
            article = item["article"]
            if article not in qty_data:
                qty_data[article] = {
                    "incoming_new": 0, "incoming_used": 0,
                    "consumption_new": 0, "consumption_used": 0,
                    "stock_new": 0, "stock_used": 0
                }

            if item["is_used"]:
                qty_data[article]['consumption_used'] += item["quantity"]
                qty_data[article]['stock_used'] -= item["quantity"]
            else:
                qty_data[article]['consumption_new'] += item["quantity"]
                qty_data[article]['stock_new'] -= item["quantity"]

        for item in items:
            archive.append({
                "action": "перемещение",
                "request_number": item.get("request_number", ""),
                "article": item["article"],
                "quantity": item["quantity"],
                "is_used": item["is_used"],
                "from_location": item.get("from_location", ""),
                "to_location": item.get("to_location", ""),
                "comment": item.get("comment", ""),
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "line_id": str(uuid.uuid4())  # ← УНИКАЛЬНЫЙ ID
            })

        save_json_file(STOCK_QTY_FILE, qty_data)
        save_json_file(ARCHIVE_FILE, archive)
        session.pop('cart_move_lines', None)
        session.pop('draft_move', None)
        return redirect(url_for('index'))

    cart_lines = session.get('cart_move_lines', [])
    selected_lines = []
    for line in cart_lines:
        equip = get_equipment_by_article(line['article'])
        if equip:
            selected_lines.append({**line, **equip})
    draft = session.get('draft_move', {})
    return render_template('move.html', selected_lines=selected_lines, restaurants=restaurants, draft=draft)

@app.route('/incoming', methods=['GET', 'POST'])
def incoming():
    if request.method == 'POST':
        draft = session.get('draft_incoming', {})
        cart_lines = session.get('cart_incoming_lines', [])
        if not cart_lines:
            return "Корзина пуста", 400

        qty_data = load_json_file(STOCK_QTY_FILE, {})
        archive = load_json_file(ARCHIVE_FILE, {})

        for line in cart_lines:
            article = line['article']
            item_data = draft.get(line['line_id'], {})
            quantity = int(item_data.get('quantity', 1))
            is_used = item_data.get('is_used', False)

            if article not in qty_data:
                qty_data[article] = {
                    "incoming_new": 0, "incoming_used": 0,
                    "consumption_new": 0, "consumption_used": 0,
                    "stock_new": 0, "stock_used": 0
                }

            if is_used:
                qty_data[article]['incoming_used'] += quantity
                qty_data[article]['stock_used'] += quantity
            else:
                qty_data[article]['incoming_new'] += quantity
                qty_data[article]['stock_new'] += quantity

            archive.append({
                "action": "приход",
                "article": article,
                "quantity": quantity,
                "is_used": is_used,
                "from_location": "",
                "to_location": "",
                "comment": item_data.get('comment', ''),
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "line_id": str(uuid.uuid4())  # ← УНИКАЛЬНЫЙ ID
            })

        save_json_file(STOCK_QTY_FILE, qty_data)
        save_json_file(ARCHIVE_FILE, archive)
        session.pop('cart_incoming_lines', None)
        session.pop('draft_incoming', None)
        return redirect(url_for('index'))

    cart_lines = session.get('cart_incoming_lines', [])
    selected_lines = []
    for line in cart_lines:
        equip = get_equipment_by_article(line['article'])
        if equip:
            selected_lines.append({**line, **equip})
    draft = session.get('draft_incoming', {})
    return render_template('incoming.html', selected_lines=selected_lines, draft=draft)

@app.route('/reference/equipment')
def equipment_ref():
    equipment_list = load_json_file(EQUIPMENT_REF_FILE, [])
    return render_template('reference/equipment.html', equipment_list=equipment_list)

@app.route('/reference/equipment/add', methods=['GET', 'POST'])
def add_equipment():
    if request.method == 'POST':
        new_item = {
            "article": request.form['article'].strip(),
            "name": request.form['name'].strip(),
            "equipment": request.form['equipment'].strip(),
            "model": request.form['model'].strip()
        }
        equipment_list = load_json_file(EQUIPMENT_REF_FILE, [])
        if not any(e['article'] == new_item['article'] for e in equipment_list):
            equipment_list.append(new_item)
            save_json_file(EQUIPMENT_REF_FILE, equipment_list)
        return redirect(url_for('equipment_ref'))
    return render_template('reference/equipment_add.html')

@app.route('/reference/equipment/delete/<article>')
def delete_equipment(article):
    equipment_list = load_json_file(EQUIPMENT_REF_FILE, [])
    equipment_list = [e for e in equipment_list if e['article'] != article]
    save_json_file(EQUIPMENT_REF_FILE, equipment_list)
    qty_data = load_json_file(STOCK_QTY_FILE, {})
    if article in qty_data:
        del qty_data[article]
        save_json_file(STOCK_QTY_FILE, qty_data)
    return redirect(url_for('equipment_ref'))

@app.route('/reference/equipment/clear', methods=['POST'])
def clear_equipment():
    save_json_file(EQUIPMENT_REF_FILE, [])
    save_json_file(STOCK_QTY_FILE, {})
    return redirect(url_for('equipment_ref'))

@app.route('/reference/equipment/import', methods=['GET', 'POST'])
def import_equipment():
    if request.method == 'POST':
        file = request.files.get('file')
        if not file or file.filename == '':
            return "❌ Файл не выбран", 400
        
        if not file.filename.endswith(('.xlsx', '.xls')):
            return "❌ Поддерживаются только .xlsx и .xls файлы", 400

        try:
            import pandas as pd
            df = pd.read_excel(file, header=None, usecols="A:D")
            df.columns = ['article', 'name', 'equipment', 'model']
            df = df.dropna(how='all').fillna('')
            
            records = []
            for _, row in df.iterrows():
                article = str(row['article']).strip()
                if article and article.lower() != 'nan':
                    records.append({
                        "article": article,
                        "name": str(row['name']).strip(),
                        "equipment": str(row['equipment']).strip(),
                        "model": str(row['model']).strip()
                    })
            
            save_json_file(EQUIPMENT_REF_FILE, records)
            return redirect(url_for('equipment_ref'))

        except Exception as e:
            return f"❌ Ошибка при обработке файла: {str(e)}", 400

    return render_template('reference/equipment_import.html')

@app.route('/reference/restaurants')
def restaurants_ref():
    restaurants_list = load_json_file(RESTAURANTS_REF_FILE, [])
    return render_template('reference/restaurants.html', restaurants_list=restaurants_list)

@app.route('/reference/restaurants/add', methods=['GET', 'POST'])
def add_restaurant():
    if request.method == 'POST':
        new_item = {
            "name": request.form['name'].strip(),
            "email": request.form['email'].strip(),
            "phone": request.form['phone'].strip(),
            "division": request.form['division'].strip(),
            "tx_engineer": request.form['tx_engineer'].strip(),
            "tx_engineer_email": request.form['tx_engineer_email'].strip(),
            "tx_engineer_phone": request.form['tx_engineer_phone'].strip()
        }
        restaurants_list = load_json_file(RESTAURANTS_REF_FILE, [])
        restaurants_list.append(new_item)
        save_json_file(RESTAURANTS_REF_FILE, restaurants_list)
        return redirect(url_for('restaurants_ref'))
    return render_template('reference/restaurants_add.html')

@app.route('/reference/restaurants/edit/<name>', methods=['GET', 'POST'])
def edit_restaurant(name):
    restaurants_list = load_json_file(RESTAURANTS_REF_FILE, [])
    restaurant = None
    for r in restaurants_list:
        if r['name'] == name:
            restaurant = r
            break
    
    if not restaurant:
        return "Ресторан не найден", 404

    if request.method == 'POST':
        updated = {
            "name": request.form['name'].strip(),
            "email": request.form['email'].strip(),
            "phone": request.form['phone'].strip(),
            "division": request.form['division'].strip(),
            "tx_engineer": request.form['tx_engineer'].strip(),
            "tx_engineer_email": request.form['tx_engineer_email'].strip(),
            "tx_engineer_phone": request.form['tx_engineer_phone'].strip()
        }
        restaurants_list = [r for r in restaurants_list if r['name'] != name]
        restaurants_list.append(updated)
        save_json_file(RESTAURANTS_REF_FILE, restaurants_list)
        return redirect(url_for('restaurants_ref'))

    return render_template('reference/restaurants_edit.html', restaurant=restaurant)

@app.route('/reference/restaurants/delete/<name>')
def delete_restaurant(name):
    restaurants_list = load_json_file(RESTAURANTS_REF_FILE, [])
    restaurants_list = [r for r in restaurants_list if r['name'] != name]
    save_json_file(RESTAURANTS_REF_FILE, restaurants_list)
    return redirect(url_for('restaurants_ref'))

@app.route('/reference/restaurants/import', methods=['GET', 'POST'])
def import_restaurants():
    if request.method == 'POST':
        file = request.files.get('file')
        if not file or file.filename == '':
            return "❌ Файл не выбран", 400
        
        if not file.filename.endswith(('.xlsx', '.xls')):
            return "❌ Поддерживаются только .xlsx и .xls файлы", 400

        try:
            import pandas as pd
            df = pd.read_excel(file, header=None, usecols="A:G")
            df.columns = [
                'name', 'email', 'phone', 'division', 'tx_engineer',
                'tx_engineer_email', 'tx_engineer_phone'
            ]
            df = df.dropna(how='all').fillna('')
            
            restaurants = []
            for _, row in df.iterrows():
                name = str(row['name']).strip()
                if name and name.lower() != 'nan':
                    restaurants.append({
                        "name": name,
                        "email": str(row['email']).strip(),
                        "phone": str(row['phone']).strip(),
                        "division": str(row['division']).strip(),
                        "tx_engineer": str(row['tx_engineer']).strip(),
                        "tx_engineer_email": str(row['tx_engineer_email']).strip(),
                        "tx_engineer_phone": str(row['tx_engineer_phone']).strip()
                    })
            
            save_json_file(RESTAURANTS_REF_FILE, restaurants)
            return redirect(url_for('restaurants_ref'))

        except Exception as e:
            return f"❌ Ошибка при обработке файла: {str(e)}", 400

    return render_template('reference/restaurants_import.html')

@app.route('/archive')
def archive_log():
    archive = load_json_file(ARCHIVE_FILE, [])
    months = sorted({r['timestamp'][:7] for r in archive}, reverse=True)
    
    month_filter = request.args.get('month', '').strip()
    article_filter = request.args.get('article', '').strip().lower()

    if month_filter:
        archive = [r for r in archive if r['timestamp'].startswith(month_filter)]
    
    if article_filter:
        archive = [r for r in archive if article_filter in str(r.get('article', '')).lower()]

    archive.sort(key=lambda x: x['timestamp'], reverse=True)

    equipment_list = load_json_file(EQUIPMENT_REF_FILE, [])
    equipment_map = {item['article']: item for item in equipment_list}
    
    for record in archive:
        art = record.get('article', '')
        equip = equipment_map.get(art, {})
        record['equipment'] = equip.get('equipment', '')
        record['name'] = equip.get('name', '')

    return render_template(
        'archive.html',
        records=archive,
        months=months,
        month_filter=month_filter,
        article_filter=article_filter
    )

# === Исправленная функция: редактирование по line_id ===
@app.route('/archive/edit/<line_id>', methods=['GET', 'POST'])
def edit_archive(line_id):
    if not line_id:
        return "Неверный ID", 400

    archive = load_json_file(ARCHIVE_FILE, [])
    
    record = None
    for r in archive:
        if r.get('line_id') == line_id:
            record = r
            break
    
    if not record:
        return "Запись не найдена", 404

    # ... остальной код

    restaurants = load_json_file(RESTAURANTS_REF_FILE, [])
    equipment_list = load_json_file(EQUIPMENT_REF_FILE, [])
    
    equipment = None
    for item in equipment_list:
        if item['article'] == record['article']:
            equipment = item
            break

    if request.method == 'POST':
        qty_data = load_json_file(STOCK_QTY_FILE, {})
        article = record['article']
        old_quantity = record['quantity']

        if article not in qty_data:
            qty_data[article] = {
                "incoming_new": 0, "incoming_used": 0,
                "consumption_new": 0, "consumption_used": 0,
                "stock_new": 0, "stock_used": 0
            }

        if record['action'] == 'приход':
            is_used = record.get('is_used', False)
            if is_used:
                qty_data[article]['incoming_used'] -= old_quantity
                qty_data[article]['stock_used'] -= old_quantity
            else:
                qty_data[article]['incoming_new'] -= old_quantity
                qty_data[article]['stock_new'] -= old_quantity
        elif record['action'] == 'перемещение':
            is_used = record.get('is_used', False)
            if is_used:
                qty_data[article]['consumption_used'] -= old_quantity
                qty_data[article]['stock_used'] += old_quantity
            else:
                qty_data[article]['consumption_new'] -= old_quantity
                qty_data[article]['stock_new'] += old_quantity

        new_quantity = int(request.form.get('quantity', 1))
        new_comment = request.form.get('comment', '').strip()
        new_is_used = 'is_used' in request.form

        if record['action'] == 'приход':
            if new_is_used:
                qty_data[article]['incoming_used'] += new_quantity
                qty_data[article]['stock_used'] += new_quantity
            else:
                qty_data[article]['incoming_new'] += new_quantity
                qty_data[article]['stock_new'] += new_quantity
        elif record['action'] == 'перемещение':
            stock_avail = qty_data[article]['stock_used'] if new_is_used else qty_data[article]['stock_new']
            if stock_avail < new_quantity:
                return "Недостаточно остатка для нового количества", 400
            if new_is_used:
                qty_data[article]['consumption_used'] += new_quantity
                qty_data[article]['stock_used'] -= new_quantity
            else:
                qty_data[article]['consumption_new'] += new_quantity
                qty_data[article]['stock_new'] -= new_quantity

        record['quantity'] = new_quantity
        record['comment'] = new_comment
        record['is_used'] = new_is_used

        if record['action'] == 'перемещение':
            record['from_location'] = request.form.get('from_location', '')
            record['to_location'] = request.form.get('to_location', '')
            record['request_number'] = request.form.get('request_number', '').strip()

        # Обновляем запись в архиве
        for i, r in enumerate(archive):
            if r.get('line_id') == line_id:
                archive[i] = record
                break

        save_json_file(STOCK_QTY_FILE, qty_data)
        save_json_file(ARCHIVE_FILE, archive)
        return redirect(url_for('archive_log'))

    return render_template('archive_edit.html', record=record, restaurants=restaurants, equipment=equipment)

@app.route('/archive/delete/<int:index>', methods=['POST'])
def delete_archive(index):
    archive = load_json_file(ARCHIVE_FILE, [])
    if index < 0 or index >= len(archive):
        return "Запись не найдена", 404

    record = archive[index]
    qty_data = load_json_file(STOCK_QTY_FILE, {})
    article = record['article']
    quantity = record['quantity']

    if article not in qty_data:
        qty_data[article] = {
            "incoming_new": 0, "incoming_used": 0,
            "consumption_new": 0, "consumption_used": 0,
            "stock_new": 0, "stock_used": 0
        }

    if record['action'] == 'приход':
        is_used = record.get('is_used', False)
        if is_used:
            qty_data[article]['incoming_used'] -= quantity
            qty_data[article]['stock_used'] -= quantity
        else:
            qty_data[article]['incoming_new'] -= quantity
            qty_data[article]['stock_new'] -= quantity
    elif record['action'] == 'перемещение':
        is_used = record.get('is_used', False)
        if is_used:
            qty_data[article]['consumption_used'] -= quantity
            qty_data[article]['stock_used'] += quantity
        else:
            qty_data[article]['consumption_new'] -= quantity
            qty_data[article]['stock_new'] += quantity

    archive.pop(index)
    save_json_file(STOCK_QTY_FILE, qty_data)
    save_json_file(ARCHIVE_FILE, archive)
    return redirect(url_for('archive_log'))

# === Очистить весь архив ===
@app.route('/archive/clear', methods=['POST'])
def clear_archive():
    save_json_file(ARCHIVE_FILE, [])
    save_json_file(STOCK_QTY_FILE, [])
    return redirect(url_for('archive_log'))

@app.route('/export_archive')
def export_archive():
    import pandas as pd
    from io import BytesIO
    archive = load_json_file(ARCHIVE_FILE, [])
    month_filter = request.args.get('month', '')
    if month_filter:
        archive = [r for r in archive if r['timestamp'].startswith(month_filter)]
    
    equipment_list = load_json_file(EQUIPMENT_REF_FILE, [])
    equipment_map = {item['article']: item for item in equipment_list}
    
    export_data = []
    for r in archive:
        equip = equipment_map.get(r["article"], {})
        export_data.append({
            "Дата и время": r["timestamp"],
            "Действие": r["action"],
            "Оборудование": equip.get("equipment", ""),
            "Артикул": r["article"],
            "Наименование": equip.get("name", ""),
            "Количество": r["quantity"],
            "Состояние": "Б/У" if r.get("is_used") else "Новая",
            "Номер заявки": r.get("request_number", ""),
            "Откуда": r.get("from_location", ""),
            "Куда": r.get("to_location", ""),
            "Комментарий": r.get("comment", "")
        })
    
    df = pd.DataFrame(export_data, columns=[
        "Дата и время", "Действие", "Оборудование", "Артикул", "Наименование", 
        "Количество", "Состояние", "Номер заявки", "Откуда", "Куда", "Комментарий"
    ])
    
    output = BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name='Архив операций')
    output.seek(0)
    
    filename = f'Архив_{month_filter}.xlsx' if month_filter else 'Архив_операций.xlsx'
    return send_file(output, as_attachment=True, download_name=filename)

# if __name__ == '__main__':
#     app.run(debug=True)