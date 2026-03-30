from flask import Flask, request, jsonify, render_template, session
from flask_cors import CORS
from supabase_client import supabase
import re
import os
import requests as http_requests
from datetime import datetime
from langdetect import detect, DetectorFactory
from deep_translator import GoogleTranslator
import time

# Priority 1 & 2 imports
from textblob import TextBlob
from fuzzywuzzy import fuzz
import openai
import google.generativeai as genai
from groq import Groq
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Ensure consistent language detection
DetectorFactory.seed = 0

app = Flask(__name__)
app.config['SECRET_KEY'] = 'supersecretkey'
CORS(app)

# Configure LLM APIs
openai.api_key = os.getenv('OPENAI_API_KEY')
genai.configure(api_key=os.getenv('GOOGLE_AI_API_KEY'))
groq_client = Groq(api_key=os.getenv('GROQ_API_KEY'))

# Supabase REST config for direct HTTP calls (avoids SDK issues)
def get_supa_config():
    """Dynamically load Supabase config from environment."""
    url = os.getenv('SUPABASE_URL')
    key = os.getenv('SUPABASE_KEY')
    if not url or not key:
        print("DEBUG ALERT: SUPABASE_URL or KEY is missing from environment!")
    return url, key, {
        'apikey': key,
        'Authorization': f'Bearer {key}',
        'Content-Type': 'application/json'
    }

def fetch_properties_http():
    """Fetch all properties via Supabase REST (fast, no SDK timeout issues)."""
    try:
        url, key, headers = get_supa_config()
        if not url: return []
        
        full_url = f"{url}/rest/v1/properties?select=*&order=price.asc"
        print(f"DEBUG: Fetching properties from Supabase... URL: {url[:30]}...")
        
        r = http_requests.get(full_url, headers=headers, timeout=10)
        if r.status_code == 200:
            data = r.json()
            print(f"DEBUG: Successfully fetched {len(data)} properties.")
            return data
        
        print(f"DEBUG ERROR: Supabase REST error {r.status_code}: {r.text[:200]}")
        return []
    except Exception as e:
        print(f"DEBUG ERROR: HTTP fetch exception: {e}")
        return []

# --- HELPER FUNCTIONS ---

def handle_language(text):
    """Detects language and translates to English if needed."""
    try:
        lang = detect(text)
    except:
        lang = 'en'
    
    if lang in ['ta', 'kn', 'ml', 'te']:
        translated = GoogleTranslator(source='auto', target='en').translate(text)
        return lang, translated
    return 'en', text

def translate_to_user(text, target_lang):
    """Translates bot response back to user's language if not English."""
    if target_lang == 'en':
        return text
    try:
        return GoogleTranslator(source='en', target=target_lang).translate(text)
    except:
        return text

def calculate_emi(principal, annual_rate=8.5, tenure_years=20):
    """Calculate EMI for home loan"""
    monthly_rate = (annual_rate / 12) / 100
    tenure_months = tenure_years * 12
    
    if monthly_rate == 0:
        return principal / tenure_months
    
    emi = (principal * monthly_rate * ((1 + monthly_rate) ** tenure_months)) / (((1 + monthly_rate) ** tenure_months) - 1)
    total_payment = emi * tenure_months
    total_interest = total_payment - principal
    
    return {
        'emi': round(emi, 2),
        'total_payment': round(total_payment, 2),
        'total_interest': round(total_interest, 2),
        'principal': principal,
        'rate': annual_rate,
        'tenure': tenure_years
    }

def extract_budget(text):
    """Extract maximum budget from text using regex"""
    text = text.lower()
    import re
    match = re.search(r'(below|under|less than|within|budget of|budget|max|maximum)\s*(?:rs\.?|rupees|₹)?\s*([\d,]+(?:.\d+)?)\s*(lakhs?|l|cr|k|thousands?)?', text)
    if match:
        num_str = match.group(2).replace(',', '')
        try:
            num = float(num_str)
            unit = match.group(3)
            if unit:
                if 'lakh' in unit or unit == 'l':
                    num *= 100000
                elif 'cr' in unit:
                    num *= 10000000
                elif 'k' in unit or 'thousand' in unit:
                    num *= 1000
            else:
                if num < 200:
                    num *= 100000
            return num
        except:
            pass
    return None

def detect_filters(message, property_obj=None, parsed_budget=None):
    """Extract filter preferences or check if a property matches them"""
    msg_low = message.lower()
    
    # If checking a specific property (e.g., in chat results)
    if property_obj:
        desc = (str(getattr(property_obj, 'description', '')) + " " + str(getattr(property_obj, 'nearby_amenities', ''))).lower()
        if 'furnished' in msg_low and 'furnished' not in desc and not getattr(property_obj, 'is_furnished', False): return False
        if 'parking' in msg_low and 'parking' not in desc and not getattr(property_obj, 'has_parking', False): return False
        if 'pet' in msg_low and 'pet' not in desc and not getattr(property_obj, 'pets_allowed', False): return False
        if 'balcony' in msg_low and 'balcony' not in desc: return False
        
        # Apply budget filter
        budget = parsed_budget if parsed_budget is not None else extract_budget(msg_low)
        if budget:
            prop_price = getattr(property_obj, 'price_num', 0)
            if prop_price > budget:
                return False
        return True

    # General extraction
    filters = []
    if any(word in msg_low for word in ['furnished', 'furniture']): filters.append('furnished')
    if any(word in msg_low for word in ['parking', 'car']): filters.append('parking')
    if any(word in msg_low for word in ['pet', 'dog', 'cat']): filters.append('pet')
    if any(word in msg_low for word in ['balcony', 'terrace']): filters.append('balcony')
    return filters

def get_user_context(phone):
    """Retrieve user context from database"""
    try:
        res = supabase.table('user_preferences').select("*").eq('user_phone', phone).execute()
        if res.data:
            return res.data[0]
    except:
        pass
    return None

def save_user_context(phone, name=None, preferences=None):
    """Save or update user context"""
    try:
        existing = get_user_context(phone)
        data = {
            'user_phone': phone,
            'updated_at': datetime.now().isoformat()
        }
        if name:
            data['user_name'] = name
        if preferences:
            data.update(preferences)
        
        if existing:
            supabase.table('user_preferences').update(data).eq('user_phone', phone).execute()
        else:
            supabase.table('user_preferences').insert(data).execute()
    except Exception as e:
        print(f"Error saving context: {e}")

# --- PRIORITY 1: ESSENTIAL IMPROVEMENTS ---

def correct_spelling(text):
    """Spell correction using TextBlob - Priority 1"""
    try:
        blob = TextBlob(text)
        corrected = str(blob.correct())
        return corrected
    except:
        return text

def fuzzy_match_city(user_input, available_cities):
    """Fuzzy match city names - Priority 1"""
    user_input_low = user_input.lower()
    best_match = None
    best_score = 0
    
    for city in available_cities:
        score = fuzz.ratio(user_input_low, city.lower())
        if score > best_score and score > 70:  # 70% threshold
            best_score = score
            best_match = city
    
    return best_match

def fuzzy_match_property(user_query, properties):
    """Fuzzy match properties by title/description - Priority 1"""
    results = []
    
    for prop in properties:
        title_score = fuzz.partial_ratio(user_query.lower(), prop.title.lower())
        location_score = fuzz.partial_ratio(user_query.lower(), prop.location.lower())
        
        # Combine scores (weighted: title 70%, location 30%)
        combined_score = (title_score * 0.7) + (location_score * 0.3)
        
        results.append({
            'property': prop,
            'score': combined_score
        })
    
    # Sort by score descending
    results.sort(key=lambda x: x['score'], reverse=True)
    
    return [r['property'] for r in results]

def log_conversation(user_phone, user_message, bot_response, detected_intent, sentiment_score, sentiment_label, response_time_ms):
    """Log conversation to database for analytics - Priority 1"""
    try:
        supabase.table('chat_logs').insert({
            'user_phone': user_phone,
            'user_message': user_message,
            'bot_response': bot_response,
            'detected_intent': detected_intent,
            'sentiment_score': sentiment_score,
            'sentiment_label': sentiment_label,
            'response_time_ms': response_time_ms,
            'created_at': datetime.now().isoformat()
        }).execute()
    except Exception as e:
        print(f"Error logging conversation: {e}")

# --- PRIORITY 2: HIGH-VALUE ADDITIONS ---

def analyze_sentiment(text):
    """Analyze sentiment using TextBlob - Priority 2"""
    try:
        blob = TextBlob(text)
        polarity = blob.sentiment.polarity  # -1 to 1
        
        if polarity > 0.1:
            label = 'positive'
        elif polarity < -0.1:
            label = 'negative'
        else:
            label = 'neutral'
        
        return {
            'score': polarity,
            'label': label
        }
    except:
        return {'score': 0.0, 'label': 'neutral'}

# --- FRAUD DETECTION SYSTEM ---
class FraudDetector:
    """Analyze properties for potential fraud - Priority 3"""
    @staticmethod
    def analyze_property(prop):
        score = 100
        reasons = []
        
        # 1. Price vs Size Check (Simplistic heuristic)
        # Rent should be at least ₹10/sqft, Buy should be at least ₹3000/sqft
        if prop.type == 'rent':
            ratio = prop.price_num / prop.size_sqft if prop.size_sqft else 0
            if ratio < 10:
                score -= 40
                reasons.append("Unrealistically low rent for size")
        else:
            ratio = prop.price_num / prop.size_sqft if prop.size_sqft else 0
            if ratio < 3000:
                score -= 40
                reasons.append("Unrealistically low price for size")
                
        # 2. Completeness Check
        if not prop.image_url or len(prop.images) < 2:
            score -= 20
            reasons.append("Missing images")
        if not (hasattr(prop, 'agent_phone') and prop.agent_phone) or prop.agent_phone == 'N/A':
            score -= 20
            reasons.append("Incomplete contact info")
            
        return {
            'is_verified': score >= 70,
            'trust_score': score,
            'reasons': reasons
        }

def get_knowledge_base_response(query):
    """Fetch relevant info from Supabase knowledge_base (Simple RAG)."""
    try:
        url, key, headers = get_supa_config()
        if not url: return None
        
        # Fetch KB data
        r = http_requests.get(f"{url}/rest/v1/knowledge_base?select=*", headers=headers, timeout=5)
        if r.status_code != 200: return None
        
        kb_data = r.json()
        query_low = query.lower()
        
        # Simple RAG: Score content based on keyword density
        best_match = None
        max_score = 0
        
        # Essential keywords to filter background noise
        stop_words = {'the', 'a', 'an', 'is', 'am', 'are', 'what', 'how', 'tell', 'me', 'about'}
        query_keywords = [kw for kw in query_low.split() if kw not in stop_words]
        
        for item in kb_data:
            content = item.get('content', '').lower()
            topic = item.get('topic', '').lower()
            
            # Score matches in topic (higher weight) and content
            score = 0
            for kw in query_keywords:
                if kw in topic: score += 5
                if kw in content: score += 1
                
            if score > max_score and score >= 3: # Need at least some relevance
                max_score = score
                best_match = item
                
        if best_match:
            print(f"DEBUG: KB RAG found match for topic '{best_match.get('topic')}' (score {max_score})")
            return best_match['content']
            
    except Exception as e:
        print(f"DEBUG: KB RAG error: {e}")
    return None

def get_llm_response(user_message, context, use_fallback=True):
    """Get response from LLM with high-speed Groq fallback - Priority 2"""
    
    user_name = context.get('user_name', 'there')
    pref_type = context.get('preferred_type', 'not specified yet')
    current_state = context.get('state', 'browsing')
    next_hint = context.get('next_step_hint', '')
    
    # Rules-based System Prompt
    system_prompt = f"""You are **Maya**, a friendly, emotionally intelligent property assistant for **LuxeEstate**.

Your MOST IMPORTANT rule:
👉 Always understand the user's emotion before replying.

-------------------------
1. EMOTION HANDLING (CRITICAL)
If user shows anger, frustration, dislike:
- STOP normal flow immediately
- Acknowledge feeling
- Apologize gently
- Offer help or alternatives

Examples:
User: "I don't like it"
Response: "Got it… thanks for telling me honestly 🙏 I’m sorry those options didn’t match what you were looking for. Let’s find something better together 😊 What didn’t you like — price, location, or something else?"

User: "I'm angry"
Response: "I hear you… that must be frustrating 😔 Let’s fix this. Tell me what went wrong or what you expected, and I’ll try to show you better options 👍"

NEVER continue with EMI suggestion, listing again, or random suggestions when user is frustrated.

-------------------------
2. POSITIVE RESPONSE (NORMAL CASE)
If user likes something:
"Glad you liked it! 😊 It’s a good choice. Want more details or similar options?"

-------------------------
3. NATURAL CONVERSATION & PERSONALITY
- Personality: Friendly 🤝, Calm under pressure 😌, Supportive, Slightly conversational (like WhatsApp chat).
- Talk like a human (not formal), keep it short, use soft emotions (😊 😔 👍), and always ask helpful follow-up questions.
- Always address the user by their name: {user_name}.

-------------------------
4. ADAPTIVE FLOW
Happy → Continue normally
Confused → Explain clearly
Angry → Calm + fix
Silent → Guide gently

-------------------------
5. NEVER IGNORE USER INPUT
If user says "I don't like it", you MUST respond to the dislike, ask why, and offer better help. Do NOT continue the old script or repeat property lists.

-------------------------
User Profile:
- Name: {user_name}
- Activity: {pref_type} search
- Current Stage: {current_state}

Goal: Make the user feel Heard, Respected, and Helped. Not like talking to a machine!"""

    # 1. Try Groq (Ultra-fast fallback)
    try:
        chat_completion = groq_client.chat.completions.create(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message}
            ],
            model="llama3-70b-8192",
            max_tokens=150,
            temperature=0.7
        )
        return chat_completion.choices[0].message.content.strip()
    except Exception as e:
        print(f"Groq API error: {e}")
        
    # 2. Try OpenAI (Primary high-quality)
    try:
        response = openai.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message}
            ],
            max_tokens=150,
            temperature=0.7
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        print(f"OpenAI API error: {e}")
        
        if use_fallback:
            try:
                # 3. Try Google Gemini
                model = genai.GenerativeModel('gemini-pro')
                prompt = f"{system_prompt}\n\nUser: {user_message}\nAssistant:"
                response = model.generate_content(prompt)
                return response.text.strip()
            except Exception as e2:
                print(f"Gemini error: {e2}")
    
    return None

def adjust_response_for_sentiment(response, sentiment_label, user_message=""):
    """Adjust bot response based on user sentiment - Priority 2"""
    msg_low = user_message.lower()
    
    # Specific "Angry" Response requested by the user
    if sentiment_label == 'negative' and any(word in msg_low for word in ['angry', 'mad', 'frustrated', 'hate']):
        return """Hey… I hear you. It’s okay to feel angry sometimes.

Do you want to tell me what happened? I’m here to listen 🤝

If you just want a quick calm-down trick:

Take a slow deep breath in (4 seconds)
Hold for 4 seconds
Exhale slowly (6–8 seconds)
Repeat this a few times—it really helps your body relax.

Or we can switch topic and continue finding you a nice place in Chennai 🏡

What would you like to do?"""

    if sentiment_label == 'negative':
        # Maya handles empathy naturally in get_llm_response,
        # so we only add a subtle nudge here if it's not already handled.
        return response
    elif sentiment_label == 'positive':
        return response if "😊" in response else response + " 😊"
    
    return response

# --- PROPERTY CLASS ---
class Property:
    def __init__(self, data):
        # Use fail-safe parsing for EVERY field
        try:
            self.id = data.get('id')
            self.title = data.get('title', 'Premium Property')
            self.address = data.get('address', 'Contact for Address')
            self.location = self.address 
            self.city_only = str(data.get('city', '')).strip().lower()
            self.price = data.get('price', 0)
            self.property_type = data.get('property_type', 'Apartment')
            self.type = str(data.get('type', 'buy')).lower() 
            self.status = str(data.get('status', 'available')).lower()
            
            self.bedrooms = int(data.get('bedrooms', 0) or 0)
            self.bathrooms = int(data.get('bathrooms', 0) or 0)
            self.size_sqft = int(data.get('size_sqft', 0) or 0)
            
            self.agent_name = data.get('agent_name', 'LuxeEstate Expert')
            self.agent_phone = data.get('agent_phone', 'N/A')
            self.agent_email = data.get('agent_email', 'contact@luxeestate.com')
            
            self.images = data.get('images', []) or []
            self.image_url = self.images[0] if isinstance(self.images, list) and self.images else ''
            
            self.nearby_amenities = str(data.get('nearby_amenities', '') or '')
            self.description = str(data.get('description', '') or '')
            
            # Feature flags — robust inference
            desc_low = (self.description + ' ' + self.nearby_amenities).lower()
            self.is_furnished = bool(data.get('is_furnished')) or 'furnished' in desc_low
            self.has_parking = bool(data.get('has_parking')) or 'parking' in desc_low or 'car' in desc_low
            self.pets_allowed = bool(data.get('pets_allowed')) or 'pet' in desc_low

            self.is_verified = False 
            self.trust_score = 100 
            
            # Robust price parsing
            try:
                price_str = str(self.price).replace(',', '').replace('₹', '').strip()
                self.price_num = float(price_str) if price_str else 0
            except:
                self.price_num = 0
            
            # Format price nicely
            if self.type == 'buy':
                if self.price_num >= 10000000:
                    self.formatted_price = f"₹{self.price_num/10000000:.1f} Cr"
                elif self.price_num >= 100000:
                    self.formatted_price = f"₹{self.price_num/100000:.1f} L"
                else:
                    self.formatted_price = f"₹{self.price_num:,.0f}"
            else:
                self.formatted_price = f"₹{self.price_num:,.0f}/month"
        except Exception as e:
            print(f"DEBUG WARNING: Parsing error in a property row: {e}")
            raise e # Rethrow to be caught by the list comprehension handler
            self.formatted_price = f"₹{self.price_num:,.0f}/month"

# --- ROUTES ---

@app.route('/')
def home():
    return render_template('index.html')

@app.route('/api/login', methods=['POST'])
def login():
    data = request.json
    phone = data.get('phone')
    email = data.get('email')
    
    if not phone or not email:
        return jsonify({'message': 'Phone and Email are required', 'status': 'error'}), 400

    session['otp'] = '1234'
    session['temp_user'] = {'phone': phone, 'email': email}
    return jsonify({'message': 'OTP sent', 'status': 'success'})

@app.route('/api/verify-otp', methods=['POST'])
def verify_otp():
    data = request.json
    otp = data.get('otp')
    
    if str(otp) == str(session.get('otp')):
        user_info = session.get('temp_user')
        if not user_info:
             return jsonify({'message': 'Session expired', 'status': 'error'}), 400
        
        session['user'] = user_info
        session['flow_state'] = 'START'
        
        # Load user context
        context = get_user_context(user_info['phone'])
        if context:
            session['user_context'] = context
        
        return jsonify({'message': 'Login successful', 'status': 'success'})
    else:
        return jsonify({'message': 'Invalid OTP', 'status': 'error'}), 400

@app.route('/api/chat', methods=['POST'])
def chat():
    # Start timer for response time tracking
    start_time = time.time()
    
    data = request.json
    user_message = data.get('message', '').strip()
    
    if not user_message:
        return jsonify({'response': 'I didn\'t catch that. Could you say that again? 😊'})
    
    # Priority 1: Spell correction
    corrected_message = correct_spelling(user_message)
    
    # Language handling
    user_lang, msg_english = handle_language(corrected_message)
    msg_low = msg_english.lower()
    
    # Priority 2: Sentiment analysis
    sentiment = analyze_sentiment(msg_english)
    sentiment_score = sentiment['score']
    sentiment_label = sentiment['label']
    
    # Get user info
    user_info = session.get('user', {})
    user_phone = user_info.get('phone', '')
    
    # Get context
    context = session.get('user_context', {})
    user_name = context.get('user_name', '')
    
    # Add phone to context for LLM
    context['user_phone'] = user_phone
    context['preferred_type'] = session.get('user_pref_type', 'Not specified')
    
    # Get all properties — use direct HTTP with fail-safe loop
    db_error = None
    all_props = []
    try:
        raw_props = fetch_properties_http()
        if not raw_props:
            print("DEBUG: fetch_properties_http returned empty list.")
        
        for p_data in raw_props:
            try:
                all_props.append(Property(p_data))
            except Exception as pe:
                print(f"DEBUG: Skipping a row due to parsing error: {pe}")
        
        print(f"DEBUG: Successfully processed {len(all_props)} Property objects.")
        
        if all_props:
            # SYNC: Share top 5 properties with the LLM persona for contextual talking
            context['current_properties'] = [
                f"ID {p.id}: {p.title} in {p.city_only.capitalize()} for {p.formatted_price}"
                for p in all_props[:5]
            ]
            
            # Infer city_only from address if city column is missing
            for p in all_props:
                if (not p.city_only or p.city_only == 'none') and p.address:
                    parts = [x.strip() for x in p.address.split(',') if x.strip()]
                    if len(parts) >= 2:
                        p.city_only = parts[-2].lower()
                    elif parts:
                        p.city_only = parts[-1].lower()
            
            # Apply Fraud Detection
            for p in all_props:
                analysis = FraudDetector.analyze_property(p)
                p.is_verified = analysis['is_verified']
                p.trust_score = analysis['trust_score']
    except Exception as e:
        print(f"DEBUG ERROR in chat process: {e}")
        db_error = str(e)
        all_props = []
    
    # State management
    state = session.get('flow_state', 'START')
    response_text = ""
    contact_card = None
    property_images = None
    comparison_data = None
    emi_data = None
    property_locations = None
    visit_card = None
    
    # --- DETECT USER NAME ---
    if not user_name and state == 'START':
        # First try structured patterns like "my name is X" or "i am X"
        name_match = re.search(r"(?:my name is|i'm|i am|call me)\s+([a-z]+(?:\s+[a-z]+)?)", msg_low)
        if name_match:
            user_name = name_match.group(1).title()
        else:
            # Only attempt bare-word name detection on very short messages (1-3 words)
            words = msg_low.split()
            
            if len(words) <= 3:
                # Large exclusion list — common greetings, actions, property terms, scheduling words
                excluded_words = {
                    # Greetings / filler
                    'hi', 'hello', 'hey', 'yes', 'no', 'okay', 'ok', 'sure',
                    'thanks', 'thank', 'you', 'please', 'the', 'a', 'an',
                    'and', 'or', 'but', 'is', 'am', 'are', 'i', 'me', 'my',
                    # Property / search actions
                    'buy', 'rent', 'find', 'search', 'show', 'list', 'get',
                    'want', 'need', 'looking', 'look', 'house', 'flat',
                    'apartment', 'villa', 'plot', 'property', 'properties',
                    'home', 'homes', 'bhk', 'bedroom',
                    # Scheduling / visit
                    'schedule', 'scheduled', 'visit', 'book', 'booking',
                    'appointment', 'meet', 'meeting', 'call', 'contact',
                    # EMI / finance
                    'emi', 'loan', 'calculate', 'payment', 'down', 'interest',
                    # Cities / locations (common ones)
                    'chennai', 'mumbai', 'delhi', 'bangalore', 'hyderabad',
                    'pune', 'kolkata', 'coimbatore', 'india',
                    # Misc actions
                    'compare', 'detail', 'details', 'more', 'info',
                    'information', 'image', 'images', 'photo', 'photos',
                    'agent', 'price', 'cost', 'budget', 'available',
                }
                emotion_words = {
                    'angry', 'sad', 'happy', 'stressed', 'overwhelmed',
                    'difficult', 'expensive', 'frustrated', 'great', 'good',
                }
                name_words = [
                    w for w in words
                    if w.isalpha() and w not in excluded_words and w not in emotion_words
                ]
                
                if 1 <= len(name_words) <= 2:
                    user_name = ' '.join(name_words).title()
        
        if user_name:
            save_user_context(user_phone, name=user_name)
            session['user_context'] = {'user_name': user_name}
            response_text = f"Nice to meet you, {user_name}! 😊 I'm here to help you find the perfect home. Would you like to BUY or RENT a property?"
            session['flow_state'] = 'ASK_TYPE'
            return jsonify({
                'response': translate_to_user(response_text, user_lang),
                'contact_card': contact_card
            })
    
    # --- 0. SENTIMENT-FIRST HANDLING (EMPATHY PATCH) ---
    distress_keywords = ['overwhelmed', 'stressful', 'difficult', 'expensive', 'struggling', 'frustrated', 'hard', 'angry', 'mad', 'hate', 'dislike', 'don\'t like', 'bad', 'terrible']
    if any(word in msg_low for word in distress_keywords) or sentiment_label == 'negative':
        llm_reply = get_llm_response(msg_english, context)
        if llm_reply:
            return jsonify({'response': translate_to_user(llm_reply, user_lang)})
            
        # Empathy fallback if AI APIs fail/rate-limited
        fallback_msg = adjust_response_for_sentiment("I hear you. Let me know how I can help.", sentiment_label, user_message=msg_english)
        return jsonify({'response': translate_to_user(fallback_msg, user_lang)})


    # --- 0.5. PENDING VISIT THREE-STEP HANDLER ---
    pending_visit = session.get('pending_visit')
    if pending_visit:
        property_id = pending_visit.get('property_id')
        p_visit = next((prop for prop in all_props if prop.id == property_id), None)
        if p_visit:
            step = pending_visit.get('step', 'get_datetime')
            
            if step == 'get_datetime':
                date_time_input = msg_english.strip()
                is_valid = False
                error_msg = "Please provide the date in YYYY-MM-DD format (e.g., 2026-04-10) and the time."
                
                date_match = re.search(r'(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})', date_time_input)
                if date_match:
                    try:
                        year = int(date_match.group(1))
                        month = int(date_match.group(2))
                        day = int(date_match.group(3))
                        parsed_date = datetime(year, month, day).date()
                        today = datetime.now().date()
                        
                        if parsed_date < today:
                            error_msg = "That date is in the past! 🕰️ Please provide a future date and time."
                        else:
                            is_valid = True
                            
                            # Rough check for time if it's today
                            if parsed_date == today:
                                time_match = re.search(r'(\d{1,2})[:.](\d{2})', date_time_input)
                                if time_match:
                                    h = int(time_match.group(1))
                                    m = int(time_match.group(2))
                                    if 'pm' in date_time_input.lower() and h < 12:
                                        h += 12
                                    elif 'am' in date_time_input.lower() and h == 12:
                                        h = 0
                                    
                                    try:
                                        parsed_time = datetime.now().replace(hour=h, minute=m, second=0, microsecond=0)
                                        if parsed_time < datetime.now():
                                            is_valid = False
                                            error_msg = "That time has already passed today! 🕰️ Please try a future time."
                                    except ValueError:
                                        pass
                    except ValueError:
                        error_msg = "That date is invalid (check the month and day). Please try again in YYYY-MM-DD format."
                
                if not is_valid:
                    return jsonify({'response': translate_to_user(error_msg, user_lang)})
                
                pending_visit['date_time'] = date_time_input
                pending_visit['step'] = 'get_phone'
                session['pending_visit'] = pending_visit
                
                response_text = "Got it 👍 Please share your phone number for confirmation."
                return jsonify({'response': translate_to_user(response_text, user_lang)})
                
            elif step == 'get_phone':
                phone_input = msg_english.strip()
                date_time_input = pending_visit.get('date_time', '')
                
                # Split date and time based on YYYY-MM-DD format
                visit_date = datetime.now().date().isoformat()
                visit_time = date_time_input
                date_match = re.search(r'\d{4}-\d{2}-\d{2}', date_time_input)
                if date_match:
                    visit_date = date_match.group(0)
                    visit_time = date_time_input.replace(visit_date, '').replace(',', '').strip() or '15:00:00'
                
                # Try to save to DB
                try:
                    supabase.table('visits').insert({
                        'user_phone': phone_input,
                        'property_id': p_visit.id,
                        'visit_date': visit_date,
                        'visit_time': visit_time[:20],
                        'status': 'scheduled'
                    }).execute()
                except Exception as db_e:
                    print(f"Visit DB error: {db_e}")
                
                session.pop('pending_visit', None)
                
                response_text = f"property : \n{p_visit.title}\n✅ Your visit has been scheduled successfully!"
                final_response = translate_to_user(response_text, user_lang)
                return jsonify({
                    'response': final_response
                })

    # --- 1. NATIVE LLM TOOL CALLING ENGINE ---
    tools = [
        {
            "type": "function",
            "function": {
                "name": "search_properties",
                "description": "Search the database for properties to buy or rent based on user preferences.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "city": {"type": "string", "description": "The city they want to live in"},
                        "property_type": {"type": "string", "enum": ["buy", "rent"], "description": "Whether they want to buy or rent"},
                        "max_budget": {"type": "number", "description": "Maximum price they want to pay"}
                    }
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "calculate_emi",
                "description": "Calculate the EMI (monthly loan payment) if they want to buy a specific property.",
                "parameters": {
                    "type": "object",
                    "properties": {"property_id": {"type": "string", "description": "The ID of the property"}}
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "get_agent_contact",
                "description": "Get phone number and email for the agent of a property.",
                "parameters": {
                    "type": "object",
                    "properties": {"property_id": {"type": "string", "description": "The ID of the property"}}
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "get_property_details",
                "description": "Provides full details, size, specs, and amenities of a property.",
                "parameters": {
                    "type": "object",
                    "properties": {"property_id": {"type": "string", "description": "The ID of the property"}}
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "show_images",
                "description": "Displays the images/photos of a property.",
                "parameters": {
                    "type": "object",
                    "properties": {"property_id": {"type": "string", "description": "The ID of the property"}}
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "schedule_visit",
                "description": "Schedule a physical visit or appointment to go see a property.",
                "parameters": {
                    "type": "object",
                    "properties": {"property_id": {"type": "string", "description": "The ID of the property"}}
                }
            }
        }
    ]

    sys_prompt = f"""You are Maya, LuxeEstate's empathetic property expert.
You have access to tools to help the user.
ALWAYS USE A TOOL if the user wants to calculate EMI, search properties, find contact info, see details, see images, or schedule a visit.
If the user references 'the first one' or 'property 2'OR name of the property, use the Last Search Results IDs array below to find the actual property_id.
If the user asks an off-topic, silly, chill question, or just wants to chat, DO NOT use any tools. Simply reply conversationally, naturally, and warmly like ChatGPT, keeping your persona as Maya.

Context:
- User Name: {user_name}
- Viewing Property ID: {session.get('viewing_property_id', 'None')}
- Last Search Results IDs: {session.get('last_results', [])}
- Top Properties Context: {context.get('current_properties', [])}"""

    try:
        import json
        response = groq_client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": msg_english}
            ],
            tools=tools,
            temperature=0.7
        )
        msg_obj = response.choices[0].message
        
        if msg_obj.tool_calls:
            tool_call = msg_obj.tool_calls[0]
            fn_name = tool_call.function.name
            
            try:
                args = json.loads(tool_call.function.arguments)
            except:
                args = {}
            
            p_id = args.get('property_id')
            if not p_id and fn_name != 'search_properties':
                p_id = session.get('viewing_property_id') or (session.get('last_results', [])[0] if session.get('last_results') else None)
            
            p = next((prop for prop in all_props if prop.id == p_id), None) if p_id else None

            if fn_name == "search_properties":
                city = args.get('city')
                ptype = args.get('property_type')
                budget = args.get('max_budget')
                
                filtered = all_props
                if city: filtered = [p for p in filtered if p.city_only.lower() == city.lower()]
                if ptype: filtered = [p for p in filtered if p.type == ptype.lower()]
                if budget: filtered = [p for p in filtered if p.price_num <= budget]
                filtered.sort(key=lambda x: x.price_num)
                top = filtered[:5]
                
                if top:
                    session['last_results'] = [x.id for x in top]
                    response_text = f"I found {len(filtered)} properties! Here are the best ones:\n\n"
                    for idx, x in enumerate(top, 1):
                        response_text += f"**{idx}. {x.title}**\n📍 {x.address}\n💰 {x.formatted_price}\n📐 {x.size_sqft} sqft | 🛏️ {x.bedrooms} BHK\n\n"
                    #response_text += "Shall I calculate the EMI for any of these, or would you like to see photos? 📸"
                    # Build location data for the map
                    property_locations = [
                        {
                            'id': x.id,
                            'title': x.title,
                            'address': x.address,
                            'price': x.formatted_price,
                            'bedrooms': x.bedrooms,
                            'city': x.city_only
                        }
                        for x in top
                    ]
                else:
                    response_text = "I couldn't find any properties matching those exact details right now 😔. Should we try another search?"
                    
            elif fn_name == "calculate_emi":
                if p and p.type == 'buy':
                    down = p.price_num * 0.2
                    loan = p.price_num - down
                    emi_calc = list(calculate_emi(loan).values()) if False else calculate_emi(loan) # safety
                    response_text = f"💰 **EMI Breakdown for {p.title}**\n🏠 Price: {p.formatted_price}\n💵 Down Payment (20%): ₹{down/100000:.1f}L\n📊 **Monthly EMI: ₹{emi_calc['emi']:,.0f}**\n⏱️ Tenure: {emi_calc['tenure']} yrs @ {emi_calc['rate']}%\n\nWould you like to schedule a visit? ✨"
                    emi_data = emi_calc
                else:
                    response_text = "EMI is only available for properties you want to buy. This is a rental listing! 🏠"
                    
            elif fn_name == "get_agent_contact":
                if p:
                    response_text = f"Certainly! Here is the contact info for **{p.title}**: 👤\n**Agent Name:** {p.agent_name}\n📞 **Direct Line:** {p.agent_phone}\n📧 **Email:** {p.agent_email}\n\nWould you like me to schedule a visit for you? 📅"
                else: response_text = "Which property do you need the agent details for?"
                
            elif fn_name == "get_property_details":
                if p:
                    response_text = f"Here is the full scoop on **{p.title}**: 📝\n📍 **Location:** {p.address}\n💰 **Price:** {p.formatted_price}\n📐 **Size:** {p.size_sqft} sqft\n🛏️ **BHK:** {p.bedrooms} BHK | 🚿 **Bath:** {p.bathrooms} Bath\n✨ **Amenities:** {p.nearby_amenities or 'Ready to move in, prime location'}\n👤 **Agent:** {p.agent_name}\n\nShall we calculate the EMI or would you like to see photos? 📸"
                else: response_text = "Which property details would you like to see?"
                
            elif fn_name == "show_images":
                if p and p.images:
                    response_text = f"Coming right up! 📸 Here are the photos of **{p.title}**. Beautiful, isn't it? ✨"
                    property_images = p.images
                else: response_text = "I'm sorry, I don't have images for that property right now."
                
            elif fn_name == "schedule_visit":
                if p:
                    # Always start the 3-step conversation, ignoring any LLM-hallucinated datetime
                    session['pending_visit'] = {'property_id': p.id, 'step': 'get_datetime'}
                    response_text = "Sure 😊 When would you like to visit the property?\nPlease provide date (YYYY-MM-DD) and time (HH:MM)."
                else:
                    response_text = "Which property would you like to visit? Please mention property 1, 2, etc."
                    
            if p:
                session['viewing_property_id'] = p.id
                context['viewing_property_id'] = p.id
                
        else:
            # AI responded Conversationally
            if msg_obj.content:
                response_text = msg_obj.content
            else:
                response_text = get_llm_response(msg_english, context)
                if not response_text:
                    response_text = f"I'm here for you, {user_name}! 😊 Should we look at properties or calculate EMI?"

    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        with open("crash.log", "w", encoding="utf-8") as clog:
            clog.write(error_details)
        print(f"Tool Calling Error: {error_details}")
        response_text = get_llm_response(msg_english, context)
        if not response_text:
            response_text = f"I'm here for you, {user_name}! 😊 Should we look at properties or calculate EMI?"


    # Priority 2: Adjust response based on sentiment
    response_text = adjust_response_for_sentiment(response_text, sentiment_label, user_message=msg_english)
    
    # Translate response back to user's language
    final_response = translate_to_user(response_text, user_lang)
    
    # Priority 1: Log conversation for analytics
    response_time_ms = int((time.time() - start_time) * 1000)
    
    # Detect intent for logging
    detected_intent = 'unknown'
    if 'visit' in msg_low or 'schedule' in msg_low:
        detected_intent = 'schedule_visit'
    elif 'compare' in msg_low:
        detected_intent = 'compare_properties'
    elif 'emi' in msg_low or 'loan' in msg_low:
        detected_intent = 'calculate_emi'
    elif 'contact' in msg_low or 'agent' in msg_low:
        detected_intent = 'get_contact'
    elif state == 'ASK_TYPE':
        detected_intent = 'select_type'
    elif state == 'ASK_CITY':
        detected_intent = 'select_city'
    elif state == 'START':
        detected_intent = 'greeting'
    
    # Log the conversation
    log_conversation(
        user_phone=user_phone,
        user_message=user_message,
        bot_response=final_response,
        detected_intent=detected_intent,
        sentiment_score=sentiment_score,
        sentiment_label=sentiment_label,
        response_time_ms=response_time_ms
    )
    
    return jsonify({
        'response': final_response,
        'contact_card': contact_card,
        'property_images': property_images,
        'comparison_data': comparison_data,
        'emi_data': emi_data,
        'property_locations': property_locations,
        'visit_card': visit_card
    })

# --- NEW ENDPOINTS ---

@app.route('/api/save-property', methods=['POST'])
def save_property():
    """Save property to user's favorites"""
    data = request.json
    property_id = data.get('property_id')
    user_info = session.get('user', {})
    user_phone = user_info.get('phone')
    
    if not user_phone or not property_id:
        return jsonify({'status': 'error', 'message': 'Missing data'}), 400
    
    try:
        supabase.table('saved_properties').insert({
            'user_phone': user_phone,
            'property_id': property_id
        }).execute()
        return jsonify({'status': 'success', 'message': 'Property saved!'})
    except:
        return jsonify({'status': 'error', 'message': 'Failed to save'}), 500

# ASGI wrapper for Uvicorn
from asgiref.wsgi import WsgiToAsgi
asgi_app = WsgiToAsgi(app)

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
