from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_sqlalchemy import SQLAlchemy
from werkzeug.utils import secure_filename
from datetime import datetime
from sqlalchemy import func
import os

app = Flask(__name__)
app.secret_key = "supersecretkey"

app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///gadgets.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'static/uploads'

db = SQLAlchemy(app)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(120), nullable=False)
    location = db.Column(db.String(200))
    is_admin = db.Column(db.Boolean, default=False)


class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    image = db.Column(db.String(200))
    price = db.Column(db.Float, nullable=False)
    stock = db.Column(db.Integer, nullable=False)
    description = db.Column(db.Text, nullable=False)

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'))
    quantity = db.Column(db.Integer, default=1)
    date = db.Column(db.DateTime, default=datetime.utcnow)  # NEW: order date
    user = db.relationship('User', backref='orders')
    product = db.relationship('Product', backref='orders')

@app.route('/')
def index():

    products = Product.query.all()

    top_products = db.session.query(
        Product,
        func.sum(Order.quantity).label('total_sold')
    ).outerjoin(Order, Product.id == Order.product_id)\
     .group_by(Product.id)\
     .order_by(func.coalesce(func.sum(Order.quantity), 0).desc())\
     .limit(6).all()

    featured_products = [p[0] for p in top_products]

    return render_template('index.html', products=products, featured_products=featured_products)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        identifier = request.form['identifier']
        password = request.form['password']

        user = User.query.filter(
            (User.email == identifier) | (User.username == identifier)
        ).first()

        if user and user.password == password:
            session['user_id'] = user.id
            session['is_admin'] = user.is_admin
            flash('Login successful!', 'success')
            return redirect(url_for('admin_dashboard' if user.is_admin else 'index'))
        else:
            flash('Invalid credentials', 'danger')

    return render_template('login.html')


@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        location = request.form['location']

        if User.query.filter_by(email=email).first():
            flash('Email already registered.', 'warning')
        else:
            user = User(username=username, email=email, password=password, location=location)  
            db.session.add(user)
            db.session.commit()
            flash('Account created successfully! You can now log in.', 'success')
            return redirect(url_for('login'))
    return render_template('signup.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully.', 'info')
    return redirect(url_for('index'))

@app.route('/products')
def view_products():
    products = Product.query.all()
    return render_template('products.html', products=products)

@app.route('/buy/<int:product_id>', methods=['POST'])
def buy_product(product_id):
    if 'user_id' not in session:
        flash('You must log in to buy products.', 'warning')
        return redirect(url_for('login'))

    product = Product.query.get_or_404(product_id)
    quantity = int(request.form['quantity'])

    if product.stock < quantity:
        flash('Not enough stock available.', 'danger')
        return redirect(url_for('view_products'))

    product.stock -= quantity

    order = Order(user_id=session['user_id'], product_id=product.id, quantity=quantity)
    db.session.add(order)
    db.session.commit()

    flash(f'Successfully purchased {quantity} x {product.name}!', 'success')
    return redirect(url_for('view_products'))

@app.route('/checkout/<int:product_id>', methods=['GET', 'POST'])
def checkout(product_id):
    if 'user_id' not in session:
        flash('You must log in to checkout.', 'warning')
        return redirect(url_for('login'))

    product = Product.query.get_or_404(product_id)

    if request.method == 'POST':
        quantity = int(request.form['quantity'])
        if quantity > product.stock:
            flash('Not enough stock available.', 'danger')
            return redirect(url_for('checkout', product_id=product.id))

        product.stock -= quantity
        order = Order(user_id=session['user_id'], product_id=product.id, quantity=quantity)
        db.session.add(order)
        db.session.commit()

        flash(f'Successfully purchased {quantity} x {product.name}!', 'success')
        return redirect(url_for('view_orders'))

    return render_template('checkout.html', product=product)

@app.route('/product/<int:product_id>')
def product_detail(product_id):
    product = Product.query.get_or_404(product_id)
    return render_template('product_detail.html', product=product)

@app.route('/orders/cancel/<int:order_id>', methods=['POST'])
def cancel_order(order_id):
    if 'user_id' not in session:
        flash('You must log in to cancel an order.', 'warning')
        return redirect(url_for('login'))

    order = Order.query.get_or_404(order_id)

    if order.user_id != session['user_id']:
        flash('You cannot cancel this order.', 'danger')
        return redirect(url_for('view_orders'))

    order.product.stock += order.quantity

    db.session.delete(order)
    db.session.commit()
    flash(f'Order #{order.id} has been canceled.', 'info')
    return redirect(url_for('view_orders'))


@app.route('/orders')
def view_orders():
    if 'user_id' not in session:
        flash('You must log in to view your orders.', 'warning')
        return redirect(url_for('login'))

    user = User.query.get(session['user_id'])
    orders = Order.query.filter_by(user_id=user.id).order_by(Order.date.desc()).all()
    return render_template('orders.html', orders=orders, user=user)

@app.route('/about')
def about():
    return render_template('about.html')

@app.route('/contact', methods=['GET'])
def contact():
    return render_template('contact.html')

@app.route('/contact', methods=['POST'])
def contact_submit():
    name = request.form['name']
    email = request.form['email']
    subject = request.form['subject']
    message = request.form['message']

    
    flash('Your message has been sent!', 'success')
    return redirect(url_for('contact'))


@app.route('/admin')
def admin_dashboard():
    if not session.get('is_admin'):
        flash('Access denied.', 'danger')
        return redirect(url_for('login'))
    products = Product.query.all()
    return render_template('admin.html', products=products)

@app.route('/admin/add', methods=['GET', 'POST'])
def add_product():
    if not session.get('is_admin'):
        return redirect(url_for('login'))

    if request.method == 'POST':
        name = request.form['name']
        price = float(request.form['price'])
        stock = int(request.form['stock'])
        description = request.form['description']

        image_file = request.files['image']
        filename = secure_filename(image_file.filename)
        image_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        image_file.save(image_path)

        product = Product(name=name, image=f'uploads/{filename}', price=price, stock=stock, description=description)
        db.session.add(product)
        db.session.commit()
        flash('Product added successfully!', 'success')
        return redirect(url_for('admin_dashboard'))

    return render_template('product_form.html')

@app.route('/admin/delete/<int:id>')
def delete_product(id):
    if not session.get('is_admin'):
        return redirect(url_for('login'))
    product = Product.query.get(id)
    db.session.delete(product)
    db.session.commit()
    flash('Product deleted!', 'info')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/orders')
def admin_view_orders():
    if not session.get('is_admin'):
        flash('Access denied.', 'danger')
        return redirect(url_for('login'))

    orders = Order.query.all()
    return render_template('admin_orders.html', orders=orders)

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        if not User.query.filter_by(email='admin@gmail.com').first():
            admin = User(username='admin', email='admin@gmail.com', password='admin', is_admin=True)
            db.session.add(admin)
            db.session.commit()
    app.run(debug=True)
