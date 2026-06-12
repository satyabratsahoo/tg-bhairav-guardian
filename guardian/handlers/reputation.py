import time
from telegram import Update
from telegram.ext import ContextTypes
from guardian import db, router
from guardian.utils.helpers import (
    check_admin_and_bot_rights,
    get_target_user,
    get_mention_html,
)

@router.command("rep")
async def reputation_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await check_admin_and_bot_rights(update, context):
        return
        
    target_id, target_name = await get_target_user(update, context)
    if not target_id:
        return
        
    chat = update.effective_chat
    reputation = db.get_reputation(target_id)
    warnings = db.get_warnings(chat.id, target_id)
    join_time = db.get_join_time(chat.id, target_id)
    verified = db.is_user_verified(target_id)
    
    join_str = time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(join_time))
    probation_remaining = max(0, int(86400 - (time.time() - join_time)))
    
    if probation_remaining > 0:
        probation_str = f"Active ({probation_remaining // 3600}h {(probation_remaining % 3600) // 60}m remaining)"
    else:
        probation_str = "Completed / Exempt"
        
    if reputation >= 90:
        trust_lbl = "🟢 High Trust"
    elif reputation >= 75:
        trust_lbl = "🟡 Normal Trust"
    elif reputation >= 50:
        trust_lbl = "🟠 Low Trust"
    else:
        trust_lbl = "🔴 Suspicious / High Spam Risk"
        
    verified_str = "✅ Verified (Phone Shared)" if verified else "❌ Unverified"
        
    mention = get_mention_html(target_id, target_name)
    rep_text = (
        f"🛡️ <b>User Security File: {target_name}</b>\n\n"
        f"• <b>User:</b> {mention}\n"
        f"• <b>User ID:</b> <code>{target_id}</code>\n"
        f"• <b>Reputation Level:</b> {reputation}/100 ({trust_lbl})\n"
        f"• <b>Identity Verification:</b> {verified_str}\n"
        f"• <b>Warnings:</b> {warnings}\n"
        f"• <b>Joined Group:</b> <code>{join_str} UTC</code>\n"
        f"• <b>Probation Status:</b> {probation_str}"
    )
    await update.message.reply_html(rep_text)

# Also register /reputation to command
@router.command("reputation")
async def reputation_alias_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await reputation_cmd(update, context)

@router.command("myrep")
async def my_reputation_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    if not chat or chat.type == "private":
        await update.message.reply_text("❌ This command can only be used in groups.")
        return
        
    user = update.effective_user
    reputation = db.get_reputation(user.id)
    warnings = db.get_warnings(chat.id, user.id)
    join_time = db.get_join_time(chat.id, user.id)
    verified = db.is_user_verified(user.id)
    
    probation_remaining = max(0, int(86400 - (time.time() - join_time)))
    if probation_remaining > 0:
        probation_str = f"Active ({probation_remaining // 3600}h {(probation_remaining % 3600) // 60}m remaining)"
    else:
        probation_str = "Exempt"
        
    if reputation >= 90:
        trust_lbl = "🟢 High Trust"
    elif reputation >= 75:
        trust_lbl = "🟡 Normal"
    elif reputation >= 50:
        trust_lbl = "🟠 Low Trust"
    else:
        trust_lbl = "🔴 Critical"
        
    verified_str = "✅ Verified" if verified else "❌ Unverified"
        
    mention = get_mention_html(user.id, user.full_name)
    rep_text = (
        f"🛡️ <b>Your Security Status:</b>\n\n"
        f"• <b>Member:</b> {mention}\n"
        f"• <b>Reputation:</b> {reputation}/100 ({trust_lbl})\n"
        f"• <b>Verification:</b> {verified_str}\n"
        f"• <b>Active Warnings:</b> {warnings}\n"
        f"• <b>Probation Status:</b> {probation_str}"
    )
    await update.message.reply_html(rep_text)

@router.command("userhistory")
async def user_history_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Admin command to trace a user's name/username change logs."""
    if not await check_admin_and_bot_rights(update, context):
        return
        
    target_id, target_name = await get_target_user(update, context)
    if not target_id:
        return
        
    logs = db.get_user_logs(target_id)
    if not logs:
        await update.message.reply_html(f"ℹ️ No profile changes recorded for user <code>{target_id}</code>.")
        return
        
    log_lines = []
    for log in logs[:15]: # Show last 15 entries
        t_str = time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(log["timestamp"]))
        evt = "Username" if log["event_type"] == "username_change" else "Name"
        old_val = log["old_value"] or "None"
        new_val = log["new_value"] or "None"
        log_lines.append(f"⏱ <code>{t_str}</code>: {evt} changed from <i>{old_val}</i> to <b>{new_val}</b>")
        
    text = f"📝 <b>Profile Change Logs: {target_name}</b>\n\n" + "\n".join(log_lines)
    await update.message.reply_html(text)
