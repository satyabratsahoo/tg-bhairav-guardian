import logging
from telegram import Update, ChatPermissions
from telegram.ext import ContextTypes
from guardian import db, router
from guardian.utils.helpers import (
    check_admin_and_bot_rights,
    get_target_user,
    is_user_admin,
    get_mention_html,
)

logger = logging.getLogger("guardian.handlers.warnings")

async def apply_warning_penalty(chat, target_id: int, target_name: str, warn_limit: int, new_warns: int) -> None:
    settings = db.get_chat_settings(chat.id)
    penalty = settings.get("warn_penalty", "ban").lower()
    mention = get_mention_html(target_id, target_name)
    
    db.reset_warnings(chat.id, target_id)
    db.unmute_user(chat.id, target_id)
    db.update_reputation(target_id, -30)
    
    if penalty == "mute":
        try:
            await chat.restrict_member(target_id, permissions=ChatPermissions(can_send_messages=False))
            db.mute_user(chat.id, target_id, None) # Perm mute
            await chat.send_message(
                f"🔇 <b>Permanently Muted:</b> {mention} exceeded warnings limit (<b>{new_warns}/{warn_limit}</b>) and has been muted.",
                parse_mode="HTML"
            )
            logger.info(f"User {target_id} permanently muted in chat {chat.id} due to warning limit.")
        except Exception as e:
            logger.error(f"Failed to mute user on warnings limit: {e}")
    elif penalty == "kick":
        try:
            await chat.ban_member(target_id)
            await chat.unban_member(target_id)
            await chat.send_message(
                f"👢 <b>Kicked:</b> {mention} exceeded warnings limit (<b>{new_warns}/{warn_limit}</b>) and has been kicked.",
                parse_mode="HTML"
            )
            logger.info(f"User {target_id} kicked in chat {chat.id} due to warning limit.")
        except Exception as e:
            logger.error(f"Failed to kick user on warnings limit: {e}")
    else: # Default ban
        try:
            await chat.ban_member(target_id)
            await chat.send_message(
                f"🚫 <b>Banned:</b> {mention} exceeded warnings limit (<b>{new_warns}/{warn_limit}</b>) and has been banned.",
                parse_mode="HTML"
            )
            logger.info(f"User {target_id} banned in chat {chat.id} due to warning limit.")
        except Exception as e:
            logger.error(f"Failed to ban user on warnings limit: {e}")

@router.command("warn")
async def warn_user_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await check_admin_and_bot_rights(update, context):
        return
    
    target_id, target_name = await get_target_user(update, context)
    if not target_id:
        return
        
    chat = update.effective_chat
    if await is_user_admin(chat, target_id):
        await update.message.reply_text("❌ Cannot warn an administrator.")
        return

    settings = db.get_chat_settings(chat.id)
    warn_limit = settings["warn_limit"]
    
    new_warns = db.add_warning(chat.id, target_id)
    
    if new_warns >= warn_limit:
        await apply_warning_penalty(chat, target_id, target_name, warn_limit, new_warns)
    else:
        db.update_reputation(target_id, -10)
        mention = get_mention_html(target_id, target_name)
        await update.message.reply_html(
            f"⚠️ <b>Warning:</b> {mention} has been warned (<b>{new_warns}/{warn_limit}</b>)."
        )

@router.command("unwarn")
async def unwarn_user_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await check_admin_and_bot_rights(update, context):
        return
    
    target_id, target_name = await get_target_user(update, context)
    if not target_id:
        return
        
    chat = update.effective_chat
    new_count = db.remove_warning(chat.id, target_id)
    mention = get_mention_html(target_id, target_name)
    await update.message.reply_html(
        f"⚠️ <b>Warning Removed:</b> {mention} warning count decreased. Current: <b>{new_count}</b>."
    )

@router.command("resetwarns")
async def reset_warns_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await check_admin_and_bot_rights(update, context):
        return
    
    target_id, target_name = await get_target_user(update, context)
    if not target_id:
        return
        
    chat = update.effective_chat
    db.reset_warnings(chat.id, target_id)
    mention = get_mention_html(target_id, target_name)
    await update.message.reply_html(f"⚠️ <b>Warnings Reset:</b> Warning count for {mention} has been reset to 0.")

@router.command("warns")
async def warns_user_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    if not chat or chat.type == "private":
        await update.message.reply_text("❌ This command can only be used in groups.")
        return
        
    target_id, target_name = await get_target_user(update, context)
    if not target_id:
        return
        
    settings = db.get_chat_settings(chat.id)
    warn_limit = settings["warn_limit"]
    count = db.get_warnings(chat.id, target_id)
    mention = get_mention_html(target_id, target_name)
    await update.message.reply_html(f"ℹ️ {mention} has <b>{count}/{warn_limit}</b> warnings.")
