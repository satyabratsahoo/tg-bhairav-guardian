from typing import Callable, Any, List, Tuple
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
)
from guardian.tracer import trace_route

class EventRouter:
    def __init__(self):
        self._commands: List[Tuple[str, Callable[..., Any]]] = []
        self._callbacks: List[Tuple[str, Callable[..., Any]]] = []
        self._messages: List[Tuple[Any, Callable[..., Any]]] = []

    def command(self, name: str):
        """Decorator to register a CommandHandler."""
        def decorator(func: Callable[..., Any]):
            self._commands.append((name, func))
            return func
        return decorator

    def callback_query(self, pattern: str):
        """Decorator to register a CallbackQueryHandler matching a regex pattern."""
        def decorator(func: Callable[..., Any]):
            self._callbacks.append((pattern, func))
            return func
        return decorator

    def message(self, filters: Any):
        """Decorator to register a MessageHandler with specific filters."""
        def decorator(func: Callable[..., Any]):
            self._messages.append((filters, func))
            return func
        return decorator

    def register_to(self, application: Application):
        """Register all gathered handlers to the Telegram Application, wrapped in tracing."""
        # 1. Register base Commands
        for name, func in self._commands:
            application.add_handler(CommandHandler(name, trace_route(func)))

        # 2. Register Callback Query Handlers
        for pattern, func in self._callbacks:
            application.add_handler(CallbackQueryHandler(trace_route(func), pattern=pattern))

        # 3. Register Message Filters
        for filters_obj, func in self._messages:
            application.add_handler(MessageHandler(filters_obj, trace_route(func)))

# Single global instance of the router
router = EventRouter()
