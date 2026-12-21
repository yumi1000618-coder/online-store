import streamlit as st
import sqlite3
import hashlib
from datetime import datetime
from openai import OpenAI

# =========================
# Page Settings
# =========================

st.set_page_config(
    page_title="AI Online Store",
    page_icon="🛍️",
    layout="wide"
)

DB_NAME = "online_store.db"


# =========================
# Database
# =========================

def get_connection():
    return sqlite3.connect(DB_NAME)


def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()


def init_database():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT,
            price REAL NOT NULL,
            inventory INTEGER NOT NULL DEFAULT 0
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            total REAL NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            product_name TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            price REAL NOT NULL
        )
    """)

    cur.execute("SELECT id FROM users WHERE username = ?", ("admin",))
    if cur.fetchone() is None:
        cur.execute(
            "INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
            ("admin", hash_password("admin123"), "admin")
        )

    cur.execute("SELECT COUNT(*) FROM products")
    if cur.fetchone()[0] == 0:
        products = [
            ("Classic T-Shirt", "Comfortable cotton T-shirt", 499, 20),
            ("Hoodie", "Warm and comfortable hoodie", 899, 15),
            ("Sneakers", "Everyday casual sneakers", 1299, 10),
            ("Backpack", "Simple school backpack", 699, 12)
        ]
        cur.executemany(
            "INSERT INTO products (name, description, price, inventory) VALUES (?, ?, ?, ?)",
            products
        )

    conn.commit()
    conn.close()


init_database()


# =========================
# Session State
# =========================

if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
if "username" not in st.session_state:
    st.session_state.username = ""
if "role" not in st.session_state:
    st.session_state.role = ""
if "cart" not in st.session_state:
    st.session_state.cart = {}
if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = []


# =========================
# Login & Register
# =========================

def login_user(username, password):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT username, role FROM users WHERE username = ? AND password = ?",
        (username, hash_password(password))
    )
    user = cur.fetchone()
    conn.close()

    if user:
        st.session_state.logged_in = True
        st.session_state.username = user[0]
        st.session_state.role = user[1]
        return True
    return False


def register_user(username, password):
    if not username or not password:
        return False, "Username and password cannot be empty."

    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
            (username, hash_password(password), "customer")
        )
        conn.commit()
        return True, "Account created successfully!"
    except sqlite3.IntegrityError:
        return False, "Username already exists."
    finally:
        conn.close()


def logout():
    st.session_state.logged_in = False
    st.session_state.username = ""
    st.session_state.role = ""
    st.session_state.cart = {}
    st.session_state.chat_messages = []
    st.rerun()


def login_page():
    st.title("🛍️ AI Online Store")
    st.write("Welcome to our AI-powered online shopping website!")

    login_tab, register_tab = st.tabs(["🔐 Login", "📝 Create Account"])

    with login_tab:
        st.subheader("Login")
        username = st.text_input("Username", key="login_username")
        password = st.text_input("Password", type="password", key="login_password")

        if st.button("Login", use_container_width=True):
            if login_user(username, password):
                st.success("Login successful!")
                st.rerun()
            else:
                st.error("Incorrect username or password.")

        st.info("Demo Admin Account: username = admin, password = admin123")

    with register_tab:
        st.subheader("Create Customer Account")
        new_username = st.text_input("New Username", key="new_username")
        new_password = st.text_input("New Password", type="password", key="new_password")
        confirm_password = st.text_input("Confirm Password", type="password", key="confirm_password")

        if st.button("Create Account", use_container_width=True):
            if new_password != confirm_password:
                st.error("Passwords do not match.")
            else:
                success, message = register_user(new_username, new_password)
                if success:
                    st.success(message)
                else:
                    st.error(message)


# =========================
# Products & Cart
# =========================

def get_products():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, name, description, price, inventory FROM products ORDER BY id")
    products = cur.fetchall()
    conn.close()
    return products


def show_products():
    st.header("🛍️ Products")
    products = get_products()

    if not products:
        st.info("No products available.")
        return

    cols = st.columns(2)
    for index, product in enumerate(products):
        product_id, name, description, price, inventory = product
        with cols[index % 2]:
            with st.container(border=True):
                st.subheader(name)
                st.write(description)
                st.write(f"💰 Price: **NT$ {price:.0f}**")

                if inventory > 0:
                    st.write(f"📦 Stock: **{inventory}**")
                    quantity = st.number_input(
                        "Quantity",
                        min_value=1,
                        max_value=inventory,
                        value=1,
                        key=f"quantity_{product_id}"
                    )

                    if st.button("Add to Cart 🛒", key=f"add_{product_id}", use_container_width=True):
                        current = st.session_state.cart.get(product_id, 0)
                        if current + quantity <= inventory:
                            st.session_state.cart[product_id] = current + quantity
                            st.success("Added to cart!")
                        else:
                            st.error("Not enough inventory.")
                else:
                    st.error("❌ Out of stock")


def show_cart():
    st.header("🛒 Shopping Cart")
    cart = st.session_state.cart

    if not cart:
        st.info("Your cart is empty.")
        return

    products = get_products()
    product_dict = {product[0]: product for product in products}
    total = 0

    for product_id, quantity in list(cart.items()):
        if product_id not in product_dict:
            continue

        product = product_dict[product_id]
        name = product[1]
        price = product[3]
        subtotal = price * quantity
        total += subtotal

        col1, col2, col3, col4 = st.columns([3, 1, 1, 1])
        with col1:
            st.write(f"**{name}**")
        with col2:
            st.write(f"NT$ {price:.0f}")
        with col3:
            st.write(f"Qty: {quantity}")
        with col4:
            if st.button("Remove", key=f"remove_{product_id}"):
                del st.session_state.cart[product_id]
                st.rerun()

    st.divider()
    st.subheader(f"Total: NT$ {total:.0f}")


# =========================
# Checkout & Orders
# =========================

def checkout():
    st.header("💳 Checkout")

    if not st.session_state.cart:
        st.info("Your cart is empty.")
        return

    products = get_products()
    product_dict = {product[0]: product for product in products}
    total = 0

    for product_id, quantity in st.session_state.cart.items():
        product = product_dict.get(product_id)
        if not product:
            continue

        name = product[1]
        price = product[3]
        inventory = product[4]

        if quantity > inventory:
            st.error(f"{name} only has {inventory} left.")
            return

        total += price * quantity

    st.subheader(f"Total: NT$ {total:.0f}")

    payment = st.selectbox(
        "Payment Method",
        ["Credit Card", "Debit Card", "Cash on Delivery"]
    )

    if st.button("Complete Order 💳", use_container_width=True):
        conn = get_connection()
        cur = conn.cursor()

        try:
            for product_id, quantity in st.session_state.cart.items():
                cur.execute("SELECT name, price, inventory FROM products WHERE id = ?", (product_id,))
                product = cur.fetchone()

                if not product:
                    raise Exception("Product not found.")

                name, price, inventory = product
                if quantity > inventory:
                    raise Exception(f"Not enough stock for {name}.")

