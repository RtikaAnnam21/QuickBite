from flask import (
    Flask, render_template, request, redirect,
    url_for, flash, session
)
import sqlite3
import os
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "quickbite_secret_key"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "canteen.db")


# --------------------------------
# DATABASE CONNECTION
# --------------------------------

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


# --------------------------------
# CREATE TABLES
# --------------------------------

def create_table():
    conn = get_db_connection()

    # STUDENTS TABLE
    conn.execute("""
        CREATE TABLE IF NOT EXISTS students (
            student_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            phone TEXT,
            password TEXT NOT NULL
        )
    """)

    # ADMINS TABLE
    conn.execute("""
        CREATE TABLE IF NOT EXISTS admins (
            admin_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            phone TEXT,
            password TEXT NOT NULL
        )
    """)

    # FOOD ITEMS TABLE
    conn.execute("""
        CREATE TABLE IF NOT EXISTS food_items (
            food_id INTEGER PRIMARY KEY AUTOINCREMENT,
            food_name TEXT NOT NULL,
            price REAL NOT NULL,
            category TEXT,
            description TEXT,
            image TEXT,
            availability TEXT DEFAULT 'Available'
        )
    """)

# ADD IMAGE COLUMN TO OLDER FOOD_ITEMS TABLE
    food_columns = [
        row["name"]
        for row in conn.execute(
            "PRAGMA table_info(food_items)"
        ).fetchall()
    ]

    if "image" not in food_columns:
        conn.execute(
            "ALTER TABLE food_items ADD COLUMN image TEXT"
        ) 

    # ORDERS TABLE
    conn.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            order_id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            order_date TEXT DEFAULT CURRENT_TIMESTAMP,
            pickup_time TEXT NOT NULL,
            total_amount REAL NOT NULL,
            order_status TEXT DEFAULT 'Pending',
            token_no TEXT UNIQUE,
            FOREIGN KEY (student_id)
                REFERENCES students(student_id)
        )
    """)

    # ORDER DETAILS TABLE
    conn.execute("""
        CREATE TABLE IF NOT EXISTS order_details (
            detail_id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            food_id INTEGER,
            food_name TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            price REAL NOT NULL,
            subtotal REAL NOT NULL,
            FOREIGN KEY (order_id)
                REFERENCES orders(order_id),
            FOREIGN KEY (food_id)
                REFERENCES food_items(food_id)
        )
    """)

    # ADD TOKEN COLUMN TO AN OLDER ORDERS TABLE
    columns = [
        row["name"]
        for row in conn.execute(
            "PRAGMA table_info(orders)"
        ).fetchall()
    ]

    if "token_no" not in columns:
        conn.execute(
            "ALTER TABLE orders ADD COLUMN token_no TEXT"
        )

    # GENERATE TOKENS FOR OLD ORDERS
    conn.execute("""
        UPDATE orders
        SET token_no = 'T' || printf('%04d', order_id)
        WHERE token_no IS NULL
    """)
# PAYMENTS TABLE
    conn.execute("""
        CREATE TABLE IF NOT EXISTS payments (
            payment_id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER UNIQUE NOT NULL,
            amount REAL NOT NULL,
            payment_method TEXT DEFAULT 'Demo',
            payment_status TEXT NOT NULL,
            transaction_id TEXT UNIQUE,
            payment_date TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (order_id)
                REFERENCES orders(order_id)
        )
    """)

    conn.commit()
    conn.close()


# --------------------------------
# HOME PAGE
# --------------------------------

@app.route("/")
def index():
    return render_template("index.html")


# --------------------------------
# STUDENT ACCESS PAGE
# --------------------------------

@app.route("/student_access")
def student_access():
    return render_template("student_access.html")


# --------------------------------
# STUDENT REGISTRATION
# --------------------------------

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")

        if not name or not email or not password:
            flash("Please fill all required fields.")
            return redirect(url_for("register"))

        hashed_password = generate_password_hash(password)

        conn = get_db_connection()

        try:
            conn.execute("""
                INSERT INTO students (name, email, phone, password)
                VALUES (?, ?, ?, ?)
            """, (name, email, phone, hashed_password))

            conn.commit()
            flash("Registration successful! Please login.")

        except sqlite3.IntegrityError:
            flash("Email already registered.")

        finally:
            conn.close()

        return redirect(url_for("login"))

    return render_template("register.html")


# --------------------------------
# STUDENT LOGIN
# --------------------------------

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        conn = get_db_connection()

        student = conn.execute("""
            SELECT * FROM students WHERE email = ?
        """, (email,)).fetchone()

        conn.close()

        if student and check_password_hash(
            student["password"], password
        ):
            session["student_id"] = student["student_id"]
            session["student_name"] = student["name"]

            return redirect(url_for("student_dashboard"))

        flash("Invalid email or password.")

    return render_template("login.html")


# --------------------------------
# STUDENT DASHBOARD
# --------------------------------

@app.route("/student-dashboard")
def student_dashboard():

    if "student_id" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()

    foods = conn.execute("""
        SELECT * FROM food_items
        ORDER BY food_id DESC
    """).fetchall()

    conn.close()

    return render_template(
        "student-dashboard.html",
        foods=foods
    )

# --------------------------------
# ADD FOOD TO CART
# --------------------------------

@app.route("/add-to-cart", methods=["POST"])
def add_to_cart():

    if "student_id" not in session:
        return redirect(url_for("login"))

    food_id = request.form.get("food_id")
    quantity = request.form.get("quantity", "1")

    try:
        food_id = int(food_id)
        quantity = int(quantity)
    except (ValueError, TypeError):
        flash("Invalid food item or quantity.")
        return redirect(url_for("student_dashboard"))

    if quantity < 1 or quantity > 20:
        flash("Quantity must be between 1 and 20.")
        return redirect(url_for("student_dashboard"))

    conn = get_db_connection()

    food = conn.execute("""
        SELECT * FROM food_items
        WHERE food_id = ?
    """, (food_id,)).fetchone()

    conn.close()

    if not food or food["availability"] != "Available":
        flash("Food item is not available.")
        return redirect(url_for("student_dashboard"))

    cart = session.get("cart", {})

    key = str(food_id)
    new_quantity = cart.get(key, 0) + quantity

    if new_quantity > 20:
        flash("Maximum quantity allowed is 20.")
        return redirect(url_for("student_dashboard"))

    cart[key] = new_quantity

    session["cart"] = cart

    flash("Food added to cart successfully!")
    return redirect(url_for("view_cart"))


# --------------------------------
# VIEW SHOPPING CART
# --------------------------------

@app.route("/cart")
def view_cart():

    if "student_id" not in session:
        return redirect(url_for("login"))

    cart = session.get("cart", {})
    cart_items = []
    total_amount = 0

    conn = get_db_connection()

    for food_id, quantity in cart.items():

        food = conn.execute("""
            SELECT * FROM food_items
            WHERE food_id = ?
        """, (food_id,)).fetchone()

        if food and food["availability"] == "Available":

            subtotal = food["price"] * quantity

            cart_items.append({
                "food_id": food["food_id"],
                "food_name": food["food_name"],
                "price": food["price"],
                "quantity": quantity,
                "subtotal": subtotal
            })

            total_amount += subtotal

    conn.close()

    return render_template(
        "cart.html",
        cart_items=cart_items,
        total_amount=total_amount
    )


# --------------------------------
# UPDATE CART QUANTITY
# --------------------------------

@app.route("/update-cart", methods=["POST"])
def update_cart():

    if "student_id" not in session:
        return redirect(url_for("login"))

    food_id = request.form.get("food_id")
    quantity = request.form.get("quantity")

    try:
        food_id = int(food_id)
        quantity = int(quantity)
    except (ValueError, TypeError):
        flash("Invalid quantity.")
        return redirect(url_for("view_cart"))

    cart = session.get("cart", {})
    key = str(food_id)

    if key not in cart:
        flash("Food item not found in cart.")
        return redirect(url_for("view_cart"))

    if quantity == 0:
        cart.pop(key)
    elif 1 <= quantity <= 20:
        cart[key] = quantity
    else:
        flash("Quantity must be between 1 and 20.")
        return redirect(url_for("view_cart"))

    session["cart"] = cart

    flash("Cart updated successfully.")
    return redirect(url_for("view_cart"))


# --------------------------------
# REMOVE ITEM FROM CART
# --------------------------------

@app.route("/remove-from-cart/<int:food_id>", methods=["POST"])
def remove_from_cart(food_id):

    if "student_id" not in session:
        return redirect(url_for("login"))

    cart = session.get("cart", {})

    cart.pop(str(food_id), None)

    session["cart"] = cart

    flash("Item removed from cart.")
    return redirect(url_for("view_cart"))


# CHECKOUT PAGE
@app.route("/checkout")
def checkout():
    if "student_id" not in session:
        return redirect(url_for("login"))

    cart = session.get("cart", {})
    if not cart:
        flash("Your cart is empty.")
        return redirect(url_for("view_cart"))

    conn = get_db_connection()
    cart_items = []
    total_amount = 0

    for food_id, quantity in cart.items():
        food = conn.execute(
            "SELECT * FROM food_items WHERE food_id = ?",
            (food_id,)
        ).fetchone()

        if not food or food["availability"] != "Available":
            conn.close()
            flash("One or more food items are unavailable.")
            return redirect(url_for("view_cart"))

        subtotal = food["price"] * quantity

        cart_items.append({
            "food_id": food["food_id"],
            "food_name": food["food_name"],
            "price": food["price"],
            "quantity": quantity,
            "subtotal": subtotal
        })

        total_amount += subtotal

    conn.close()

    return render_template(
        "checkout.html",
        cart_items=cart_items,
        total_amount=total_amount
    )


# CONFIRM PAYMENT
@app.route("/confirm-payment", methods=["POST"])
def confirm_payment():
    if "student_id" not in session:
        return redirect(url_for("login"))

    cart = session.get("cart", {})
    pickup_time = request.form.get("pickup_time", "").strip()
    payment_method = request.form.get("payment_method", "")

    if not cart or not pickup_time:
        flash("Please select pickup time and add food items.")
        return redirect(url_for("checkout"))

    if payment_method not in ["Demo", "Cash"]:
        flash("Please select a valid payment method.")
        return redirect(url_for("checkout"))

    conn = get_db_connection()

    try:
        total_amount = 0
        cart_items = []

        for food_id, quantity in cart.items():
            food = conn.execute(
                "SELECT * FROM food_items WHERE food_id = ?",
                (food_id,)
            ).fetchone()

            quantity = int(quantity)

            if not food or food["availability"] != "Available":
                raise ValueError("A selected food item is unavailable.")

            if quantity < 1 or quantity > 20:
                raise ValueError("Invalid quantity.")

            subtotal = food["price"] * quantity
            total_amount += subtotal

            cart_items.append({
                "food_id": food["food_id"],
                "food_name": food["food_name"],
                "price": food["price"],
                "quantity": quantity,
                "subtotal": subtotal
            })

        cursor = conn.execute("""
            INSERT INTO orders
            (student_id, pickup_time, total_amount, order_status)
            VALUES (?, ?, ?, 'Pending')
        """, (session["student_id"], pickup_time, total_amount))

        order_id = cursor.lastrowid
        token_no = "T" + str(order_id).zfill(4)

        conn.execute(
            "UPDATE orders SET token_no = ? WHERE order_id = ?",
            (token_no, order_id)
        )

        for item in cart_items:
            conn.execute("""
                INSERT INTO order_details
                (order_id, food_id, food_name, quantity, price, subtotal)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                order_id,
                item["food_id"],
                item["food_name"],
                item["quantity"],
                item["price"],
                item["subtotal"]
            ))

        if payment_method == "Demo":
            payment_status = "Successful (Demo)"
            transaction_id = "DEMO" + str(order_id).zfill(6)
        else:
            payment_status = "Pending"
            transaction_id = "CASH" + str(order_id).zfill(6)

        conn.execute("""
            INSERT INTO payments
            (order_id, amount, payment_method, payment_status, transaction_id)
            VALUES (?, ?, ?, ?, ?)
        """, (
            order_id,
            total_amount,
            payment_method,
            payment_status,
            transaction_id
        ))

        conn.commit()
        session.pop("cart", None)

        if payment_method == "Demo":
            flash("Demo payment successful! Your token is " + token_no)
        else:
            flash("Order placed! Pay cash at pickup. Your token is " + token_no)

        return redirect(url_for("student_orders"))

    except (ValueError, TypeError) as error:
        conn.rollback()
        flash(str(error))
        return redirect(url_for("view_cart"))

    except Exception:
        conn.rollback()
        flash("Unable to process your order. Please try again.")
        return redirect(url_for("view_cart"))

    finally:
        conn.close()
# --------------------------------
# PLACE ORDER
# --------------------------------

@app.route("/place-order", methods=["POST"])
def place_order():

    if "student_id" not in session:
        return redirect(url_for("login"))

    food_id = request.form.get("food_id")
    quantity = request.form.get("quantity", "1")
    pickup_time = request.form.get("pickup_time", "").strip()

    try:
        quantity = int(quantity)
    except ValueError:
        flash("Please enter a valid quantity.")
        return redirect(url_for("student_dashboard"))

    if quantity <= 0 or not pickup_time:
        flash("Please enter a valid quantity and pickup time.")
        return redirect(url_for("student_dashboard"))

    conn = get_db_connection()

    food = conn.execute("""
        SELECT * FROM food_items
        WHERE food_id = ?
    """, (food_id,)).fetchone()

    if not food or food["availability"] != "Available":
        conn.close()
        flash("This food item is not available.")
        return redirect(url_for("student_dashboard"))

    price = food["price"]
    subtotal = price * quantity

    cursor = conn.execute("""
        INSERT INTO orders
        (student_id, pickup_time, total_amount, order_status)
        VALUES (?, ?, ?, 'Pending')
    """, (
        session["student_id"],
        pickup_time,
        subtotal
    ))

    order_id = cursor.lastrowid

    # CREATE UNIQUE TOKEN NUMBER
    token_no = f"T{order_id:04d}"

    conn.execute("""
        UPDATE orders
        SET token_no = ?
        WHERE order_id = ?
    """, (token_no, order_id))

    conn.execute("""
        INSERT INTO order_details
        (order_id, food_id, food_name, quantity, price, subtotal)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        order_id,
        food["food_id"],
        food["food_name"],
        quantity,
        price,
        subtotal
    ))

    conn.commit()
    conn.close()

    flash(f"Order placed successfully! Your token number is {token_no}.")
    return redirect(url_for("student_orders"))


# --------------------------------
# STUDENT ORDER HISTORY
# --------------------------------

@app.route("/student-orders")
def student_orders():

    if "student_id" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()

    orders = conn.execute("""
        SELECT
            orders.*,
            payments.payment_status
        FROM orders
        LEFT JOIN payments
        ON orders.order_id = payments.order_id
        WHERE orders.student_id = ?
        ORDER BY orders.order_id DESC
    """, (session["student_id"],)).fetchall()

    order_items = {}

    for order in orders:
        items = conn.execute("""
            SELECT *
            FROM order_details
            WHERE order_id = ?
        """, (order["order_id"],)).fetchall()

        order_items[order["order_id"]] = items

    conn.close()

    return render_template(
        "student_orders.html",
        orders=orders,
        order_items=order_items
    )

# CANCEL STUDENT ORDER
@app.route("/cancel-order/<int:order_id>", methods=["POST"])
def cancel_order(order_id):
    if "student_id" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()

    try:
        order = conn.execute("""
            SELECT * FROM orders
            WHERE order_id = ? AND student_id = ?
        """, (order_id, session["student_id"])).fetchone()

        if not order:
            flash("Order not found.")
            return redirect(url_for("student_orders"))

        if order["order_status"] != "Pending":
            flash("Only pending orders can be cancelled.")
            return redirect(url_for("student_orders"))

        conn.execute("""
            UPDATE orders
            SET order_status = 'Cancelled'
            WHERE order_id = ?
        """, (order_id,))

        conn.execute("""
            UPDATE payments
            SET payment_status = CASE
                WHEN payment_method = 'Demo' THEN 'Reversed (Demo)'
                WHEN payment_method = 'Cash' THEN 'Cancelled'
                ELSE payment_status
            END
            WHERE order_id = ?
        """, (order_id,))

        conn.commit()
        flash("Order cancelled successfully.")

    except Exception:
        conn.rollback()
        flash("Unable to cancel this order.")

    finally:
        conn.close()

    return redirect(url_for("student_orders"))
# --------------------------------
# STUDENT LOGOUT
# --------------------------------

@app.route("/logout")
def logout():
    session.pop("student_id", None)
    session.pop("student_name", None)
    return redirect(url_for("index"))


# --------------------------------
# ADMIN REGISTRATION
# --------------------------------

@app.route("/admin_register", methods=["GET", "POST"])
def admin_register():

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")

        if not name or not email or not password:
            flash("Please fill all required fields.")
            return redirect(url_for("admin_register"))

        hashed_password = generate_password_hash(password)

        conn = get_db_connection()

        try:
            conn.execute("""
                INSERT INTO admins (name, email, phone, password)
                VALUES (?, ?, ?, ?)
            """, (name, email, phone, hashed_password))

            conn.commit()
            flash("Admin registration successful. Please login.")

        except sqlite3.IntegrityError:
            flash("Admin email already registered.")

        finally:
            conn.close()

        return redirect(url_for("admin_login"))

    return render_template("admin_register.html")


# --------------------------------
# ADMIN LOGIN
# --------------------------------

@app.route("/admin_login", methods=["GET", "POST"])
def admin_login():

    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        conn = get_db_connection()

        admin = conn.execute("""
            SELECT * FROM admins WHERE email = ?
        """, (email,)).fetchone()

        conn.close()

        if admin and check_password_hash(
            admin["password"], password
        ):
            session["admin_id"] = admin["admin_id"]
            session["admin_name"] = admin["name"]

            return redirect(url_for("admin_dashboard"))

        flash("Invalid admin email or password.")

    return render_template("admin_login.html")


# --------------------------------
# ADMIN DASHBOARD
# --------------------------------

@app.route("/admin-dashboard")
def admin_dashboard():

    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    conn = get_db_connection()

    # Total Students
    student_count = conn.execute(
        "SELECT COUNT(*) FROM students"
    ).fetchone()[0]

    # Total Admins
    admin_count = conn.execute(
        "SELECT COUNT(*) FROM admins"
    ).fetchone()[0]

    # Total Food Items
    food_count = conn.execute(
        "SELECT COUNT(*) FROM food_items"
    ).fetchone()[0]

    conn.close()

    return render_template(
        "admin-dashboard.html",
        student_count=student_count,
        admin_count=admin_count,
        food_count=food_count
    )

# --------------------------------
# ADMIN PROFILE
# --------------------------------

@app.route("/admin-profile")
def admin_profile():

    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    conn = get_db_connection()

    admin = conn.execute("""
        SELECT * FROM admins
        WHERE admin_id = ?
    """, (session["admin_id"],)).fetchone()

    conn.close()

    return render_template(
        "admin_profile.html",
        admin=admin
    )


# --------------------------------
# VIEW ALL STUDENTS
# --------------------------------

@app.route("/admin-students")
def admin_students():

    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    conn = get_db_connection()

    students = conn.execute("""
        SELECT * FROM students
        ORDER BY student_id DESC
    """).fetchall()

    conn.close()

    return render_template(
        "admin_students.html",
        students=students
    )


# --------------------------------
# VIEW FOOD ITEMS
# --------------------------------

@app.route("/admin-foods")
def admin_foods():

    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    conn = get_db_connection()

    foods = conn.execute("""
        SELECT * FROM food_items
        ORDER BY food_id DESC
    """).fetchall()

    conn.close()

    return render_template(
        "admin_foods.html",
        foods=foods
    )


# --------------------------------
# ADD FOOD ITEM
# --------------------------------

@app.route("/admin-add-food", methods=["GET", "POST"])
def admin_add_food():

    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    if request.method == "POST":

        food_name = request.form.get("food_name", "").strip()
        price = request.form.get("price", "0")
        category = request.form.get("category", "")
        description = request.form.get("description", "")
        image = request.form.get("image", "")
        availability = request.form.get("availability", "Available")

        try:
            price = float(price)
            if price < 0:
                raise ValueError
        except ValueError:
            flash("Please enter a valid price.")
            return redirect(url_for("admin_add_food"))

        if not food_name:
            flash("Food name is required.")
            return redirect(url_for("admin_add_food"))

        conn = get_db_connection()

        conn.execute("""
            INSERT INTO food_items
            (food_name, price, category, description, image, availability)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            food_name,
            price,
            category,
            description,
            image,
            availability
        ))

        conn.commit()
        conn.close()

        flash("Food item added successfully.")
        return redirect(url_for("admin_foods"))

    return render_template("admin_add_food.html")


# --------------------------------
# EDIT FOOD ITEM
# --------------------------------

@app.route("/admin-edit-food/<int:food_id>", methods=["GET", "POST"])
def admin_edit_food(food_id):

    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    conn = get_db_connection()

    food = conn.execute("""
        SELECT * FROM food_items
        WHERE food_id = ?
    """, (food_id,)).fetchone()

    if not food:
        conn.close()
        flash("Food item not found.")
        return redirect(url_for("admin_foods"))

    if request.method == "POST":

        food_name = request.form.get("food_name", "").strip()
        price = request.form.get("price", "0")
        category = request.form.get("category", "")
        description = request.form.get("description", "")
        image = request.form.get("image", "")
        availability = request.form.get("availability", "Available")

        try:
            price = float(price)
            if price < 0:
                raise ValueError
        except ValueError:
            conn.close()
            flash("Please enter a valid price.")
            return redirect(
                url_for("admin_edit_food", food_id=food_id)
            )

        conn.execute("""
            UPDATE food_items
            SET food_name = ?,
                price = ?,
                category = ?,
                description = ?,
                image = ?,
                availability = ?
            WHERE food_id = ?
        """, (
            food_name,
            price,
            category,
            description,
            image,
            availability,
            food_id
        ))

        conn.commit()
        conn.close()

        flash("Food item updated successfully.")
        return redirect(url_for("admin_foods"))

    conn.close()

    return render_template(
        "admin_edit_food.html",
        food=food
    )


# --------------------------------
# DELETE FOOD ITEM
# --------------------------------

@app.route("/admin-delete-food/<int:food_id>", methods=["POST"])
def admin_delete_food(food_id):

    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    conn = get_db_connection()

    try:
        food = conn.execute("""
            SELECT food_id FROM food_items
            WHERE food_id = ?
        """, (food_id,)).fetchone()

        if not food:
            flash("Food item not found.")
            return redirect(url_for("admin_foods"))

        conn.execute("""
            DELETE FROM food_items
            WHERE food_id = ?
        """, (food_id,))

        conn.commit()
        flash("Food item deleted successfully.")

    except Exception:
        conn.rollback()
        flash("This food item cannot be deleted because it may be linked to existing orders.")

    finally:
        conn.close()

    return redirect(url_for("admin_foods"))
# --------------------------------
# ADMIN MANAGE ORDERS
# --------------------------------

@app.route("/admin-orders")
def admin_orders():

    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    conn = get_db_connection()

    orders = conn.execute("""
        SELECT
            orders.*,
            students.name AS student_name,
            students.phone AS student_phone,
            payments.payment_method,
            payments.payment_status,
            payments.transaction_id,
            payments.payment_date
        FROM orders
        JOIN students
        ON orders.student_id = students.student_id
        LEFT JOIN payments
        ON orders.order_id = payments.order_id
        ORDER BY orders.order_id DESC
    """).fetchall()

    conn.close()

    return render_template(
        "admin_orders.html",
        orders=orders
    )

# --------------------------------
# ADMIN MARK PAYMENT AS PAID
# --------------------------------

@app.route("/admin-mark-payment/<int:order_id>", methods=["POST"])
def admin_mark_payment(order_id):

    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    conn = get_db_connection()

    try:
        result = conn.execute("""
            UPDATE payments
            SET payment_status = 'Paid'
            WHERE order_id = ?
            AND payment_method = 'Cash'
            AND payment_status = 'Pending'
            AND EXISTS (
                SELECT 1 FROM orders
                WHERE orders.order_id = payments.order_id
                AND orders.order_status != 'Cancelled'
            )
        """, (order_id,))

        conn.commit()

        if result.rowcount > 0:
            flash("Cash payment marked as Paid successfully.")
        else:
            flash("Payment could not be updated.")

    except Exception:
        conn.rollback()
        flash("Unable to update payment status.")

    finally:
        conn.close()

    return redirect(url_for("admin_orders"))

# --------------------------------
# ADMIN ORDER DETAILS
# --------------------------------

@app.route("/admin-order-details/<int:order_id>")
def admin_order_details(order_id):

    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    conn = get_db_connection()

    order = conn.execute("""
        SELECT
            orders.*,
            students.name AS student_name,
            students.phone AS student_phone
        FROM orders
        JOIN students
        ON orders.student_id = students.student_id
        WHERE orders.order_id = ?
    """, (order_id,)).fetchone()

    items = conn.execute("""
        SELECT * FROM order_details
        WHERE order_id = ?
    """, (order_id,)).fetchall()

    conn.close()

    if not order:
        flash("Order not found.")
        return redirect(url_for("admin_orders"))

    return render_template(
        "admin_order_details.html",
        order=order,
        items=items
    )


# --------------------------------
# UPDATE ORDER STATUS BY ADMIN
# --------------------------------

@app.route("/admin-update-order/<int:order_id>", methods=["POST"])
def admin_update_order(order_id):

    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    status = request.form.get("order_status", "")

    allowed_statuses = [
        "Pending",
        "Preparing",
        "Ready",
        "Completed",
        "Cancelled"
    ]

    if status not in allowed_statuses:
        flash("Invalid order status.")
        return redirect(url_for("admin_orders"))

    conn = get_db_connection()

    conn.execute("""
        UPDATE orders
        SET order_status = ?
        WHERE order_id = ?
    """, (status, order_id))

    conn.commit()
    conn.close()

    flash("Order status updated.")
    return redirect(url_for("admin_orders"))


# --------------------------------
# FOOD PROVIDER DASHBOARD
# --------------------------------

@app.route("/food-provider")
def food_provider():

    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    search_token = request.args.get("token", "").strip()

    conn = get_db_connection()

    if search_token:
        orders = conn.execute("""
            SELECT orders.*,
                   students.name AS student_name,
                   students.phone AS student_phone
            FROM orders
            JOIN students
            ON orders.student_id = students.student_id
            WHERE orders.token_no = ?
            ORDER BY orders.order_id DESC
        """, (search_token,)).fetchall()
    else:
        orders = conn.execute("""
            SELECT orders.*,
                   students.name AS student_name,
                   students.phone AS student_phone
            FROM orders
            JOIN students
            ON orders.student_id = students.student_id
            ORDER BY orders.order_id DESC
        """).fetchall()

    order_items = {}

    for order in orders:
        items = conn.execute("""
            SELECT * FROM order_details
            WHERE order_id = ?
        """, (order["order_id"],)).fetchall()

        order_items[order["order_id"]] = items

    conn.close()

    return render_template(
        "food_provider.html",
        orders=orders,
        order_items=order_items,
        search_token=search_token
    )


# --------------------------------
# FOOD PROVIDER UPDATE ORDER STATUS
# --------------------------------

@app.route("/food-provider-update/<int:order_id>", methods=["POST"])
def food_provider_update(order_id):

    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    status = request.form.get("order_status", "")

    allowed_statuses = [
        "Preparing",
        "Ready",
        "Completed"
    ]

    if status not in allowed_statuses:
        flash("Invalid order status.")
        return redirect(url_for("food_provider"))

    conn = get_db_connection()

    conn.execute("""
        UPDATE orders
        SET order_status = ?
        WHERE order_id = ?
    """, (status, order_id))

    conn.commit()
    conn.close()

    flash("Order status updated successfully.")
    return redirect(url_for("food_provider"))


# --------------------------------
# ADMIN LOGOUT
# --------------------------------

@app.route("/admin_logout")
def admin_logout():

    session.pop("admin_id", None)
    session.pop("admin_name", None)

    return redirect(url_for("index"))


# --------------------------------
# RUN APPLICATION
# --------------------------------

if __name__ == "__main__":
    create_table()
    app.run(debug=True)