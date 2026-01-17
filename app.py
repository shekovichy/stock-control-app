import streamlit as st
import sqlite3
import pandas as pd
import numpy as np
import os

# Try importing OpenCV, but don't crash if it fails
try:
    import cv2
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False
    print("Warning: OpenCV (cv2) could not be imported. Camera features will be disabled.")

# --- Configuration & Database ---
DB_FILE = 'inventorya.db'

def get_connection():
    return sqlite3.connect(DB_FILE)

def init_db():
    conn = get_connection()
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            sku TEXT UNIQUE NOT NULL,
            price REAL,
            cost REAL DEFAULT 0.0,
            category TEXT,
            discount_percent REAL DEFAULT 0.0
        )
    ''')
    try:
        c.execute('SELECT discount_percent FROM products LIMIT 1')
    except sqlite3.OperationalError:
        c.execute('ALTER TABLE products ADD COLUMN discount_percent REAL DEFAULT 0.0')
        
    conn.commit()
    conn.close()

# --- Logic ---

def get_product_by_scan(query):
    conn = get_connection()
    query = query.strip()
    # 1. Exact SKU (Case Insensitive)
    df = pd.read_sql("SELECT * FROM products WHERE sku = ? COLLATE NOCASE", conn, params=(query,))
    # 2. Contains SKU
    if df.empty:
        df = pd.read_sql("SELECT * FROM products WHERE sku LIKE ?", conn, params=(f"%{query}%",))
    # 3. Contains Name
    if df.empty:
        df = pd.read_sql("SELECT * FROM products WHERE name LIKE ?", conn, params=(f"%{query}%",))
        
    conn.close()
    if not df.empty:
        return df.iloc[0]
    return None

def upsert_product(name, sku, price, category, discount):
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("SELECT id FROM products WHERE sku=?", (sku,))
        if c.fetchone():
            c.execute('UPDATE products SET name=?, price=?, category=?, discount_percent=? WHERE sku=?', (name, price, category, discount, sku))
            msg = f"Updated: {name}"
        else:
            c.execute('INSERT INTO products (name, sku, price, category, discount_percent) VALUES (?, ?, ?, ?, ?)', (name, sku, price, category, discount))
            msg = f"Added: {name}"
        conn.commit()
        return True, msg
    except Exception as e:
        return False, str(e)
    finally:
        conn.close()

def decode_barcode(image_file):
    if not CV2_AVAILABLE:
        return None
    try:
        bytes_data = image_file.getvalue()
        file_bytes = np.asarray(bytearray(bytes_data), dtype=np.uint8)
        img = cv2.imdecode(file_bytes, 1)
        
        # Initialize Barcode Detector
        bardet = cv2.barcode_BarcodeDetector()
        retval, decoded_info, decoded_type, points = bardet.detectAndDecode(img)
        
        if retval:
            return decoded_info[0]
    except Exception:
        pass
    return None

# --- UI ---

def main():
    st.set_page_config(page_title="Al Ahram Home", page_icon="🏠", layout="centered")
    init_db()
    
    # --- VISUAL THEME (AL AHRAM RED) ---
    st.markdown("""
        <style>
        /* Global Background */
        .stApp {
            background-color: #F8F9FA;
        }
        
        /* Sidebar */
        [data-testid="stSidebar"] {
            background-color: white;
            border-right: 1px solid #eee;
        }
        
        /* Headers */
        h1, h2, h3 {
            color: #C8102E !important; /* Al Ahram Red */
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            font-weight: 700;
        }
        
        /* Buttons */
        .stButton button {
            background-color: #C8102E;
            color: white;
            border-radius: 8px;
            font-weight: bold;
            border: none;
        }
        .stButton button:hover {
            background-color: #A00C24;
            color: white;
        }
        
        /* Inputs */
        input {
            border-radius: 8px !important;
            padding: 10px !important;
        }
        
        /* Card Style Container */
        [data-testid="stVerticalBlock"] > [style*="flex-direction: column;"] > [data-testid="stVerticalBlock"] {
            background-color: white;
            padding: 20px;
            border-radius: 15px;
            box-shadow: 0 4px 6px rgba(0,0,0,0.05);
        }
        
        /* Metrics */
        [data-testid="stMetricValue"] {
            color: #C8102E;
            font-size: 2.5rem !important;
        }
        
        /* Discount Badge */
        .discount-tag {
            background-color: #28a745;
            color: white;
            padding: 4px 12px;
            border-radius: 20px;
            font-size: 0.9rem;
            font-weight: bold;
        }
        </style>
    """, unsafe_allow_html=True)

    # --- HEADER / LOGO ---
    col_logo, col_title = st.columns([1, 4])
    with col_logo:
        # Check if logo exists
        if os.path.exists("logo.jpg"):
            st.image("logo.jpg", width=80)
        else:
            st.write("🏠")
    with col_title:
        st.title("AL-AHRAM HOME")

    # --- SIDEBAR ---
    with st.sidebar:
        st.header("Menu")
        mode = st.radio("Go to", ["Scanner", "Management", "Data Upload"])

    # --- PAGE: SCANNER ---
    if mode == "Scanner":
        st.write("### 🔍 Price Checker")
        
        # Tabs for Input Method
        tab_cam, tab_type = st.tabs(["📸 Camera", "⌨️ Manual"])
        
        query = None
        
        with tab_cam:
            if CV2_AVAILABLE:
                st.info("Tap 'Take Photo' to scan a barcode.")
                img_file = st.camera_input("Scan Barcode", label_visibility="collapsed")
                if img_file:
                    code = decode_barcode(img_file)
                    if code:
                        st.success(f"Scanned: {code}")
                        query = code
                    else:
                        st.warning("No barcode detected. Try moving closer/further or use Manual tab.")
            else:
                st.error("⚠️ Camera Library Error")
                st.warning("The camera tool (OpenCV) is having trouble running on this computer's specific Python version. Please use the **Manual** tab for now.")
        
        with tab_type:
             with st.form("manual_form", clear_on_submit=False): # Keep text to allow correction
                manual_q = st.text_input("Enter Code / Name", placeholder="e.g. 1001...")
                if st.form_submit_button("Search", use_container_width=True):
                    query = manual_q

        # --- PROCESS SEARCH ---
        if query:
            product = get_product_by_scan(query)
            
            st.divider()
            
            if product is not None:
                # PRODUCT CARD
                with st.container():
                    st.caption(f"CATEGORY: {str(product['category']).upper()}")
                    st.header(product['name'])
                    st.caption(f"SKU: {product['sku']}")
                    
                    price = float(product['price'])
                    discount = float(product['discount_percent'])
                    
                    if discount > 0:
                        final = price * (1 - discount/100)
                        c1, c2 = st.columns(2)
                        with c1:
                            st.markdown(f"#### ~~${price:,.0f}~~")
                            st.caption("Was")
                        with c2:
                            st.metric("NOW", f"${final:,.0f}")
                            st.markdown(f"<span class='discount-tag'>SAVE {discount:g}%</span>", unsafe_allow_html=True)
                    else:
                        st.metric("PRICE", f"${price:,.0f}")
            else:
                st.error("❌ Item Not Found")
                st.markdown(f"*Searched for: '{query}'*")

    # --- PAGE: MANAGEMENT ---
    elif mode == "Management":
        st.subheader("📝 Add / Edit Product")
        with st.form("edit_form"):
            e_sku = st.text_input("Barcode")
            e_name = st.text_input("Item Name")
            c1, c2 = st.columns(2)
            with c1: e_price = st.number_input("Price", 0.0)
            with c2: e_disc = st.number_input("Discount %", 0.0, 100.0)
            e_cat = st.text_input("Category", "General")
            
            if st.form_submit_button("Save Item"):
                if e_sku and e_name:
                    success, msg = upsert_product(e_name, e_sku, e_price, e_cat, e_disc)
                    if success: st.success(msg)
                    else: st.error(msg)
                else:
                    st.warning("Barcode and Name required.")

    # --- PAGE: UPLOAD ---
    elif mode == "Data Upload":
        st.subheader("📤 Bulk Data")
        
        # Delete Zone
        with st.expander("Danger Zone (Delete All)"):
            st.warning("Deleting all items cannot be undone.")
            if st.button("DELETE ALL DATA", type="primary"):
                conn = get_connection()
                conn.execute("DELETE FROM products")
                conn.execute("VACUUM")
                conn.commit()
                conn.close()
                st.success("Deleted all items.")
        
        st.divider()
        
        # Upload
        st.write("#### Upload Excel")
        up_file = st.file_uploader("Select File", type="xlsx")
        if up_file:
            try:
                df = pd.read_excel(up_file)
                df.columns = [str(c).strip().lower() for c in df.columns]
                
                # Auto-Map
                col_code = next((c for c in df.columns if c in ['code','sku','barcode','item code']), None)
                col_price = next((c for c in df.columns if c in ['price','retail price','selling price']), None)
                
                if not col_code or not col_price:
                    st.error(f"Missing Columns. Found: {list(df.columns)}")
                    st.write("Need: `Code`, `Price`")
                else:
                    st.write(f"Matched: Code=`{col_code}`, Price=`{col_price}`")
                    if st.button("Start Upload"):
                        conn = get_connection()
                        count = 0
                        bar = st.progress(0)
                        
                        col_name = next((c for c in df.columns if c in ['name','description','item']), None)
                        
                        for i, row in df.iterrows():
                            # SKU Clean
                            raw_code = row[col_code]
                            if pd.isna(raw_code): continue
                            if isinstance(raw_code, float) and raw_code.is_integer(): sku = str(int(raw_code))
                            else: sku = str(raw_code).strip()
                            
                            price = float(row[col_price])
                            name = str(row[col_name]).strip() if col_name else "Unknown"
                            
                            # Upsert
                            conn.execute("INSERT OR REPLACE INTO products (name, sku, price, category, discount_percent) VALUES (?, ?, ?, ?, ?)",
                                         (name, sku, price, "General", 0.0))
                            count += 1
                            bar.progress((i+1)/len(df))
                        
                        conn.commit()
                        conn.close()
                        st.success(f"Uploaded {count} items!")
            except Exception as e:
                st.error(str(e))

if __name__ == "__main__":
    main()
