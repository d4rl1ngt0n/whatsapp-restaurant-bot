# Restaurant WhatsApp Bot Configuration
# Customize this for your restaurant

# Restaurant Information
RESTAURANT_NAME = "Taste of Paradise"
RESTAURANT_PHONE = "+1-555-123-4567"
RESTAURANT_ADDRESS = "123 Main Street, Downtown"
RESTAURANT_HOURS = "Mon-Sun: 11:00 AM - 10:00 PM"
RESTAURANT_WEBSITE = "https://tasteofparadise.com"

# Preset Quick Response Questions
# These will appear as clickable buttons in WhatsApp
PRESET_QUESTIONS = {
    "menu": {
        "question": "🍽️ What's on your menu today?",
        "response": f"""Here's our current menu at {RESTAURANT_NAME}:

🍕 Pizzas: Margherita, Pepperoni, BBQ Chicken
🍝 Pasta: Carbonara, Bolognese, Alfredo  
🥗 Salads: Caesar, Greek, Garden
🍖 Mains: Grilled Salmon, Beef Tenderloin, Chicken Marsala
🍰 Desserts: Tiramisu, Chocolate Cake, Cheesecake

Would you like to know about any specific dish or make a reservation?"""
    },
    
    "hours": {
        "question": "🕐 What are your opening hours?",
        "response": f"""🕐 {RESTAURANT_NAME} Hours:

{RESTAURANT_HOURS}

We're open daily for lunch and dinner! 🍽️

Need a reservation? Just let me know!"""
    },
    
    "reservation": {
        "question": "📅 How can I make a reservation?",
        "response": f"""📅 Making a reservation at {RESTAURANT_NAME} is easy!

📞 Call us: {RESTAURANT_PHONE}
🌐 Online: {RESTAURANT_WEBSITE}
💬 WhatsApp: Just send us your preferred date, time, and party size!

We'll confirm your reservation within minutes! ✨"""
    },
    
    "delivery": {
        "question": "🚚 Do you offer delivery?",
        "response": f"""🚚 Yes! {RESTAURANT_NAME} offers delivery through:

📱 Uber Eats
🍕 DoorDash  
🚀 Grubhub

Delivery hours: 11:00 AM - 9:30 PM

Want to order? I can help you with the process!"""
    },
    
    "location": {
        "question": "📍 Where are you located?",
        "response": f"""📍 {RESTAURANT_NAME} is located at:

{RESTAURANT_ADDRESS}

🚗 Free parking available
🚇 5 min walk from Main Street Station
🚌 Bus routes: 101, 203, 305

Need directions? Just ask!"""
    },
    
    "specials": {
        "question": "🎉 What are today's specials?",
        "response": f"""🎉 Today's Specials at {RESTAURANT_NAME}:

🍕 Lunch Special: Any pizza + salad + drink = $15.99
🍝 Pasta Tuesday: All pasta dishes 20% off
🍷 Wine Wednesday: 50% off all wines
🥩 Weekend Special: Prime Rib with sides = $29.99

Valid until closing! 🕐"""
    },
    
    "dietary": {
        "question": "🥗 Do you have vegetarian/vegan options?",
        "response": f"""🥗 Absolutely! {RESTAURANT_NAME} offers many vegetarian and vegan options:

🥗 Vegetarian: Margherita Pizza, Pasta Primavera, Greek Salad
🌱 Vegan: Vegan Margherita, Plant-based Pasta, Buddha Bowl
🌾 Gluten-free: GF Pizza Crust, GF Pasta available

All dietary restrictions accommodated! Just let us know when ordering."""
    },
    
    "contact": {
        "question": "📞 How can I contact you?",
        "response": f"""📞 Contact {RESTAURANT_NAME}:

📱 WhatsApp: This chat!
📞 Phone: {RESTAURANT_PHONE}
📧 Email: info@tasteofparadise.com
🌐 Website: {RESTAURANT_WEBSITE}
📍 Address: {RESTAURANT_ADDRESS}

We're here to help! 😊"""
    }
}

# Welcome Message
WELCOME_MESSAGE = f"""🍽️ Welcome to {RESTAURANT_NAME}! 

I'm your AI assistant, here to help with:
• Menu information
• Reservations
• Delivery options
• Hours and location
• Special offers

Just ask me anything or click one of the quick reply buttons below! 😊"""

# Quick Reply Button Configuration
# WhatsApp allows max 3 buttons per message
QUICK_REPLY_BUTTONS = [
    {"id": "menu", "title": "🍽️ Menu"},
    {"id": "hours", "title": "🕐 Hours"}, 
    {"id": "reservation", "title": "📅 Reservation"}
] 