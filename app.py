import os
import urllib.parse
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for
from flask_sqlalchemy import SQLAlchemy

app = Flask(__name__)

# Автоматически определяем полный путь к crm_service.accdb в папке проекта
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, 'crm_service.accdb')

conn_str = (
    r'DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};'
    rf'DBQ={DB_PATH};'
)
quoted_conn_str = urllib.parse.quote_plus(conn_str)

app.config['SQLALCHEMY_DATABASE_URI'] = f'access+pyodbc:///?odbc_connect={quoted_conn_str}'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# --- МОДЕЛИ БАЗЫ ДАННЫХ (под ваши таблицы в crm_service.accdb) ---

class Client(db.Model):
    __tablename__ = 'клиенты'
    client_id = db.Column(db.Integer, primary_key=True)
    fio = db.Column('ФИО', db.String(150), nullable=False)
    phone = db.Column('телефон', db.String(30), nullable=False)
    reg_date = db.Column('дата регистрации', db.String(50))

    orders = db.relationship('Order', backref='client', lazy=True)

class Master(db.Model):
    __tablename__ = 'мастера'
    master_id = db.Column(db.Integer, primary_key=True)
    fio = db.Column('ФИО', db.String(150), nullable=False)
    specialization = db.Column('специализация', db.String(150))
    phone = db.Column('телефон', db.String(30))

    orders = db.relationship('Order', backref='master', lazy=True)

class OrderStatus(db.Model):
    __tablename__ = 'статусы заказов'
    status_id = db.Column(db.Integer, primary_key=True)
    name = db.Column('статус', db.String(50), nullable=False)
    color = db.Column('цвет', db.String(20))

    orders = db.relationship('Order', backref='status', lazy=True)

class DeviceType(db.Model):
    __tablename__ = 'типы устройств'
    type_id = db.Column(db.Integer, primary_key=True)
    name = db.Column('название устройства', db.String(100), nullable=False)

    orders = db.relationship('Order', backref='device_type', lazy=True)

class Brand(db.Model):
    __tablename__ = 'бренды'
    brand_id = db.Column(db.Integer, primary_key=True)
    name = db.Column('название бренда', db.String(100), nullable=False)

    orders = db.relationship('Order', backref='brand', lazy=True)

class PriceList(db.Model):
    __tablename__ = 'прайс лист'
    service_id = db.Column(db.Integer, primary_key=True)
    name = db.Column('название услуги', db.String(150), nullable=False)
    price = db.Column('цена', db.Float, nullable=False)

class Order(db.Model):
    __tablename__ = 'заказы'
    order_id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey('клиенты.client_id'), nullable=False)
    master_id = db.Column(db.Integer, db.ForeignKey('мастера.master_id'), nullable=False)
    status_id = db.Column(db.Integer, db.ForeignKey('статусы заказов.status_id'), nullable=False)
    type_id = db.Column(db.Integer, db.ForeignKey('типы устройств.type_id'), nullable=False)
    brand_id = db.Column(db.Integer, db.ForeignKey('бренды.brand_id'), nullable=False)
    total_cost = db.Column('итоговая стоимость', db.Float, default=0.0)
    created_at = db.Column('дата приема', db.String(50))

    order_services = db.relationship('OrderService', backref='order', lazy=True)

class OrderService(db.Model):
    __tablename__ = 'услуги в заказе'
    id = db.Column('Код', db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('заказы.order_id'), nullable=False)
    service_id = db.Column(db.Integer, db.ForeignKey('прайс лист.service_id'), nullable=False)

    service = db.relationship('PriceList')

# --- МАРШРУТЫ САЙТА ---

@app.route('/', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        fio = request.form.get('fio').strip()
        phone = request.form.get('phone').strip()
        type_id = int(request.form.get('type_id'))
        brand_id = int(request.form.get('brand_id'))
        master_id = int(request.form.get('master_id'))
        status_id = int(request.form.get('status_id'))
        selected_service_ids = [int(x) for x in request.form.getlist('services')]

        # 1. Ищем клиента по телефону или создаём нового в таблице "клиенты"
        client = Client.query.filter_by(phone=phone).first()
        if not client:
            client = Client(
                fio=fio,
                phone=phone,
                reg_date=datetime.now().strftime('%Y-%m-%d')
            )
            db.session.add(client)
            db.session.commit()  # в Access фиксируем сразу, чтобы получить client_id

        # 2. Считаем итоговую стоимость по выбранным услугам
        services = []
        if selected_service_ids:
            services = PriceList.query.filter(PriceList.service_id.in_(selected_service_ids)).all()
        total_cost = sum(s.price for s in services)

        # 3. Создаём заказ в таблице "заказы"
        new_order = Order(
            client_id=client.client_id,
            master_id=master_id,
            status_id=status_id,
            type_id=type_id,
            brand_id=brand_id,
            total_cost=total_cost,
            created_at=datetime.now().strftime('%Y-%m-%d %H:%M')
        )
        db.session.add(new_order)
        db.session.commit()  # фиксируем, чтобы Access присвоил счётчик order_id

        # 4. Привязываем выбранные услуги в таблицу "услуги в заказе"
        for s in services:
            db.session.add(OrderService(order_id=new_order.order_id, service_id=s.service_id))

        db.session.commit()
        return redirect(url_for('index'))

    return render_template(
        'index.html',
        orders=Order.query.order_by(Order.order_id.desc()).all(),
        masters=Master.query.all(),
        statuses=OrderStatus.query.all(),
        types=DeviceType.query.all(),
        brands=Brand.query.all(),
        services=PriceList.query.all()
    )
@app.route('/order/<int:order_id>/status', methods=['POST'])
def update_status(order_id):
    order = Order.query.get_or_404(order_id)
    new_status_id = request.form.get('status_id')
    if new_status_id:
        order.status_id = int(new_status_id)
        db.session.commit()
    return redirect(url_for('index'))

@app.route('/order/<int:order_id>/delete', methods=['POST'])
def delete_order(order_id):
    order = Order.query.get_or_404(order_id)
    # Сначала удаляем связанные записи из таблицы "услуги в заказе", чтобы Access не выдал ошибку целостности
    OrderService.query.filter_by(order_id=order_id).delete()
    db.session.delete(order)
    db.session.commit()
    return redirect(url_for('index'))

if __name__ == '__main__':
    app.run(debug=True)
