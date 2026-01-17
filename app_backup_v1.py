import streamlit as st
import sqlite3
import pandas as pd
import altair as alt
from datetime import datetime

import hashlib

# --- Configuration & Database ---

DB_FILE = 'inventorya.db'

def get_connection():
    conn = sqlite3.connect(DB_FILE)
    return conn

# --- Security & Utils ---
def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def verify_password(stored_password, provided_password):
    # Check if stored is hash (64 chars hex)
    if len(stored_password) == 64:
        return stored_password == hash_password(provided_password)
    else:
        # Legacy plain text component - Auto-migrate if we could, but for now just check equality
        # Better: if match, return True (Caller should handle migration if possible, or just allow)
        return stored_password == provided_password

def log_activity(user, action, details):
    try:
        conn = get_connection()
        c = conn.cursor()
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        c.execute("INSERT INTO activity_log (user, action, timestamp, details) VALUES (?, ?, ?, ?)", 
                  (user, action, timestamp, details))
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Log Error: {e}")

def init_db():
    conn = get_connection()
    c = conn.cursor()
    
    # Products table
    c.execute('''
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            sku TEXT UNIQUE NOT NULL,
            price REAL,
            cost REAL DEFAULT 0.0
        )
    ''')
    
    # Simple migration: check if cost column exists, if not, add it.
    try:
        c.execute('SELECT cost FROM products LIMIT 1')
    except sqlite3.OperationalError:
        c.execute('ALTER TABLE products ADD COLUMN cost REAL DEFAULT 0.0')
        print("Migrated: Added 'cost' column to products table.")
    
    # Inventory table
    c.execute('''
        CREATE TABLE IF NOT EXISTS inventory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            branch_name TEXT NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER DEFAULT 0,
            FOREIGN KEY(product_id) REFERENCES products(id),
            UNIQUE(branch_name, product_id)
        )
    ''')

    # Transfer Orders table
    c.execute('''
        CREATE TABLE IF NOT EXISTS transfer_orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            from_branch TEXT NOT NULL,
            to_branch TEXT NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            status TEXT DEFAULT 'PENDING',
            created_at TEXT NOT NULL,
            FOREIGN KEY(product_id) REFERENCES products(id)
        )
    ''')
    
    c.execute('''
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            type TEXT NOT NULL,
            from_branch TEXT,
            to_branch TEXT,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            FOREIGN KEY(product_id) REFERENCES products(id)
        )
    ''')
    
    
    # Sales Tickets (Headers)
    c.execute('''
        CREATE TABLE IF NOT EXISTS sales_tickets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticket_ref TEXT NOT NULL,
            branch TEXT NOT NULL,
            customer_name TEXT,
            total_amount REAL,
            discount REAL,
            final_amount REAL,
            payment_method TEXT,
            date TEXT NOT NULL,
            note TEXT
        )
    ''')
    
    
    # Customers
    c.execute('''
        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            phone TEXT,
            email TEXT
        )
    ''')

    # --- Commission System Tables ---
    
    # Employees
    c.execute('''
        CREATE TABLE IF NOT EXISTS employees (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            role TEXT,
            active INTEGER DEFAULT 1
        )
    ''')
    
    # Monthly Targets (Flexible Key-Value for categories or global)
    # target_type: 'TOTAL', 'UPT', 'CAT_XCOM', 'CAT_ALU', etc.
    c.execute('''
        CREATE TABLE IF NOT EXISTS monthly_targets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER,
            month_str TEXT, -- YYYY-MM
            target_type TEXT,
            target_value REAL
        )
    ''')
    
    # KPI Scores
    c.execute('''
        CREATE TABLE IF NOT EXISTS kpi_scores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER,
            month_str TEXT,
            score REAL
        )
    ''')
    
    # Sales Items (For Commission Category Tracking)
    c.execute('''
        CREATE TABLE IF NOT EXISTS sales_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticket_ref TEXT,
            product_id INTEGER,
            product_name TEXT,
            category TEXT,
            quantity INTEGER,
            price REAL,
            total REAL
        )
    ''')
    
    # Users (Login)
    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            password TEXT NOT NULL,
            role TEXT NOT NULL
        )
    ''')
    
    # Expenses
    c.execute('''
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            branch TEXT,
            description TEXT,
            amount REAL,
            category TEXT,
            date TEXT,
            user TEXT
        )
    ''')
    
    # Activity Log (New)
    c.execute('''
        CREATE TABLE IF NOT EXISTS activity_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user TEXT,
            action TEXT,
            timestamp TEXT,
            details TEXT
        )
    ''')
    
    # --- Schema Migrations (Add Columns) ---
    try:
        c.execute("ALTER TABLE products ADD COLUMN category TEXT")
    except:
        pass # Already exists
        
    try:
        c.execute("ALTER TABLE sales_tickets ADD COLUMN employee_id INTEGER")
    except:
        pass
        
    try:
        c.execute("ALTER TABLE employees ADD COLUMN branch TEXT")
    except:
        pass
    
    conn.commit()
    conn.close()

def seed_data():
    conn = get_connection()
    c = conn.cursor()
    
    # Seed Admin User
    c.execute("SELECT username FROM users WHERE username='admin'")
    if not c.fetchone():
        # Default password: admin
        hashed_admin = hash_password('admin')
        c.execute("INSERT INTO users (username, password, role) VALUES ('admin', ?, 'Admin')", (hashed_admin,))
    
    # Check if products exist
    c.execute('SELECT COUNT(*) FROM products')
    if c.fetchone()[0] == 0:
        products = [
            ('Widget A', 'WA001', 10.0, 5.0, 'Xcom'),
            ('Widget B', 'WB002', 20.0, 10.0, 'ALU'),
            ('Gadget X', 'GX001', 50.0, 25.0, 'Nstick'),
            ('Gadget Y', 'GY002', 100.0, 40.0, 'STS')
        ]
        c.executemany('INSERT INTO products (name, sku, price, cost, category) VALUES (?, ?, ?, ?, ?)', products)
    
    conn.commit()
    conn.close()

# --- Data Handling Functions ---

def get_products():
    conn = get_connection()
    df = pd.read_sql('SELECT * FROM products', conn)
    conn.close()
    return df

def get_inventory(branch=None):
    conn = get_connection()
    query = '''
        SELECT p.name, p.sku, i.branch_name, i.quantity 
        FROM inventory i
        JOIN products p ON i.product_id = p.id
    '''
    if branch:
        query += f" WHERE i.branch_name = '{branch}'"
    
    df = pd.read_sql(query, conn)
    conn.close()
    return df

def add_product(name, sku, price, cost=0.0, conn=None):
    should_close = False
    if conn is None:
        conn = get_connection()
        should_close = True
        
    c = conn.cursor()
    try:
        c.execute('INSERT INTO products (name, sku, price, cost) VALUES (?, ?, ?, ?)', (name, sku, price, cost))
        if should_close:
            conn.commit()
            log_activity(st.session_state.get('username', 'System'), 'ADD_PRODUCT', f"Added {name} ({sku})")
            st.success(f"Product '{name}' added successfully!")
    except sqlite3.IntegrityError:
        pass # Handle silently or let caller handle
        # st.error("Error: SKU already exists.") 
    except Exception as e:
        st.error(f"Error: {e}")
    finally:
        if should_close:
            conn.close()

def update_stock(branch, product_id, quantity, transaction_type, from_branch=None, to_branch=None, conn=None, mode='ADD'):
    # This function handles simple Add/Deduct. 
    # For transfers, we might call this twice or handle specifically.
    # Quantity can be negative for deduction.
    
    should_close = False
    if conn is None:
        conn = get_connection()
        should_close = True
        
    c = conn.cursor()
    
    # UPSERT Logic
    if mode == 'SET':
        sql = '''
            INSERT INTO inventory (branch_name, product_id, quantity) 
            VALUES (?, ?, ?)
            ON CONFLICT(branch_name, product_id) 
            DO UPDATE SET quantity = excluded.quantity
        '''
    else:
        # Default ADD/DEDUCT
        sql = '''
            INSERT INTO inventory (branch_name, product_id, quantity) 
            VALUES (?, ?, ?)
            ON CONFLICT(branch_name, product_id) 
            DO UPDATE SET quantity = quantity + excluded.quantity
        '''

    c.execute(sql, (branch, product_id, quantity))
    
    # Log transaction
    trans_date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c.execute('''
        INSERT INTO transactions (date, type, from_branch, to_branch, product_id, quantity)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (trans_date, transaction_type, from_branch if from_branch else branch, to_branch, product_id, abs(quantity)))
    
    if should_close:
        conn.commit()
        # Log Activity
        try:
             # Try to get username, might be background or bulk
             user = 'System'
             if 'username' in st.session_state: user = st.session_state['username']
             
             if 'BULK' not in transaction_type:
                  log_activity(user, 'UPDATE_STOCK', f"{branch}: {transaction_type} Product {product_id} Qty {quantity}")
        except: pass
        conn.close()

def transfer_stock(product_id, qty, from_branch, to_branch):
    # Deduct from source
    conn = get_connection()
    c = conn.cursor()
    
    # Check source availability
    c.execute('SELECT quantity FROM inventory WHERE branch_name = ? AND product_id = ?', (from_branch, product_id))
    res = c.fetchone()
    if not res or res[0] < qty:
        st.error("Insufficient stock in source branch.")
        conn.close()
        return

    conn.close()
    
    # Proceed
    update_stock(to_branch, product_id, qty, 'TRANSFER_IN', from_branch=from_branch, to_branch=to_branch)
    st.success("Transfer completed successfully!")

def create_transfer_order(product_id, qty, from_branch, to_branch):
    conn = get_connection()
    c = conn.cursor()
    
    # Check source availability
    c.execute('SELECT quantity FROM inventory WHERE branch_name = ? AND product_id = ?', (from_branch, product_id))
    res = c.fetchone()
    if not res or res[0] < qty:
        st.error("Insufficient stock in source branch.")
        conn.close()
        return None

    # Deduct from source immediately
    try:
        # Create Order
        created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        c.execute('''
            INSERT INTO transfer_orders (from_branch, to_branch, product_id, quantity, status, created_at)
            VALUES (?, ?, ?, ?, 'PENDING', ?)
        ''', (from_branch, to_branch, product_id, qty, created_at))
        order_id = c.lastrowid
        conn.commit()
        conn.close()
        
        # Deduct Stock
        update_stock(from_branch, product_id, -qty, 'TRANSFER_OUT_PENDING', from_branch=from_branch, to_branch=to_branch)
        
        return order_id
        
    except Exception as e:
        st.error(f"Error creating transfer order: {e}")
        conn.close()
        return None

def get_transfer_order(order_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute('''
        SELECT t.id, t.from_branch, t.to_branch, p.name, p.sku, t.product_id, t.quantity, t.status 
        FROM transfer_orders t
        JOIN products p ON t.product_id = p.id
        WHERE t.id = ?
    ''', (order_id,))
    order = c.fetchone()
    conn.close()
    return order

def complete_transfer_order(order_id):
    order = get_transfer_order(order_id)
    if not order:
        st.error("Order not found.")
        return
    
    if order[7] != 'PENDING': # Status index
        st.error(f"Order is already {order[7]}.")
        return

    to_branch = order[2]
    product_id = order[5]
    qty = order[6]
    from_branch = order[1]

    # Add to destination
    update_stock(to_branch, product_id, qty, 'TRANSFER_IN_COMPLETED', from_branch=from_branch, to_branch=to_branch)
    
    # Update Status
    conn = get_connection()
    c = conn.cursor()
    c.execute("UPDATE transfer_orders SET status = 'COMPLETED' WHERE id = ?", (order_id,))
    conn.commit()
    conn.close()
    
    st.success(f"Transfer Order #{order_id} received successfully!")

def delete_stock(branch, product_ids):
    if not product_ids:
        return
        
    conn = get_connection()
    c = conn.cursor()
    try:
        placeholders = ','.join('?' for _ in product_ids)
        # Delete from inventory for this branch
        query = f"DELETE FROM inventory WHERE branch_name = ? AND product_id IN ({placeholders})"
        c.execute(query, (branch, *product_ids))
        conn.commit()
        log_activity(st.session_state.get('username', 'Admin'), 'DELETE_STOCK', f"Deleted {len(product_ids)} items from {branch}")
        st.success(f"Deleted {len(product_ids)} items from stock.")
    except Exception as e:
        st.error(f"Error deleting stock: {e}")
    finally:
        conn.close()

def add_customer(name, phone, email):
    conn = get_connection()
    c = conn.cursor()
    c.execute("INSERT INTO customers (name, phone, email) VALUES (?, ?, ?)", (name, phone, email))
    conn.commit()
    conn.close()

def get_customers():
    conn = get_connection()
    df = pd.read_sql("SELECT name, phone FROM customers", conn)
    conn.close()
    return df

# --- Commission Helpers ---
def add_employee(name, role, branch):
    conn = get_connection()
    c = conn.cursor()
    c.execute("INSERT INTO employees (name, role, branch) VALUES (?, ?, ?)", (name, role, branch))
    conn.commit()
    conn.close()
    log_activity(st.session_state.get('username', 'Admin'), 'ADD_EMPLOYEE', f"Added {name} ({role})")

def get_employees(branch_filter=None):
    conn = get_connection()
    if branch_filter:
        df = pd.read_sql(f"SELECT id, name, role, branch FROM employees WHERE active=1 AND branch='{branch_filter}'", conn)
    else:
        df = pd.read_sql("SELECT id, name, role, branch FROM employees WHERE active=1", conn)
    conn.close()
    return df

def set_target(emp_id, month, t_type, value):
    conn = get_connection()
    c = conn.cursor()
    # Upsert logic for target
    c.execute("DELETE FROM monthly_targets WHERE employee_id=? AND month_str=? AND target_type=?", (emp_id, month, t_type))
    c.execute("INSERT INTO monthly_targets (employee_id, month_str, target_type, target_value) VALUES (?, ?, ?, ?)", (emp_id, month, t_type, value))
    conn.commit()
    conn.close()
    log_activity(st.session_state.get('username', 'Admin'), 'SET_TARGET', f"Set target {t_type}={value} for Emp {emp_id}")

def set_kpi(emp_id, month, score):
    conn = get_connection()
    c = conn.cursor()
    c.execute("DELETE FROM kpi_scores WHERE employee_id=? AND month_str=?", (emp_id, month))
    c.execute("INSERT INTO kpi_scores (employee_id, month_str, score) VALUES (?, ?, ?)", (emp_id, month, score))
    conn.commit()
    conn.close()
    log_activity(st.session_state.get('username', 'Admin'), 'SET_KPI', f"Set KPI {score} for Emp {emp_id}")


# --- Login Logic ---
def login_screen():
    st.subheader("🔐 Stock Control App Login")
    
    username = st.text_input("Username")
    password = st.text_input("Password", type="password")
    
    if st.button("Login"):
        conn = get_connection()
        c = conn.cursor()
        c.execute("SELECT password, role FROM users WHERE username=?", (username,))
        result = c.fetchone()
        
        if result:
            stored_password = result[0]
            role = result[1]
            if verify_password(stored_password, password):
                # Login Success
                st.success(f"Welcome, {username}!")
                st.session_state['logged_in'] = True
                st.session_state['user_role'] = role
                st.session_state['username'] = username # Store username for logs
                
                # Auto-Migrate to Hash if legacy
                if len(stored_password) != 64:
                    new_hash = hash_password(password)
                    c.execute("UPDATE users SET password=? WHERE username=?", (new_hash, username))
                    conn.commit()
                    print(f"Migrated user {username} to hashed password.")
                
                conn.close()
                st.rerun()
            else:
                conn.close()
                st.error("Invalid credentials")
        else:
            conn.close()
            st.error("Invalid credentials")

# --- Main App ---

def main():
    st.set_page_config(page_title="Al Ahram Home", layout="wide")
    
    # Initialize DB
    init_db()
    seed_data()
    
    # --- THEME INJECTION (Al Ahram Red) ---
    st.markdown("""
    <style>
        /* Sidebar Background */
        [data-testid="stSidebar"] {
            background-color: #CA1F3D;
        }
        /* Sidebar Text & Headers */
        [data-testid="stSidebar"] h1, [data-testid="stSidebar"] h2, [data-testid="stSidebar"] h3, 
        [data-testid="stSidebar"] span, [data-testid="stSidebar"] label, [data-testid="stSidebar"] div {
            color: white !important;
        }
        /* Sidebar Separator */
        [data-testid="stSidebar"] hr {
            border-color: white;
        }
        
        /* Main Headers (H1, H2, H3) - Red Brand Color */
        h1, h2, h3, h4 {
            color: #CA1F3D !important;
        }
        
        /* Primary Buttons */
        div.stButton > button {
            background-color: #CA1F3D;
            color: white;
            border-color: #CA1F3D;
        }
        div.stButton > button:hover {
            background-color: #A01830;
            color: white;
            border-color: #A01830;
        }
        div.stButton > button:active {
            background-color: #A01830;
            color: white;
        }
        
        /* Metric Labels/Values */
        [data-testid="stMetricLabel"] {
            color: #555;
        }
        [data-testid="stMetricValue"] {
            color: #CA1F3D;
        }
    </style>
    """, unsafe_allow_html=True)
    
    # --- Auth Check (DISABLED) ---
    # if 'logged_in' not in st.session_state:
    #    st.session_state['logged_in'] = False
    #    st.session_state['user_role'] = None
        
    # if not st.session_state['logged_in']:
    #    login_screen()
    #    return

    # --- Auto-Login as Admin ---
    if 'logged_in' not in st.session_state or not st.session_state['logged_in']:
        st.session_state['logged_in'] = True
        st.session_state['user_role'] = 'Admin' # Default to Admin for full access
        st.session_state['username'] = 'admin'


    # --- Authenticated App ---
    user_role = st.session_state['user_role']
    
    # Sidebar
    st.sidebar.markdown("# 🏠 AL-AHRAM HOME")
    st.sidebar.markdown(f"**Role:** {user_role}", unsafe_allow_html=True)
    st.sidebar.divider()
    # st.sidebar.header(f"📦 Stock Control ({user_role})")
    locations = ['AAA WH', 'AAA WH 2', 'Sekka', 'Bakos', 'Zegio', 'Gaber', 'Hanovil', 'Ready WH']
    
    # --- Dynamic Branch Loading (Updates 'locations' with DB branches) ---
    try:
        conn = get_connection()
        db_branches = pd.read_sql("SELECT DISTINCT branch_name FROM inventory", conn)['branch_name'].tolist()
        conn.close()
        # Merge and Unique
        locations = sorted(list(set(locations).union(set(db_branches))))
    except:
        pass # Fallback to hardcoded
        
    selected_branch = st.sidebar.selectbox("Select Current Location", locations)
    
    # Role-Based Menu
    menu_options = ["Dashboard", "Sales (POS)"] # Everyone gets these (Dash is view only for cashier)
    
    if user_role == 'Admin' or user_role == 'Manager':
        menu_options.extend(["Add Product", "Receive Stock", "Transfer Stock", "Manage Stock", "Expenses", "Daily Sales Upload", "HR & Commissions", "Bulk Stock Upload", "Barcode Generator"])
    
    if user_role == 'Admin':
        menu_options.append("User Management")
        menu_options.append("Audit Log")
        menu_options.append("Database Backup")
    # Cashiers can also add Expenses (e.g. cleaning supplies)
    # Cashiers can also add Expenses (e.g. cleaning supplies)
    if user_role == 'Cashier' and "Expenses" not in menu_options:
         menu_options.append("Expenses")
    
    # Ensure navigation state matches valid options
    if 'nav_selection' not in st.session_state:
        st.session_state['nav_selection'] = menu_options[0]
    elif st.session_state['nav_selection'] not in menu_options:
         st.session_state['nav_selection'] = menu_options[0]

    page = st.sidebar.radio("Go to", menu_options, key="nav_selection")
    
    
    # --- Pages ---
    
    if page == "Dashboard":
        st.subheader(f"📊 Dashboard - {selected_branch}")
        
        conn = get_connection()
        
        # 1. KPI Cards
        # Sales Data (Join items with products to get cost)
        df_sales_metrics = pd.read_sql(f'''
            SELECT st.date, st.final_amount, si.quantity, p.cost, si.total as item_rev
            FROM sales_tickets st
            JOIN sales_items si ON st.ticket_ref = si.ticket_ref
            LEFT JOIN products p ON si.product_id = p.id
            WHERE st.branch = '{selected_branch}'
        ''', conn)
        
        # Expenses Data
        df_expenses_metrics = pd.read_sql(f"SELECT amount, date FROM expenses WHERE branch='{selected_branch}'", conn)
        
        # Calculations
        if not df_sales_metrics.empty:
            total_revenue = df_sales_metrics['item_rev'].sum()
            # Handle NaN cost and ensure float type to avoid downcasting warnings
            df_sales_metrics['cost'] = pd.to_numeric(df_sales_metrics['cost'], errors='coerce').fillna(0.0)
            total_cogs = (df_sales_metrics['quantity'] * df_sales_metrics['cost']).sum()
            gross_profit = total_revenue - total_cogs
        else:
            total_revenue = 0
            total_cogs = 0
            gross_profit = 0
            
        total_expenses = df_expenses_metrics['amount'].sum() if not df_expenses_metrics.empty else 0
        net_profit = gross_profit - total_expenses
        
        # Display KPIs
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Total Revenue", f"${total_revenue:,.2f}")
        k2.metric("Gross Profit", f"${gross_profit:,.2f}")
        k3.metric("Expenses", f"${total_expenses:,.2f}", delta_color="inverse")
        k4.metric("Net Profit", f"${net_profit:,.2f}", delta=f"${net_profit:,.2f}")
        
        st.divider()
        
        # 2. Charts
        c_chart1, c_chart2 = st.columns(2)
        
        with c_chart1:
            st.write("#### Sales Trend (Daily)")
            if not df_sales_metrics.empty:
                df_sales_metrics['day'] = df_sales_metrics['date'].astype(str).str.slice(0, 10)
                daily_sales = df_sales_metrics.groupby('day')['item_rev'].sum().reset_index()
                
                chart = alt.Chart(daily_sales).mark_bar().encode(
                    x='day',
                    y='item_rev',
                    tooltip=['day', 'item_rev']
                ).interactive()
                st.altair_chart(chart, width="stretch")
            else:
                st.info("No sales data.")

        with c_chart2:
            st.write("#### Top Categories")
            df_cats = pd.read_sql(f'''
                SELECT si.category, SUM(si.total) as revenue
                FROM sales_items si
                JOIN sales_tickets st ON si.ticket_ref = st.ticket_ref
                WHERE st.branch = '{selected_branch}'
                GROUP BY si.category
            ''', conn)
            
            if not df_cats.empty:
                 pie = alt.Chart(df_cats).mark_arc().encode(
                     theta='revenue',
                     color='category',
                     tooltip=['category', 'revenue']
                 )
                 st.altair_chart(pie, width="stretch")
            else:
                 st.info("No category data.")

        st.divider()
        c_kpi1, c_kpi2 = st.columns(2)
        with c_kpi1:
            st.write("#### Low Stock Alerts (< 10)")
            df_stock = pd.read_sql(f'''
                SELECT p.name, p.sku, i.quantity, p.category 
                FROM inventory i 
                JOIN products p ON i.product_id = p.id 
                WHERE i.branch_name = '{selected_branch}' AND i.quantity < 10
            ''', conn)
            
            if not df_stock.empty:
                st.dataframe(df_stock.style.map(lambda x: 'color: red' if isinstance(x, int) and x<10 else '', subset=['quantity']), hide_index=True)
            else:
                st.success("No items low on stock.")

        with c_kpi2:
             st.write("#### 💀 Dead Stock (No Sales 30 Days)")
             # Logic: Products in inventory for this branch BUT NOT in transactions (of type POS_SALE or similar) in last 30 days
             # We look at ALL transactions for the product globally or branch specific? Usually Branch specific.
             # Let's say dead stock at THIS branch.
             df_dead = pd.read_sql(f'''
                SELECT p.name, p.sku, i.quantity
                FROM inventory i
                JOIN products p ON i.product_id = p.id
                WHERE i.branch_name = '{selected_branch}' AND i.quantity > 0
                AND p.id NOT IN (
                    SELECT product_id FROM transactions 
                    WHERE from_branch = '{selected_branch}' 
                    AND date >= date('now', '-30 days')
                )
             ''', conn)
             if not df_dead.empty:
                 st.dataframe(df_dead, hide_index=True)
             else:
                 st.info("Great! No dead stock found.")

        conn.close()


    elif page == "Add Product":
        st.subheader("➕ Add New Product")
        with st.form("add_product_form"):
            name = st.text_input("Product Name")
            sku = st.text_input("Product Code (SKU)")
            col1, col2 = st.columns(2)
            with col1:
                cost = st.number_input("Cost Price", min_value=0.0, step=0.01)
            with col2:
                price = st.number_input("Selling Price", min_value=0.0, step=0.01)
            
            quantity = st.number_input("Initial Quantity", min_value=0, step=1, value=0)
            branch = st.selectbox("Branch", locations)
            category = st.selectbox("Category (Commission)", ["Xcom", "ALU", "Nstick", "STS", "Other"])
            
            submitted = st.form_submit_button("Add Product")
            
            if submitted:
                if name and sku and price > 0:
                    try:
                        conn = get_connection()
                        # Assuming add_product is updated to handle initial stock and branch
                        # Or, we call add_product and then update_stock
                        # For this change, we'll assume add_product is modified or a new helper is used.
                        # If add_product only adds product, then we need to add stock separately.
                        # Let's assume add_product now handles initial stock and branch.
                        # NOTE: The original add_product signature is (name, sku, price, cost).
                        # This change implies a new or modified add_product function.
                        # For faithful execution, I'll call the original add_product and then update stock.
                        
                        # First, add the product
                        c = conn.cursor()
                        c.execute("INSERT INTO products (name, sku, price, cost) VALUES (?, ?, ?, ?)", (name, sku, price, cost))
                        product_id = c.lastrowid # Get the ID of the newly inserted product
                        
                        # Then, add initial stock to the specified branch
                        if quantity > 0:
                            c.execute("INSERT INTO inventory (product_id, branch_name, quantity) VALUES (?, ?, ?) ON CONFLICT(product_id, branch_name) DO UPDATE SET quantity = quantity + EXCLUDED.quantity", (product_id, branch, quantity))
                        
                        # Update Category
                        c.execute("UPDATE products SET category = ? WHERE id = ?", (category, product_id))
                        conn.commit()
                        conn.close()
                        st.success(f"Product '{name}' added to {branch} with {quantity} units successfully!")
                    except Exception as e:
                        st.error(f"Error adding product: {e}")
                else:
                    st.error("Please fill in all required fields (Name, Product Code, Selling Price > 0).")
        
        st.write("### Existing Products")
        st.dataframe(get_products())

    elif page == "Receive Stock":
        st.subheader("📥 Receive Stock (Existing Product)")
        st.write(f"Adding stock to **{selected_branch}**")
        
        tab1, tab2 = st.tabs(["Direct Stock Add", "Receive Transfer Order"])
        
        with tab1:
            st.write("#### Add New Stock Manually")
            products = get_products()
            if products.empty:
                st.warning("No products defined. Add products first.")
            else:
                # Create a display column
                products['display'] = products['sku'] + " - " + products['name']
                
                selected_product_str = st.selectbox("Select Product (Search by Code or Name)", products['display'])
                
                # Get ID based on selection
                pid = products[products['display'] == selected_product_str]['id'].values[0]
                
                qty = st.number_input("Quantity", min_value=1, step=1)
                
                if st.button("Add Stock"):
                    update_stock(selected_branch, pid, qty, 'RECEIVE')
                    st.success(f"Added {qty} units to {selected_branch}")
                    
        with tab2:
            st.write("#### Receive Incoming Transfer")
            
            if "found_order" not in st.session_state:
                st.session_state["found_order"] = None
                
            col_search1, col_search2 = st.columns([3, 1])
            with col_search1:
                order_id_input = st.number_input("Enter Transfer Order Number", min_value=1, step=1, key="order_search_input")
            with col_search2:
                if st.button("Find Order"):
                    order = get_transfer_order(order_id_input)
                    if order:
                        st.session_state["found_order"] = order
                    else:
                        st.session_state["found_order"] = None
                        st.error("Order not found.")
            
            if st.session_state["found_order"]:
                order = st.session_state["found_order"]
                # Verify destination branch matches selected branch
                if order[2] != selected_branch:
                    st.error(f"This order is intended for '{order[2]}', but you are currently at '{selected_branch}'.")
                elif order[7] != 'PENDING':
                     st.warning(f"This order is already {order[7]}.")
                else:
                    st.success("Order Found")
                    st.write(f"**From:** {order[1]}")
                    st.write(f"**Product:** {order[4]} - {order[3]}")
                    st.write(f"**Quantity:** {order[6]}")
                    st.write(f"**Date:** {order[8] if len(order) > 8 else 'N/A'}") # created_at is index 6 in create, but check select
                    
                    if st.button("Confirm Receipt (Process Transfer)"):
                        complete_transfer_order(order[0])
                        st.session_state["found_order"] = None # Reset
                        st.rerun()

    elif page == "Transfer Stock":
        st.subheader("🚚 Transfer Stock")
        
        # From specific to specific
        col1, col2 = st.columns(2)
        with col1:
            from_loc = st.selectbox("From (Source)", locations, index=0)
        with col2:
            # Default to second option if available, else first
            def_idx = 1 if len(locations) > 1 else 0
            to_loc = st.selectbox("To (Destination)", locations, index=def_idx)
            
        if from_loc == to_loc:
            st.error("Source and Destination cannot be the same.")
        
        # Get available stock at source
        conn = get_connection()
        query_stock = f'''
            SELECT p.id, p.name, p.sku, i.quantity
            FROM inventory i
            JOIN products p ON i.product_id = p.id
            WHERE i.branch_name = '{from_loc}' AND i.quantity > 0
        '''
        available_products = pd.read_sql(query_stock, conn)
        conn.close()
        
        if available_products.empty:
            st.warning(f"No stock available at {from_loc} to transfer.")
        else:
            # Search method selection
            search_method = st.radio("Search By:", ["Code (SKU)", "Product Name"], horizontal=True)
            
            if search_method == "Code (SKU)":
                available_products['display'] = available_products['sku'] + " - " + available_products['name'] + " (Qty: " + available_products['quantity'].astype(str) + ")"
                available_products = available_products.sort_values(by='sku')
            else:
                available_products['display'] = available_products['name'] + " - " + available_products['sku'] + " (Qty: " + available_products['quantity'].astype(str) + ")"
                available_products = available_products.sort_values(by='name')
                
            product_str_trans = st.selectbox("Product to Transfer", available_products['display'])
            
            pid_trans = available_products[available_products['display'] == product_str_trans]['id'].values[0]
            max_qty = available_products[available_products['display'] == product_str_trans]['quantity'].values[0]
            
            qty_trans = st.number_input("Transfer Quantity", min_value=1, max_value=int(max_qty), step=1)
            
            if st.button("Create Transfer Order"):
                order_id = create_transfer_order(int(pid_trans), int(qty_trans), from_loc, to_loc)
                if order_id:
                    st.success(f"Transfer initiated! Order #{order_id} created. Provide this ID to the receiving branch to complete the transfer.")




    elif page == "Sales (POS)":
        # --- NEW PROFESSIONAL POS UI ---

        # 1. Custom CSS
        st.markdown("""
        <style>
            /* --- Global Container --- */
            .main .block-container {
                max-width: 100%;
                padding: 1rem;
            }

            /* --- Ticket Container (Left) --- */
            .ticket-container {
                background-color: white;
                border: 1px solid #ddd;
                height: 75vh;
                display: flex;
                flex-direction: column;
                border-radius: 8px;
                box-shadow: 0 4px 6px rgba(0,0,0,0.1);
            }
            .ticket-header {
                background-color: #f8f9fa;
                padding: 10px;
                font-weight: bold;
                border-bottom: 2px solid #CA1F3D;
                display: grid;
                grid-template-columns: 1fr 3fr 1fr 1fr 1fr;
                gap: 5px;
            }
            .ticket-body {
                flex-grow: 1;
                overflow-y: auto;
                padding: 10px;
                font-family: 'Consolas', 'Courier New', monospace;
            }
            .ticket-item {
                display: grid;
                grid-template-columns: 1fr 3fr 1fr 1fr 1fr;
                gap: 5px;
                padding: 8px 0;
                border-bottom: 1px dotted #eee;
                align-items: center;
            }
            .ticket-item.return-item {
                color: #d9534f;
                font-style: italic;
            }
            .ticket-footer {
                background-color: #333;
                color: white;
                padding: 15px;
                font-size: 1.2rem;
                display: flex;
                justify-content: space-between;
                border-bottom-left-radius: 8px;
                border-bottom-right-radius: 8px;
            }

            /* --- Control Panel (Right) --- */
            .control-panel {
                height: 75vh;
                display: flex;
                flex-direction: column;
                gap: 10px;
            }
            
            /* Big Total Display */
            .total-display {
                background-color: #222;
                color: #0f0;
                font-family: 'Consolas', monospace;
                font-size: 3.5rem;
                padding: 20px;
                text-align: right;
                border-radius: 8px;
                box-shadow: inset 0 0 10px #000;
                margin-bottom: 10px;
            }
            
            /* Buttons */
            .stButton button {
                width: 100%;
                font-weight: bold;
                border-radius: 6px;
                height: 100%;
                min-height: 50px;
            }
            
            .ticket-header div:nth-child(1), .ticket-item div:nth-child(1) {
                text-align: center;
            }
            .ticket-header div:nth-child(3), .ticket-item div:nth-child(3) {
                text-align: right;
            }
            .ticket-header div:nth-child(4), .ticket-item div:nth-child(4) {
                text-align: right;
            }
            .ticket-header div:nth-child(5), .ticket-item div:nth-child(5) {
                text-align: right;
                font-weight: bold;
            }
        </style>
        """, unsafe_allow_html=True)

        # --- STATE MANAGEMENT ---
        if 'pos_cart' not in st.session_state: st.session_state['pos_cart'] = []
        if 'pos_mode' not in st.session_state: st.session_state['pos_mode'] = 'SALES' # SALES or RETURN
        if 'pos_customer' not in st.session_state: st.session_state['pos_customer'] = None # {id, name}
        if 'pos_sales_person' not in st.session_state: st.session_state['pos_sales_person'] = None # {id, name}
        
        # --- HELPERS ---
        def add_to_cart(sku_or_name):
            conn_pos = get_connection()
            # Try Exact SKU first
            res = pd.read_sql("SELECT * FROM products WHERE sku = ?", conn_pos, params=(sku_or_name,))
            # If not, try Exact Name
            if res.empty:
                 res = pd.read_sql("SELECT * FROM products WHERE name = ?", conn_pos, params=(sku_or_name,))
            # If not, try Partial Search
            if res.empty:
                 res = pd.read_sql(f"SELECT * FROM products WHERE sku LIKE '%{sku_or_name}%' OR name LIKE '%{sku_or_name}%'", conn_pos)
            
            conn_pos.close()
            
            if not res.empty:
                # If multiple found, pick first (For scanner this is usually unique, for manual it's a best guess)
                # In a real app we might show a picker, but for speed we pick first.
                prod = res.iloc[0]
                
                # Check Mode
                qty_mult = 1 if st.session_state['pos_mode'] == 'SALES' else -1
                
                # Add to cart
                st.session_state['pos_cart'].append({
                    'id': prod['id'],
                    'name': prod['name'],
                    'sku': prod['sku'],
                    'price': prod['price'],
                    'cost': prod['cost'], # Needed for margin calc in reports
                    'qty': qty_mult,
                    'discount': 0.0
                })
                # Play sound effect or toast
                st.toast(f"Added: {prod['name']}", icon="✅")
            else:
                st.error(f"Item not found: {sku_or_name}")

        def clear_cart():
            st.session_state['pos_cart'] = []
            st.session_state['pos_customer'] = None

        # --- UI LAYOUT ---
        col_ticket, col_controls = st.columns([1.5, 1])

        # --- LEFT: TICKET VIEW ---
        with col_ticket:
            # Header Info
            st.caption(f"📍 {selected_branch} | 📅 {datetime.now().strftime('%Y-%m-%d')}")
            
            # Ticket Container
            html_ticket = """
            <div class="ticket-container">
                <div class="ticket-header">
                    <div style="text-align:center">Qty</div>
                    <div>Item</div>
                    <div>Price</div>
                    <div>Disc</div>
                    <div>Total</div>
                </div>
                <div class="ticket-body">
            """
            
            total_qty = 0
            sub_total = 0.0
            
            for idx, item in enumerate(st.session_state['pos_cart']):
                line_total = (item['price'] * item['qty']) - item['discount']
                sub_total += line_total
                total_qty += abs(item['qty'])
                
                # Visual style for return
                item_class = "ticket-item return-item" if item['qty'] < 0 else "ticket-item"
                
                html_ticket += f"""
                <div class="{item_class}">
                    <div style="font-weight:bold; font-size:1.1rem; text-align:center">{item['qty']}</div>
                    <div>{item['name']}<br><small>{item['sku']}</small></div>
                    <div style="text-align:right">{item['price']:.2f}</div>
                    <div style="text-align:right">{item['discount']:.2f}</div>
                    <div style="text-align:right; font-weight:bold">{line_total:.2f}</div>
                </div>
                """
            
            html_ticket += """
                <div id="ticket-bottom"></div>
                </div>
                <div class="ticket-footer">
            """
            html_ticket += f"""
                    <div>Items: {total_qty}</div>
                    <div>TOTAL: ${sub_total:,.2f}</div>
                </div>
            </div>
            <script>
                var box = document.querySelector('.ticket-body');
                if(box) box.scrollTop = box.scrollHeight;
            </script>
            """
            st.markdown(html_ticket, unsafe_allow_html=True)

        # --- RIGHT: CONTROL PANEL ---
        with col_controls:
            # 1. Total Display
            st.markdown(f'<div class="total-display">${sub_total:,.2f}</div>', unsafe_allow_html=True)
            
            if st.session_state['pos_mode'] == 'RETURN':
                 st.warning("⚠️ RETURN MODE ACTIVE")

            # 2. Scanner Input (Auto Focus)
            scan_code = st.text_input("🔦 SCAN ITEM", key="scanner_input", placeholder="Scan Barcode or Type Name...", label_visibility="collapsed")
            if scan_code:
                add_to_cart(scan_code)
                # Hack to refrain from full reload lag? Streamlit reruns anyway.
                # To clear input we might need a session state callback/key hacking, 
                # but simplest is just rerun. 
                # We can use a unique key per run to force clear but that loses focus.
                # Just rerun is Standard Streamlit.
                st.rerun()

            st.divider()

            # 3. People Section
            c_p1, c_p2 = st.columns(2)
            with c_p1:
                # Sales Person
                pos_emps = get_employees(selected_branch)
                emp_names = ["-- Select Rep --"] + pos_emps['name'].tolist()
                
                # Check if current selection valid
                curr_emp_idx = 0
                if st.session_state['pos_sales_person']:
                    if st.session_state['pos_sales_person']['name'] in emp_names:
                        curr_emp_idx = emp_names.index(st.session_state['pos_sales_person']['name'])
                
                sel_emp = st.selectbox("Sales Rep", emp_names, index=curr_emp_idx, label_visibility="collapsed", placeholder="Sales Rep")
                if sel_emp != "-- Select Rep --":
                    # Find ID
                    emp_row = pos_emps[pos_emps['name'] == sel_emp].iloc[0]
                    st.session_state['pos_sales_person'] = {'id': int(emp_row['id']), 'name': sel_emp}
                else:
                    st.session_state['pos_sales_person'] = None

            with c_p2:
                # Customer
                custs = get_customers()
                cust_names = ["Walk-in"] + custs['name'].tolist()
                
                curr_cust_idx = 0
                if st.session_state['pos_customer']:
                     if st.session_state['pos_customer']['name'] in cust_names:
                         curr_cust_idx = cust_names.index(st.session_state['pos_customer']['name'])
                         
                sel_cust = st.selectbox("Customer", cust_names, index=curr_cust_idx, label_visibility="collapsed")
                # We treat text as name for now. In real app, we'd look up ID properly.
                # Since get_customers only returns name/phone, we map by name.
                st.session_state['pos_customer'] = {'name': sel_cust}

            st.divider()

            # 4. Action Grid
            # Row 1: Void Line, Mode, Clear
            r1_c1, r1_c2, r1_c3 = st.columns(3)
            with r1_c1:
                if st.button("❌ Void Last"):
                    if st.session_state['pos_cart']: st.session_state['pos_cart'].pop()
                    st.rerun()
            with r1_c2:
                mode_label = "🔄 To Return" if st.session_state['pos_mode'] == 'SALES' else "🛒 To Sales"
                btn_type = "secondary" if st.session_state['pos_mode'] == 'SALES' else "primary"
                if st.button(mode_label, type=btn_type):
                    st.session_state['pos_mode'] = 'RETURN' if st.session_state['pos_mode'] == 'SALES' else 'SALES'
                    st.rerun()
            with r1_c3:
                if st.button("🗑️ Clear All"):
                    clear_cart()
                    st.rerun()
            
            # Row 2: Customer, Numpad/Actions...
            # For brevity, we focus on BIG PAY BUTTON
            
            st.write("") # Spacer
            
            # Payment
            pay_c1, pay_c2 = st.columns([1, 2])
            with pay_c1:
                pay_method = st.selectbox("Method", ["CASH", "CARD", "INSTAPAY"], label_visibility="collapsed")
            with pay_c2:
                if st.button(f"💵 PAY ${sub_total:,.2f}", type="primary", use_container_width=True):
                    if not st.session_state['pos_cart']:
                        st.error("Cart is empty!")
                    else:
                        # --- TRANSACTION COMMIT ---
                        try:
                            conn_tx = get_connection()
                            c = conn_tx.cursor()
                            
                            # Ref
                            ref_id = f"TX-{int(datetime.now().timestamp())}"
                            
                            # Gather Info
                            cust_name = st.session_state['pos_customer']['name'] if st.session_state['pos_customer'] else "Walk-in"
                            emp_id = st.session_state['pos_sales_person']['id'] if st.session_state['pos_sales_person'] else None
                            
                            # HEADER
                            c.execute('''INSERT INTO sales_tickets 
                                (ticket_ref, branch, customer_name, total_amount, discount, final_amount, payment_method, date, employee_id)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''', 
                                (ref_id, selected_branch, cust_name, sub_total, 0.0, sub_total, pay_method, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), emp_id))
                                
                            # ITEMS & STOCK
                            for item in st.session_state['pos_cart']:
                                # Calc Line Total
                                l_tot = (item['price'] * item['qty']) - item['discount']
                                
                                # Inventory Update
                                # Logic:
                                # Sales (Pos Qty) -> Deduct Stock (-Qty)
                                # Return (Neg Qty) -> Add Stock (-NegQty = +PosQty)
                                # So we always deduct the raw qty from cart.
                                # Example: Cart Qty -1 (Return). Deducting -1 adds 1. Correct.
                                update_stock(selected_branch, item['id'], -item['qty'], 'POS_TX', conn=conn_tx)
                                
                                # Sales Item Log
                                c.execute('''INSERT INTO sales_items 
                                    (ticket_ref, product_id, product_name, category, quantity, price, total)
                                    VALUES (?, ?, ?, ?, ?, ?, ?)''',
                                    (ref_id, item['id'], item['name'], 'Gen', item['qty'], item['price'], l_tot))
                            
                            conn_tx.commit()
                            conn_tx.close()
                            
                            st.success(f"Transaction {ref_id} Complete!")
                            st.balloons()
                            clear_cart()
                            st.rerun()
                            
                        except Exception as e:
                            st.error(f"Transaction Failed: {e}")


    elif page == "Daily Sales Upload":
        st.subheader("📥 Bulk Daily Sales Upload")
        st.write("Upload an Excel file with daily sales to deduct stock.")
        
        sales_file = st.file_uploader("Upload Daily Sales Excel", type="xlsx", key="sales_uploader_page")
        
        if sales_file:
            if st.button("Process Daily Sales"):
                try:
                    df_sales = pd.read_excel(sales_file)
                    required_cols = ['Code', 'QTY']
                    if not all(col in df_sales.columns for col in required_cols):
                        st.error(f"File must contain columns: {', '.join(required_cols)}")
                    else:
                        conn = get_connection()
                        c = conn.cursor()
                        
                        processed_sales = 0
                        sales_errors = []
                        
                        progress_bar = st.progress(0)
                        
                        try:
                            for idx, row in df_sales.iterrows():
                                sku = str(row['Code']).strip()
                                qty = int(row['QTY'])
                                
                                # Find Product ID
                                c.execute("SELECT id, name FROM products WHERE sku = ?", (sku,))
                                prod = c.fetchone()
                                
                                if prod:
                                    p_id = prod[0]
                                    p_name = prod[1]
                                    
                                    update_stock(selected_branch, p_id, -qty, 'BULK_SALE', conn=conn)
                                    processed_sales += 1
                                else:
                                    sales_errors.append(f"Row {idx+1}: SKU '{sku}' not found.")
                                
                                progress_bar.progress((idx + 1) / len(df_sales))
                                
                            conn.commit()
                            st.success(f"Processed {processed_sales} sales records.")
                            
                            if sales_errors:
                                st.warning(f"Issues with {len(sales_errors)} rows:")
                                for err in sales_errors:
                                    st.write(err)
                                    
                        except Exception as e:
                            conn.rollback()
                            st.error(f"Error processing sales: {e}")
                        finally:
                            conn.close()
                            
                except Exception as e:
                    st.error(f"Error reading file: {e}")

    elif page == "Bulk Stock Upload":
        st.subheader("📤 Bulk Stock Upload")
        
        mode = st.radio("Upload Mode", ["Standard (Single Branch)", "Multi-Branch Matrix (All Stores)"], horizontal=True)
        
        if mode == "Standard (Single Branch)":
            st.write("Upload an Excel file with columns: `Name`, `Code`, `Cost`, `QTY` (Price is optional).")
            st.info("Stock will be ADDED to existing levels.")
            
            upload_branch = st.selectbox("Select Target Branch for Upload", locations)
            uploaded_file = st.file_uploader("Choose Excel File", type="xlsx", key="std_up")
            
            if uploaded_file and st.button("Process Standard Upload"):
                try:
                    df = pd.read_excel(uploaded_file)
                    required_columns = ['Code', 'Name', 'Cost', 'QTY']
                    
                    if not all(col in df.columns for col in required_columns):
                         st.error(f"Missing columns: {required_columns}")
                    else:
                        conn = get_connection()
                        c = conn.cursor()
                        pro_count = 0
                        errors = []
                        pb = st.progress(0)
                        
                        try:
                            for idx, row in df.iterrows():
                                try:
                                    sku = str(row['Code']).strip()
                                    name = row['Name']
                                    cost = float(row['Cost'])
                                    qty = int(row['QTY'])
                                    price = float(row.get('Price', 0.0))
                                    
                                    # Product Check/Create
                                    c.execute("SELECT id FROM products WHERE sku=?", (sku,))
                                    res = c.fetchone()
                                    if res:
                                        pid = res[0]
                                    else:
                                        add_product(name, sku, price, cost, conn=conn)
                                        pid = c.execute("SELECT id FROM products WHERE sku=?", (sku,)).fetchone()[0]
                                        
                                    update_stock(upload_branch, pid, qty, 'BULK_IMPORT', conn=conn, mode='ADD')
                                    pro_count += 1
                                except Exception as e:
                                    errors.append(f"Row {idx}: {e}")
                                pb.progress((idx+1)/len(df))
                            conn.commit()
                            st.success(f"Added {pro_count} items to {upload_branch}")
                            if errors:
                                st.error(f"{len(errors)} Errors.")
                                st.write(errors)
                        except Exception as e:
                            st.error(f"DB Error: {e}")
                            conn.rollback()
                        finally:
                            conn.close()
                except Exception as e:
                    st.error(f"File Error: {e}")

        else:
            # MATRIX UPLOAD
            st.write("### 🏢 Multi-Branch Matrix Upload")
            st.markdown("""
            **Format Instructions:**
            - **Required Columns:** `Code` (SKU), `Description` (Name), `Price`, `Family` (Category).
            - **Branch Columns:** Any other column name will be treated as a **Branch Name**.
            - **Behavior:** This mode will **OVERWRITE (SET)** the stock quantity for the branch to the value in the file.
            """)
            
            matrix_file = st.file_uploader("Choose Matrix Excel", type="xlsx", key="mat_up")
            
            if matrix_file and st.button("Process Matrix Upload"):
                try:
                    df = pd.read_excel(matrix_file)
                    
                    # 1. Normalize Header
                    # We want to identify the special columns regardless of case
                    # Map: lower_col_name -> valid_key
                    # Keys: 'code', 'description', 'price', 'family', 'cost'
                    
                    col_map = {}
                    branch_cols = []
                    
                    reserved = ['code', 'sku', 'description', 'name', 'product', 'price', 'family', 'category', 'cost']
                    
                    for col in df.columns:
                        c_low = str(col).strip().lower()
                        if c_low in ['code', 'sku']:
                            col_map['sku'] = col
                        elif c_low in ['description', 'name', 'product']:
                            col_map['name'] = col
                        elif c_low in ['price', 'selling price']:
                            col_map['price'] = col
                        elif c_low in ['family', 'category']:
                            col_map['category'] = col
                        elif c_low in ['cost']:
                             col_map['cost'] = col
                        else:
                             # It is likely a branch
                             # Filter out empty, Unnamed, or Numeric-looking columns
                             c_str = str(col).strip()
                             c_low = c_str.lower()
                             
                             if "unnamed" in c_low or c_low == "":
                                 continue
                                 
                             # Check if purely numeric (e.g. '1', '2')
                             if c_str.isdigit():
                                 continue
                                 
                             branch_cols.append(col)
                    
                    if 'sku' not in col_map:
                        st.error("Could not find a 'Code' or 'SKU' column.")
                        st.stop()
                        
                    st.write(f"**Detected Branches:** {', '.join(branch_cols)}")
                    
                    conn = get_connection()
                    c = conn.cursor()
                    
                    count_processed = 0
                    errors = []
                    pb = st.progress(0)
                    
                    try:
                        for idx, row in df.iterrows():
                            try:
                                # Data Extraction
                                sku = str(row[col_map['sku']]).strip()
                                
                                # Skip empty sku
                                if not sku or sku.lower() == 'nan':
                                    continue
                                
                                name = row[col_map['name']] if 'name' in col_map else "Unknown"
                                price = float(row[col_map['price']]) if 'price' in col_map else 0.0
                                category = str(row[col_map['category']]) if 'category' in col_map else "Other"
                                cost = float(row[col_map.get('cost')]) if 'cost' in col_map else 0.0
                                
                                # 1. Upsert Product
                                c.execute("SELECT id FROM products WHERE sku=?", (sku,))
                                exist = c.fetchone()
                                
                                if exist:
                                    pid = exist[0]
                                    # Optional: Update Price/Name if changed?
                                    # Let's update details to match the 'Master Sheet' concept
                                    c.execute("UPDATE products SET name=?, price=?, category=? WHERE id=?", (name, price, category, pid))
                                else:
                                    c.execute("INSERT INTO products (name, sku, price, cost, category) VALUES (?, ?, ?, ?, ?)", (name, sku, price, cost, category))
                                    pid = c.lastrowid
                                
                                # 2. Update Stock for Each Branch Column
                                for b_col in branch_cols:
                                    qty_raw = row[b_col]
                                    
                                    # Handle empty/nan as 0
                                    try:
                                        qty = int(float(qty_raw))
                                    except:
                                        qty = 0
                                        
                                    # Update Stock (SET mode)
                                    # We use the raw column name as the branch name
                                    # This might create new branches in inventory table, which is fine as they will show up in sidebar next reload
                                    update_stock(str(b_col).strip(), pid, qty, 'MATRIX_SET', conn=conn, mode='SET')
                                
                                count_processed += 1
                                
                            except Exception as inner_e:
                                errors.append(f"Row {idx}: {inner_e}")
                            
                            pb.progress((idx+1)/len(df))
                            
                        conn.commit()
                        st.success(f"Processed {count_processed} products across {len(branch_cols)} branches!")
                        if errors:
                            st.warning(f"Issues: {len(errors)}")
                            st.write(errors)
                            
                    except Exception as e:
                        conn.rollback()
                        st.error(f"Critical Error: {e}")
                    finally:
                        conn.close()

                except Exception as e:
                    st.error(f"File Error: {e}")

    elif page == "HR & Commissions":
        st.subheader("👥 HR, Targets & Commissions")
        
        tab_emp, tab_target, tab_calc = st.tabs(["Employees", "Set Targets", "Commission Dashboard"])
        
        # --- TAB 1: EMPLOYEES ---
        with tab_emp:
            c1, c2 = st.columns([1, 2])
            with c1:
                st.write("#### Add New Employee")
                n_emp = st.text_input("Employee Name")
                r_emp = st.selectbox("Role", ["Sales", "Manager", "Stock Keeper"])
                b_emp = st.selectbox("Branch", locations)
                if st.button("Add Employee"):
                    if n_emp:
                        add_employee(n_emp, r_emp, b_emp)
                        st.success(f"Added {n_emp} to {b_emp}")
                        st.rerun()
            
            with c2:
                st.write(f"#### Employees at {selected_branch}")
                st.dataframe(get_employees(selected_branch))

        # --- TAB 2: TARGETS & KPI ---
        with tab_target:
            st.info(f"Set Monthly Targets details for **{selected_branch}** staff.")
            
            all_emps = get_employees(selected_branch)
            if all_emps.empty:
                st.warning("No employees found.")
            else:
                c_sel1, c_sel2 = st.columns(2)
                with c_sel1:
                    t_emp_name = st.selectbox("Select Employee", all_emps['name'], key="target_emp")
                    t_emp_id = all_emps[all_emps['name'] == t_emp_name].iloc[0]['id']
                with c_sel2:
                    current_month = datetime.now().strftime("%Y-%m")
                    t_month = st.text_input("Month (YYYY-MM)", value=current_month)
                
                st.divider()
                
                # Targets Form
                st.write(f"**Targets for {t_emp_name} ({t_month})**")
                
                c_t1, c_t2, c_t3, c_t4 = st.columns(4)
                # Category Targets
                val_xcom = st.number_input("Target: Xcom ($)", min_value=0.0, step=100.0)
                val_alu = st.number_input("Target: ALU ($)", min_value=0.0, step=100.0)
                val_nstick = st.number_input("Target: Nstick ($)", min_value=0.0, step=100.0)
                val_sts = st.number_input("Target: STS ($)", min_value=0.0, step=100.0)
                
                c_k1, c_k2 = st.columns(2)
                val_upt = st.number_input("Target: UPT (Units/Ticket)", min_value=0.0, step=0.1, value=2.0)
                val_kpi = st.number_input("Manual KPI Score (0-100)", min_value=0.0, max_value=100.0, step=1.0)
                
                if st.button("💾 Save Targets & KPI"):
                     set_target(t_emp_id, t_month, 'CAT_Xcom', val_xcom)
                     set_target(t_emp_id, t_month, 'CAT_ALU', val_alu)
                     set_target(t_emp_id, t_month, 'CAT_Nstick', val_nstick)
                     set_target(t_emp_id, t_month, 'CAT_STS', val_sts)
                     set_target(t_emp_id, t_month, 'UPT', val_upt)
                     set_kpi(t_emp_id, t_month, val_kpi)
                     st.success("Targets Saved!")

        # --- TAB 3: CALCULATION ---
        with tab_calc:
            st.write("### Commission Calculator")
            
            if all_emps.empty:
                st.write("No employees.")
            else:
                # Selectors
                cc1, cc2 = st.columns(2)
                with cc1:
                    c_emp_name = st.selectbox("Employee", all_emps['name'], key="calc_emp")
                    c_emp_id = all_emps[all_emps['name'] == c_emp_name].iloc[0]['id']
                with cc2:
                    c_month = st.text_input("Month", value=datetime.now().strftime("%Y-%m"), key="calc_month")
                
                if st.button("Run Calculation"):
                    conn = get_connection()
                    
                    df_sales = pd.read_sql(f"SELECT st.date, si.category, si.total, si.quantity, st.ticket_ref FROM sales_items si JOIN sales_tickets st ON si.ticket_ref = st.ticket_ref WHERE st.employee_id = {c_emp_id}", conn)
                    
                    # Fetch Targets
                    df_targets = pd.read_sql(f"SELECT target_type, target_value FROM monthly_targets WHERE employee_id={c_emp_id} AND month_str='{c_month}'", conn)
                    
                    # Fetch KPI
                    df_kpi = pd.read_sql(f"SELECT score FROM kpi_scores WHERE employee_id={c_emp_id} AND month_str='{c_month}'", conn)
                    kpi_score = df_kpi.iloc[0]['score'] if not df_kpi.empty else 0.0
                    
                    conn.close()
                    
                    # --- Python Calc Logic ---
                    # Filter Date (Simple substr match)
                    target_suffix = f"{c_month.split('-')[1]}.{c_month.split('-')[0]}" # MM.YYYY
                    df_sales_mo = df_sales[df_sales['date'].str.contains(target_suffix, na=False)]
                    
                    if df_sales_mo.empty:
                        st.warning(f"No sales found for {c_emp_name} in {c_month}")
                    else:
                        # 1. ACHIEVEMENT (60%)
                        cats = ['Xcom', 'ALU', 'Nstick', 'STS']
                        weights = {'Xcom': 0.40, 'ALU': 0.40, 'Nstick': 0.15, 'STS': 0.05}
                        
                        total_weighted_ach = 0
                        
                        st.write("#### 1. Achievement Breakdown (60% Weight)")
                        cols = st.columns(4)
                        for idx, cat in enumerate(cats):
                            # Actual
                            actual = df_sales_mo[df_sales_mo['category'] == cat]['total'].sum()
                            
                            # Target
                            t_row = df_targets[df_targets['target_type'] == f'CAT_{cat}']
                            target = t_row.iloc[0]['target_value'] if not t_row.empty else 1.0 
                            
                            # Score
                            pct = (actual / target) * 100 if target > 0 else 0
                            contrib = pct * weights[cat]
                            total_weighted_ach += contrib
                            
                            with cols[idx]:
                                st.metric(f"{cat} (Target: ${target:,.0f})", f"${actual:,.0f}", f"{pct:.1f}%")
                                st.caption(f"Weight: {weights[cat]*100}%. Contrib: {contrib:.1f}")

                        st.info(f"**Total Achievement Score:** {total_weighted_ach:.2f}%")
                        
                        # 2. UPT (20%)
                        st.write("#### 2. UPT Breakdown (20% Weight)")
                        total_items = df_sales_mo['quantity'].sum()
                        total_tickets = df_sales_mo['ticket_ref'].nunique()
                        actual_upt = total_items / total_tickets if total_tickets > 0 else 0
                        
                        t_upt_row = df_targets[df_targets['target_type'] == 'UPT']
                        target_upt = t_upt_row.iloc[0]['target_value'] if not t_upt_row.empty else 1.0
                        
                        upt_score_raw = (actual_upt / target_upt) * 100 if target_upt > 0 else 0
                        st.metric("UPT (Items / Ticket)", f"{actual_upt:.2f}", f"Target: {target_upt}")
                        st.write(f"UPT Score: {upt_score_raw:.2f}%")
                        
                        # 3. KPI (20%)
                        st.write("#### 3. KPI Breakdown (20% Weight)")
                        st.metric("Manual KPI Score", f"{kpi_score}/100")
                        
                        # --- FINAL CALC ---
                        st.divider()
                        final_score = (total_weighted_ach * 0.60) + (upt_score_raw * 0.20) + (kpi_score * 0.20)
                        
                        st.title(f"🏆 Final Commission Score: {final_score:.2f}%")
                        st.markdown("> *Calculation = (Ach_Score × 0.6) + (UPT_Score × 0.2) + (KPI_Score × 0.2)*")


    elif page == "Expenses":
        st.subheader("💸 Expenses & Petty Cash")
        
        c1, c2 = st.columns([1, 2])
        
        with c1:
            st.info(f"Adding Expense for **{selected_branch}**")
            with st.form("add_expense_form"):
                ex_desc = st.text_input("Description (e.g. Cleaning)")
                ex_cat = st.selectbox("Category", ["Utilities", "Supplies", "Maintenance", "Staff Food", "Other"])
                ex_amt = st.number_input("Amount ($)", min_value=0.0, step=10.0)
                ex_date = st.date_input("Date", value=datetime.now())
                
                if st.form_submit_button("Log Expense"):
                    conn = get_connection()
                    c = conn.cursor()
                    current_user = st.session_state.get('user_role', 'Unknown') # Or username if we stored it
                    # Note: We didn't store username in session, only role. Let's assume role or fix login to store username.
                    # Fix: Login stores 'logged_in'=True. Let's just say "Admin" or "Staff" for now.
                    # Or better, update login to store 'username'.
                    # For now, just store Role.
                    
                    c.execute("INSERT INTO expenses (branch, description, amount, category, date, user) VALUES (?, ?, ?, ?, ?, ?)", 
                              (selected_branch, ex_desc, ex_amt, ex_cat, ex_date.strftime("%Y-%m-%d"), current_user))
                    conn.commit()
                    conn.close()
                    log_activity(st.session_state.get('username', 'User'), 'ADD_EXPENSE', f"${ex_amt} for {ex_desc}")
                    st.success("Expense Logged!")
                    st.rerun()

        with c2:
            st.write("#### Recent Expenses")
            conn = get_connection()
            df_ex = pd.read_sql(f"SELECT date, category, description, amount, user FROM expenses WHERE branch='{selected_branch}' ORDER BY id DESC", conn)
            conn.close()
            
            if not df_ex.empty:
                st.dataframe(df_ex, width="stretch")
                st.write(f"**Total Expenses (This List):** ${df_ex['amount'].sum():,.2f}")




    elif page == "Manage Stock":
        st.subheader("🗑️ Manage Stock (Delete Items)")
        
        m_branch = st.selectbox("Select Branch to Manage", locations)
        
        # Load Inventory for this branch
        conn = get_connection()
        df_inv = pd.read_sql(f'''
            SELECT i.product_id, p.name, p.sku, i.quantity 
            FROM inventory i
            JOIN products p ON i.product_id = p.id
            WHERE i.branch_name = '{m_branch}'
        ''', conn)
        conn.close()
        
        if df_inv.empty:
            st.info(f"No stock found in {m_branch}.")
        else:
            st.warning(f"Managing Stock for: **{m_branch}**")
            
            # Multi-Select for Deletion
            df_inv['display'] = df_inv['sku'] + " | " + df_inv['name']
            
            # Option 1: Delete Specific Items
            st.write("#### Delete Specific Items")
            selected_items = st.multiselect("Select Items to Remove", df_inv['display'])
            
            if st.button("Delete Selected Items"):
                if selected_items:
                    # Get IDs
                    ids_to_del = df_inv[df_inv['display'].isin(selected_items)]['product_id'].tolist()
                    delete_stock(m_branch, ids_to_del)
                    st.rerun()
                else:
                    st.warning("No items selected.")
            
            st.divider()
            
            # Option 2: Delete All
            st.write("#### ⚠️ Danger Zone")
            if st.button(f"DELETE ALL STOCK FROM {m_branch}", type="primary"):
                @st.dialog("Confirm Wipe")
                def confirm_wipe():
                    st.error(f"Are you sure you want to delete ALL {len(df_inv)} items from {m_branch}?")
                    st.write("This action cannot be undone.")
                    if st.button("Yes, Delete Everything"):
                        conn = get_connection()
                        c = conn.cursor()
                        c.execute("DELETE FROM inventory WHERE branch_name=?", (m_branch,))
                        conn.commit()
                        conn.close()
                        st.success(f"All stock cleared from {m_branch}!")
                        st.rerun()
                confirm_wipe()
            
            st.divider()
            st.write("### Current Inventory")
            st.dataframe(df_inv[['name', 'sku', 'quantity']], width="stretch")


    elif page == "Barcode Generator":
        st.subheader("🏷️ Barcode Label Generator")
        
        st.write("Generate printable barcodes for your stock.")
        
        conn = get_connection()
        products_df = pd.read_sql("SELECT name, sku, price FROM products", conn)
        conn.close()
        
        if products_df.empty:
            st.warning("No products found.")
        else:
            c1, c2 = st.columns(2)
            with c1:
                # Search Product
                prod_list = products_df.apply(lambda x: f"{x['name']} ({x['sku']})", axis=1).tolist()
                sel_prod_str = st.selectbox("Select Product", prod_list)
                
                # Extract SKU
                sel_sku = sel_prod_str.split('(')[-1].replace(')', '')
                prod_data = products_df[products_df['sku'] == sel_sku].iloc[0]
                
            with c2:
                num_labels = st.number_input("Number of Labels", min_value=1, value=12, step=1)
            
            if st.button("Generate Labels"):
                st.divider()
                st.write("### Preview & Print")
                st.info("💡 To Print: Right-click the area below and select 'Print', or use your browser's Print function (Ctrl+P).")
                
                # HTML template with Google Fonts (Libre Barcode 39)
                # Code 39 is simple and alphanumeric.
                html = f"""
                <html>
                <head>
                <link href="https://fonts.googleapis.com/css2?family=Libre+Barcode+39+Text&display=swap" rel="stylesheet">
                <style>
                    .label-sheet {{
                        display: grid;
                        grid-template-columns: repeat(3, 1fr);
                        gap: 10px;
                        padding: 10px;
                        width: 100%;
                        max-width: 21cm; /* Approx A4 width */
                        margin: 0 auto;
                        box-sizing: border-box;
                    }}
                    .label {{
                        border: 1px dashed #444;
                        padding: 5px;
                        text-align: center;
                        height: 120px;
                        display: flex;
                        flex-direction: column;
                        justify-content: center;
                        align-items: center;
                        background: white;
                        break-inside: avoid;
                        page-break-inside: avoid;
                    }}
                    .barcode {{
                        font-family: 'Libre Barcode 39 Text', cursive;
                        font-size: 42px;
                        margin: 0;
                        white-space: nowrap;
                    }}
                    .name {{
                        font-family: sans-serif;
                        font-size: 12px;
                        font-weight: bold;
                        margin-bottom: 2px;
                        white-space: nowrap; 
                        overflow: hidden;
                        text-overflow: ellipsis;
                        max-width: 95%;
                    }}
                    .price {{
                        font-family: sans-serif;
                        font-size: 14px;
                        margin-top: 2px;
                    }}
                    @media print {{
                        @page {{ 
                            size: auto;   /* auto is the initial value */
                            margin: 5mm;  /* this affects the margin in the printer settings */
                        }}
                        body * {{
                            visibility: hidden;
                        }}
                        .stApp {{
                            display: none;
                        }}
                        .label-sheet, .label-sheet * {{
                            visibility: visible;
                        }}
                        .label-sheet {{
                            position: absolute;
                            left: 0;
                            top: 0;
                            width: 100%;
                            display: grid;
                            grid-template-columns: repeat(3, 1fr);
                            gap: 5mm;
                        }}
                        .label {{
                            border: 1px solid #000;
                        }}
                    }}
                </style>
                </head>
                <body>
                    <div class="label-sheet">
                        {''.join([f'''
                        <div class="label">
                            <div class="name">{prod_data['name']}</div>
                            <div class="barcode">*{prod_data['sku']}*</div>
                            <div class="price">${prod_data['price']:.2f}</div>
                        </div>
                        ''' for _ in range(num_labels)])}
                    </div>
                </body>
                </html>
                """
                
                
                st.components.v1.html(html, height=600, scrolling=True)

    elif page == "User Management" and user_role == 'Admin':
        st.subheader("🛡️ User Management")
        
        c1, c2 = st.columns([1, 2])
        
        with c1:
            st.write("#### Create User")
            with st.form("create_user"):
                new_user = st.text_input("Username")
                new_pass = st.text_input("Password", type="password")
                new_role = st.selectbox("Role", ["Manager", "Cashier", "Admin"])
                
                if st.form_submit_button("Create Account"):
                    if new_user and new_pass:
                        try:
                            conn = get_connection()
                            c = conn.cursor()
                            hashed_pw = hash_password(new_pass)
                            c.execute("INSERT INTO users (username, password, role) VALUES (?, ?, ?)", (new_user, hashed_pw, new_role))
                            conn.commit()
                            conn.close()
                            log_activity(st.session_state.get('username', 'Admin'), 'CREATE_USER', f"Created user {new_user} ({new_role})")
                            st.success(f"User {new_user} created!")
                            st.rerun()
                        except Exception as e:
                            st.error(f"Error (Username might be taken): {e}")
                    else:
                        st.warning("Please fill details.")
        
        with c2:
            st.write("#### Existing Users")
            conn = get_connection()
            df_users = pd.read_sql("SELECT username, role FROM users", conn)
            conn.close()
            
            # Delete logic
            for idx, row in df_users.iterrows():
                u_name = row['username']
                u_role = row['role']
                
                col_u1, col_u2, col_u3 = st.columns([2, 2, 1])
                col_u1.write(f"👤 **{u_name}**")
                col_u2.write(f"badge: {u_role}")
                
                if u_name != st.session_state.get('username', 'admin') and u_name != 'admin': # Prevent deleting self or root admin
                    if col_u3.button("🗑️", key=f"del_user_{u_name}"):
                        conn = get_connection()
                        conn.execute("DELETE FROM users WHERE username=?", (u_name,))
                        conn.commit()
                        conn.close()
                        st.warning(f"Deleted {u_name}")
                        st.rerun()
            
            st.caption("Note: You cannot delete the main 'admin' or yourself.")

    elif page == "Audit Log" and user_role == 'Admin':
        st.subheader("🛡️ System Audit Log")
        conn = get_connection()
        # Filter options
        c1, c2 = st.columns(2)
        u_filter = c1.text_input("Filter by User")
        a_filter = c2.text_input("Filter by Action")
        
        query = "SELECT * FROM activity_log WHERE 1=1"
        params = []
        if u_filter:
            query += " AND user LIKE ?"
            params.append(f"%{u_filter}%")
        if a_filter:
            query += " AND action LIKE ?"
            params.append(f"%{a_filter}%")
            
        query += " ORDER BY id DESC LIMIT 100"
        
        logs = pd.read_sql(query, conn, params=params)
        conn.close()
        st.dataframe(logs, width="stretch")

    elif page == "Database Backup" and user_role == 'Admin':
        st.subheader("💾 Database Backup")
        st.write("Download a copy of the current database for safekeeping.")
        
        # Flush DB to ensure latest data is written
        # Since we use WAL or auto-commit, file should be current enough.
        # But to be safe, we might want to VACUUM or just read.
        
        try:
            with open(DB_FILE, "rb") as f:
                bytes_data = f.read()
                st.download_button(
                    label="Download inventory.db",
                    data=bytes_data,
                    file_name=f"inventory_backup_{datetime.now().strftime('%Y%m%d_%H%M')}.db",
                    mime="application/x-sqlite3"
                )
        except Exception as e:
            st.error(f"Error reading DB: {e}")

if __name__ == '__main__':
    main()
