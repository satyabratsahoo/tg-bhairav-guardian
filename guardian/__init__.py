from guardian.database import DatabaseManager
from guardian.router import router

# Shared database singleton instance across all components
db = DatabaseManager()
