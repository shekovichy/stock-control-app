import sys
from pyngrok import ngrok, conf
import time

# Configure Ngrok
conf.get_default().region = "us"
conf.get_default().auth_token = "38LdYXpZhxUm8QgKrPcVOl5UnHU_3J1evRajkpREm7jWbtkry"

def start_tunnel():
    try:
        # Check if port 8171 is being tunneled
        public_url = ngrok.connect(8171).public_url
        print(f"SUCCESS: Tunnel Established!")
        print(f"URL: {public_url}")
        
        # Keep alive
        while True:
            time.sleep(1)
            
    except Exception as e:
        print(f"ERROR: {e}")
        # Check for auth error
        if "ERR_NGROK_4018" in str(e) or "authentication" in str(e).lower():
            print("AUTH_REQUIRED: You need an Ngrok Auth Token.")
            print("1. Sign up at https://dashboard.ngrok.com/signup")
            print("2. Get your token from https://dashboard.ngrok.com/get-started/your-authtoken")
            print("3. Run: ngrok config add-authtoken <YOUR_TOKEN>")

if __name__ == "__main__":
    print("Initializing Ngrok Tunnel for Port 8171...")
    start_tunnel()
