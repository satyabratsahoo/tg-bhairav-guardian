import os
import sys
import time
import py_compile
from guardian.database import DatabaseManager

TEST_DB = "test_guardian.db"

def run_db_tests():
    print("--- Running Refactored Database Integration Tests ---")
    
    # Ensure clean start
    if os.path.exists(TEST_DB):
        os.remove(TEST_DB)
        
    db = DatabaseManager(TEST_DB)
    
    # 1. Test Settings (Phase 1, 2 & 3 + Organization updates)
    print("Testing settings operations...")
    chat_id = 123456789
    settings = db.get_chat_settings(chat_id)
    
    # Check default values
    assert settings["welcome_enabled"] == 1, "Default welcome should be 1"
    assert settings["warn_limit"] == 3, "Default warn_limit should be 3"
    assert settings["media_filter_enabled"] == 0, "Default media_filter should be 0"
    assert settings["group_profile"] == "standard", "Default group profile should be 'standard'"
    assert settings["phone_required"] == 0, "Default phone verification should be 0"
    assert settings["firewall_enabled"] == 1, "Default firewall status should be 1"
    
    # Check setting updates
    db.update_chat_setting(chat_id, "group_profile", "organization")
    db.update_chat_setting(chat_id, "phone_required", 1)
    settings = db.get_chat_settings(chat_id)
    assert settings["group_profile"] == "organization", "Updated group profile should be 'organization'"
    assert settings["phone_required"] == 1, "Updated phone_required should be 1"
    
    # Check invalid settings restriction
    try:
        db.update_chat_setting(chat_id, "invalid_setting_key", 1)
        assert False, "Should raise ValueError for invalid setting keys"
    except ValueError:
        pass
        
    print("[OK] Settings tests passed.")
    
    # 2. Test Warnings
    print("Testing warnings operations...")
    user_id = 987654321
    assert db.get_warnings(chat_id, user_id) == 0, "Initial warning count should be 0"
    
    cnt = db.add_warning(chat_id, user_id)
    assert cnt == 1, f"Add warning should return 1, got {cnt}"
    assert db.get_warnings(chat_id, user_id) == 1, "Get warning should return 1"
    
    cnt = db.add_warning(chat_id, user_id)
    assert cnt == 2, f"Add warning should return 2, got {cnt}"
    
    cnt = db.remove_warning(chat_id, user_id)
    assert cnt == 1, f"Remove warning should return 1, got {cnt}"
    
    db.reset_warnings(chat_id, user_id)
    assert db.get_warnings(chat_id, user_id) == 0, "After reset warning count should be 0"
    print("[OK] Warnings tests passed.")
    
    # 3. Test Muting
    print("Testing muting operations...")
    db.mute_user(chat_id, user_id, None)
    assert db.is_user_muted(chat_id, user_id) is True, "User should be permanently muted"
    
    db.unmute_user(chat_id, user_id)
    assert db.is_user_muted(chat_id, user_id) is False, "User should be unmuted"
    
    db.mute_user(chat_id, user_id, 10)
    assert db.is_user_muted(chat_id, user_id) is True, "User should be temporarily muted"
    
    db.mute_user(chat_id, user_id, -5) # set unmute_time in the past
    expired = db.get_expired_mutes()
    assert (chat_id, user_id) in expired, "Mute should be in expired list"
    
    assert db.is_user_muted(chat_id, user_id) is False, "Expired mute should report as not muted"
    print("[OK] Muting tests passed.")
    
    # 4. Test Seen Users & Trace logging
    print("Testing seen users resolution & change auditing...")
    db.record_user(user_id, "BhairavDev", "Bhairav Dev")
    
    res1 = db.get_user_by_username("BhairavDev")
    assert res1 is not None, "Username resolution failed"
    assert res1["user_id"] == user_id, f"Resolved ID mismatch: got {res1['user_id']}"
    assert res1["full_name"] == "Bhairav Dev", f"Resolved name mismatch: got {res1['full_name']}"
    
    # Trigger name/username change log
    db.record_user(user_id, "NewUsername", "Bhairav NewName")
    logs = db.get_user_logs(user_id)
    assert len(logs) == 2, f"Expected 2 audits (name change + username change), got {len(logs)}"
    assert logs[0]["event_type"] in ["username_change", "name_change"]
    print("[OK] Seen users & audit tests passed.")
    
    # 5. Test Join Times
    print("Testing join time tracking...")
    join_time_1 = db.get_join_time(chat_id, user_id)
    assert join_time_1 > 0, "Should generate current timestamp if none exists"
    
    time.sleep(0.1)
    join_time_2 = db.get_join_time(chat_id, user_id)
    assert join_time_1 == join_time_2, "Querying join time should return the stored timestamp"
    print("[OK] Join time tracking tests passed.")
    
    # 6. Test DM Spam Reports
    print("Testing DM spam reports...")
    target_id = 555555555
    rep1 = 11111
    rep2 = 22222
    
    assert db.add_report(chat_id, target_id, rep1) == 1, "First report count should be 1"
    assert db.add_report(chat_id, target_id, rep1) == 1, "Duplicate report from same user should still be 1"
    assert db.add_report(chat_id, target_id, rep2) == 2, "Second independent report should make count 2"
    
    db.clear_reports(chat_id, target_id)
    # Check if cleared: add report from rep2 again, should start from 1
    assert db.add_report(chat_id, target_id, rep2) == 1, "After clear, reports count should reset to 1"
    print("[OK] DM spam reports tests passed.")
    
    # 7. Test Behavioral Trust/Reputation
    print("Testing behavioral trust scoring...")
    assert db.get_reputation(user_id) == 100, "Initial reputation should be 100"
    
    # Decrement reputation
    new_rep = db.update_reputation(user_id, -15)
    assert new_rep == 85, f"Reputation should be 85, got {new_rep}"
    assert db.get_reputation(user_id) == 85, "Should read 85 from database"
    print("[OK] Behavioral trust tests passed.")

    # 8. Test Identity Verification Logging
    print("Testing phone identity verification status...")
    assert db.is_user_verified(user_id) is False, "User should be unverified initially"
    db.record_verification(user_id, "+1234567890", "+1")
    assert db.is_user_verified(user_id) is True, "User should be verified after record"
    print("[OK] Identity verification tests passed.")

    # 9. Test Firewall Blacklist
    print("Testing blacklist firewall functions...")
    assert db.is_user_blacklisted(user_id) is False, "User should not be blacklisted initially"
    db.blacklist_user(user_id, "Spam joiner")
    assert db.is_user_blacklisted(user_id) is True, "User should be blacklisted"
    db.unblacklist_user(user_id)
    assert db.is_user_blacklisted(user_id) is False, "User should be unblacklisted"
    print("[OK] Firewall blacklist tests passed.")

    # 10. Test Rules and Stats
    print("Testing group rules and stats tracking...")
    assert db.get_rules(chat_id) is None, "Rules should be empty initially"
    db.set_rules(chat_id, "1. Follow guidelines. 2. Be civil.")
    assert db.get_rules(chat_id) == "1. Follow guidelines. 2. Be civil.", "Rules text mismatch"
    
    stats = db.get_stats(chat_id)
    assert stats.get("spam_deleted", 0) == 0
    db.increment_stat(chat_id, "spam_deleted", 5)
    stats = db.get_stats(chat_id)
    assert stats.get("spam_deleted", 0) == 5, "Stat increment failed"
    print("[OK] Rules and stats tests passed.")
    
    # Cleanup
    if os.path.exists(TEST_DB):
        os.remove(TEST_DB)
    print("[OK] All database integration tests completed successfully!")

def compile_check_all():
    print("--- Running Compile-time Syntax Checks ---")
    files_to_check = [
        "main.py",
        "verify_bot.py",
        "guardian/__init__.py",
        "guardian/config.py",
        "guardian/database.py",
        "guardian/tracer.py",
        "guardian/router.py",
        "guardian/core/__init__.py",
        "guardian/core/firewall.py",
        "guardian/core/protection.py",
        "guardian/handlers/__init__.py",
        "guardian/handlers/admin.py",
        "guardian/handlers/warnings.py",
        "guardian/handlers/reputation.py",
        "guardian/handlers/verification.py",
        "guardian/handlers/report.py",
        "guardian/handlers/settings.py",
        "guardian/handlers/welcome.py",
        "guardian/handlers/extra.py",
        "guardian/handlers/message_filter.py",
    ]
    for path in files_to_check:
        try:
            py_compile.compile(path, doraise=True)
            print(f"[OK] Syntax checks passed: {path}")
        except py_compile.PyCompileError as e:
            print(f"[ERROR] Compilation failed: {path}\nReason: {e}")
            sys.exit(1)
    print("[SUCCESS] All files syntax check passed!")

if __name__ == "__main__":
    run_db_tests()
    compile_check_all()
    print("[SUCCESS] All programmatic verifications passed!")
