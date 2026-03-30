import os
from dotenv import load_dotenv
from supabase import create_client, Client

load_dotenv()

url: str = os.environ.get("SUPABASE_URL")
key: str = os.environ.get("SUPABASE_KEY")

# Create Supabase client with explicit timeout settings
# supabase-py v2 uses httpx under the hood
try:
    from supabase.lib.client_options import ClientOptions
    options = ClientOptions(
        postgrest_client_timeout=15,
        storage_client_timeout=15,
    )
    supabase: Client = create_client(url, key, options=options)
except Exception:
    # Fallback: plain client
    supabase: Client = create_client(url, key)


def get_properties(city: str = None, prop_type: str = None, limit: int = 50):
    """Fetch properties with optional city and type filters."""
    try:
        query = supabase.table('properties').select("*")
        if city:
            query = query.ilike('city', f'%{city}%')
        if prop_type:
            query = query.eq('type', prop_type)
        query = query.eq('status', 'available').limit(limit)
        response = query.execute()
        return response.data
    except Exception as e:
        print(f"Error fetching properties: {e}")
        return []


def get_user_by_phone(phone):
    """Get user by phone from users table."""
    try:
        response = supabase.table('user_preferences').select("*").eq('user_phone', phone).execute()
        return response.data[0] if response.data else None
    except Exception as e:
        print(f"Error fetching user: {e}")
        return None
