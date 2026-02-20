import requests
import hmac
import hashlib
import json
import time
from datetime import datetime
import subprocess
import os
import sys
import logging
import ctypes
import shutil
from PyQt5 import QtWidgets, QtCore, QtGui
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QIcon
from logging.handlers import RotatingFileHandler

if getattr(sys, 'frozen', False):
    # Running as PyInstaller bundle
    base_path = sys._MEIPASS
else:
    base_path = os.path.dirname(__file__)

icon_path = os.path.join(os.path.dirname(__file__), "1.ico")

## --- CONFIGURATION START ---

# Setup Paths (Adaptive to any system and user)
APPDATA_DIR = os.path.expanduser("~\\AppData\\Roaming")
MIZUBOT_DIR = os.path.join(APPDATA_DIR, "MizuBot")
ENDFIELD_DIR = os.path.join(MIZUBOT_DIR, "Endfield")
AUTOLOGIN_DIR = os.path.join(ENDFIELD_DIR, "AutoLogin")

# Create directories if they don't exist
os.makedirs(AUTOLOGIN_DIR, exist_ok=True)

# Config file path
CONFIG_FILE = os.path.join(AUTOLOGIN_DIR, "config.json")

LOG_DIR = AUTOLOGIN_DIR
LOG_FILE = os.path.join(LOG_DIR, "log.txt")

# Configure logging
logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)

# Clear existing handlers to avoid duplicates
logger.handlers.clear()

# File handler (rotating)
# Rotate when file reaches ~20MB, keep 3 backups
rotating_handler = RotatingFileHandler(LOG_FILE, maxBytes=20 * 1024 * 1024, backupCount=3, encoding='utf-8')
rotating_handler.setLevel(logging.DEBUG)
formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
rotating_handler.setFormatter(formatter)
logger.addHandler(rotating_handler)

# Console handler
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)
console_handler.setFormatter(formatter)
logger.addHandler(console_handler)

logger.info(f"Logging initialized. Log file: {LOG_FILE}")

# API Endpoints
URLS = {
    "refresh": "https://zonai.skport.com/web/v1/auth/refresh",
    "attendance": "https://zonai.skport.com/web/v1/game/endfield/attendance"
}


# Default configuration structure
DEFAULT_CONFIG = {
    "profiles": [
        {
            "cred": "",
            "token": "",
            "skGameRole": "",
            "platform": "3",
            "vName": "1.0.0",
            "accountName": "Account_1"
        }
    ],
    "discord": {
        "enabled": True,
        "user_id": "",
        "webhook_url": ""
    }
}


def load_config():
    """Load configuration from JSON file"""
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Failed to load config: {e}")
            return DEFAULT_CONFIG.copy()
    return None


def save_config(config):
    """Save configuration to JSON file"""
    try:
        with open(CONFIG_FILE, 'w') as f:
            json.dump(config, f, indent=4)
        logger.info("Configuration saved successfully")
        return True
    except Exception as e:
        logger.error(f"Failed to save config: {e}")
        return False


class ConfigDialog(QtWidgets.QDialog):
    """Dialog for configuring profiles and Discord settings"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("EndField AutoLogin Configuration")
        self.setGeometry(200, 200, 600, 500)
        self.config = None
        self.loading = False
        self.setup_ui()
        self.apply_dark_mode()
    
    def setup_ui(self):
        main_layout = QtWidgets.QVBoxLayout()
        
        # Title
        title = QtWidgets.QLabel("EndField AutoLogin Setup")
        title_font = title.font()
        title_font.setPointSize(14)
        title_font.setBold(True)
        title.setFont(title_font)
        main_layout.addWidget(title)
        
        # Tabs for profiles and Discord
        self.tabs = QtWidgets.QTabWidget()
        
        # Profiles Tab
        profiles_widget = self.create_profiles_tab()
        self.tabs.addTab(profiles_widget, "Profiles")
        
        # Discord Tab
        discord_widget = self.create_discord_tab()
        self.tabs.addTab(discord_widget, "Discord")
        
        main_layout.addWidget(self.tabs)
        
        # Buttons
        button_layout = QtWidgets.QHBoxLayout()
        
        self.btn_save = QtWidgets.QPushButton("Save & Close")
        self.btn_save.clicked.connect(self.save_and_close)
        button_layout.addWidget(self.btn_save)
        
        self.btn_cancel = QtWidgets.QPushButton("Cancel")
        self.btn_cancel.clicked.connect(self.reject)
        button_layout.addWidget(self.btn_cancel)
        
        main_layout.addLayout(button_layout)
        self.setLayout(main_layout)
    
    def create_profiles_tab(self):
        widget = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout()
        
        # Profile list
        layout.addWidget(QtWidgets.QLabel("Profiles:"))
        
        self.profile_list = QtWidgets.QListWidget()
        layout.addWidget(self.profile_list)
        
        # Profile form
        form_group = QtWidgets.QGroupBox("Profile Details")
        form_layout = QtWidgets.QFormLayout()
        
        self.txt_account_name = QtWidgets.QLineEdit()
        self.txt_account_name.setPlaceholderText("e.g., Account_1")
        form_layout.addRow("Account Name:", self.txt_account_name)
        
        self.txt_cred = QtWidgets.QLineEdit()
        self.txt_cred.setPlaceholderText("From browser Network tab (F12)")
        form_layout.addRow("Credentials (cred):", self.txt_cred)
        
        self.txt_sk_game_role = QtWidgets.QLineEdit()
        self.txt_sk_game_role.setPlaceholderText("Format: 3_YOUR_ID_2")
        form_layout.addRow("SK Game Role:", self.txt_sk_game_role)
        
        self.txt_platform = QtWidgets.QLineEdit()
        self.txt_platform.setText("3")
        form_layout.addRow("Platform:", self.txt_platform)
        
        self.txt_vname = QtWidgets.QLineEdit()
        self.txt_vname.setText("1.0.0")
        form_layout.addRow("Game Version:", self.txt_vname)
        
        form_group.setLayout(form_layout)
        layout.addWidget(form_group)
        
        # Profile buttons
        button_layout = QtWidgets.QHBoxLayout()
        
        self.btn_add_profile = QtWidgets.QPushButton("Add Profile")
        self.btn_add_profile.clicked.connect(self.add_profile)
        button_layout.addWidget(self.btn_add_profile)
        
        self.btn_remove_profile = QtWidgets.QPushButton("Remove Profile")
        self.btn_remove_profile.clicked.connect(self.remove_profile)
        button_layout.addWidget(self.btn_remove_profile)
        
        layout.addLayout(button_layout)
        widget.setLayout(layout)
        return widget
    
    def create_discord_tab(self):
        widget = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout()
        
        layout.addWidget(QtWidgets.QLabel("Discord Notifications:"))
        
        form_group = QtWidgets.QGroupBox("Discord Settings")
        form_layout = QtWidgets.QFormLayout()
        
        self.chk_discord_enabled = QtWidgets.QCheckBox("Enable Discord Notifications")
        self.chk_discord_enabled.setChecked(True)
        form_layout.addRow(self.chk_discord_enabled)
        
        self.txt_discord_user_id = QtWidgets.QLineEdit()
        self.txt_discord_user_id.setPlaceholderText("Your Discord User ID (optional, for error pings)")
        form_layout.addRow("Discord User ID:", self.txt_discord_user_id)
        
        self.txt_discord_webhook = QtWidgets.QLineEdit()
        self.txt_discord_webhook.setPlaceholderText("https://discord.com/api/webhooks/...")
        form_layout.addRow("Webhook URL:", self.txt_discord_webhook)
        
        form_group.setLayout(form_layout)
        layout.addWidget(form_group)
        
        layout.addStretch()
        widget.setLayout(layout)
        return widget
    
    def load_config_to_ui(self):
        """Load saved config into UI"""
        self.config = load_config()
        if self.config is None:
            self.config = DEFAULT_CONFIG.copy()
        
        # Load profiles
        for profile in self.config.get("profiles", []):
            self.profile_list.addItem(profile.get("accountName", "Unknown"))
        
        # Load Discord settings
        discord = self.config.get("discord", {})
        self.chk_discord_enabled.setChecked(discord.get("enabled", True))
        self.txt_discord_user_id.setText(discord.get("user_id", ""))
        self.txt_discord_webhook.setText(discord.get("webhook_url", ""))
        
        # Load first profile if exists
        if self.profile_list.count() > 0:
            self.profile_list.setCurrentRow(0)
            self.load_profile_to_form(0)
        
        # Connect selection change
        self.profile_list.itemSelectionChanged.connect(self.on_profile_selected)

        # Save when editing is finished (focus lost or Enter pressed)
        self.txt_account_name.editingFinished.connect(self.save_current_profile_immediate)
        self.txt_cred.editingFinished.connect(self.save_current_profile_immediate)
        self.txt_sk_game_role.editingFinished.connect(self.save_current_profile_immediate)
        self.txt_platform.editingFinished.connect(self.save_current_profile_immediate)
        self.txt_vname.editingFinished.connect(self.save_current_profile_immediate)
    
    def on_profile_selected(self):
        """Handle profile selection"""
        index = self.profile_list.row(self.profile_list.currentItem())
        if index >= 0:
            self.load_profile_to_form(index)
    
    def load_profile_to_form(self, index):
        """Load selected profile into form"""
        if index < len(self.config["profiles"]):
            profile = self.config["profiles"][index]
            # Prevent change handlers from saving while populating
            self.loading = True
            try:
                self.txt_account_name.setText(profile.get("accountName", ""))
                self.txt_cred.setText(profile.get("cred", ""))
                self.txt_sk_game_role.setText(profile.get("skGameRole", ""))
                self.txt_platform.setText(profile.get("platform", "3"))
                self.txt_vname.setText(profile.get("vName", "1.0.0"))
            finally:
                self.loading = False
    
    def save_current_profile(self):
        """Save current form data to config"""
        index = self.profile_list.row(self.profile_list.currentItem())
        if index >= 0 and index < len(self.config["profiles"]):
            # Preserve token if it exists
            existing_token = self.config["profiles"][index].get("token", "")
            self.config["profiles"][index] = {
                "accountName": self.txt_account_name.text() or "Account",
                "cred": self.txt_cred.text(),
                "token": existing_token,
                "skGameRole": self.txt_sk_game_role.text(),
                "platform": self.txt_platform.text() or "3",
                "vName": self.txt_vname.text() or "1.0.0"
            }
            # Update list item text
            self.profile_list.item(index).setText(self.txt_account_name.text() or "Account")

    def save_current_profile_immediate(self):
        """Save current form data to config and write to disk immediately"""
        # Avoid saving while loading UI
        if getattr(self, 'loading', False):
            return
        index = self.profile_list.row(self.profile_list.currentItem())
        if index >= 0 and index < len(self.config["profiles"]):
            # Preserve token if it exists
            existing_token = self.config["profiles"][index].get("token", "")
            self.config["profiles"][index] = {
                "accountName": self.txt_account_name.text() or "Account",
                "cred": self.txt_cred.text(),
                "token": existing_token,
                "skGameRole": self.txt_sk_game_role.text(),
                "platform": self.txt_platform.text() or "3",
                "vName": self.txt_vname.text() or "1.0.0"
            }
            # Update list item text
            self.profile_list.item(index).setText(self.txt_account_name.text() or "Account")
            # Persist to disk
            save_config(self.config)

    def on_field_changed(self, _=None):
        """Handler for immediate saving when any field changes"""
        self.save_current_profile_immediate()
    
    def add_profile(self):
        """Add a new profile"""
        self.save_current_profile()
        new_profile = {
            "accountName": "New Account",
            "cred": "",
            "token": "",
            "skGameRole": "",
            "platform": "3",
            "vName": "1.0.0"
        }
        self.config["profiles"].append(new_profile)
        self.profile_list.addItem("New Account")
        self.profile_list.setCurrentRow(self.profile_list.count() - 1)
    
    def remove_profile(self):
        """Remove selected profile"""
        index = self.profile_list.row(self.profile_list.currentItem())
        if index >= 0:
            self.profile_list.takeItem(index)
            self.config["profiles"].pop(index)
    
    def save_and_close(self):
        """Save all settings and close"""
        self.save_current_profile()
        
        # Save Discord settings
        self.config["discord"] = {
            "enabled": self.chk_discord_enabled.isChecked(),
            "user_id": self.txt_discord_user_id.text(),
            "webhook_url": self.txt_discord_webhook.text()
        }
        
        save_config(self.config)
        self.accept()
    
    def apply_dark_mode(self):
        self.setStyleSheet("""
            QWidget {
                background-color: #0d1117;
                color: #e0e0e0;
                font-family: 'Segoe UI', 'Arial', sans-serif;
                font-size: 11px;
            }
            
            QLabel {
                color: #b0b0b0;
                font-weight: 500;
            }
            
            QLineEdit {
                background-color: #1c1f26;
                color: #e0e0e0;
                border: 2px solid #30363d;
                border-radius: 6px;
                padding: 6px 8px;
                margin: 2px;
            }
            
            QLineEdit:focus {
                border: 2px solid #58a6ff;
            }
            
            QListWidget {
                background-color: #1c1f26;
                color: #e0e0e0;
                border: 1px solid #30363d;
                border-radius: 6px;
                outline: none;
            }
            
            QListWidget::item:selected {
                background-color: #3b434b;
            }
            
            QPushButton {
                background-color: #238636;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 8px 16px;
                font-weight: 600;
                margin: 2px;
            }
            
            QPushButton:hover {
                background-color: #2ea043;
            }
            
            QCheckBox {
                color: #b0b0b0;
                spacing: 5px;
            }
            
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
                border: 2px solid #30363d;
                border-radius: 3px;
                background-color: #1c1f26;
            }
            
            QCheckBox::indicator:checked {
                background-color: #238636;
                border: 2px solid #238636;
            }
            
            QGroupBox {
                color: #b0b0b0;
                border: 1px solid #30363d;
                border-radius: 6px;
                margin-top: 8px;
                padding-top: 8px;
                font-weight: 600;
            }
            
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 12px;
                padding: 0 4px;
                color: #c9d1d9;
            }
            
            QTabWidget::pane {
                border: 1px solid #30363d;
            }
            
            QTabBar::tab {
                background-color: #1c1f26;
                color: #b0b0b0;
                padding: 6px 12px;
                border: 1px solid #30363d;
            }
            
            QTabBar::tab:selected {
                background-color: #0d1117;
                color: #58a6ff;
                border-bottom: 2px solid #58a6ff;
            }
        """)


def task_exists(task_name):
    """Check if a Windows scheduled task exists"""
    try:
        result = subprocess.run(
            ["schtasks", "/query", "/tn", task_name],
            capture_output=True,
            text=True,
            timeout=10
        )
        return result.returncode == 0
    except Exception as e:
        logger.warning(f"Failed to check task existence: {e}")
        return False


def create_scheduled_task():
    """Create Windows scheduled tasks: daily 1:00AM and at logon"""
    tasks = [
        {"name": "EndField_AutoLogin_Daily", "trigger": ["/sc", "daily", "/st", "01:00"]},
        {"name": "EndField_AutoLogin_Logon", "trigger": ["/sc", "onlogon"]}
    ]

    # Check if any tasks need to be created
    tasks_to_create = [task for task in tasks if not task_exists(task["name"])]
    
    # Only request admin privileges if tasks need to be created
    if tasks_to_create and not ctypes.windll.shell32.IsUserAnAdmin():
        logger.info("Requesting admin privileges to create scheduled tasks...")
        ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, " ".join(sys.argv), None, 1)
        sys.exit()

    script_path = copy_script_to_autologin()  # Use the copied script path

    # Determine command
    if script_path.endswith('.exe'):
        task_action = f"\"{script_path}\""
    else:
        python_exe = sys.executable
        task_action = f"\"{python_exe}\" \"{script_path}\""

    success = True

    for task in tasks:
        task_name = task["name"]

        if task_exists(task_name):
            logger.info(f"Task '{task_name}' already exists. Skipping creation.")
            continue

        try:
            logger.info(f"Creating scheduled task '{task_name}'...")
            cmd = [
                "schtasks", "/create",
                "/tn", task_name,
                "/tr", task_action,
                "/rl", "highest",
                "/f"
            ] + task["trigger"]

            subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            logger.info(f"Task '{task_name}' created successfully with trigger: {task['trigger']}")
        except Exception as e:
            logger.error(f"Failed to create task '{task_name}': {e}")
            success = False

    return success

def copy_script_to_autologin():
    """Copy this script/executable to the autologin folder for safety and scheduling"""
    
    # Use sys.executable if running as a frozen executable, else __file__
    if getattr(sys, 'frozen', False):
        script_path = sys.executable
    else:
        script_path = os.path.abspath(__file__)
    
    # Determine the destination filename
    if script_path.endswith('.exe'):
        dest_filename = "Endfield AutoLogin.exe"
    else:
        dest_filename = "Endfield AutoLogin.py"
    
    dest_path = os.path.join(AUTOLOGIN_DIR, dest_filename)
    
    try:
        # Copy if destination doesn't exist or source is newer
        should_copy = False
        if not os.path.exists(dest_path):
            should_copy = True
            logger.info(f"Script not found in autologin folder. Copying...")
        else:
            source_mtime = os.path.getmtime(script_path)
            dest_mtime = os.path.getmtime(dest_path)
            if source_mtime > dest_mtime:
                should_copy = True
                logger.info(f"Script is newer. Updating copy in autologin folder...")
        
        if should_copy:
            shutil.copy2(script_path, dest_path)
            logger.info(f"Script copied to: {dest_path}")
        else:
            logger.info(f"Using existing script at: {dest_path}")
        
        return dest_path
    except Exception as e:
        logger.error(f"Failed to copy script: {e}")
        logger.warning(f"Falling back to original script at: {script_path}")
        return script_path

def check_missed_run():
    """Check if a scheduled run was missed (e.g., PC was off at scheduled time)"""
    last_run_file = os.path.join(LOG_DIR, "last_run.txt")
    
    try:
        today = datetime.now().strftime("%Y-%m-%d")
        
        # Check if last run file exists and contains today's date
        if os.path.exists(last_run_file):
            with open(last_run_file, 'r') as f:
                last_run_date = f.read().strip()
            
            if last_run_date == today:
                logger.info("Script already ran today. Skipping execution.")
                return False
        
        # If we're here, script hasn't run today
        logger.info("Missed scheduled run detected (or first run of the day). Running check-in now.")
        return True
    except Exception as e:
        logger.error(f"Error checking missed run: {e}")
        return True  # Run if there's an error checking


def record_run():
    """Record that the script ran today"""
    last_run_file = os.path.join(LOG_DIR, "last_run.txt")
    try:
        today = datetime.now().strftime("%Y-%m-%d")
        with open(last_run_file, 'w') as f:
            f.write(today)
        logger.info(f"Recorded execution for {today}")
    except Exception as e:
        logger.error(f"Failed to record run: {e}")


def main():
    logger.info("=" * 60)
    logger.info("Starting EndField AutoLogin Script")
    logger.info("=" * 60)
    logger.info(f"Running as user: {os.getenv('USERNAME')}")
    logger.info(f"System: {sys.platform}")
    logger.info(f"Python: {sys.version}")
    logger.info(f"Log directory: {LOG_DIR}")
    logger.info("=" * 60)
    
    # Check if config exists, if not show config dialog
    if not os.path.exists(CONFIG_FILE):
        logger.info("Configuration file not found. Launching configuration dialog...")
        app = QtWidgets.QApplication.instance()
        if app is None:
            app = QtWidgets.QApplication(sys.argv)
        
        config_dialog = ConfigDialog()
        config_dialog.load_config_to_ui()
        
        if config_dialog.exec_() == QtWidgets.QDialog.Rejected:
            logger.warning("Configuration cancelled by user. Exiting.")
            return
    
    # Load config
    config = load_config()
    if config is None:
        logger.error("Failed to load configuration. Exiting.")
        return
    
    profiles = config.get("profiles", [])
    discord_config = config.get("discord", {})
    
    if not profiles:
        logger.error("No profiles configured. Exiting.")
        return
    
    logger.info(f"Loaded {len(profiles)} profile(s)")
    
    # Setup scheduled task on first run (this will copy script to autologin folder)
    create_scheduled_task()
    
    # Check if we already ran today (handles missed runs)
    if not check_missed_run():
        logger.info("Exiting: Script already executed today.")
        return
    
    results = []

    # Process each profile sequentially
    for i, profile in enumerate(profiles):
        account_name = profile.get("accountName", f"Account_{i}")
        logger.info(f"[{account_name}] Checking credentials and performing check-in...")
        
        try:
            # 1. Attempt to refresh the Token
            # This ensures we have a valid key for signing the request and bypasses login CAPTCHA.
            new_token = refresh_token(profile)
            
            profile["token"] = new_token
            logger.info(f"[{account_name}] Token refreshed successfully.")
            
            # 2. Perform Check-in
            claim_result = auto_claim_function(profile)
            results.append(claim_result)

        except Exception as e:
            logger.error(f"[{account_name}] Error: {str(e)}")
            results.append({
                "name": account_name,
                "success": False,
                "status": "⛔ Auth/Refresh Failed",
                "rewards": f"Please update your 'cred': {str(e)}"
            })
        
        # Sleep for 1 second to avoid rate limiting
        time.sleep(1)
    
    # Discord notification
    if discord_config.get("enabled") and discord_config.get("webhook_url"):
        send_discord_embed(results, discord_config)
    
    # Record that we ran today (prevents duplicate runs)
    record_run()
    
    logger.info("=" * 60)
    logger.info("EndField AutoLogin Script Completed")
    logger.info("=" * 60)


def refresh_token(profile):
    """Refresh the authentication token"""
    cred = profile["cred"]
    platform = profile["platform"]
    vName = profile["vName"]
    
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "cred": cred,
        "platform": platform,
        "vName": vName,
        "Origin": "https://game.skport.com",
        "Referer": "https://game.skport.com/"
    }

    try:
        response = requests.get(URLS["refresh"], headers=headers, timeout=10)
        json_data = response.json()

        if json_data.get("code") == 0 and json_data.get("data") and json_data["data"].get("token"):
            return json_data["data"]["token"]
        else:
            # If code is not 0, the cred might be expired.
            if json_data.get("code") != 0:
                raise Exception(f"Refresh Failed (Code: {json_data.get('code')}, Msg: {json_data.get('message')})")
            return None
    except requests.RequestException as e:
        logger.error(f"Network error during token refresh: {str(e)}")
        raise Exception(f"Network error during token refresh: {str(e)}")


def generate_sign(path, body, timestamp, token, platform, vName):
    """
    Endfield Signature Algorithm (HMAC-SHA256 -> MD5)
    """
    str_to_sign = path + body + timestamp
    header_json = json.dumps({
        "platform": platform,
        "timestamp": timestamp,
        "dId": "",
        "vName": vName
    }, separators=(',', ':'))
    str_to_sign += header_json
    
    # Sign using the token obtained from refresh
    hmac_bytes = hmac.new(token.encode(), str_to_sign.encode(), hashlib.sha256).digest()
    hmac_hex = hmac_bytes.hex()
    
    # MD5 of the hex string
    md5_hash = hashlib.md5(hmac_hex.encode()).hexdigest()
    return md5_hash


def auto_claim_function(profile):
    """
    Main Check-in Function
    """
    cred = profile["cred"]
    token = profile["token"]
    sk_game_role = profile["skGameRole"]
    platform = profile["platform"]
    vName = profile["vName"]
    account_name = profile["accountName"]
    
    # 1. Prepare Parameters
    timestamp = str(int(time.time()))
    path = "/web/v1/game/endfield/attendance"
    body = ""
    
    # 2. Generate Signature
    sign = generate_sign(path, body, timestamp, token, platform, vName)

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/144.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json",
        "sk-language": "en_US",  # Changed to en_US for English response (if supported), or keep zh_Hant
        "sk-game-role": sk_game_role,
        "cred": cred,
        "platform": platform,
        "vName": vName,
        "timestamp": timestamp,
        "sign": sign,
        "Origin": "https://game.skport.com",
        "Referer": "https://game.skport.com/"
    }

    result = {
        "name": account_name,
        "success": False,
        "status": "",
        "rewards": ""
    }

    try:
        response = requests.post(URLS["attendance"], headers=headers, data=body, timeout=10)
        json_data = response.json()

        logger.info(f"[{account_name}] API Response Code: {json_data.get('code')}")
        
        if json_data.get("code") == 0:
            result["success"] = True
            result["status"] = "✅ Check-in Successful"
            
            if json_data.get("data") and json_data["data"].get("awardIds"):
                awards_list = []
                for award in json_data["data"]["awardIds"]:
                    resource_map = json_data["data"].get("resourceInfoMap", {})
                    resource = resource_map.get(award.get("id"))
                    if resource:
                        awards_list.append(f"{resource.get('name')} x{resource.get('count')}")
                    else:
                        awards_list.append(award.get("id", "Unknown Item"))
                result["rewards"] = "\n".join(awards_list)
            else:
                result["rewards"] = "No detailed reward info."

        elif json_data.get("code") == 10001:
            result["success"] = True
            result["status"] = "👌 Already Checked In"
            result["rewards"] = "Nothing to claim"
        else:
            result["success"] = False
            result["status"] = f"❌ Error (Code: {json_data.get('code')})"
            result["rewards"] = json_data.get("message", "Unknown Error")
    except requests.RequestException as error:
        result["success"] = False
        result["status"] = "💥 Exception"
        result["rewards"] = str(error)
        logger.error(f"[{account_name}] Network error: {error}")
    except json.JSONDecodeError as error:
        result["success"] = False
        result["status"] = "💥 Exception"
        result["rewards"] = f"JSON decode error: {str(error)}"
        logger.error(f"[{account_name}] JSON error: {error}")
    except Exception as error:
        result["success"] = False
        result["status"] = "💥 Exception"
        result["rewards"] = str(error)
        logger.error(f"[{account_name}] Error: {error}")

    return result


def send_discord_embed(results, discord_config):
    """
    Send Report to Discord
    """
    all_success = all(r["success"] for r in results)
    embed_color = 5763719 if all_success else 15548997  # Green or Red
    
    fields = []
    for r in results:
        reward_text = r["rewards"] if r["rewards"] else "None"
        fields.append({
            "name": f"👤 {r['name']}",
            "value": f"**Status:** {r['status']}\n**Rewards:**\n{reward_text}",
            "inline": True
        })

    payload = {
        "username": "Endfield Autologin",
        "avatar_url": "https://pbs.twimg.com/profile_images/1984225639407529984/2_3-HRTS_400x400.jpg",
        "embeds": [{
            "title": "📡 Endfield Daily Check-in Report",
            "color": embed_color,
            "fields": fields,
            "footer": {
                "text": f"Time: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} (UTC)",
                "icon_url": "https://assets.skport.com/assets/favicon.ico"
            }
        }]
    }

    if not all_success and discord_config.get("user_id"):
        payload["content"] = f"<@{discord_config.get('user_id')}> Script encountered an error, please check logs!"

    try:
        requests.post(
            discord_config.get("webhook_url"),
            json=payload,
            timeout=10
        )
        logger.info("Discord notification sent successfully.")
    except Exception as e:
        logger.error(f"Failed to send Discord webhook: {str(e)}")


if __name__ == "__main__":
    main()
