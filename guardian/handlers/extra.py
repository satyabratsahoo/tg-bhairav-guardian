import time
import logging
from telegram import Update
from telegram.ext import ContextTypes
from guardian import db, router
from guardian.utils.helpers import (
    check_admin_and_bot_rights,
    get_target_user,
    get_mention_html,
)
from guardian.tracer import get_recent_traces

logger = logging.getLogger("guardian.handlers.extra")

@router.command("help")
async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    help_text = (
        "🛡️ <b>Bhairav Guardian - Admin Controls</b> 🛡️\n\n"
        "<b>Moderation Commands:</b>\n"
        "• <code>/ban [reply | @username | ID]</code> — Ban a user\n"
        "• <code>/unban [reply | @username | ID]</code> — Unban a user\n"
        "• <code>/kick [reply | @username | ID]</code> — Kick a user (evict)\n"
        "• <code>/mute [reply | @username | ID] [duration]</code> — Mute a user (e.g., /mute 30m, /mute 1d)\n"
        "• <code>/unmute [reply | @username | ID]</code> — Unmute a user\n\n"
        "<b>Warning System:</b>\n"
        "• <code>/warn [reply | @username | ID]</code> — Warn a user (applies configured penalty)\n"
        "• <code>/unwarn [reply | @username | ID]</code> — Remove one warning\n"
        "• <code>/resetwarns [reply | @username | ID]</code> — Clear warnings\n"
        "• <code>/warns [reply | @username | ID]</code> — Check warnings status\n\n"
        "<b>Smart Security & Trust:</b>\n"
        "• <code>/report [reply]</code> — Vote to ban a member for DM spam/calls (any member can use this)\n"
        "• <code>/rep [reply | @username]</code> — View a user's trust profile and reputation status\n"
        "• <code>/userhistory [reply | @username]</code> — View name/username change logs\n"
        "• <code>/myrep</code> — Check your own reputation level and probation time\n"
        "• <code>/advisory</code> — Admin checklist to configure native anti-scraper options\n\n"
        "<b>Group Rules & Whitelist:</b>\n"
        "• <code>/rules</code> — Read group rules\n"
        "• <code>/setrules [text]</code> — Set group rules\n"
        "• <code>/whitelist [reply | @username | ID]</code> — Exempt user from verification & filters\n\n"
        "<b>System Diagnostics & Setup:</b>\n"
        "• <code>/stats</code> — View group security performance metrics\n"
        "• <code>/admin</code> — Open Private Message Admin Console\n"
        "• <code>/trace</code> — View recent trace logs (Admin only)\n"
        "• <code>/db_cleanup</code> — Run cleanup of expired temporary records\n"
        "• <code>/lock</code> — Lockdown group (restrict posting)\n"
        "• <code>/unlock</code> — Unlock group\n"
        "• <code>/settings</code> — In-chat settings menu"
    )
    await update.message.reply_html(help_text)

@router.command("advisory")
async def advisory_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await check_admin_and_bot_rights(update, context):
        return
        
    advisory_text = (
        "🛡️ <b>Bhairav Guardian - Admin Security Advisory</b> 🛡️\n\n"
        "To ensure complete protection against scrapers and DM spammers, we recommend configuring these native Telegram settings:\n\n"
        "1. <b>Hide Group Member List</b>\n"
        "Spammers scrape member lists to direct message (DM) spam or call users privately. Hiding the member list completely prevents this.\n"
        "• <i>How:</i> Go to Group Settings -> Members -> Enable <b>Hide Members</b>.\n\n"
        "2. <b>Restrict Voice Calls & Permissions</b>\n"
        "Make sure only admins can make voice calls in the group.\n"
        "• <i>How:</i> Go to Group Settings -> Permissions -> Disable <b>Start Video Chats / Voice Chats</b> for normal users.\n\n"
        "3. <b>Enforce Bot Admin Rights</b>\n"
        "Confirm Bhairav Guardian has: <i>Delete Messages</i>, <i>Ban Users</i>, and <i>Restrict Members</i> rights so all filters function correctly."
    )
    await update.message.reply_html(advisory_text)

@router.command("stats")
async def stats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    if not chat or chat.type == "private":
        await update.message.reply_text("❌ This command can only be used in groups.")
        return
        
    if not await check_admin_and_bot_rights(update, context):
        return
        
    stats_data = db.get_stats(chat.id)
    text = (
        f"📊 <b>Security Performance Stats: {chat.title}</b>\n\n"
        f"• Deleted Spam Messages: <b>{stats_data.get('spam_deleted', 0)}</b>\n"
        f"• Auto-Banned Spammers: <b>{stats_data.get('spam_banned', 0)}</b>\n"
        f"• Issued Mutes: <b>{stats_data.get('member_mutes', 0)}</b>\n"
        f"• Issued Warnings: <b>{stats_data.get('member_warns', 0)}</b>\n"
        f"• Issued Kicks: <b>{stats_data.get('member_kicks', 0)}</b>\n"
        f"• Firewall Lockdowns: <b>{stats_data.get('firewall_lockdowns', 0)}</b>\n"
        f"• Failed CAPTCHAs: <b>{stats_data.get('captcha_failed', 0)}</b>"
    )
    await update.message.reply_html(text)

@router.command("rules")
async def rules_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    if not chat:
        return
    rules_text = db.get_rules(chat.id)
    if not rules_text:
        await update.message.reply_text("ℹ️ No rules have been configured for this group yet.")
    else:
        await update.message.reply_html(f"📜 <b>Group Rules for {chat.title}:</b>\n\n{rules_text}")

@router.command("setrules")
async def setrules_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await check_admin_and_bot_rights(update, context):
        return
        
    rules_text = " ".join(context.args)
    if not rules_text:
        await update.message.reply_text("❌ Please specify the rules. Example: `/setrules 1. Be nice. 2. No spam.`")
        return
        
    db.set_rules(update.effective_chat.id, rules_text)
    await update.message.reply_text("✅ Group rules updated successfully.")

@router.command("whitelist")
async def whitelist_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await check_admin_and_bot_rights(update, context):
        return
        
    target_id, target_name = await get_target_user(update, context)
    if not target_id:
        return
        
    # Whitelist means they get verified flag, and rep set to 100
    db.record_verification(target_id, "WHITELISTED", "WL")
    db.update_reputation(target_id, 100)
    
    mention = get_mention_html(target_id, target_name)
    await update.message.reply_html(f"❇️ {mention} has been added to the whitelist. All filters and verification steps will be bypassed for them.")

@router.command("trace")
async def trace_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    # Only allow trace inside PM with an admin, or admins in group
    # To keep it private and secure, verify user is admin in at least one chat
    chat = update.effective_chat
    user_id = update.effective_user.id
    
    # Simple check: verify user is admin in some group or current group
    is_admin = False
    if chat.type != "private":
        is_admin = await check_admin_and_bot_rights(update, context)
    else:
        with db._conn_context() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT chat_id FROM settings")
            chat_ids = [row["chat_id"] for row in cursor.fetchall()]
        for cid in chat_ids:
            try:
                g_chat = await context.bot.get_chat(cid)
                if await check_admin_and_bot_rights(update, context): # wait check_admin needs Update
                    pass
            except Exception:
                pass
        # We can just verify if user administers any chat in DB
        for cid in chat_ids:
            try:
                g_chat = await context.bot.get_chat(cid)
                member = await g_chat.get_member(user_id)
                if member.status in ["administrator", "creator"]:
                    is_admin = True
                    break
            except Exception:
                continue

    if not is_admin:
        await update.message.reply_text("❌ Permission Denied: Only administrators can view trace logs.")
        return

    traces = get_recent_traces(15)
    if not traces:
        await update.message.reply_text("ℹ️ No trace records captured yet.")
        return

    trace_txt = "🔍 <b>System Trace Logs (Last 15):</b>\n\n" + "\n".join(traces)
    await update.message.reply_html(f"<code>{trace_txt}</code>")

@router.command("db_cleanup")
async def db_cleanup_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await check_admin_and_bot_rights(update, context):
        return
        
    chat = update.effective_chat
    # Clean expired temporary mutes
    expired = db.get_expired_mutes()
    cleaned_mutes = len(expired)
    for chat_id, user_id in expired:
        try:
            await context.bot.restrict_chat_member(
                chat_id=chat_id,
                user_id=user_id,
                permissions=ChatPermissions(
                    can_send_messages=True,
                    can_send_media_messages=True,
                    can_send_polls=True,
                    can_send_other_messages=True,
                    can_add_web_page_previews=True
                )
            )
        except Exception:
            pass
        finally:
            db.unmute_user(chat_id, user_id)
            
    await update.message.reply_html(f"🧹 <b>Database Cleanup Complete!</b>\n- Unmuted expired mutes count: <b>{cleaned_mutes}</b>")
