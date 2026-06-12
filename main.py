import logging
import asyncio
from telegram import ChatPermissions, Update
from telegram.ext import Application

# Import guardian configurations and modular components
from guardian.config import BOT_TOKEN
from guardian import db, router

# Importing handlers triggers the decorator registrations on the router
import guardian.handlers

# Setup Logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("guardian.main")

async def unmute_loop(application: Application):
    """Background polling loop that restores messaging rights of users whose temporary mute has expired."""
    while True:
        try:
            expired = db.get_expired_mutes()
            for chat_id, user_id in expired:
                try:
                    await application.bot.restrict_chat_member(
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
                    logger.info(f"Automatically unmuted user {user_id} in chat {chat_id}")
                except Exception as e:
                    logger.error(f"Failed to auto-unmute user {user_id} in chat {chat_id}: {e}")
                finally:
                    db.unmute_user(chat_id, user_id)
        except Exception as e:
            logger.error(f"Error in unmute loop: {e}")
        await asyncio.sleep(10)

async def post_init(application: Application) -> None:
    """Invoked after Telegram client application initiates. Starts background unmute loops."""
    asyncio.create_task(unmute_loop(application))

def main() -> None:
    if not BOT_TOKEN or BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
        logger.error("TELEGRAM_BOT_TOKEN is not set properly in the .env file.")
        return

    # Initialize client application
    application = Application.builder().token(BOT_TOKEN).post_init(post_init).build()

    # Register all modular commands, messages, and callback routes
    router.register_to(application)

    logger.info("Bhairav Guardian Bot is starting up in modular mode...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
