import time
import re
import asyncio
import logging
from telegram import Update, ChatPermissions
from telegram.ext import ContextTypes, filters
from guardian import db, router
from guardian.config import (
    BANNED_KEYWORDS,
    CJK_CYR_ARAB,
    REPUTATION_RESTRICTION_LIMIT,
)
from guardian.utils.helpers import (
    is_user_admin,
    get_mention_html,
    delete_after_delay,
)
from guardian.handlers.warnings import apply_warning_penalty
from guardian.core.protection import (
    check_low_reputation_restriction,
    verify_has_profile_photo,
)

logger = logging.getLogger("guardian.handlers.message_filter")

# In-memory stores
user_message_timestamps = {} # (chat_id, user_id) -> list of timestamps
user_message_counts = {} # (chat_id, user_id) -> int (for reputation increments)

async def check_message_content(update: Update, context: ContextTypes.DEFAULT_TYPE, is_edit: bool = False) -> bool:
    """
    Core checking engine. Scans a message for links, media, stickers, scripts, keywords.
    Returns True if the message was flag-deleted and handled, False otherwise.
    """
    message = update.message if not is_edit else update.edited_message
    if not message:
        return False
        
    user = message.from_user
    chat = message.chat
    
    if not user or chat.type == "private":
        return False
        
    # Record/trace user
    db.record_user(user.id, user.username, user.full_name)
    
    # Exclude admins
    if await is_user_admin(chat, user.id):
        return False

    settings = db.get_chat_settings(chat.id)
    mention = get_mention_html(user.id, user.full_name)
    
    # Check if user has low reputation restriction
    has_low_rep = check_low_reputation_restriction(user.id)
    
    # Check if account is in 24h Probation Period
    joined_at = db.get_join_time(chat.id, user.id)
    is_in_probation = (time.time() - joined_at < 86400)
    
    # Identity verification check: if unidentified user (no username AND no profile photo)
    is_unidentified = False
    if not user.username:
        has_photo = await verify_has_profile_photo(context.bot, user.id)
        if not has_photo:
            is_unidentified = True

    # Link presence
    has_link = False
    if message.entities:
        for entity in message.entities:
            if entity.type in ["url", "text_link"]:
                has_link = True
                break
    if not has_link and message.text:
        text_lower = message.text.lower()
        if "t.me/" in text_lower or "telegram.me/" in text_lower:
            has_link = True

    # Media presence
    is_media = (
        message.photo or
        message.video or
        message.document or
        message.voice or
        message.audio or
        message.video_note
    )

    # Sticker/GIF presence
    is_sticker = (
        message.sticker is not None or
        message.animation is not None
    )

    # Forward presence
    is_forwarded = (
        message.forward_date is not None or
        message.forward_from is not None or
        message.forward_from_chat is not None or
        message.forward_origin is not None
    )

    # A. Low Reputation, Probation, or Unidentified Restrictions
    if (is_in_probation or has_low_rep or is_unidentified) and (has_link or is_media or is_sticker or is_forwarded):
        try:
            await message.delete()
            db.update_reputation(user.id, -5)
            db.increment_stat(chat.id, "spam_deleted")
            
            reason = "your account is under a 24-hour probation period"
            if has_low_rep:
                reason = "your account reputation is low (< 50)"
            elif is_unidentified:
                reason = "your account profile details are empty (unidentified user)"
                
            prob_warn = await chat.send_message(
                f"⚠️ {mention}, {reason}. "
                "Sending links, media, stickers, or forwarded posts is restricted.",
                parse_mode="HTML"
            )
            asyncio.create_task(delete_after_delay(prob_warn, 10))
        except Exception as e:
            logger.error(f"Failed to delete restricted message: {e}")
        return True

    # B. Forward Filter
    if settings.get("forward_filter_enabled", 0) and is_forwarded:
        try:
            await message.delete()
            db.update_reputation(user.id, -5)
            db.increment_stat(chat.id, "spam_deleted")
            fwd_warn = await chat.send_message(
                f"⚠️ Forwarded posts are not allowed in this group, {mention}.",
                parse_mode="HTML"
            )
            asyncio.create_task(delete_after_delay(fwd_warn, 10))
        except Exception as e:
            logger.error(f"Failed to delete forwarded message: {e}")
        return True

    # C. Sticker and GIF Filter
    if settings.get("sticker_filter_enabled", 0) and is_sticker:
        try:
            await message.delete()
            db.update_reputation(user.id, -5)
            db.increment_stat(chat.id, "spam_deleted")
            stk_warn = await chat.send_message(
                f"⚠️ Stickers and GIFs are not allowed in this group, {mention}.",
                parse_mode="HTML"
            )
            asyncio.create_task(delete_after_delay(stk_warn, 10))
        except Exception as e:
            logger.error(f"Failed to delete sticker: {e}")
        return True

    # D. Media Filter
    if settings.get("media_filter_enabled", 0) and is_media:
        try:
            await message.delete()
            db.update_reputation(user.id, -5)
            db.increment_stat(chat.id, "spam_deleted")
            med_warn = await chat.send_message(
                f"⚠️ Media uploads are not allowed in this group, {mention}.",
                parse_mode="HTML"
            )
            asyncio.create_task(delete_after_delay(med_warn, 10))
        except Exception as e:
            logger.error(f"Failed to delete media: {e}")
        return True

    # E. Link Filter
    if settings.get("link_filter_enabled", 1) and has_link:
        try:
            await message.delete()
            db.update_reputation(user.id, -5)
            db.increment_stat(chat.id, "spam_deleted")
            link_warn = await chat.send_message(
                f"⚠️ Links are not allowed in this group, {mention}. Message removed.",
                parse_mode="HTML"
            )
            asyncio.create_task(delete_after_delay(link_warn, 10))
        except Exception as e:
            logger.error(f"Failed to delete link message: {e}")
        return True

    # F. Language / Script Filter
    if settings.get("language_filter_enabled", 0) and message.text:
        if CJK_CYR_ARAB.search(message.text):
            try:
                await message.delete()
                db.update_reputation(user.id, -5)
                db.increment_stat(chat.id, "spam_deleted")
                lang_warn = await chat.send_message(
                    f"⚠️ Non-Latin character scripts are restricted in this group, {mention}.",
                    parse_mode="HTML"
                )
                asyncio.create_task(delete_after_delay(lang_warn, 10))
            except Exception as e:
                logger.error(f"Failed to delete foreign script message: {e}")
            return True

    # G. Banned Keywords Filter
    if message.text:
        text = message.text.lower()
        for keyword in BANNED_KEYWORDS:
            if keyword in text:
                try:
                    await message.delete()
                except Exception:
                    pass
                
                db.increment_stat(chat.id, "spam_deleted")
                warn_limit = settings["warn_limit"]
                new_warns = db.add_warning(chat.id, user.id)
                db.increment_stat(chat.id, "member_warns")
                
                if new_warns >= warn_limit:
                    await apply_warning_penalty(chat, user.id, user.full_name, warn_limit, new_warns)
                else:
                    db.update_reputation(user.id, -10)
                    kw_warn = await chat.send_message(
                        f"⚠️ <b>Warning:</b> {mention} warned (<b>{new_warns}/{warn_limit}</b>) for containing banned keywords.",
                        parse_mode="HTML"
                    )
                    asyncio.create_task(delete_after_delay(kw_warn, 10))
                return True
                
    return False

@router.message(filters.ALL & ~filters.COMMAND & ~filters.StatusUpdate.ALL & ~filters.UpdateType.EDITED_MESSAGE)
async def handle_incoming_messages(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
        
    user = update.effective_user
    chat = update.effective_chat
    
    if not user or chat.type == "private":
        return
        
    # Check if user is admin
    if await is_user_admin(chat, user.id):
        return

    settings = db.get_chat_settings(chat.id)
    mention = get_mention_html(user.id, user.full_name)

    # 1. Anti-Flood Filter (Only on incoming messages, not edits)
    if settings.get("anti_flood_enabled", 1):
        now = time.time()
        key = (chat.id, user.id)
        timestamps = user_message_timestamps.get(key, [])
        timestamps = [t for t in timestamps if now - t <= 3.0]
        timestamps.append(now)
        user_message_timestamps[key] = timestamps
        
        if len(timestamps) > 5:
            try:
                await update.message.delete()
            except Exception:
                pass
                
            try:
                await chat.restrict_member(user.id, permissions=ChatPermissions(can_send_messages=False))
                db.mute_user(chat.id, user.id, 300) # 5 mins
                db.update_reputation(user.id, -20)
                db.increment_stat(chat.id, "member_mutes")
                
                flood_warn = await chat.send_message(
                    f"🌊 {mention} has been temporarily muted for <b>5 minutes</b> due to rapid spam flooding.",
                    parse_mode="HTML"
                )
                asyncio.create_task(delete_after_delay(flood_warn, 10))
            except Exception as e:
                logger.error(f"Failed to mute flooding user: {e}")
            return

    # Run core content checks
    flagged = await check_message_content(update, context, is_edit=False)
    if flagged:
        return

    # 2. Increment reputation for clean messaging (1 rep point for every 10 clean messages)
    key = (chat.id, user.id)
    msg_count = user_message_counts.get(key, 0) + 1
    if msg_count >= 10:
        db.update_reputation(user.id, 1)
        user_message_counts[key] = 0
    else:
        user_message_counts[key] = msg_count

@router.message(filters.UpdateType.EDITED_MESSAGE)
async def handle_edited_messages(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Scan message edits. This stops spammers who post clean text first, then edit it to insert spam."""
    if not update.edited_message:
        return
        
    user = update.edited_message.from_user
    chat = update.edited_message.chat
    
    if not user or chat.type == "private":
        return
        
    # Check admin status
    if await is_user_admin(chat, user.id):
        return

    # Scan the content of the edited message
    await check_message_content(update, context, is_edit=True)
