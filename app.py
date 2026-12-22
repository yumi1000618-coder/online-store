import streamlit as st
import sqlite3
import hashlib
from datetime import datetime
from openai import OpenAI

st.set_page_config(page_title="AI Online Store", page_icon="🛍️", layout="wide")
DB_NAME = "online_store.db"
GEMINI_OPENAI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
MODEL_CANDIDATES = [
    "gemini-helium",
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
]

def get_conn():
    return sqlite3.connect(DB_NAME)

def hash_pw(pw):
    return hashlib.sha256(pw.encode()).hexdigest()

def init_db():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL)")
    cur.execute("CREATE TABLE IF NOT EXISTS products (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, description TEXT, price REAL NOT NULL, inventory INTEGER NOT NULL DEFAULT 0)")
    cur.execute("CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL, total REAL NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL)")
    cur.execute("CREATE TABLE IF NOT EXISTS order_items (id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER NOT NULL, product_id INTEGER NOT NULL, product_name TEXT NOT NULL, quantity INTEGER NOT NULL, price REAL NOT NULL)")
    if not cur.execute("SELECT id FROM users WHERE username = 'admin'").fetchone():
        cur.execute("INSERT INTO users (username, password, role) VALUES (?, ?, ?)", ("admin", hash_pw("admin123"), "admin"))
    if cur.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
        cur.executemany("INSERT INTO products (name, description, price, inventory) VALUES (?, ?, ?, ?)", [
            ("Classic T-Shirt", "Comfortable cotton T-shirt", 499, 20),
            ("Hoodie", "Warm and comfortable hoodie", 899, 15),
            ("Sneakers", "Everyday casual sneakers", 1299, 10),
            ("Backpack", "Simple school backpack", 699, 12)
        ])
    conn.commit()
    conn.close()

init_db()

for k, v in [("logged_in", False), ("username", ""), ("role", ""), ("cart", {}), ("chat_messages", [])]:
    if k not in st.session_state:
        st.session_state[k] = v

def get_products():
    conn = get_conn()
    rows = conn.execute("SELECT id, name, description, price, inventory FROM products ORDER BY id").fetchall()
    conn.close()
    return rows

def logout():
    for k, v in [("logged_in", False), ("username", ""), ("role", ""), ("cart", {}), ("chat_messages", [])]:
        st.session_state[k] = v
    st.rerun()

def login_page():
    st.title("🛍️ AI Online Store")
    t1, t2 = st.tabs(["🔐 Login", "📝 Create Account"])
    with t1:
        u = st.text_input("Username", key="lu")
        p = st.text_input("Password", type="password", key="lp")
        if st.button("Login", use_container_width=True):
            conn = get_conn()
            user = conn.execute("SELECT username, role FROM users WHERE username=? AND password=?", (u, hash_pw(p))).fetchone()
            conn.close()
            if user:
                st.session_state.logged_in, st.session_state.username, st.session_state.role = True, user[0], user[1]
                st.rerun()
            else:
                st.error("Incorrect username or password.")
        st.info("Demo Admin: admin / admin123")
    with t2:
        nu = st.text_input("New Username", key="nu")
        np = st.text_input("New Password", type="password", key="np")
        cp = st.text_input("Confirm Password", type="password", key="cp")
        if st.button("Create Account", use_container_width=True):
            if not nu or not np or np != cp:
                st.error("Invalid input or passwords do not match.")
            else:
                conn = get_conn()
                try:
                    conn.execute("INSERT INTO users (username, password, role) VALUES (?, ?, 'customer')", (nu, hash_pw(np)))
                    conn.commit()
                    st.success("Account created! Please login.")
                except sqlite3.IntegrityError:
                    st.error("Username already exists.")
                finally:
                    conn.close()

def show_products():
    st.header("🛍️ Products")
    cols = st.columns(2)
    for i, (pid, name, desc, price, inv) in enumerate(get_products()):
        with cols[i % 2]:
            with st.container(border=True):
                st.subheader(name)
                st.write(desc)
                st.write(f"💰 Price: **NT$ {price:.0f}** | 📦 Stock: **{inv}**")
                if inv > 0:
                    qty = st.number_input("Qty", 1, inv, 1, key=f"q_{pid}")
                    if st.button("Add to Cart 🛒", key=f"a_{pid}", use_container_width=True):
                        cur_q = st.session_state.cart.get(pid, 0)
                        if cur_q + qty <= inv:
                            st.session_state.cart[pid] = cur_q + qty
                            st.success("Added!")
                        else:
                            st.error("Not enough stock.")
                else:
                    st.error("❌ Out of stock")

def show_cart_and_checkout():
    st.header("🛒 Cart & Checkout")
    if not st.session_state.cart:
        st.info("Your cart is empty.")
        return
    pdict = {p[0]: p for p in get_products()}
    total = 0
    for pid, qty in list(st.session_state.cart.items()):
        if pid in pdict:
            _, name, _, price, _ = pdict[pid]
            total += price * qty
            c1, c2, c3 = st.columns([3, 2, 1])
            c1.write(f"**{name}** (x{qty})")
            c2.write(f"NT$ {price * qty:.0f}")
            if c3.button("Remove", key=f"r_{pid}"):
                del st.session_state.cart[pid]
                st.rerun()
    st.divider()
    st.subheader(f"Total: NT$ {total:.0f}")
    pay = st.selectbox("Payment Method", ["Credit Card", "Debit Card", "Cash on Delivery"])
    if st.button("Complete Order 💳", use_container_width=True):
        conn = get_conn()
        cur = conn.cursor()
        try:
            for pid, qty in st.session_state.cart.items():
                row = cur.execute("SELECT name, price, inventory FROM products WHERE id=?", (pid,)).fetchone()
                if not row or qty > row[2]:
                    raise Exception("Stock insufficient.")
            cur.execute("INSERT INTO orders (username, total, status, created_at) VALUES (?, ?, 'Completed', ?)", (st.session_state.username, total, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
            oid = cur.lastrowid
            for pid, qty in st.session_state.cart.items():
                name, price = cur.execute("SELECT name, price FROM products WHERE id=?", (pid,)).fetchone()
                cur.execute("INSERT INTO order_items (order_id, product_id, product_name, quantity, price) VALUES (?, ?, ?, ?, ?)", (oid, pid, name, qty, price))
                cur.execute("UPDATE products SET inventory = inventory - ? WHERE id=?", (qty, pid))
            conn.commit()
            st.session_state.cart = {}
            st.success(f"🎉 Order #{oid} completed! ({pay})")
        except Exception as e:
            conn.rollback()
            st.error(f"Order failed: {e}")
        finally:
            conn.close()

def show_order_history():
    st.header("📜 Order History")
    conn = get_conn()
    if st.session_state.role == "admin":
        orders = conn.execute(
            "SELECT id, username, total, status, created_at FROM orders ORDER BY id DESC"
        ).fetchall()
    else:
        orders = conn.execute(
            "SELECT id, username, total, status, created_at FROM orders WHERE username=? ORDER BY id DESC",
            (st.session_state.username,),
        ).fetchall()

    if not orders:
        conn.close()
        st.info("No completed orders yet.")
        return

    for oid, uname, total, status, created_at in orders:
        title = f"Order #{oid} — NT$ {total:.0f} | {status} | {created_at}"
        if st.session_state.role == "admin":
            title += f" (User: {uname})"
        with st.expander(title):
            items = conn.execute(
                "SELECT product_name, quantity, price FROM order_items WHERE order_id=?",
                (oid,),
            ).fetchall()
            for pname, qty, price in items:
                st.write(f"- **{pname}** × {qty} — NT$ {price * qty:.0f}")
    conn.close()

def ask_gemini(question):
    if "GEMINI_API_KEY" not in st.secrets:
        return "AI 暫時無法使用，請在 Streamlit Secrets 設定 GEMINI_API_KEY。"

    store_data = "\n".join([
        f"- {n}: {d} | Price: NT$ {p:.0f} | Stock: {inv}"
        for _, n, d, p, inv in get_products()
    ])
    prompt = (
        f"You are an online store AI assistant. Use ONLY this database:\n{store_data}\n"
        "Rules: Never invent items/prices/stock. If missing, say unavailable. "
        "If stock is 0, say out of stock. Recommend in-stock items. "
        "Reply in the user's language."
    )
    client = OpenAI(
        api_key=st.secrets["GEMINI_API_KEY"],
        base_url=GEMINI_OPENAI_BASE_URL,
    )

    last_error = None
    for model_name in MODEL_CANDIDATES:
        try:
            res = client.chat.completions.create(
                model=model_name,
                messages=[
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": question},
                ],
            )
            return res.choices[0].message.content
        except Exception as e:
            last_error = e
            if "404" in str(e) or "NOT_FOUND" in str(e):
                continue
            return f"AI 暫時無法使用（模型：{model_name}，錯誤：{e}）"

    return f"AI 暫時無法使用，候選模型皆回傳 404（最後錯誤：{last_error}）。"

def ai_chatbot():
    st.header("🤖 AI Shopping Assistant")
    st.info("Try: 'Do you have Sneakers in stock?' or 'Recommend something warm'")
    for m in st.session_state.chat_messages:
        with st.chat_message(m["role"]):
            st.write(m["content"])
    if q := st.chat_input("Ask about products, prices, stock..."):
        st.session_state.chat_messages.append({"role": "user", "content": q})
        st.chat_message("user").write(q)
        with st.chat_message("assistant"):
            with st.spinner("Checking database..."):
                ans = ask_gemini(q)
                st.write(ans)
                st.session_state.chat_messages.append({"role": "assistant", "content": ans})

def admin_tools():
    st.header("📦 Manage Products")
    with st.form("add_p"):
        n, d = st.text_input("Name"), st.text_area("Description")
        p, inv = st.number_input("Price", 0.0, value=100.0), st.number_input("Inventory", 0, value=10)
        if st.form_submit_button("Add Product") and n:
            conn = get_conn()
            conn.execute("INSERT INTO products (name, description, price, inventory) VALUES (?, ?, ?, ?)", (n, d, p, inv))
            conn.commit()
            conn.close()
            st.rerun()
    for pid, n, d, p, inv in get_products():
        with st.expander(f"{n} — NT$ {p:.0f} (Stock: {inv})"):
            nn, nd = st.text_input("Name", n, key=f"n_{pid}"), st.text_area("Desc", d, key=f"d_{pid}")
            np, ni = st.number_input("Price", 0.0, value=float(p), key=f"p_{pid}"), st.number_input("Stock", 0, value=int(inv), key=f"i_{pid}")
            c1, c2 = st.columns(2)
            if c1.button("Save", key=f"s_{pid}"):
                conn = get_conn()
                conn.execute("UPDATE products SET name=?, description=?, price=?, inventory=? WHERE id=?", (nn, nd, np, ni, pid))
                conn.commit()
                conn.close()
                st.rerun()
            if c2.button("Delete", key=f"del_{pid}"):
                conn = get_conn()
                conn.execute("DELETE FROM products WHERE id=?", (pid,))
                conn.commit()
                conn.close()
                st.rerun()

if not st.session_state.logged_in:
    login_page()
else:
    st.title(f"🛍️ AI Online Store — Welcome, {st.session_state.username}!")
    tabs = [
        "🛍️ Products",
        "🛒 Cart & Checkout",
        "📜 Order History",
        "🤖 AI Shopping Assistant",
    ]
    if st.session_state.role == "admin":
        tabs.append("👑 Admin Manage")
    menu = st.radio("Menu", tabs, horizontal=True)
    st.divider()
    if menu == "🛍️ Products":
        show_products()
    elif menu == "🛒 Cart & Checkout":
        show_cart_and_checkout()
    elif menu == "📜 Order History":
        show_order_history()
    elif menu == "🤖 AI Shopping Assistant":
        ai_chatbot()
    elif menu == "👑 Admin Manage":
        admin_tools()
    st.divider()
    if st.button("🚪 Logout"):
        logout()
