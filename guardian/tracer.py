import time
import random
import logging
import traceback
import functools
from collections import deque
from typing import Callable, Any, Dict, List
from telegram import Update
from telegram.ext import ContextTypes

logger = logging.getLogger("guardian.tracer")

# In-memory ring buffer for the last 100 execution traces/errors
TRACE_BUFFER = deque(maxlen=100)

class TraceContext:
    def __init__(self, update: Update, handler_name: str):
        self.trace_id = f"tr-{int(time.time()) % 100000}-{random.randint(10, 99)}"
        self.handler_name = handler_name
        self.start_time = time.time()
        self.user_id = update.effective_user.id if update and update.effective_user else None
        self.chat_id = update.effective_chat.id if update and update.effective_chat else None
        self.update_id = update.update_id if update else None

    def log_start(self):
        msg = f"[{self.trace_id}] Start handler={self.handler_name} user_id={self.user_id} chat_id={self.chat_id} update_id={self.update_id}"
        logger.info(msg)
        self._append_buffer(msg)

    def log_success(self):
        duration = (time.time() - self.start_time) * 1000
        msg = f"[{self.trace_id}] Success handler={self.handler_name} duration={duration:.2f}ms"
        logger.info(msg)
        self._append_buffer(msg)

    def log_error(self, exc: Exception):
        duration = (time.time() - self.start_time) * 1000
        tb_str = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        msg = f"[{self.trace_id}] Error handler={self.handler_name} duration={duration:.2f}ms: {exc}\n{tb_str}"
        logger.error(msg)
        self._append_buffer(f"[{self.trace_id}] ERROR: {exc} ({self.handler_name})")

    def _append_buffer(self, line: str):
        timestamp = time.strftime('%H:%M:%S', time.localtime())
        TRACE_BUFFER.append(f"[{timestamp}] {line}")

def get_recent_traces(limit: int = 15) -> List[str]:
    """Retrieve the most recent trace lines."""
    traces = list(TRACE_BUFFER)
    return traces[-limit:]

def trace_route(func: Callable[..., Any]) -> Callable[..., Any]:
    """
    Decorator that injects tracing, measures execution times,
    and catches/logs exceptions without interrupting the Telegram bot runner.
    """
    @functools.wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE, *args, **kwargs):
        ctx = TraceContext(update, func.__name__)
        ctx.log_start()
        try:
            # Inject trace_id into context so handlers can access it if needed
            context.user_data["last_trace_id"] = ctx.trace_id
            
            result = await func(update, context, *args, **kwargs)
            ctx.log_success()
            return result
        except Exception as e:
            ctx.log_error(e)
            # Send alert to the user in a safe way if it is a message reply
            if update.effective_chat and update.effective_message:
                try:
                    await update.effective_message.reply_html(
                        f"⚠️ <b>An internal error occurred.</b>\n"
                        f"Trace ID: <code>{ctx.trace_id}</code>\n"
                        f"Admins can review this error logs in detail using /trace."
                    )
                except Exception:
                    pass
            # We absorb exceptions so the bot application itself remains responsive
            return None
    return wrapper
