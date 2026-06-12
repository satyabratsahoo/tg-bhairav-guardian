import time
import logging
from guardian import db
from guardian.config import COMMAND_COOLDOWN_SECONDS, REPUTATION_RESTRICTION_LIMIT

logger = logging.getLogger("guardian.protection")

# In-memory store for command rate limits (user_id -> last_command_time)
command_cooldowns = {}

def is_command_cooldown_active(user_id: int) -> bool:
    """
    Check if a command rate limit cooldown is active for a user.
    Returns True if user is rate-limited, False otherwise.
    """
    now = time.time()
    last_time = command_cooldowns.get(user_id, 0.0)
    if now - last_time < COMMAND_COOLDOWN_SECONDS:
        return True
    command_cooldowns[user_id] = now
    return False

def check_low_reputation_restriction(user_id: int) -> bool:
    """
    Check if a user should be restricted due to having low reputation (rep < 50).
    """
    rep = db.get_reputation(user_id)
    return rep < REPUTATION_RESTRICTION_LIMIT

def is_suspicious_username(username: str) -> bool:
    """
    Heuristics to check if a username looks like a random bot account.
    E.g., ends in a sequence of more than 5 consecutive digits.
    """
    if not username:
        return False
        
    # Count consecutive numbers at the end
    num_suffix_len = 0
    for char in reversed(username):
        if char.isdigit():
            num_suffix_len += 1
        else:
            break
            
    if num_suffix_len >= 5:
        return True
    return False

async def verify_has_profile_photo(bot, user_id: int) -> bool:
    """
    Check if the user has at least one profile photo.
    Returns True if they do, or False if they have no profile photos.
    """
    try:
        photos = await bot.get_user_profile_photos(user_id, limit=1)
        return photos.total_count > 0
    except Exception as e:
        logger.error(f"Error checking profile photo for user {user_id}: {e}")
        # If API fails (e.g. privacy settings or network issues), default to True to prevent false positives
        return True
