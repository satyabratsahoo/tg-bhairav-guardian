# 🛡️ Bhairav Guardian - Telegram Group Moderation Bot

An advanced, modular, and highly configurable group moderation and security bot for Telegram, built with `python-telegram-bot` and SQLite.

Bhairav Guardian is designed with a **zero-trust, defense-in-depth** security architecture to protect Telegram communities, developer groups, and corporate chats from automated spam, coordinated bot raids, malicious phishing links, name-spoofing, and stealthy "message-edit" spam tactics.

---

## 💡 The Intent & Motivation

Telegram groups are a vital communication medium for communities, open-source projects, and teams. However, they are constantly targeted by malicious agents:
1. **Automated Bot Raids:** Scraper bots and spam networks joining groups rapidly to harvest user details or broadcast spam.
2. **Stealth Spam (Edited Messages):** Malicious accounts posting a clean message first (to bypass standard message filters), then editing it later to add phishing links or spam redirects.
3. **Suspicious Accounts & Name Spoofing:** Bot accounts utilizing automated Cyrillic, CJK, or Arabic scripts, or usernames with random numerical suffixes while lacking profile pictures to avoid detection.
4. **Peer Moderation Needs:** In active groups, administrators cannot watch the chat 24/7. Members need a reliable, democratic way to collectively flag and ban spammers.

**Bhairav Guardian** was built to address these vulnerabilities with a zero-cost, self-hosted, modular architecture. It treats posting messages not as an inherent right, but as a privilege earned through verification and maintained through positive behavioral reputation.

---

## ✨ Core Features

* **🛡️ Gatekeeper Join Firewall:** Tracks the frequency of incoming member joins. If a join flood (e.g., more than 5 joins in 10 seconds) is detected, the bot initiates a **Group Lockdown**, restricting send permissions for all non-administrators until an admin manually unlocks the group via `/unlock`.
* **🧩 Advanced Verification:**
  * **Interactive Emoji CAPTCHA:** Automatically restricts new members and requires them to click a button matching a randomized target emoji (e.g., "Apple 🍎") within 2 minutes. Failure triggers an automatic eviction/kick.
  * **Contact Details (Phone) Verification:** Groups can enforce phone verification. The bot restricts the user and prompts them to share their authenticated phone contact via a private chat deep link to unlock posting privileges.
* **📈 Behavioral Reputation System:** Users start with a reputation score of **100**. Sending clean messages slowly increases reputation (+1 for every 10 messages). Infractions (such as triggers of link/media filters, warnings, or flood detection) deduct points. If a user's reputation drops below **50**, their posting privileges for media, links, forwards, or stickers are automatically revoked.
* **💬 Modular Content Filters:** Blocks unauthorized links, media, stickers, GIFs, forwarded posts, and specific non-Latin character sets (CJK, Cyrillic, Arabic) for unverified or low-reputation users.
* **✏️ Edited Message Scanning:** Runs all message checks against both new *and* edited messages to defeat stealth-edit spam strategies.
* **👮 Warnings & Penalties:** Tracks user warnings. When a configurable warning limit (3, 5, or 10) is reached, the bot automatically enforces a customizable penalty: **MUTE**, **KICK**, or **BAN**.
* **📊 Private Admin Console Dashboard:** Admins can PM the bot `/admin` to open a private control panel. Here, they can configure settings across multiple groups, view detailed group performance metrics, toggle firewalls, and apply predefined security profiles (*Standard, Public, and School/Organization*).
* **👥 Democratic Peer Reports:** Any member can reply to a spammer's message with `/report`. If the user receives **2 independent reports** from separate members, the bot automatically bans them and cleans their warnings and mutes.
* **📝 Profile Change Logs (Audit Trail):** Tracks history of name and username changes for all members to catch bad actors attempting to alter their identity.

---

## 🛠️ Project Structure

```
tg-bhairav-guardian/
├── main.py                  # Bot entry point and background unmute scheduler
├── verify_bot.py            # Diagnostic script (syntax check & database integration tests)
├── requirements.txt         # Dependencies manifest
├── .gitignore               # Configures Git to ignore venv, credentials, and local databases
├── guardian/
│   ├── __init__.py          # DB manager initialization & router registration
│   ├── config.py            # Constants, keyword lists, regexes, and configuration parameters
│   ├── database.py          # SQLite database wrapper managing tables, updates, and metrics
│   ├── router.py            # Decorator-based router for clean handler registration
│   ├── tracer.py            # Internal logger & trace history system
│   ├── core/
│   │   ├── __init__.py
│   │   ├── firewall.py      # Flood checks, chat lockdowns, and country code parser
│   │   └── protection.py    # Command cooldowns, profile photo validations, and username heuristics
│   └── handlers/
│       ├── __init__.py      # Handler submodule exports
│       ├── admin.py         # Moderation commands (ban, mute, kick, lock/unlock, and PM Console)
│       ├── extra.py         # Rules, help, whitelist, stats, and trace commands
│       ├── message_filter.py# Real-time message content scanner (for both new and edited messages)
│       ├── report.py        # Peer-based reporting command
│       ├── reputation.py    # Reputation queries, trust files, and name logs
│       ├── settings.py      # Inline keyboard-driven chat settings manager
│       ├── verification.py  # Shared contact (phone number) verification handler
│       ├── warnings.py      # Warn command and penalty processor
│       └── welcome.py       # Member join, auto-eviction scanner, CAPTCHA, and deep link generator
```

---

## 🚀 Command Reference

### Administrative Commands

| Command | Arguments | Scope | Description |
| :--- | :--- | :--- | :--- |
| `/admin` | None | PM Only | Launches the Private Admin Console dashboard. |
| `/settings` | None | Group | Displays the interactive in-chat settings manager. |
| `/lock` | None | Group | Locks the group, restricting posting for non-administrators. |
| `/unlock` | None | Group | Unlocks the group, restoring member permissions. |
| `/ban` | `[reply / @username / ID]` | Group | Bans a user from the group. |
| `/unban` | `[reply / @username / ID]` | Group | Unbans a user. |
| `/kick` | `[reply / @username / ID]` | Group | Kicks a user from the group (allows re-joining). |
| `/mute` | `[reply / @username / ID] [duration]` | Group | Mutes a user (e.g. `/mute 15m`, `/mute 1d`, or permanent). |
| `/unmute` | `[reply / @username / ID]` | Group | Unmutes a user. |
| `/warn` | `[reply / @username / ID]` | Group | Warns a user and applies warning penalties. |
| `/unwarn` | `[reply / @username / ID]` | Group | Decreases a user's warning count. |
| `/resetwarns`| `[reply / @username / ID]` | Group | Resets warning count for a user to 0. |
| `/warns` | `[reply / @username / ID]` | Group | Inspects warnings status of a member. |
| `/userhistory`| `[reply / @username]` | Group | Displays profile changes audit trail for a user. |
| `/whitelist` | `[reply / @username / ID]` | Group | Whitelists a user (exempts them from filters). |
| `/setrules` | `[text]` | Group | Sets custom rules for the group. |
| `/trace` | None | Group/PM | Displays recent system log traces (Admin only). |
| `/stats` | None | Group | Displays group security performance statistics. |
| `/db_cleanup`| None | Group | Force purges expired database records and unmutes. |
| `/advisory` | None | Group | Shows native Telegram settings checklist for security. |

### Public/General Commands

| Command | Arguments | Scope | Description |
| :--- | :--- | :--- | :--- |
| `/help` | None | Group/PM | Displays the command guide. |
| `/rules` | None | Group | Displays the group guidelines. |
| `/myrep` | None | Group | Shows the sender's reputation level and probation time. |
| `/rep` | `[reply / @username]` | Group | Shows trust/warnings status for a specific user. |
| `/report` | `[reply]` | Group | Votes to ban a user for spam/harassment (2 votes required). |

---

## 📦 Installation & Setup

### 1. Prerequisites
* Python 3.8 or higher
* SQLite3

### 2. Setup Files & Virtual Environment
Clone the repository, create a virtual environment, and install dependencies:
```bash
# Clone the repository
git clone <your-repository-url>
cd tg-bhairav-guardian

# Create virtual environment
python -m venv .venv

# Activate virtual environment (Windows)
.venv\Scripts\activate

# Activate virtual environment (Linux/macOS)
source .venv/bin/activate

# Install required packages
pip install -r requirements.txt
```

### 3. Environment Variable Configuration
Configure your Telegram Bot Token in a `.env` file in the root directory:
```env
TELEGRAM_BOT_TOKEN="YOUR_BOT_TOKEN_HERE"
```

*Note: You can get a Telegram Bot Token by messaging [@BotFather](https://t.me/BotFather) on Telegram.*

### 4. Running the Bot
Once configured, execute the main entry script to start the bot:
```bash
python main.py
```

---

## 🧪 Testing and Quality Control

Bhairav Guardian comes equipped with a double-verification suite in `verify_bot.py`:
1. **Compile-Time Syntax Check:** Compiles all files to verify there are no syntax errors.
2. **Database Integration Tests:** Runs a suite of 10 automated test cases (testing settings configuration, warning increments/resets, mutes, username change auditing, reputation scoring, identity verification, blacklist controls, peer report thresholds, rules, and stats caching) using a clean temporary database.

To execute the test suite:
```bash
python verify_bot.py
```
If successful, you will see `[SUCCESS] All programmatic verifications passed!`.
