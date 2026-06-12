import asyncio
import logging
from typing import Tuple, Optional
from telegram import Update, ChatPermissions
from telegram.ext import ContextTypes
from guardian import db

logger = logging.getLogger("guardian.helpers")

async def is_user_admin(chat, user_id: int) -> bool:
    if user_id == 1087968824:  # GroupAnonymousBot ID
        return True
    try:
        member = await chat.get_member(user_id)
        return member.status in ["administrator", "creator"]
    except Exception as e:
        logger.error(f"Error checking admin status for {user_id}: {e}")
        return False

async def is_bot_admin(chat, bot_id: int) -> bool:
    try:
        member = await chat.get_member(bot_id)
        return member.status == "administrator"
    except Exception:
        return False

def get_mention_html(user_id: int, full_name: str) -> str:
    escaped_name = full_name.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return f'<a href="tg://user?id={user_id}">{escaped_name}</a>'

async def delete_after_delay(message, delay=10):
    try:
        await asyncio.sleep(delay)
        await message.delete()
    except Exception:
        pass

async def check_admin_and_bot_rights(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    chat = update.effective_chat
    if not chat or chat.type == "private":
        if update.message:
            await update.message.reply_text("❌ This command can only be used in groups.")
        return False
        
    sender_id = update.effective_user.id
    if not await is_user_admin(chat, sender_id):
        if update.message:
            await update.message.reply_text("❌ You do not have administrator permissions to run this command.")
        return False
        
    bot_id = context.bot.id
    if not await is_bot_admin(chat, bot_id):
        if update.message:
            await update.message.reply_text("❌ I must be an administrator with appropriate permissions to perform this action.")
        return False
        
    return True

async def get_target_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> Tuple[Optional[int], Optional[str]]:
    message = update.message
    if not message:
        return None, None

    # Case 1: Reply to a message
    if message.reply_to_message:
        target = message.reply_to_message.from_user
        db.record_user(target.id, target.username, target.full_name)
        return target.id, target.full_name

    # Case 2: Mention, username or ID in args
    if context.args:
        arg = context.args[0]
        # Check numeric ID
        if arg.isdigit():
            user_id = int(arg)
            user_info = db.get_user_by_username(arg)
            full_name = user_info["full_name"] if user_info else f"User {user_id}"
            return user_id, full_name
            
        # Check username
        if arg.startswith("@"):
            user_info = db.get_user_by_username(arg)
            if user_info:
                return user_info["user_id"], user_info["full_name"]
            else:
                for entity in message.entities:
                    if entity.type == "text_mention":
                        return entity.user.id, entity.user.full_name
                await message.reply_text(f"❌ Could not resolve username '{arg}'. They must interact with me first.")
                return None, None

    await message.reply_text("❌ Please reply to a user's message or specify a user ID / @username.")
    return None, None

def parse_duration(arg: str) -> Optional[int]:
    if not arg:
        return None
    try:
        unit = arg[-1].lower()
        val = int(arg[:-1])
        if unit == 's':
            return val
        elif unit == 'm':
            return val * 60
        elif unit == 'h':
            return val * 3600
        elif unit == 'd':
            return val * 86400
        else:
            return int(arg) * 60
    except ValueError:
        return None
