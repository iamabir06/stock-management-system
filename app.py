from flask import Flask, render_template, request, redirect, url_for
import sqlite3
from datetime import datetime

app = Flask(__name__)

DATABASE = "database.db"


def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            quantity INTEGER NOT NULL DEFAULT 0,
            price REAL NOT NULL DEFAULT 0,
            minimum_stock INTEGER NOT NULL DEFAULT 5
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            type TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            date TEXT NOT NULL,
            FOREIGN KEY (product_id) REFERENCES products(id)
        )
    """)

    # Add minimum_stock to an older database if it doesn't exist
    columns = conn.execute("PRAGMA table_info(products)").fetchall()
    column_names = [column["name"] for column in columns]

    if "minimum_stock" not in column_names:
        conn.execute(
            "ALTER TABLE products ADD COLUMN minimum_stock INTEGER NOT NULL DEFAULT 5"
        )

    conn.commit()
    conn.close()


@app.route("/")
def home():
    conn = get_db()

    total_products = conn.execute(
        "SELECT COUNT(*) FROM products"
    ).fetchone()[0]

    total_stock = conn.execute(
        "SELECT COALESCE(SUM(quantity), 0) FROM products"
    ).fetchone()[0]

    inventory_value = conn.execute(
        "SELECT COALESCE(SUM(quantity * price), 0) FROM products"
    ).fetchone()[0]

    low_stock = conn.execute(
        "SELECT COUNT(*) FROM products WHERE quantity <= minimum_stock"
    ).fetchone()[0]

    recent_products = conn.execute("""
        SELECT * FROM products
        ORDER BY id DESC
        LIMIT 5
    """).fetchall()

    conn.close()

    return render_template(
        "index.html",
        total_products=total_products,
        total_stock=total_stock,
        inventory_value=inventory_value,
        low_stock=low_stock,
        products=recent_products
    )


@app.route("/products")
def products():
    search = request.args.get("search", "").strip()

    conn = get_db()

    if search:
        product_list = conn.execute("""
            SELECT * FROM products
            WHERE name LIKE ? OR category LIKE ?
            ORDER BY id DESC
        """, (f"%{search}%", f"%{search}%")).fetchall()
    else:
        product_list = conn.execute("""
            SELECT * FROM products
            ORDER BY id DESC
        """).fetchall()

    conn.close()

    return render_template(
        "products.html",
        products=product_list,
        search=search
    )


@app.route("/add", methods=["GET", "POST"])
def add_product():
    if request.method == "POST":
        name = request.form["name"]
        category = request.form["category"]
        quantity = int(request.form["quantity"])
        price = float(request.form["price"])
        minimum_stock = int(request.form["minimum_stock"])

        conn = get_db()

        cursor = conn.execute("""
            INSERT INTO products
            (name, category, quantity, price, minimum_stock)
            VALUES (?, ?, ?, ?, ?)
        """, (name, category, quantity, price, minimum_stock))

        product_id = cursor.lastrowid

        if quantity > 0:
            conn.execute("""
                INSERT INTO transactions
                (product_id, type, quantity, date)
                VALUES (?, ?, ?, ?)
            """, (
                product_id,
                "Initial Stock",
                quantity,
                datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            ))

        conn.commit()
        conn.close()

        return redirect(url_for("products"))

    return render_template("add_product.html")


@app.route("/edit/<int:product_id>", methods=["GET", "POST"])
def edit_product(product_id):
    conn = get_db()

    product = conn.execute(
        "SELECT * FROM products WHERE id = ?",
        (product_id,)
    ).fetchone()

    if not product:
        conn.close()
        return redirect(url_for("products"))

    if request.method == "POST":
        name = request.form["name"]
        category = request.form["category"]
        price = float(request.form["price"])
        minimum_stock = int(request.form["minimum_stock"])

        conn.execute("""
            UPDATE products
            SET name = ?, category = ?, price = ?, minimum_stock = ?
            WHERE id = ?
        """, (
            name,
            category,
            price,
            minimum_stock,
            product_id
        ))

        conn.commit()
        conn.close()

        return redirect(url_for("products"))

    conn.close()

    return render_template(
        "edit_product.html",
        product=product
    )


@app.route("/delete/<int:product_id>")
def delete_product(product_id):
    conn = get_db()

    conn.execute(
        "DELETE FROM transactions WHERE product_id = ?",
        (product_id,)
    )

    conn.execute(
        "DELETE FROM products WHERE id = ?",
        (product_id,)
    )

    conn.commit()
    conn.close()

    return redirect(url_for("products"))


@app.route("/stock/<int:product_id>/<action>", methods=["POST"])
def update_stock(product_id, action):
    quantity = int(request.form["quantity"])

    if quantity <= 0:
        return redirect(url_for("products"))

    conn = get_db()

    product = conn.execute(
        "SELECT quantity FROM products WHERE id = ?",
        (product_id,)
    ).fetchone()

    if not product:
        conn.close()
        return redirect(url_for("products"))

    current_stock = product["quantity"]

    if action == "in":
        new_stock = current_stock + quantity
        transaction_type = "Stock In"

    elif action == "out":
        if quantity > current_stock:
            conn.close()
            return redirect(url_for("products"))

        new_stock = current_stock - quantity
        transaction_type = "Stock Out"

    else:
        conn.close()
        return redirect(url_for("products"))

    conn.execute(
        "UPDATE products SET quantity = ? WHERE id = ?",
        (new_stock, product_id)
    )

    conn.execute("""
        INSERT INTO transactions
        (product_id, type, quantity, date)
        VALUES (?, ?, ?, ?)
    """, (
        product_id,
        transaction_type,
        quantity,
        datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ))

    conn.commit()
    conn.close()

    return redirect(url_for("products"))


@app.route("/transactions")
def transactions():
    conn = get_db()

    transaction_list = conn.execute("""
        SELECT
            transactions.id,
            products.name,
            transactions.type,
            transactions.quantity,
            transactions.date
        FROM transactions
        JOIN products
        ON transactions.product_id = products.id
        ORDER BY transactions.id DESC
    """).fetchall()

    conn.close()

    return render_template(
        "transactions.html",
        transactions=transaction_list
    )


if __name__ == "__main__":
    init_db()
    app.run(debug=True)