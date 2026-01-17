import sqlite3
import hashlib

DB_FILE = 'inventorya.db'

def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def reset_admin():
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        
        # SQL to check if admin exists
        c.execute("SELECT username FROM users WHERE username='admin'")
        if not c.fetchone():
            print("User 'admin' does not exist. Creating...")
            c.execute("INSERT INTO users (username, password, role) VALUES ('admin', ?, 'Admin')", (hash_password('admin'),))
        else:
            print("User 'admin' found. Updating password...")
            new_pass = hash_password('admin')
            c.execute("UPDATE users SET password=? WHERE username='admin'", (new_pass,))
            
        conn.commit()
        conn.close()
        print("SUCCESS: Password for 'admin' has been reset to 'admin'.")
        
    except Exception as e:
        print(f"ERROR: {e}")

if __name__ == "__main__":
    reset_admin()
