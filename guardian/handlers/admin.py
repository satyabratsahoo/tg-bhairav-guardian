import logging
import asyncio
from typing import Optional
from telegram import (
    Update,
    ChatPermissions,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.ext import ContextTypes
from guardian import db, router
from guardian.utils.helpers import (
    check_admin_and_bot_rights,
    get_target_user,
    is_user_admin,
    get_mention_html,
    parse_duration,
)
from guardian.core.firewall import execute_firewall_lockdown

logger = logging.getLogger("guardian.handlers.admin")

# Commands
@router.command("ban")
async def ban_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await check_admin_and_bot_rights(update, context):
        return
    
    target_id, target_name = await get_target_user(update, context)
    if not target_id:
        return
        
    chat = update.effective_chat
    if await is_user_admin(chat, target_id):
        await update.message.reply_text("❌ Cannot ban an administrator.")
        return

    try:
        await chat.ban_member(target_id)
        mention = get_mention_html(target_id, target_name)
        await update.message.reply_html(f"🚫 <b>Banned:</b> {mention} has been banned from the group.")
        db.reset_warnings(chat.id, target_id)
        db.unmute_user(chat.id, target_id)
        db.clear_reports(chat.id, target_id)
        db.increment_stat(chat.id, "member_bans")
        logger.info(f"Banned user {target_id} in chat {chat.id}")
    except Exception as e:
        logger.error(f"Failed to ban: {e}")
        await update.message.reply_text("❌ Failed to ban. Make sure I have 'Ban Users' permissions.")

@router.command("unban")
async def unban_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await check_admin_and_bot_rights(update, context):
        return
    
    target_id, target_name = await get_target_user(update, context)
    if not target_id:
        return
        
    chat = update.effective_chat
    try:
        await chat.unban_member(target_id)
        mention = get_mention_html(target_id, target_name)
        await update.message.reply_html(f"✅ <b>Unbanned:</b> {mention} has been unbanned.")
        db.unblacklist_user(target_id)
        logger.info(f"Unbanned user {target_id} in chat {chat.id}")
    except Exception as e:
        logger.error(f"Failed to unban: {e}")
        await update.message.reply_text("❌ Failed to unban. Make sure I have 'Ban Users' permissions.")

@router.command("kick")
async def kick_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await check_admin_and_bot_rights(update, context):
        return
    
    target_id, target_name = await get_target_user(update, context)
    if not target_id:
        return
        
    chat = update.effective_chat
    if await is_user_admin(chat, target_id):
        await update.message.reply_text("❌ Cannot kick an administrator.")
        return

    try:
        await chat.ban_member(target_id)
        await chat.unban_member(target_id)
        mention = get_mention_html(target_id, target_name)
        await update.message.reply_html(f"👢 <b>Kicked:</b> {mention} has been kicked.")
        db.reset_warnings(chat.id, target_id)
        db.unmute_user(chat.id, target_id)
        db.clear_reports(chat.id, target_id)
        db.increment_stat(chat.id, "member_kicks")
        logger.info(f"Kicked user {target_id} in chat {chat.id}")
    except Exception as e:
        logger.error(f"Failed to kick: {e}")
        await update.message.reply_text("❌ Failed to kick user.")

@router.command("mute")
async def mute_user_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await check_admin_and_bot_rights(update, context):
        return
    
    target_id, target_name = await get_target_user(update, context)
    if not target_id:
        return
        
    chat = update.effective_chat
    if await is_user_admin(chat, target_id):
        await update.message.reply_text("❌ Cannot mute an administrator.")
        return

    duration_str = None
    duration_secs = None
    
    if update.message.reply_to_message and context.args:
        duration_str = context.args[0]
    elif not update.message.reply_to_message and len(context.args) > 1:
        duration_str = context.args[1]

    if duration_str:
        duration_secs = parse_duration(duration_str)
        if not duration_secs:
            await update.message.reply_text("❌ Invalid duration format. Use e.g. 30s, 15m, 2h, 1d.")
            return

    try:
        await chat.restrict_member(target_id, permissions=ChatPermissions(can_send_messages=False))
        db.mute_user(chat.id, target_id, duration_secs)
        db.increment_stat(chat.id, "member_mutes")
        mention = get_mention_html(target_id, target_name)
        
        if duration_secs:
            await update.message.reply_html(f"🔇 <b>Muted:</b> {mention} has been muted for <b>{duration_str}</b>.")
        else:
            await update.message.reply_html(f"🔇 <b>Muted:</b> {mention} has been permanently muted.")
        logger.info(f"Muted user {target_id} in chat {chat.id} for {duration_secs}s")
    except Exception as e:
        logger.error(f"Failed to mute: {e}")
        await update.message.reply_text("❌ Failed to mute. Make sure I have 'Restrict Members' permissions.")

@router.command("unmute")
async def unmute_user_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await check_admin_and_bot_rights(update, context):
        return
    
    target_id, target_name = await get_target_user(update, context)
    if not target_id:
        return
        
    chat = update.effective_chat
    try:
        await chat.restrict_member(
            target_id,
            permissions=ChatPermissions(
                can_send_messages=True,
                can_send_media_messages=True,
                can_send_polls=True,
                can_send_other_messages=True,
                can_add_web_page_previews=True
            )
        )
        db.unmute_user(chat.id, target_id)
        mention = get_mention_html(target_id, target_name)
        await update.message.reply_html(f"🔊 <b>Unmuted:</b> {mention} has been unmuted.")
        logger.info(f"Unmuted user {target_id} in chat {chat.id}")
    except Exception as e:
        logger.error(f"Failed to unmute: {e}")
        await update.message.reply_text("❌ Failed to unmute user.")

@router.command("lock")
async def lock_group_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await check_admin_and_bot_rights(update, context):
        return
    
    chat = update.effective_chat
    try:
        await chat.set_permissions(
            ChatPermissions(
                can_send_messages=False,
                can_send_media_messages=False,
                can_send_polls=False,
                can_send_other_messages=False,
                can_add_web_page_previews=False
            )
        )
        await update.message.reply_html("🔒 <b>Group Locked:</b> Non-administrators are restricted from sending messages.")
    except Exception as e:
        logger.error(f"Failed to lock: {e}")
        await update.message.reply_text("❌ Failed to lock group. Make sure I have administrative rights.")

@router.command("unlock")
async def unlock_group_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await check_admin_and_bot_rights(update, context):
        return
    
    chat = update.effective_chat
    try:
        await chat.set_permissions(
            ChatPermissions(
                can_send_messages=True,
                can_send_media_messages=True,
                can_send_polls=True,
                can_send_other_messages=True,
                can_add_web_page_previews=True,
                can_invite_users=True
            )
        )
        await update.message.reply_html("🔓 <b>Group Unlocked:</b> Members are now allowed to send messages.")
    except Exception as e:
        logger.error(f"Failed to unlock: {e}")
        await update.message.reply_text("❌ Failed to unlock group.")

# ----------------- ADMIN COMMAND CENTER DASHBOARD -----------------

@router.command("admin")
async def admin_console_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Entry point for the Admin console. Must be run in a private chat with the bot."""
    if update.effective_chat.type != "private":
        await update.message.reply_text("❌ The Admin Console can only be accessed in a private message with me. Use /admin here.")
        return
        
    user_id = update.effective_user.id
    keyboard = []
    
    # Run DB query to get all chats and check admin status
    # In SQLite settings holds all active chat configs
    # We will query and scan each chat
    with db._conn_context() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT chat_id FROM settings")
        chat_ids = [row["chat_id"] for row in cursor.fetchall()]

    admin_chats = []
    for cid in chat_ids:
        try:
            # Avoid API rate-limiting or failures
            chat = await context.bot.get_chat(cid)
            if await is_user_admin(chat, user_id):
                admin_chats.append((cid, chat.title or f"Group {cid}"))
        except Exception:
            continue

    if not admin_chats:
        await update.message.reply_text(
            "ℹ️ <b>Admin Console:</b> You do not appear to administer any groups that I am guarding.\n"
            "Make sure you are an administrator in the group and that I have been added there."
        )
        return

    for cid, title in admin_chats:
        keyboard.append([InlineKeyboardButton(title, callback_data=f"adm_group:{cid}")])
        
    keyboard.append([InlineKeyboardButton("❌ Close", callback_data="adm_close")])
    
    await update.message.reply_html(
        "🛡️ <b>Bhairav Guardian Admin Console</b> 🛡️\n\n"
        "Select a group to manage security profiles, view stats, and toggle firewall rules:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

@router.callback_query("^adm_")
async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    data = query.data
    user_id = query.from_user.id
    
    if data == "adm_close":
        await query.message.delete()
        return
        
    if data.startswith("adm_group:"):
        chat_id = int(data.split(":")[1])
        await render_admin_group_panel(query, context, chat_id, user_id)
        
    elif data.startswith("adm_profile:"):
        parts = data.split(":")
        chat_id = int(parts[1])
        profile = parts[2]
        
        # Update setting
        db.update_chat_setting(chat_id, "group_profile", profile)
        
        # Enforce preset configurations depending on profile type
        if profile == "organization":
            db.update_chat_setting(chat_id, "phone_required", 1)
            db.update_chat_setting(chat_id, "captcha_enabled", 1)
            db.update_chat_setting(chat_id, "link_filter_enabled", 1)
            db.update_chat_setting(chat_id, "media_filter_enabled", 1)
        elif profile == "public":
            db.update_chat_setting(chat_id, "phone_required", 0)
            db.update_chat_setting(chat_id, "captcha_enabled", 1)
            db.update_chat_setting(chat_id, "link_filter_enabled", 1)
        else: # Standard
            db.update_chat_setting(chat_id, "phone_required", 0)
            db.update_chat_setting(chat_id, "captcha_enabled", 1)
            db.update_chat_setting(chat_id, "link_filter_enabled", 0)
            
        await render_admin_group_panel(query, context, chat_id, user_id)
        
    elif data.startswith("adm_toggle_fw:"):
        chat_id = int(data.split(":")[1])
        settings = db.get_chat_settings(chat_id)
        new_val = 0 if settings["firewall_enabled"] else 1
        db.update_chat_setting(chat_id, "firewall_enabled", new_val)
        await render_admin_group_panel(query, context, chat_id, user_id)
        
    elif data.startswith("adm_toggle_pr:"):
        chat_id = int(data.split(":")[1])
        settings = db.get_chat_settings(chat_id)
        new_val = 0 if settings["phone_required"] else 1
        db.update_chat_setting(chat_id, "phone_required", new_val)
        await render_admin_group_panel(query, context, chat_id, user_id)

    elif data == "adm_main":
        # Return to main list
        # Re-fetch groups
        with db._conn_context() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT chat_id FROM settings")
            chat_ids = [row["chat_id"] for row in cursor.fetchall()]

        keyboard = []
        for cid in chat_ids:
            try:
                chat = await context.bot.get_chat(cid)
                if await is_user_admin(chat, user_id):
                    keyboard.append([InlineKeyboardButton(chat.title or f"Group {cid}", callback_data=f"adm_group:{cid}")])
            except Exception:
                continue
        keyboard.append([InlineKeyboardButton("❌ Close", callback_data="adm_close")])
        await query.edit_message_text(
            "🛡️ <b>Bhairav Guardian Admin Console</b> 🛡️\n\n"
            "Select a group to manage security profiles, view stats, and toggle firewall rules:",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

async def render_admin_group_panel(query, context, chat_id: int, user_id: int) -> None:
    try:
        chat = await context.bot.get_chat(chat_id)
    except Exception:
        await query.message.reply_text("❌ Could not communicate with the group. Is the bot still in it?")
        return

    # Check if user is still admin
    if not await is_user_admin(chat, user_id):
        await query.message.reply_text("❌ Permission Denied: You are no longer an administrator in this group.")
        return

    settings = db.get_chat_settings(chat_id)
    stats_data = db.get_stats(chat_id)
    
    profile = settings.get("group_profile", "standard")
    fw_lbl = "🟢 Firewall: ON" if settings["firewall_enabled"] else "🔴 Firewall: OFF"
    phone_lbl = "📱 Contact Verify: REQUIRED" if settings["phone_required"] else "📱 Contact Verify: OPTIONAL"
    
    # Emojis for security profile indicators
    standard_emoji = "🔹" if profile == "standard" else "⚪"
    public_emoji = "🔸" if profile == "public" else "⚪"
    org_emoji = "🏢" if profile == "organization" else "⚪"
    
    text = (
        f"🏢 <b>Console: {chat.title}</b>\n"
        f"• Group ID: <code>{chat_id}</code>\n"
        f"• Profile Type: <b>{profile.upper()}</b>\n\n"
        f"📈 <b>Security Metrics:</b>\n"
        f"- Banned Spammers: {stats_data.get('spam_banned', 0)}\n"
        f"- Kicked Users: {stats_data.get('member_kicks', 0)}\n"
        f"- Mutes Applied: {stats_data.get('member_mutes', 0)}\n"
        f"- Spam Messages Deleted: {stats_data.get('spam_deleted', 0)}\n"
        f"- Firewall Lockdowns Triggered: {stats_data.get('firewall_lockdowns', 0)}\n\n"
        f"Adjust firewall triggers and group security policies below:"
    )
    
    keyboard = [
        [
            InlineKeyboardButton(f"{standard_emoji} Standard", callback_data=f"adm_profile:{chat_id}:standard"),
            InlineKeyboardButton(f"{public_emoji} Public", callback_data=f"adm_profile:{chat_id}:public"),
            InlineKeyboardButton(f"{org_emoji} School/Org", callback_data=f"adm_profile:{chat_id}:organization")
        ],
        [InlineKeyboardButton(fw_lbl, callback_data=f"adm_toggle_fw:{chat_id}")],
        [InlineKeyboardButton(phone_lbl, callback_data=f"adm_toggle_pr:{chat_id}")],
        [InlineKeyboardButton("⬅️ Back to Group List", callback_data="adm_main")]
    ]
    
    await query.edit_message_text(text, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(keyboard))
