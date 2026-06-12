import logging
import time
from telegram import (
    Update,
    ChatPermissions,
    ReplyKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardRemove,
)
from telegram.ext import ContextTypes, filters
from guardian import db, router
from guardian.utils.helpers import get_mention_html
from guardian.core.firewall import parse_country_code

logger = logging.getLogger("guardian.handlers.verification")

@router.message(filters.CONTACT)
async def handle_shared_contact(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handles shared phone contacts in private chat to verify identity."""
    if update.effective_chat.type != "private":
        return

    contact = update.message.contact
    user = update.effective_user
    
    # Critical security check: contact user_id must match the sender's user_id
    if contact.user_id != user.id:
        await update.message.reply_text("❌ Verification Failed: You must share your own contact number, not someone else's.")
        return

    # Extract details
    phone = contact.phone_number
    country = parse_country_code(phone)
    
    # Check if country code or user is blacklisted
    if db.is_user_blacklisted(user.id):
        await update.message.reply_text("❌ Verification Rejected: Your account is blacklisted by the firewall.", reply_markup=ReplyKeyboardRemove())
        return

    # Save verification in DB
    db.record_verification(user.id, phone, country)
    db.update_reputation(user.id, 20) # Reward reputation for verification

    await update.message.reply_text(
        "✅ <b>Verification Successful!</b>\n"
        f"Phone number: <code>{phone}</code>\n"
        f"Region prefix: <code>{country}</code>\n\n"
        "Your identity is now verified across all guarded groups.",
        parse_mode="HTML",
        reply_markup=ReplyKeyboardRemove()
    )

    # Resolve if they were pending verification in any chat
    # Retrieve the last verification chat ID from user_data
    chat_id = context.user_data.get("pending_verify_chat_id")
    if chat_id:
        try:
            # Unmute user in group chat
            await context.bot.restrict_chat_member(
                chat_id=chat_id,
                user_id=user.id,
                permissions=ChatPermissions(
                    can_send_messages=True,
                    can_send_media_messages=True,
                    can_send_polls=True,
                    can_send_other_messages=True,
                    can_add_web_page_previews=True
                )
            )
            chat_info = await context.bot.get_chat(chat_id)
            await update.message.reply_text(f"🔊 You have been unmuted and can now post in <b>{chat_info.title}</b>.", parse_mode="HTML")
            
            mention = get_mention_html(user.id, user.full_name)
            await context.bot.send_message(
                chat_id=chat_id,
                text=f"✅ {mention} has successfully verified their identity (phone contact verified) and is now unmuted.",
                parse_mode="HTML"
            )
            context.user_data.pop("pending_verify_chat_id", None)
            logger.info(f"User {user.id} verified and unmuted in chat {chat_id}")
        except Exception as e:
            logger.error(f"Failed to unmute user {user.id} in chat {chat_id} after verification: {e}")
            await update.message.reply_text("⚠️ Verification complete, but I failed to automatically unmute you in the group. Please check with an admin.")
            
def get_verification_keyboard() -> ReplyKeyboardMarkup:
    """Generates the contact sharing verification reply keyboard."""
    btn = KeyboardButton(text="📱 Share Contact Details", request_contact=True)
    return ReplyKeyboardMarkup([[btn]], resize_keyboard=True, one_time_keyboard=True)
