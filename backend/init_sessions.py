from playwright.sync_api import sync_playwright
import os

# Dynamically create the path inside your current working directory
# This moves the folder to C:\Users\YourName\zca_user_data where permissions are completely open
PERSISTENT_PROFILE_DIR = os.path.abspath(os.path.join(os.path.expanduser("~"), "zca_user_data"))
def authorize_social_profiles():
    """Spawns a visible browser to allow manual login to social media."""
    print(f"Initializing Stateful Authentication Environment at: {PERSISTENT_PROFILE_DIR}")
    
    # This will now safely create the folder without triggering WinError 5
    os.makedirs(PERSISTENT_PROFILE_DIR, exist_ok=True)
    
    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=PERSISTENT_PROFILE_DIR,
            headless=False, # Must be visible so you can log in
            viewport={"width": 1280, "height": 720},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        )
        page = context.new_page()
        
        platforms = [
            "https://www.instagram.com",
            "https://x.com/login",
            "https://www.youtube.com"
        ]
        
        for url in platforms:
            page.goto(url)
            print(f"\n[ACTION REQUIRED] Navigated to: {url}")
            print("Please log into your account manually in the browser window.")
            input("Press Enter in this console ONLY AFTER you have fully logged in...")
            
        context.close()
        print(f"\nAll session profiles successfully saved to {PERSISTENT_PROFILE_DIR}!")

if __name__ == "__main__":
    authorize_social_profiles()