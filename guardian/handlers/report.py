import time
import asyncio
import logging
from telegram import Update
from telegram.ext import ContextTypes
from guardian import db, router
from guardian.utils.helpers import (
    is_user_admin,
    get_mention_html,
    delete_after_delay,
)

logger = logging.getLogger("guardian.handlers.report")

# In-memory store to prevent report command flooding (reporter_id -> last_report_time)
reporter_rate_limits = {}

@router.command("report")
async def report_user_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    if not chat or chat.type == "private":
        await update.message.reply_text("❌ This command can only be used in groups.")
        return
        
    message = update.message
    if not message.reply_to_message:
        reply = await message.reply_text("❌ Reply to a spammer's message with `/report` to vote for a ban.", parse_mode="HTML")
        asyncio.create_task(delete_after_delay(message, 5))
        asyncio.create_task(delete_after_delay(reply, 10))
        return
        
    target_user = message.reply_to_message.from_user
    reporter_user = update.effective_user
    
    # Check if target is admin or bot
    if await is_user_admin(chat, target_user.id):
        await message.reply_text("❌ Cannot report an administrator.")
        return
    if target_user.id == context.bot.id:
        await message.reply_text("❌ You cannot report me!")
        return
    if target_user.id == reporter_user.id:
        await message.reply_text("❌ You cannot report yourself!")
        return
        
    # Protection Step: Report Flood Cooldown
    now = time.time()
    last_report = reporter_rate_limits.get(reporter_user.id, 0.0)
    if now - last_report < 15.0: # 15 seconds cooldown
        warn = await message.reply_text("⚠️ Please wait a bit before raising another report.")
        asyncio.create_task(delete_after_delay(message, 5))
        asyncio.create_task(delete_after_delay(warn, 10))
        return
    reporter_rate_limits[reporter_user.id] = now
        
    db.record_user(target_user.id, target_user.username, target_user.full_name)
    db.record_user(reporter_user.id, reporter_user.username, reporter_user.full_name)
    
    num_reports = db.add_report(chat.id, target_user.id, reporter_user.id)
    logger.info(f"User {target_user.id} reported by {reporter_user.id} in chat {chat.id}. Total reports: {num_reports}")
    
    try:
        await message.delete()
    except Exception:
        pass
        
    if num_reports >= 2:
        try:
            await chat.ban_member(target_user.id)
            db.clear_reports(chat.id, target_user.id)
            db.reset_warnings(chat.id, target_user.id)
            db.unmute_user(chat.id, target_user.id)
            db.update_reputation(target_user.id, -50)
            db.increment_stat(chat.id, "spam_banned")
            
            mention = get_mention_html(target_user.id, target_user.full_name)
            await chat.send_message(
                f"🚫 <b>Auto-Banned:</b> {mention} has been banned due to receiving multiple reports for DM spam/calls from group members.",
                parse_mode="HTML"
            )
        except Exception as e:
            logger.error(f"Failed to auto-ban reported user: {e}")
    else:
        mention = get_mention_html(target_user.id, target_user.full_name)
        notify = await chat.send_message(
            f"⚠️ {mention} has been reported for DM spam (<b>{num_reports}/2</b> votes). They will be banned if reported again.",
            parse_mode="HTML"
        )
        asyncio.create_task(delete_after_delay(notify, 15))
