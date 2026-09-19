#!/usr/bin/env python3
"""Preflight check for the EcoLoop backend.

Validates the .env file, required settings, Supabase API reachability, applied
migrations and the storage bucket before starting the app. Run from anywhere:

    python scripts/preflight_check.py

Paths are resolved relative to this file, so it works regardless of the
current working directory.
"""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent

# Make `app.*` importable when the script is run directly.
sys.path.insert(0, str(BACKEND_DIR))


def check_env_file():
    """Check if .env file exists."""
    env_path = BACKEND_DIR / ".env"
    if not env_path.exists():
        print("❌ ERROR: .env file not found!")
        print(f"   Expected location: {env_path}")
        print("   Run: cp .env.example .env")
        print("   Then edit .env with your Supabase credentials from 'supabase start'")
        return False
    print("✅ .env file exists")
    return True


def check_required_env_vars():
    """Check if required environment variables are set."""
    try:
        from app.core.settings import settings
    except Exception as e:
        print(f"❌ ERROR: Failed to load settings: {e}")
        print("   Make sure .env file has all required variables")
        return False

    required_vars = {
        "DATABASE_URL": settings.database_url,
        "SUPABASE_URL": settings.supabase_url,
        "SUPABASE_ANON_KEY": settings.supabase_anon_key,
        "SUPABASE_SERVICE_ROLE_KEY": settings.supabase_service_role_key,
    }

    all_set = True
    for var_name, var_value in required_vars.items():
        if not var_value:
            print(f"❌ ERROR: {var_name} is not set in .env")
            all_set = False
        else:
            # Mask sensitive values
            masked_value = var_value[:8] + "..." if len(var_value) > 8 else "***"
            print(f"✅ {var_name}: {masked_value}")

    if not all_set:
        print("\n💡 TIP: Run 'supabase start' and copy values from output to .env")
        return False

    return True


def check_supabase_api_connection():
    """Test that the Supabase API is reachable with the configured keys."""
    try:
        from app.db.session import supabase

        # Listing buckets is the cheapest authenticated call available.
        response = supabase.storage.list_buckets()
        print(f"✅ Supabase API reachable (found {len(response)} storage buckets)")
        return True
    except Exception as e:
        print(f"❌ ERROR: Supabase API connection failed: {e}")
        print("   Make sure Supabase is running: supabase start")
        return False


def check_storage_bucket():
    """Check if the Images storage bucket exists."""
    try:
        from app.db.session import supabase

        buckets = supabase.storage.list_buckets()
        bucket_names = [b.name for b in buckets]

        if "Images" in bucket_names:
            print("✅ Storage bucket 'Images' exists")
            return True
        else:
            print("⚠️  WARNING: Storage bucket 'Images' not found")
            print("   The app will attempt to create it on startup")
            print(
                "   Or create it in Supabase Studio (http://127.0.0.1:54323 > "
                "Storage) as a public bucket"
            )
            return True  # Not critical, app will try to create it
    except Exception as e:
        print(f"⚠️  WARNING: Could not check storage buckets: {e}")
        return True  # Not critical


def check_migrations():
    """Check if database migrations (and the dev seed) have been applied."""
    try:
        from app.db.session import supabase

        response = supabase.table("whale_species").select("id").limit(1).execute()

        count = len(response.data) if response.data else 0
        if count > 0:
            print("✅ Database migrations applied (whale_species has rows)")
        else:
            print("⚠️  WARNING: No whale species found")
            print("   Run: supabase db reset  # applies migrations + seed.sql")
        return True
    except Exception as e:
        print(f"❌ ERROR: Database migrations not applied: {e}")
        print("   Run: supabase db reset")
        print("   This will apply all migrations and seed data")
        return False


def main():
    """Run all preflight checks."""
    print("=" * 60)
    print("🚀 EcoLoop Backend Preflight Check")
    print("=" * 60)
    print()

    checks = [
        ("Environment File", check_env_file),
        ("Environment Variables", check_required_env_vars),
        ("Supabase API Connection", check_supabase_api_connection),
        ("Database Migrations", check_migrations),
        ("Storage Bucket", check_storage_bucket),
    ]

    results = []
    for check_name, check_func in checks:
        print(f"\n📋 Checking: {check_name}")
        print("-" * 60)
        result = check_func()
        results.append((check_name, result))
        print()

    print("=" * 60)
    print("📊 PREFLIGHT CHECK SUMMARY")
    print("=" * 60)

    passed = sum(1 for _, result in results if result)
    total = len(results)

    for check_name, result in results:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{status}: {check_name}")

    print()
    print(f"Result: {passed}/{total} checks passed")
    print()

    if passed == total:
        print("🎉 All checks passed! Ready to start the backend.")
        print("   Run: uvicorn app.main:app --reload")
        return 0
    else:
        print("❌ Some checks failed. Please fix the issues above.")
        print("\n💡 Quick Start:")
        print("   1. cd backend")
        print("   2. supabase start")
        print("   3. cp .env.example .env")
        print("   4. Edit .env with values from supabase start")
        print("   5. supabase db reset  # Apply migrations and seed data")
        print("   6. python scripts/preflight_check.py")
        return 1


if __name__ == "__main__":
    sys.exit(main())
