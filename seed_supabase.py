from supabase_client import supabase
import uuid
from datetime import datetime

def seed_properties():
    print("Forcing property seed...")
    try:
        # Force seed: Delete existing and insert new
        supabase.table('properties').delete().neq('id', '00000000-0000-0000-0000-000000000000').execute()
        
        print("Seeding properties...")
        # Following the exact user schema provided
        props = [
            {
                "id": "11111111-1111-1111-1111-111111111111",
                "address": "123 Main Street",
                "city": "Chennai",
                "price": 7500000.0,
                "property_type": "Apartment",
                "title": "Luxury 2BHK Apartment",
                "status": "available",
                "agent_name": "John Doe",
                "agent_email": "agent@example.com",
                "agent_phone": "9999999999",
                "agent_photo": "",
                "bedrooms": 2,
                "bathrooms": 2,
                "size_sqft": 1200,
                "latitude": None,
                "longitude": None,
                "nearby_amenities": "Metro, School, Hospital",
                "postal_code": "600001",
                "state": "Tamil Nadu",
                "description": "Spacious 2BHK with modern amenities and great ventilation.",
                "images": ["https://images.unsplash.com/photo-1522708323590-d24dbb6b0267?w=800"],
                "created_at": datetime.now().isoformat(),
                "updated_at": datetime.now().isoformat(),
                "type": "buy"
            },
            {
                "id": str(uuid.uuid4()),
                "address": "45 Beach Road",
                "city": "Chennai",
                "price": 8500000.0,
                "property_type": "Apartment",
                "title": "Premium 2BHK Apartment",
                "status": "available",
                "agent_name": "Anita Rao",
                "agent_email": "anita@example.com",
                "agent_phone": "9966554433",
                "agent_photo": "",
                "bedrooms": 2,
                "bathrooms": 2,
                "size_sqft": 1300,
                "latitude": None,
                "longitude": None,
                "nearby_amenities": "Beach, Park, Gym",
                "postal_code": "600041",
                "state": "Tamil Nadu",
                "description": "Premium sea-facing apartment with high-end furnishing and parking.",
                "images": ["https://images.unsplash.com/photo-1502672260266-1c1ef2d93688?w=800"],
                "created_at": datetime.now().isoformat(),
                "updated_at": datetime.now().isoformat(),
                "type": "buy"
            },
             {
                "id": str(uuid.uuid4()),
                "address": "12 Sunrise Avenue",
                "city": "Chennai",
                "price": 12000000.0,
                "property_type": "Villa",
                "title": "Elegant 3BHK Villa",
                "status": "available",
                "agent_name": "Ramesh Kumar",
                "agent_email": "ramesh@example.com",
                "agent_phone": "9876543210",
                "agent_photo": "",
                "bedrooms": 3,
                "bathrooms": 3,
                "size_sqft": 1800,
                "latitude": None,
                "longitude": None,
                "nearby_amenities": "Garden, Club, Pool",
                "postal_code": "600100",
                "state": "Tamil Nadu",
                "description": "Elegant independent villa in a gated community with private garden.",
                "images": ["https://images.unsplash.com/photo-1600596542815-ffad4c1539a9?w=800"],
                "created_at": datetime.now().isoformat(),
                "updated_at": datetime.now().isoformat(),
                "type": "buy"
            },
            {
                "id": str(uuid.uuid4()),
                "address": "78 Skyview Towers",
                "city": "Chennai",
                "price": 25000000.0,
                "property_type": "Penthouse",
                "title": "Luxury 4BHK Penthouse",
                "status": "available",
                "agent_name": "Suresh Menon",
                "agent_email": "suresh@example.com",
                "agent_phone": "9955443322",
                "agent_photo": "",
                "bedrooms": 4,
                "bathrooms": 4,
                "size_sqft": 2500,
                "latitude": None,
                "longitude": None,
                "nearby_amenities": "Rooftop, Gym, Spa",
                "postal_code": "600002",
                "state": "Tamil Nadu",
                "description": "Exclusive penthouse with panoramic city views and smart home features.",
                "images": ["https://images.unsplash.com/photo-1512917774080-9991f1c4c750?w=800"],
                "created_at": datetime.now().isoformat(),
                "updated_at": datetime.now().isoformat(),
                "type": "buy"
            },
            {
                "id": str(uuid.uuid4()),
                "address": "123 west Street",
                "city": "Chennai",
                "price": 650000.0,
                "property_type": "Apartment",
                "title": "Small 2BHK Apartment",
                "status": "available",
                "agent_name": "John Doe",
                "agent_email": "agent@example.com",
                "agent_phone": "9999999999",
                "agent_photo": "",
                "bedrooms": 2,
                "bathrooms": 2,
                "size_sqft": 1200,
                "latitude": None,
                "longitude": None,
                "nearby_amenities": "",
                "postal_code": "",
                "state": "",
                "description": "Unrealistically cheap property for fraud detection test.",
                "images": [],
                "created_at": datetime.now().isoformat(),
                "updated_at": datetime.now().isoformat(),
                "type": "buy"
            }
        ]
        
        result = supabase.table('properties').insert(props).execute()
        print(f"✅ Seeded {len(props)} properties successfully!")
    except Exception as e:
        print(f"❌ Error seeding properties: {e}")

def seed_knowledge_base():
    print("Checking knowledge base...")
    try:
        res = supabase.table('knowledge_base').select("id").execute()
        if res.data:
            print(f"Knowledge base table has {len(res.data)} items. Skipping seed.")
            return

        print("Seeding knowledge base...")
        kb_data = [
            {
                "topic": "Rental Agreement",
                "content": "To rent a property with LuxeEstate, you need a valid identity proof (Aadhar/Passport) and a security deposit (usually 2-3 months rent). The agreement is valid for 11 months and can be renewed."
            },
            {
                "topic": "Home Loan Basics",
                "content": "Most banks provide home loans up to 80% of the property value. For LuxeEstate properties, we have partnerships with HDFC and ICICI bank for faster processing and competitive interest rates (starting at 8.7%)."
            },
            {
                "topic": "LuxeEstate Values",
                "content": "LuxeEstate is committed to transparency and luxury. Every listing on our platform is verified by our agents. We operate in Chennai, Bangalore, and Hyderabad."
            }
        ]
        
        result = supabase.table('knowledge_base').insert(kb_data).execute()
        print(f"✅ Seeded {len(kb_data)} knowledge base items successfully!")
    except Exception as e:
        print(f"❌ Error seeding knowledge base: {e}")

if __name__ == "__main__":
    seed_properties()
    seed_knowledge_base()
