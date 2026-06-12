import time
import logging
from typing import Dict, List
from telegram import ChatPermissions
from guardian import db
from guardian.config import MAX_JOINS_IN_WINDOW, JOIN_WINDOW_SECONDS

logger = logging.getLogger("guardian.firewall")

# In-memory store for join time tracking (chat_id -> List of timestamps)
join_history: Dict[int, List[float]] = {}

def track_join_and_check_flood(chat_id: int) -> bool:
    """
    Track a new member join event. Returns True if join flood firewall is triggered.
    """
    now = time.time()
    if chat_id not in join_history:
        join_history[chat_id] = []
        
    # Remove joins outside the time window
    join_history[chat_id] = [t for t in join_history[chat_id] if now - t <= JOIN_WINDOW_SECONDS]
    
    # Add current join event
    join_history[chat_id].append(now)
    
    if len(join_history[chat_id]) >= MAX_JOINS_IN_WINDOW:
        logger.warning(f"Firewall Triggered in chat {chat_id}! Join count: {len(join_history[chat_id])}")
        return True
    return False

async def execute_firewall_lockdown(chat, bot) -> None:
    """
    Restrict posting permissions in the chat and broadcast a firewall alert message.
    """
    try:
        # Restrict non-admins from posting entirely
        await chat.set_permissions(
            ChatPermissions(
                can_send_messages=False,
                can_send_media_messages=False,
                can_send_polls=False,
                can_send_other_messages=False,
                can_add_web_page_previews=False
            )
        )
        alert_msg = (
            "🔥 <b>FIREWALL LOCKDOWN ACTIVE</b> 🔥\n\n"
            "An extremely high rate of new member joins (potential bot raid) has been detected.\n"
            "This chat is temporarily locked down. Admins can unlock it using /unlock."
        )
        await bot.send_message(chat_id=chat.id, text=alert_msg, parse_mode="HTML")
        logger.info(f"Firewall locked down chat {chat.id}")
        db.increment_stat(chat.id, "firewall_lockdowns")
    except Exception as e:
        logger.error(f"Failed to execute firewall lockdown in chat {chat.id}: {e}")

def parse_country_code(phone: str) -> str:
    """
    Extract the country code from a phone number string.
    Example: '+12345678' -> '+1' or '+919876543210' -> '+91'
    """
    clean_phone = "".join(c for c in phone if c.isdigit() or c == "+")
    if not clean_phone.startswith("+"):
        clean_phone = "+" + clean_phone
        
    # Check common 3-digit country codes
    # For a general heuristic, we can extract the first 3 digits after the plus sign, or first 2, or first 1
    # Simple prefixes list lookup or just return first 3 characters
    if len(clean_phone) > 3:
        # Match common prefixes (like +91, +44, +1, +7)
        # We'll just return the first few digits.
        if clean_phone.startswith("+1") or clean_phone.startswith("+7"):
            return clean_phone[:2] # +1, +7
        if len(clean_phone) >= 4:
            # Multi-digit codes e.g. +91, +380, etc.
            # Return up to 3 digits (e.g. +380, +998)
            return clean_phone[:4]
    return clean_phone[:3]
