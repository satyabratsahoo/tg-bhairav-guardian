import logging
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.ext import ContextTypes
from guardian import db, router
from guardian.utils.helpers import is_user_admin

logger = logging.getLogger("guardian.handlers.settings")

def get_settings_keyboard(chat_id: int, page: int = 1) -> InlineKeyboardMarkup:
    settings = db.get_chat_settings(chat_id)
    keyboard = []
    
    if page == 1:
        welcome_lbl = "✅ Welcome: ON" if settings["welcome_enabled"] else "❌ Welcome: OFF"
        captcha_lbl = "✅ CAPTCHA: ON" if settings["captcha_enabled"] else "❌ CAPTCHA: OFF"
        warn_lbl = f"⚠️ Warn Limit: {settings['warn_limit']}"
        
        penalty = settings.get("warn_penalty", "ban").lower()
        if penalty == "mute":
            penalty_lbl = "🔇 Penalty: MUTE"
        elif penalty == "kick":
            penalty_lbl = "👢 Penalty: KICK"
        else:
            penalty_lbl = "🚫 Penalty: BAN"
            
        keyboard = [
            [InlineKeyboardButton(welcome_lbl, callback_data="toggle:welcome_enabled:1")],
            [InlineKeyboardButton(captcha_lbl, callback_data="toggle:captcha_enabled:1")],
            [InlineKeyboardButton(warn_lbl, callback_data="cycle:warn_limit:1")],
            [InlineKeyboardButton(penalty_lbl, callback_data="cycle:warn_penalty:1")],
            [InlineKeyboardButton("➡️ Content Filters", callback_data="settings_page:2")]
        ]
    else:
        link_lbl = "✅ Link Filter: ON" if settings["link_filter_enabled"] else "❌ Link Filter: OFF"
        media_lbl = "✅ Media Filter: ON" if settings["media_filter_enabled"] else "❌ Media Filter: OFF"
        sticker_lbl = "✅ Stickers/GIFs: ON" if settings["sticker_filter_enabled"] else "❌ Stickers/GIFs: OFF"
        forward_lbl = "✅ Forwards: ON" if settings["forward_filter_enabled"] else "❌ Forwards: OFF"
        lang_lbl = "✅ Script Filter: ON" if settings["language_filter_enabled"] else "❌ Script Filter: OFF"
        
        keyboard = [
            [InlineKeyboardButton(link_lbl, callback_data="toggle:link_filter_enabled:2")],
            [InlineKeyboardButton(media_lbl, callback_data="toggle:media_filter_enabled:2")],
            [InlineKeyboardButton(sticker_lbl, callback_data="toggle:sticker_filter_enabled:2")],
            [InlineKeyboardButton(forward_lbl, callback_data="toggle:forward_filter_enabled:2")],
            [InlineKeyboardButton(lang_lbl, callback_data="toggle:language_filter_enabled:2")],
            [InlineKeyboardButton("⬅️ General Settings", callback_data="settings_page:1")]
        ]
        
    keyboard.append([InlineKeyboardButton("🚪 Close Settings", callback_data="settings_close")])
    return InlineKeyboardMarkup(keyboard)

@router.command("settings")
async def settings_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    if not chat or chat.type == "private":
        await update.message.reply_text("❌ This command can only be used in groups.")
        return
        
    sender_id = update.effective_user.id
    if not await is_user_admin(chat, sender_id):
        await update.message.reply_text("❌ Only administrators can configure settings.")
        return

    reply_markup = get_settings_keyboard(chat.id, page=1)
    await update.message.reply_html(
        "🛡️ <b>Bhairav Guardian Settings — Page 1 (General Settings)</b> 🛡️\n\n"
        "Configure welcoming flows and warnings enforcement thresholds:",
        reply_markup=reply_markup
    )

@router.callback_query("^(toggle:|cycle:|settings_page:|settings_close)")
async def settings_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    chat = query.message.chat
    sender_id = query.from_user.id
    
    if not await is_user_admin(chat, sender_id):
        return
        
    data = query.data
    if data == "settings_close":
        await query.message.delete()
        return
        
    if data.startswith("settings_page:"):
        page = int(data.split(":")[1])
        reply_markup = get_settings_keyboard(chat.id, page=page)
        text = (
            "🛡️ <b>Bhairav Guardian Settings — Page 1 (General Settings)</b> 🛡️\n\n"
            "Configure welcoming flows and warnings enforcement thresholds:"
            if page == 1 else
            "🛡️ <b>Bhairav Guardian Settings — Page 2 (Content Filters)</b> 🛡️\n\n"
            "Configure filters to block specific formats and languages for non-administrators:"
        )
        await query.edit_message_text(text, parse_mode="HTML", reply_markup=reply_markup)
        
    elif data.startswith("toggle:"):
        parts = data.split(":")
        setting_name = parts[1]
        page = int(parts[2])
        
        settings = db.get_chat_settings(chat.id)
        new_val = 0 if settings[setting_name] else 1
        db.update_chat_setting(chat.id, setting_name, new_val)
        
        reply_markup = get_settings_keyboard(chat.id, page=page)
        await query.edit_message_reply_markup(reply_markup=reply_markup)
        
    elif data.startswith("cycle:"):
        parts = data.split(":")
        setting_name = parts[1]
        page = int(parts[2])
        
        settings = db.get_chat_settings(chat.id)
        
        if setting_name == "warn_limit":
            current = settings["warn_limit"]
            new_limit = 3
            if current == 3:
                new_limit = 5
            elif current == 5:
                new_limit = 10
            elif current == 10:
                new_limit = 3
            db.update_chat_setting(chat.id, "warn_limit", new_limit)
            
        elif setting_name == "warn_penalty":
            current = settings.get("warn_penalty", "ban").lower()
            new_penalty = "ban"
            if current == "ban":
                new_penalty = "mute"
            elif current == "mute":
                new_penalty = "kick"
            elif current == "kick":
                new_penalty = "ban"
            db.update_chat_setting(chat.id, "warn_penalty", new_penalty)
            
        reply_markup = get_settings_keyboard(chat.id, page=page)
        await query.edit_message_reply_markup(reply_markup=reply_markup)
