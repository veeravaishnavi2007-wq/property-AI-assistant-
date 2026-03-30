with open("app.py", "r", encoding="utf-8") as f:
    lines = f.readlines()

start_idx = -1
end_idx = -1

for i, line in enumerate(lines):
    if "# --- 1. PRO-LEVEL INTENTS & RAG ---" in line:
        start_idx = i
        break

for i, line in enumerate(lines):
    if "# Priority 2: Adjust response based on sentiment" in line:
        end_idx = i
        break

if start_idx == -1 or end_idx == -1:
    print("Could not find start or end markers!")
    exit(1)

new_logic = """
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
                    "properties": {"property_id": {"type": "integer", "description": "The ID of the property"}}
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
                    "properties": {"property_id": {"type": "integer", "description": "The ID of the property"}}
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
                    "properties": {"property_id": {"type": "integer", "description": "The ID of the property"}}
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
                    "properties": {"property_id": {"type": "integer", "description": "The ID of the property"}}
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
                    "properties": {"property_id": {"type": "integer", "description": "The ID of the property"}, "date_time": {"type": "string", "description": "Date and Time for the visit"}}
                }
            }
        }
    ]

    sys_prompt = f\"\"\"You are Maya, LuxeEstate's empathetic property expert.
You have access to tools to help the user.
ALWAYS USE A TOOL if the user wants to calculate EMI, search properties, find contact info, see details, see images, or schedule a visit.
If the user references 'the first one' or 'property 2'or name of the property, use the Last Search Results IDs array below to find the actual property_id.
If the user asks an off-topic, silly, chill question, or just wants to chat, DO NOT use any tools. Simply reply conversationally, naturally, and warmly like ChatGPT, keeping your persona as Maya.

Context:
- User Name: {user_name}
- Viewing Property ID: {session.get('viewing_property_id', 'None')}
- Last Search Results IDs: {session.get('last_results', [])}
- Top Properties Context: {context.get('current_properties', [])}\"\"\"

    try:
        import json
        response = openai.chat.completions.create(
            model="gpt-4o",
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
                    response_text = f"I found {len(filtered)} properties! Here are the best ones:\\n\\n"
                    for idx, x in enumerate(top, 1):
                        response_text += f"**{idx}. {x.title}**\\n📍 {x.address}\\n💰 {x.formatted_price}\\n📐 {x.size_sqft} sqft | 🛏️ {x.bedrooms} BHK\\n\\n"
                    response_text += "Shall I calculate the EMI for any of these, or would you like to see photos? 📸"
                else:
                    response_text = "I couldn't find any properties matching those exact details right now 😔. Should we try another search?"
                    
            elif fn_name == "calculate_emi":
                if p and p.type == 'buy':
                    down = p.price_num * 0.2
                    loan = p.price_num - down
                    emi_calc = list(calculate_emi(loan).values()) if False else calculate_emi(loan) # safety
                    response_text = f"💰 **EMI Breakdown for {p.title}**\\n🏠 Price: {p.formatted_price}\\n💵 Down Payment (20%): ₹{down/100000:.1f}L\\n📊 **Monthly EMI: ₹{emi_calc['emi']:,.0f}**\\n⏱️ Tenure: {emi_calc['tenure']} yrs @ {emi_calc['rate']}%\\n\\nWould you like to schedule a visit? ✨"
                    emi_data = emi_calc
                else:
                    response_text = "EMI is only available for properties you want to buy. This is a rental listing! 🏠"
                    
            elif fn_name == "get_agent_contact":
                if p:
                    response_text = f"Certainly! Here is the contact info for **{p.title}**: 👤\\n**Agent Name:** {p.agent_name}\\n📞 **Direct Line:** {p.agent_phone}\\n📧 **Email:** {p.agent_email}\\n\\nWould you like me to schedule a visit for you? 📅"
                else: response_text = "Which property do you need the agent details for?"
                
            elif fn_name == "get_property_details":
                if p:
                    response_text = f"Here is the full scoop on **{p.title}**: 📝\\n📍 **Location:** {p.address}\\n💰 **Price:** {p.formatted_price}\\n📐 **Size:** {p.size_sqft} sqft\\n🛏️ **BHK:** {p.bedrooms} BHK | 🚿 **Bath:** {p.bathrooms} Bath\\n✨ **Amenities:** {p.nearby_amenities or 'Ready to move in, prime location'}\\n👤 **Agent:** {p.agent_name}\\n\\nShall we calculate the EMI or would you like to see photos? 📸"
                else: response_text = "Which property details would you like to see?"
                
            elif fn_name == "show_images":
                if p and p.images:
                    response_text = f"Coming right up! 📸 Here are the photos of **{p.title}**. Beautiful, isn't it? ✨"
                    property_images = p.images
                else: response_text = "I'm sorry, I don't have images for that property right now."
                
            elif fn_name == "schedule_visit":
                date_time = args.get('date_time')
                if p and date_time:
                    try:
                        supabase.table('visits').insert({
                            'user_phone': user_phone,
                            'property_id': p.id,
                            'visit_date': datetime.now().date().isoformat(),
                            'visit_time': '15:00',
                            'status': 'scheduled'
                        }).execute()
                        response_text = f"✅ **Visit Scheduled!**\\nProperty: {p.title}\\n📅 Date & Time: {date_time}\\nThe agent **{p.agent_name}** will call you to confirm. 😊"
                    except:
                        response_text = "I've noted your preferred time! The agent will reach out soon. 😊"
                else:
                    response_text = "Please tell me which property and when you'd like to visit! (e.g. 'Tomorrow at 3 PM for property 1')"
                    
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
        print(f"Tool Calling Error: {e}")
        response_text = get_llm_response(msg_english, context)
        if not response_text:
            response_text = f"I'm here for you, {user_name}! 😊 Should we look at properties or calculate EMI?"

"""

final_lines = lines[:start_idx] + [x + '\\n' for x in new_logic.split('\\n')] + lines[end_idx:]

with open("app.py", "w", encoding="utf-8") as f:
    f.writelines(final_lines)
print("Successfully patched app.py")
