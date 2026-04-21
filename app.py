from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'your_secret_key'

def connect_db():
    return sqlite3.connect('users.db')

def init_db():
    with connect_db() as con:
        cur = con.cursor()
        # Users table
        cur.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password TEXT NOT NULL,
                role TEXT NOT NULL
            )
        ''')
        # Orders table
        cur.execute('''
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER,
                items TEXT,
                status TEXT DEFAULT 'Pending',
                date_time TEXT,
                FOREIGN KEY (customer_id) REFERENCES users(id)
            )
        ''')
        # Dues table
        cur.execute('''
            CREATE TABLE IF NOT EXISTS dues (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER,
                amount REAL,
                date_time TEXT,
                FOREIGN KEY (customer_id) REFERENCES users(id)
            )
        ''')
        # Notifications table
        cur.execute('''
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER,
                message TEXT,
                is_read INTEGER DEFAULT 0,
                date_time TEXT,
                FOREIGN KEY (customer_id) REFERENCES users(id)
            )
        ''')
        con.commit()

init_db()

@app.route('/')
def index():
    return redirect(url_for('login'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        password = generate_password_hash(request.form['password'])
        role = request.form['role']

        with connect_db() as con:
            cur = con.cursor()
            try:
                cur.execute("INSERT INTO users (name, email, password, role) VALUES (?, ?, ?, ?)",
                            (name, email, password, role))
                con.commit()
                flash('Registration successful. Please log in.', 'success')
                return redirect(url_for('login'))
            except sqlite3.IntegrityError:
                flash('Email already registered.', 'danger')

    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']

        with connect_db() as con:
            cur = con.cursor()
            cur.execute("SELECT * FROM users WHERE email=?", (email,))
            user = cur.fetchone()

            if user and check_password_hash(user[3], password):
                session['user_id'] = user[0]
                session['role'] = user[4]
                flash('Login successful!', 'success')

                if user[4] == 'customer':
                    return redirect(url_for('customer_dashboard'))
                elif user[4] == 'shopkeeper':
                    return redirect(url_for('shopkeeper_dashboard'))
                else:
                    return redirect(url_for('dashboard'))
            else:
                flash('Invalid email or password.', 'danger')

    return render_template('login.html')

@app.route('/customer_dashboard', methods=['GET', 'POST'])
def customer_dashboard():
    if 'user_id' not in session or session['role'] != 'customer':
        return redirect(url_for('login'))

    customer_id = session['user_id']
    con = connect_db()
    cur = con.cursor()

    # Handle order submission
    if request.method == 'POST':
        items = request.form['items']
        cur.execute("INSERT INTO orders (customer_id, items, date_time) VALUES (?, ?, ?)",
                    (customer_id, items, datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
        con.commit()
        flash('Order placed successfully.', 'success')

    # Fetch dues
    cur.execute("SELECT amount, date_time FROM dues WHERE customer_id=?", (customer_id,))
    dues = cur.fetchall()

    # Fetch unread notifications
    cur.execute("SELECT message FROM notifications WHERE customer_id=? AND is_read=0", (customer_id,))
    notifications = cur.fetchall()
    # Mark as read
    cur.execute("UPDATE notifications SET is_read=1 WHERE customer_id=?", (customer_id,))
    con.commit()

    return render_template('customer_dashboard.html', dues=dues, notifications=notifications)

@app.route('/shopkeeper_dashboard')
def shopkeeper_dashboard():
    if 'user_id' not in session or session['role'] != 'shopkeeper':
        return redirect(url_for('login'))

    with connect_db() as con:
        cur = con.cursor()
        cur.execute("SELECT id, name FROM users WHERE role='customer'")
        customers = cur.fetchall()

    return render_template('shopkeeper_dashboard.html', customers=customers)

@app.route('/view_customer/<int:customer_id>', methods=['GET', 'POST'])
def view_customer(customer_id):
    if 'user_id' not in session or session['role'] != 'shopkeeper':
        return redirect(url_for('login'))

    with connect_db() as con:
        cur = con.cursor()

        if request.method == 'POST':
            if 'due_amount' in request.form:
                amount = float(request.form['due_amount'])
                cur.execute("INSERT INTO dues (customer_id, amount, date_time) VALUES (?, ?, ?)",
                            (customer_id, amount, datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
                cur.execute("INSERT INTO notifications (customer_id, message, date_time) VALUES (?, ?, ?)",
                            (customer_id, f"Due added: ₹{amount}", datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
                con.commit()

            elif 'paid_amount' in request.form:
                amount = float(request.form['paid_amount']) * -1  # 👈 minus karna yahin hota hai
                cur.execute("INSERT INTO dues (customer_id, amount, date_time) VALUES (?, ?, ?)",
                            (customer_id, amount, datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
                cur.execute("INSERT INTO notifications (customer_id, message, date_time) VALUES (?, ?, ?)",
                            (customer_id, f"Payment received: ₹{-amount}", datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
                con.commit()

            elif 'order_id' in request.form and 'status' in request.form:
                order_id = request.form['order_id']
                status = request.form['status']
                cur.execute("UPDATE orders SET status=? WHERE id=?", (status, order_id))
                cur.execute("INSERT INTO notifications (customer_id, message, date_time) VALUES (?, ?, ?)",
                            (customer_id, f"Your order #{order_id} status updated to {status}.", datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
                con.commit()

        cur.execute("SELECT id, amount, date_time FROM dues WHERE customer_id=?", (customer_id,))
        dues = cur.fetchall()
        cur.execute("SELECT id, items, status, date_time FROM orders WHERE customer_id=?", (customer_id,))
        orders = cur.fetchall()

    return render_template('view_customer.html', dues=dues, orders=orders, customer_id=customer_id)


@app.route('/customer_snapshot/<int:customer_id>', methods=['GET', 'POST'])
def customer_snapshot(customer_id):
    if 'user_id' not in session or session['role'] != 'shopkeeper':
        return redirect(url_for('login'))

    with connect_db() as con:
        cur = con.cursor()

        if request.method == 'POST':
            if 'paid_amount' in request.form:
                amount = float(request.form['paid_amount']) * -1  # store as negative
                cur.execute("INSERT INTO dues (customer_id, amount, date_time) VALUES (?, ?, ?)",
                            (customer_id, amount, datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
                cur.execute("INSERT INTO notifications (customer_id, message, date_time) VALUES (?, ?, ?)",
                            (customer_id, f"Payment received: ₹{-amount}", datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
                con.commit()

        cur.execute("SELECT amount, date_time FROM dues WHERE customer_id=?", (customer_id,))
        dues = cur.fetchall()
        cur.execute("SELECT items, status, date_time FROM orders WHERE customer_id=?", (customer_id,))
        orders = cur.fetchall()
        cur.execute("SELECT message, date_time FROM notifications WHERE customer_id=? ORDER BY date_time DESC LIMIT 5", (customer_id,))
        notifications = cur.fetchall()

    return render_template('customer_snapshot.html', dues=dues, orders=orders, notifications=notifications, customer_id=customer_id)


@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('dashboard.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully.', 'info')
    return redirect(url_for('login'))

if __name__ == '__main__':
    app.run(debug=True)