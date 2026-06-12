import time
import random
import logging
import asyncio
from typing import Dict
from telegram import (
    Update,
    ChatPermissions,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.ext import ContextTypes
from guardian import db, router
from guardian.config import (
    SPAM_NAME_KEYWORDS,
    CAPTCHA_EMOJIS,
    PROBATION_PERIOD_SECONDS,
)
from guardian.utils.helpers import (
    is_bot_admin,
    get_mention_html,
    is_user_admin,
)
from guardian.core.firewall import (
    track_join_and_check_flood,
    execute_firewall_lockdown,
)
from guardian.core.protection import (
    is_suspicious_username,
    verify_has_profile_photo,
)

logger = logging.getLogger("guardian.handlers.welcome")

# In-memory stores
pending_captchas: Dict[tuple, tuple] = {} # (chat_id, user_id) -> (message_id, Task)

@router.command("start")
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    chat = update.effective_chat
    
    # Check deep link start verification payloads
    if chat.type == "private" and context.args:
        payload = context.args[0]
        if payload.startswith("verify_"):
            try:
                chat_id = int(payload.split("_")[1])
                context.user_data["pending_verify_chat_id"] = chat_id
                
                # Check if group exists and get title
                try:
                    g_info = await context.bot.get_chat(chat_id)
                    title = g_info.title
                except Exception:
                    title = "the group"
                    
                from guardian.handlers.verification import get_verification_keyboard
                await update.message.reply_html(
                    f"🛡️ <b>Identity Verification: {title}</b>\n\n"
                    "This group enforces strict identity verification to prevent spam and scrape bots.\n"
                    "Please click the button below to share your contact details and verify your account.",
                    reply_markup=get_verification_keyboard()
                )
                return
            except Exception as e:
                logger.error(f"Error parsing verification deep link payload: {e}")
                
    if chat.type == "private":
        welcome_text = (
            f"Hi {user.mention_html()}! 🛡️ I am <b>Bhairav Guardian</b>, an advanced group moderation bot.\n\n"
            "To use me, add me to your Telegram Group and promote me to <b>Administrator</b> with permissions to:\n"
            "- Delete Messages\n"
            "- Ban Users\n"
            "- Restrict Members\n\n"
            "Use /help to see the admin commands list."
        )
    else:
        welcome_text = (
            f"Hi {user.mention_html()}! 🛡️ I am active and guarding this group.\n"
            "Admins can configure advanced filters and policies using /settings or PM /admin."
        )
    await update.message.reply_html(welcome_text)

async def kick_after_timeout(chat_id: int, user_id: int, message_id: int, bot) -> None:
    try:
        await asyncio.sleep(120)
        if (chat_id, user_id) in pending_captchas:
            await bot.ban_chat_member(chat_id, user_id)
            await bot.unban_chat_member(chat_id, user_id)
            db.increment_stat(chat_id, "captcha_failed")
            try:
                await bot.delete_message(chat_id, message_id)
            except Exception:
                pass
                
            pending_captchas.pop((chat_id, user_id), None)
            logger.info(f"Auto-kicked user {user_id} in chat {chat_id} due to CAPTCHA timeout.")
    except asyncio.CancelledError:
        pass
    except Exception as e:
        logger.error(f"Error in CAPTCHA auto-kick: {e}")

@router.callback_query("^captcha_click:")
async def captcha_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    data = query.data
    
    parts = data.split(":")
    result = parts[1]
    target_user_id = int(parts[2])
    
    clicking_user_id = query.from_user.id
    chat_id = query.message.chat_id
    
    if clicking_user_id != target_user_id:
        await query.answer("❌ This verification challenge is not for you!", show_alert=True)
        return
        
    if (chat_id, target_user_id) in pending_captchas:
        _, task = pending_captchas.pop((chat_id, target_user_id))
        task.cancel()
        
    if result == "correct":
        await query.answer("✅ Verification successful! Welcome to the group.", show_alert=True)
        try:
            # check if they also need phone verification
            settings = db.get_chat_settings(chat_id)
            is_verified = db.is_user_verified(target_user_id)
            if settings["phone_required"] and not is_verified:
                # Keep muted and alert about phone verification
                mention = get_mention_html(clicking_user_id, query.from_user.full_name)
                bot_info = await context.bot.get_me()
                keyboard = InlineKeyboardMarkup([[
                    InlineKeyboardButton("📱 Verify Phone Contact", url=f"https://t.me/{bot_info.username}?start=verify_{chat_id}")
                ]])
                await query.message.chat.send_message(
                    f"⚠️ {mention}, CAPTCHA solved, but this group requires phone verification.\n"
                    "Please verify your identity in Private Chat to unlock posting privileges.",
                    reply_markup=keyboard,
                    parse_mode="HTML"
                )
            else:
                await query.message.chat.restrict_member(
                    target_user_id,
                    permissions=ChatPermissions(
                        can_send_messages=True,
                        can_send_media_messages=True,
                        can_send_polls=True,
                        can_send_other_messages=True,
                        can_add_web_page_previews=True
                    )
                )
        except Exception as e:
            logger.error(f"Failed to unmute verified user: {e}")
    else:
        await query.answer("❌ Incorrect choice! You have been kicked.", show_alert=True)
        try:
            await query.message.chat.ban_member(target_user_id)
            await query.message.chat.unban_member(target_user_id)
            db.increment_stat(chat_id, "captcha_failed")
        except Exception as e:
            logger.error(f"Failed to kick user due to failed CAPTCHA: {e}")
            
    try:
        await query.message.delete()
    except Exception:
        pass

# Message handler for new chat members
@router.message(filters.StatusUpdate.NEW_CHAT_MEMBERS)
async def welcome_new_members(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    if not chat:
        return
        
    settings = db.get_chat_settings(chat.id)
    bot_id = context.bot.id
    is_bot_ad = await is_bot_admin(chat, bot_id)
    
    for member in update.message.new_chat_members:
        if member.id == bot_id:
            await update.message.reply_html(
                "🛡️ <b>Bhairav Guardian</b> is active! Promote me to admin with 'Restrict Members' and 'Delete Messages' to activate protection filters."
            )
            continue
            
        # Record join time
        db.record_join(chat.id, member.id)
        
        # 1. Firewall rate check
        if settings["firewall_enabled"]:
            if track_join_and_check_flood(chat.id) and is_bot_ad:
                await execute_firewall_lockdown(chat, context.bot)
                continue
        
        # 2. Profile Anti-Spam Scanner (Suspicious Username & No Profile Photo)
        name_str = f"{member.first_name or ''} {member.last_name or ''} @{member.username or ''}".lower()
        is_spammer = False
        
        # Keyword check
        for kw in SPAM_NAME_KEYWORDS:
            if kw in name_str:
                is_spammer = True
                break
                
        # Advanced Profile check: Suspicious Username heuristic AND No profile photo
        if not is_spammer and is_bot_ad:
            has_photo = await verify_has_profile_photo(context.bot, member.id)
            is_suspicious = is_suspicious_username(member.username)
            if not has_photo and is_suspicious:
                is_spammer = True
                logger.info(f"Flagged user {member.id} as spammer due to empty profile details + suspicious username.")

        if is_spammer and is_bot_ad:
            try:
                await chat.ban_member(member.id)
                await update.message.delete()
                mention = get_mention_html(member.id, member.full_name)
                await chat.send_message(
                    f"🛡️ <b>Bhairav Guardian Auto-Eviction:</b> Evicted {mention} instantly due to suspicious spam profile signature.",
                    parse_mode="HTML"
                )
                db.increment_stat(chat.id, "spam_banned")
                logger.info(f"Auto-evicted spam-joiner {member.id} in chat {chat.id}")
                continue
            except Exception as e:
                logger.error(f"Failed to auto-evict spam-joiner: {e}")
                
        # 3. Welcome Greetings & CAPTCHA/Identity verification
        if not settings["welcome_enabled"]:
            continue
            
        mention = get_mention_html(member.id, member.full_name)
        
        # Check if phone number is required for the chat
        is_verified = db.is_user_verified(member.id)
        
        if settings["phone_required"] and not is_verified and is_bot_ad:
            try:
                # Restrict user
                await chat.restrict_member(member.id, permissions=ChatPermissions(can_send_messages=False))
                
                bot_info = await context.bot.get_me()
                keyboard = InlineKeyboardMarkup([[
                    InlineKeyboardButton("📱 Verify Identity", url=f"https://t.me/{bot_info.username}?start=verify_{chat.id}")
                ]])
                
                await update.message.reply_html(
                    f"Welcome {mention}! 🛡️\n\n"
                    "This group requires <b>identity verification</b>.\n"
                    "Please click the button below to verify your phone number in Private Chat to unlock group privileges.",
                    reply_markup=keyboard
                )
                continue
            except Exception as e:
                logger.error(f"Failed to initiate phone verification for user {member.id}: {e}")
        
        # Standard CAPTCHA fallback
        if settings["captcha_enabled"] and is_bot_ad:
            try:
                await chat.restrict_member(member.id, permissions=ChatPermissions(can_send_messages=False))
                
                all_keys = list(CAPTCHA_EMOJIS.keys())
                target_key = random.choice(all_keys)
                target_emoji = CAPTCHA_EMOJIS[target_key]
                
                distractors = []
                while len(distractors) < 2:
                    dist_key = random.choice(all_keys)
                    dist_emoji = CAPTCHA_EMOJIS[dist_key]
                    if dist_emoji != target_emoji and dist_emoji not in distractors:
                        distractors.append(dist_emoji)
                        
                options = [target_emoji] + distractors
                random.shuffle(options)
                
                keyboard = []
                for opt in options:
                    res_val = "correct" if opt == target_emoji else "wrong"
                    keyboard.append(InlineKeyboardButton(opt, callback_data=f"captcha_click:{res_val}:{member.id}:{target_emoji}"))
                reply_markup = InlineKeyboardMarkup([keyboard])
                
                captcha_msg = await update.message.reply_html(
                    f"Welcome {mention}! 🛡️\n\n"
                    "Please solve the verification CAPTCHA to prove you are human.\n"
                    f"<b>Click the button matching the target: {target_key}</b> within 2 minutes.",
                    reply_markup=reply_markup
                )
                
                kick_task = asyncio.create_task(kick_after_timeout(chat.id, member.id, captcha_msg.message_id, context.bot))
                pending_captchas[(chat.id, member.id)] = (captcha_msg.message_id, kick_task)
            except Exception as e:
                logger.error(f"Failed to set up CAPTCHA for user {member.id}: {e}")
        else:
            await update.message.reply_html(f"Welcome {mention} to the group!")
