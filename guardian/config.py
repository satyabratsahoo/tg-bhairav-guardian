import os
import re
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

# Database Path
DB_FILE = "guardian.db"

# Basic list of keywords to filter
BANNED_KEYWORDS = [
    "scam",
    "free money",
    "click here for prize",
    "double your crypto",
    "get rich quick",
]

# Spam keywords for user names & usernames
SPAM_NAME_KEYWORDS = [
    "crypto",
    "forex",
    "invest",
    "t.me/",
    "telegram.me/",
    "free money",
    "get rich",
    "doubler",
    "officia1",
    "support_",
]

# Emojis for CAPTCHA
CAPTCHA_EMOJIS = {
    "Apple 🍎": "🍎",
    "Banana 🍌": "🍌",
    "Car 🚗": "🚗",
    "Dog 🐶": "🐶",
    "Cat 🐱": "🐱",
    "Plane ✈️": "✈️",
    "Football ⚽": "⚽",
    "Heart ❤️": "❤️",
    "Star ⭐": "⭐",
    "Book 📖": "📖"
}

# Regex to detect Cyrillic, Arabic, Chinese characters
CJK_CYR_ARAB = re.compile(r"[\u0400-\u04FF\u0600-\u06FF\u4e00-\u9fff]")

# Firewall & Protection Parameters
MAX_JOINS_IN_WINDOW = 5       # Max joins before firewall lockdown
JOIN_WINDOW_SECONDS = 10.0     # Time window for joins tracking
COMMAND_COOLDOWN_SECONDS = 2.0 # Cooldown between user command calls
REPUTATION_RESTRICTION_LIMIT = 50 # Below this rep, users are restricted
PROBATION_PERIOD_SECONDS = 86400 # 24 hours
