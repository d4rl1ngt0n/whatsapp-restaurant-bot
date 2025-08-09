from dotenv import load_dotenv
load_dotenv()
import os
# Hardcode the correct access token to override any .env or environment issues
os.environ["META_ACCESS_TOKEN"] = "EAARdYxLRGuMBO6PFmrOA44FOvjFi2hcS6XWZACMMsBeUQfChCAh7A0SyOQHw16R4K1ezXsWYdI5KV5TpZAqBZBFXuycyJQGG3VETvLqRREtWQ90hDedKUyeYffCdDZC7aqakvDkZBsAK59uNS7c1pdZBnZCQgLQUdIL46ZBFChVIi3s0xBWY6fxeSBZB1jfjPfws7oYBe6bB5o4KiQ6kdM3ABdT9w6NrlJIEMJQ11TooLVgZDZD"
print("DEBUG: META_ACCESS_TOKEN =", os.getenv("META_ACCESS_TOKEN"))
META_PHONE_NUMBER_ID = os.getenv("META_PHONE_NUMBER_ID")

import os
import json
import logging
import re
from datetime import datetime, timedelta
from flask import Flask, request, jsonify, render_template, send_file
from utils.ai_handler import AIHandler
from utils.meta_api import MetaAPI
from restaurant_config import *
import requests
import threading
import time
from typing import Optional
import pandas as pd
from io import BytesIO


# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = os.getenv('FLASK_SECRET_KEY', 'restaurant-bot-secret-key')

# Meta WhatsApp Business API Configuration
META_ACCESS_TOKEN = os.getenv('META_ACCESS_TOKEN')
META_PHONE_NUMBER_ID = os.getenv('META_PHONE_NUMBER_ID')
META_VERIFY_TOKEN = os.getenv('META_VERIFY_TOKEN')

# OpenAI Configuration
OPENAI_MODEL = os.getenv('OPENAI_MODEL', 'gpt-3.5-turbo')

print("Current META_ACCESS_TOKEN (first 20 chars):", os.getenv('META_ACCESS_TOKEN')[:20])

# Initialize OpenAI

class UserState:
    """Enhanced user state management for guided order flow with improved UX"""
    
    def __init__(self, user_id):
        self.user_id = user_id
        self.cart = []
        self.current_step = "main_menu"
        self.return_state = None
        self.menu_page = 1
        self.order_number = None
        self.order_status = None
        self.order_start_time = None
        self.estimated_completion_time = None
        self.last_status_update = None
        self.status_notifications_sent = set()  # Track which notifications have been sent
        self.order_type = None  # "dine_in" or "takeaway"
        self.table_number = None
        self.pickup_name = None
        self.last_activity = datetime.now()
        self.order_history = []
        self.setup_complete = False  # True when order setup is complete
        
        # New UX enhancement fields
        self.user_name = None  # Store user's first name for personalization
        self.last_order = None  # Store last order for reorder functionality
        self.is_new_user = True  # Track if this is a new user
        self.last_ai_recommendations = []  # Store AI recommendations for item selection
        
    def add_to_cart(self, item_number, name, price, quantity=1, bot=None):
        """Add item to cart or update quantity if already exists. Always resolve name/price from menu if item_number is given."""
        # If name or price look wrong, resolve from menu
        if (not name or name.isdigit() or 'Ghc' in name) or (not price or not any(c.isdigit() for c in str(price))):
            item = None
            if bot is not None:
                try:
                    item = bot.find_menu_item_by_number(item_number)
                except Exception:
                    pass
            if item:
                name = item['name']
                price = item['price']
        # Check if item already in cart
        for item in self.cart:
            if item["item_number"] == item_number:
                item["quantity"] += quantity
                item["name"] = name
                item["price"] = price
                return f"✅ Updated quantity of {name} to {item['quantity']}"
        # Add new item
        self.cart.append({
            "item_number": item_number,
            "name": name,
            "price": price,
            "quantity": quantity
        })
        return f"✅ Added {quantity}x {name} to your cart"
    
    def remove_from_cart(self, item_number):
        """Remove item from cart"""
        for i, item in enumerate(self.cart):
            if item["item_number"] == item_number:
                removed_item = self.cart.pop(i)
                return f"✅ Removed {removed_item['name']} from cart"
        return "❌ Item not found in cart"
    
    def update_quantity(self, item_number, new_quantity):
        """Update quantity of item in cart"""
        for item in self.cart:
            if item["item_number"] == item_number:
                if new_quantity <= 0:
                    return self.remove_from_cart(item_number)
                item["quantity"] = new_quantity
                return f"✅ Updated {item['name']} quantity to {new_quantity}"
        return "❌ Item not found in cart"
    
    def get_cart_total(self):
        """Calculate total price of cart (parse price as number)."""
        total = 0
        for item in self.cart:
            price_str = str(item["price"]).replace("GHS", "").replace("Ghc", "").replace(" ", "").strip()
            try:
                price = float(price_str)
                total += price * item["quantity"]
            except ValueError:
                continue
        return total
    
    def get_cart_summary(self):
        """Get formatted cart summary (show correct name/price)."""
        if not self.cart:
            return "Your cart is empty"
        summary = "🛒 *Your Cart:*\n"
        for item in self.cart:
            # Clean up price to show as 'GHS 190'
            price_str = str(item['price']).replace('Ghc', '').replace('GHS', '').strip()
            summary += f"• {item['quantity']}x {item['name']} - GHS {price_str}\n"
        summary += f"\n💰 *Total: GHS {self.get_cart_total():.2f}*"
        return summary
    
    def clear_cart(self):
        """Clear the cart"""
        self.cart = []
        return "🛒 Cart cleared"
    
    def is_cart_empty(self):
        """Check if cart is empty"""
        return len(self.cart) == 0
    
    def is_returning_user(self):
        """Check if user has order history"""
        return len(self.order_history) > 0
    
    def get_first_name(self):
        """Get user's first name for personalization"""
        if self.user_name:
            return self.user_name.split()[0] if ' ' in self.user_name else self.user_name
        return "there"
    
    def set_return_state(self, state):
        """Set return state for temporary AI diversion"""
        self.return_state = state
    
    def get_return_state(self):
        """Get and clear return state"""
        state = self.return_state
        self.return_state = None
        return state
    
    def add_order_to_history(self, order):
        """Add order to history and update last order"""
        # Store only the order number, not the entire order dictionary
        self.order_history.append(order['order_number'])
        self.last_order = order['order_number']
        self.is_new_user = False

def get_meta_api_url():
    phone_number_id = os.getenv('META_PHONE_NUMBER_ID')
    return f"https://graph.facebook.com/v18.0/{phone_number_id}/messages" if phone_number_id else None

class RestaurantBot:
    def __init__(self):
        self.meta_access_token = META_ACCESS_TOKEN
        self.phone_number_id = META_PHONE_NUMBER_ID
        self.restaurant_name = RESTAURANT_NAME
        
        # Initialize AI handler with conversation context
        self.ai_handler = AIHandler(os.getenv('OPENAI_API_KEY') or 'test_key', OPENAI_MODEL)
        
        # Enhanced user state management
        self.user_states = {}  # user_id -> UserState object
        
        # Menu pagination tracking
        self.user_menu_page = {}
        self.MENU_PAGE_SIZE = 8  # Number of menu lines per page (adjust as needed)
        
        # Order management
        self.order_counter = 1000  # Start order numbers from 1000
        self.active_orders = {}    # Track active orders
        self.completed_orders = {} # Track completed orders
        
        # Debug menu structure on startup
        self.debug_menu_structure()
        
    def debug_menu_structure(self):
        """Debug method to print the menu structure"""
        menu_structure = self.get_menu_pages()
        logger.info("=== MENU STRUCTURE DEBUG ===")
        for category, subcats in menu_structure.items():
            logger.info(f"Category: {category}")
            for subcat, items in subcats.items():
                logger.info(f"  Subcategory: {subcat} ({len(items)} items)")
                for item in items[:3]:  # Show first 3 items
                    logger.info(f"    {item}")
        logger.info("=== END MENU STRUCTURE ===")
    
    def get_user_state(self, user_id):
        """Get or create user state"""
        if user_id not in self.user_states:
            self.user_states[user_id] = UserState(user_id)
        return self.user_states[user_id]
    
    def generate_persistent_buttons(self, user_id, primary_buttons=None, include_cart=True, include_menu=True, include_back=True, include_ask=True):
        """Generate persistent action buttons that appear on most screens, with WhatsApp-compliant titles"""
        buttons = []
        # Add primary buttons first, but ensure titles are <= 20 chars
        if primary_buttons:
            for btn in primary_buttons:
                btn = btn.copy()
                if len(btn['title']) > 20:
                    # Shorten common titles
                    if 'recommend' in btn['title'].lower():
                        btn['title'] = '❓ Recommend'
                    elif 'menu' in btn['title'].lower():
                        btn['title'] = '🍽️ Menu'
                    elif 'main menu' in btn['title'].lower():
                        btn['title'] = '🏠 Main Menu'
                    elif 'place another' in btn['title'].lower():
                        btn['title'] = '🛍️ New Order'
                    elif 'track order' in btn['title'].lower():
                        btn['title'] = '📊 Track Order'
                    elif 'add more' in btn['title'].lower():
                        btn['title'] = '➕ Add More'
                    elif 'back' in btn['title'].lower():
                        btn['title'] = '🔙 Back'
                    else:
                        btn['title'] = btn['title'][:20]
                buttons.append(btn)
        # Only add persistent buttons if we have room (WhatsApp limit is 3)
        if len(buttons) < 3:
            if include_cart and not self.get_user_state(user_id).is_cart_empty():
                buttons.append({"id": "cart", "title": "🛒 Cart"})
        if len(buttons) < 3:
            if include_menu:
                buttons.append({"id": "menu", "title": "🍽️ Menu"})
        if len(buttons) < 3:
            if include_back:
                buttons.append({"id": "back", "title": "🔙 Back"})
        if len(buttons) < 3:
            if include_ask:
                buttons.append({"id": "ask", "title": "❓ Recommend"})
        # Ensure we don't exceed WhatsApp's 3-button limit
        return buttons[:3]
    
    def detect_natural_language_intent(self, message):
        """Detect intent and entities from natural language input"""
        message_lower = message.lower().strip()
        
        # Intent patterns
        intent_patterns = {
            'add_to_cart': [
                r'(?:i want|i need|add|order|get|buy)\s+(\d+)?\s*([^0-9]+)',
                r'(\d+)\s+([^0-9]+)',
                r'([^0-9]+)\s+(\d+)',
                r'(?:can i have|give me)\s+(\d+)?\s*([^0-9]+)'
            ],
            'inquire': [
                r'(?:what|which|tell me about|do you have|is there)\s+([^?]+)',
                r'(?:recommend|suggestion|best|popular|favorite)',
                r'(?:vegan|vegetarian|gluten|spicy|healthy|protein|carbs)',
                r'(?:how much|price|cost)'
            ],
            'navigate': [
                r'(?:show|view|see|browse)\s+(?:menu|food|dishes)',
                r'(?:menu|food|dishes)',
                r'(?:what\'s|what is)\s+(?:on|in)\s+(?:the\s+)?menu'
            ]
        }
        
        import re
        
        # Check for add to cart intent
        for pattern in intent_patterns['add_to_cart']:
            match = re.search(pattern, message_lower)
            if match:
                groups = match.groups()
                if len(groups) == 2:
                    quantity = groups[0] if groups[0] else "1"
                    item_name = groups[1].strip()
                else:
                    quantity = "1"
                    item_name = groups[0].strip()
                
                # Try to find matching menu item
                matched_item = self.find_menu_item_by_name(item_name)
                if matched_item:
                    return {
                        'intent': 'add_to_cart',
                        'quantity': int(quantity),
                        'item': matched_item,
                        'confidence': 0.8
                    }
        
        # Check for inquire intent
        for pattern in intent_patterns['inquire']:
            if re.search(pattern, message_lower):
                return {
                    'intent': 'inquire',
                    'query': message,
                    'confidence': 0.7
                }
        
        # Check for navigate intent
        for pattern in intent_patterns['navigate']:
            if re.search(pattern, message_lower):
                return {
                    'intent': 'navigate',
                    'destination': 'menu',
                    'confidence': 0.9
                }
        
        return {
            'intent': 'unknown',
            'confidence': 0.0
        }
    
    def find_menu_item_by_name(self, item_name):
        """Find menu item by name using fuzzy matching"""
        item_name_lower = item_name.lower().strip()
        
        # Load menu items
        menu_items = self.ai_handler.menu_items
        
        # Direct match
        for item in menu_items:
            if item_name_lower in item['name'].lower():
                return item
        
        # Fuzzy matching for common variations
        name_variations = {
            'jollof': 'jollof rice',
            'rice': 'fried rice',
            'kebab': 'beef kebab',
            'chicken': 'grilled chicken',
            'pizza': 'margherita pizza',
            'salad': 'caesar salad',
            'soup': 'tomato soup',
            'pasta': 'spaghetti bolognese',
            'burger': 'classic burger',
            'steak': 'grilled steak',
            'fish': 'grilled salmon',
            'shrimp': 'grilled shrimp',
            'salmon': 'grilled salmon',
            'beef': 'beef tenderloin',
            'pork': 'pork chops',
            'lamb': 'lamb chops',
            'vegan': 'vegan options',
            'vegetarian': 'vegetarian options',
            'gluten': 'gluten-free options',
            'spicy': 'spicy options',
            'healthy': 'healthy options',
            'protein': 'high-protein options',
            'carbs': 'carbohydrate options'
        }
        
        for variation, full_name in name_variations.items():
            if variation in item_name_lower:
                # Find the best match for this variation
                for item in menu_items:
                    if any(tag in item.get('tags', []) for tag in [variation, full_name.split()[0]]):
                        return item
        
        return None
    
    def handle_natural_language_order(self, user_id, message):
        """Handle natural language ordering like 'I want 2 jollof rice'"""
        intent = self.detect_natural_language_intent(message)
        
        if intent['intent'] == 'add_to_cart':
            item = intent['item']
            quantity = intent['quantity']
            
            # Add to cart
            state = self.get_user_state(user_id)
            result = state.add_to_cart(item['number'], item['name'], item['price'], quantity, bot=self)
            
            response = f"{result}\n\nWhat would you like to do next?"
            buttons = self.generate_persistent_buttons(user_id, [
                {"id": "continue", "title": "🛒 Add More"},
                {"id": "cart", "title": "🛒 View Cart"}
            ])
            
            return response, buttons
        
        elif intent['intent'] == 'inquire':
            # Handle inquiry with AI
            return self.handle_ai_inquiry(user_id, message)
        
        elif intent['intent'] == 'navigate':
            # Navigate to menu
            return self.start_menu_browsing(user_id)
        
        return None  # Fall back to regular processing
    
    def handle_ai_inquiry(self, user_id, message):
        """Handle AI inquiry with return state preservation"""
        state = self.get_user_state(user_id)
        
        # Save current state for return
        if state.current_step != "main_menu":
            state.set_return_state(state.current_step)
        
        # Get AI response using the smart recommendation system
        ai_response = self.get_ai_response(message, user_id)
        
        # Handle tuple response (text + buttons)
        if isinstance(ai_response, tuple):
            response_text, response_buttons = ai_response
        else:
            response_text = ai_response
            response_buttons = []
        
        # Add return option if we're not in main menu
        if state.return_state:
            response = f"{response_text}\n\nWould you like to continue where you left off?"
            buttons = self.generate_persistent_buttons(user_id, [
                {"id": "return", "title": "🔁 Continue Order"},
                {"id": "menu", "title": "🍽️ Browse Menu"}
            ])
        else:
            response = response_text
            buttons = response_buttons if response_buttons else self.generate_persistent_buttons(user_id)
        
        return response, buttons
    
    def handle_return_to_previous_state(self, user_id):
        """Handle return to previous state after AI inquiry"""
        state = self.get_user_state(user_id)
        return_state = state.get_return_state()
        
        if return_state:
            state.current_step = return_state
            return self.handle_guided_order_flow(user_id, "return")
        
        # Fallback to main menu
        state.current_step = "main_menu"
        return self.get_personalized_greeting(user_id)
    
    def get_personalized_greeting(self, user_id):
        """Get personalized greeting based on user type"""
        state = self.get_user_state(user_id)
        
        if state.is_new_user:
            response = """👋 Welcome to Taste of Paradise!  
I can help you order food, ask questions, or check something.  
What would you like to do?"""
            
            buttons = self.generate_persistent_buttons(user_id, [
                {"id": "menu", "title": "🍽️ Browse Menu"},
                {"id": "order", "title": "🛍️ Start Order"}
            ], include_menu=False)  # Don't add another menu button since we already have one
        else:
            first_name = state.get_first_name()
            response = f"""👋 Welcome back, {first_name}!  
Ready for another great meal?"""
            
            buttons = self.generate_persistent_buttons(user_id, [
                {"id": "reorder", "title": "🔁 Reorder Last Meal"},
                {"id": "menu", "title": "🍽️ Browse Menu"},
                {"id": "status", "title": "📊 Track Order"}
            ], include_menu=False)  # Don't add another menu button since we already have one
        
        return response, buttons
    
    def handle_reorder_last_meal(self, user_id):
        """Handle reordering the last meal"""
        state = self.get_user_state(user_id)
        
        if not state.last_order:
            return "❌ No previous order found. Let's start fresh!", self.generate_persistent_buttons(user_id, [
                {"id": "menu", "title": "🍽️ Browse Menu"}
            ])
        
        # Clear current cart and add last order items
        state.cart = []
        for item in state.last_order.get('items', []):
            state.add_to_cart(item['item_number'], item['name'], item['price'], item['quantity'], bot=self)
        
        response = f"🔁 Added your last order to cart:\n{state.get_cart_summary()}\n\nReady to checkout?"
        buttons = self.generate_persistent_buttons(user_id, [
            {"id": "checkout", "title": "💳 Checkout"},
            {"id": "menu", "title": "🍽️ Modify Order"}
        ])
        
        return response, buttons
    
    def send_message(self, to_number, message, quick_replies=None):
        """Send a message via Meta WhatsApp Business API with optional quick replies. Splits long messages."""
        try:
            print("DEBUG: META_PHONE_NUMBER_ID at send time:", os.getenv('META_PHONE_NUMBER_ID'))
            print("DEBUG: get_meta_api_url() at send time:", get_meta_api_url())
            headers = {
                'Authorization': f'Bearer {self.meta_access_token}',
                'Content-Type': 'application/json'
            }
            # WhatsApp max text length is 1024 chars
            chunks = [message[i:i+1024] for i in range(0, len(message), 1024)]
            for idx, chunk in enumerate(chunks):
                if idx == 0 and quick_replies:
                    # Ensure chunk is a string (not a list)
                    if isinstance(chunk, list):
                        chunk = '\n'.join(str(line) for line in chunk)
                    
                    # Sanitize button IDs to prevent duplicates
                    sanitized_buttons = self.sanitize_button_ids(quick_replies)
                    
                    payload = {
                        'messaging_product': 'whatsapp',
                        'to': to_number,
                        'type': 'interactive',
                        'interactive': {
                            'type': 'button',
                            'body': {'text': chunk},
                            'action': {
                                'buttons': [
                                    {
                                        "type": "reply",
                                        "reply": {
                                            "id": button.get("payload") or button.get("id"),
                                            "title": button["title"]
                                        }
                                    } for button in sanitized_buttons
                                ]
                            }
                        }
                    }
                    logger.info(f"Sending interactive message with {len(sanitized_buttons)} buttons to {to_number}")
                else:
                    # Subsequent chunks as plain text
                    payload = {
                        'messaging_product': 'whatsapp',
                        'to': to_number,
                        'type': 'text',
                        'text': {'body': chunk}
                    }
                    logger.info(f"Sending text message chunk to {to_number}")
                logger.info(f"Payload: {json.dumps(payload, indent=2)}")
                response = requests.post(get_meta_api_url(), headers=headers, json=payload)
                
                # Check for specific error types
                if response.status_code == 400:
                    error_data = response.json()
                    if 'error' in error_data:
                        error_code = error_data['error'].get('code')
                        error_message = error_data['error'].get('message', '')
                        
                        if error_code == 10:  # Permission error
                            logger.error(f"Meta API Permission Error: {error_message}")
                            logger.info("This might be due to unverified test number. Please verify your phone number in Meta Developer Portal.")
                            return None
                        elif "test number" in error_message.lower():
                            logger.error(f"Test Number Restriction: {error_message}")
                            logger.info("Test numbers have restrictions. Please verify your phone number or use a production number.")
                            return None
                
                response.raise_for_status()
                logger.info(f"Message chunk sent successfully to {to_number}")
            return True
        except requests.exceptions.RequestException as e:
            logger.error(f"Error sending message: {str(e)}")
            if hasattr(e, 'response') and e.response is not None:
                logger.error(f"Response content: {e.response.text}")
            return None
    
    def handle_preset_question(self, question_key):
        """Handle preset quick response questions"""
        if question_key == "menu":
            # Read and format menu from file
            try:
                with open("restaurant_menu.txt", "r", encoding="utf-8") as f:
                    lines = f.readlines()
                formatted_lines = []
                item_num = 1
                for line in lines:
                    line = line.strip()
                    # Section headers
                    if line.startswith('####'):
                        section = line.replace('#', '').replace('*', '').strip()
                        formatted_lines.append(f"\n*{section.upper()}*")
                    # Ignore markdown dividers
                    elif line.startswith('---') or not line:
                        continue
                    # Menu items
                    elif '-' in line and not line.startswith('**'):
                        # Remove markdown bold and extra symbols
                        clean_line = line.replace('**', '').replace('*', '').replace('®', '').replace('  ', ' ')
                        formatted_lines.append(f"{item_num}. {clean_line}")
                        item_num += 1
                    # Hours, notes, etc.
                    elif line.lower().startswith('hours') or line.lower().startswith('happy hour') or line.startswith('Note:'):
                        formatted_lines.append(f"\n_{line}_")
                    # Section titles (###)
                    elif line.startswith('###'):
                        section = line.replace('#', '').replace('*', '').strip()
                        formatted_lines.append(f"\n*{section.upper()}*")
                    else:
                        # Any other line
                        formatted_lines.append(line)
                menu_text = '\n'.join(formatted_lines)
                return menu_text
            except Exception as e:
                logger.error(f"Error reading menu file: {str(e)}")
                return "Sorry, the menu is currently unavailable. Please try again later."
        if question_key in PRESET_QUESTIONS:
            return PRESET_QUESTIONS[question_key]["response"]
        return None
    

    def get_ai_response(self, user_message, user_id):
        """Get AI response with enhanced context and recommendation tracking"""
        try:
            # Check if this is a menu-related query
            menu_keywords = ['menu', 'food', 'dish', 'meal', 'order', 'eat', 'hungry', 'recommend', 'suggestion', 'vegetarian', 'gluten', 'spicy', 'price', 'under', 'above']
            has_menu_keywords = any(keyword in user_message.lower() for keyword in menu_keywords)
            
            logger.info(f"User message: '{user_message}'")
            logger.info(f"Menu keywords check: {has_menu_keywords}")
            if has_menu_keywords:
                logger.info(f"Matched keywords: {[kw for kw in menu_keywords if kw in user_message.lower()]}")
            
            # If it's a menu-related query, use AI with enhanced context
            if has_menu_keywords:
                logger.info("Menu-related query detected, using AI with enhanced context")
                
                # Try smart recommendation first
                smart_recommendation = self.ai_handler.get_smart_recommendation(user_message, user_id)
                logger.info(f"Smart recommendation result: {smart_recommendation[:100]}...")
                
                # Check if smart recommendation contains numbered items (1. Item Name (GHS 100))
                if smart_recommendation and any(f"{i}." in smart_recommendation for i in range(1, 10)):
                    logger.info("Using smart recommendation for menu query")
                    # Extract recommendations and store them
                    recommendations = self.extract_recommendations_from_ai_response(smart_recommendation)
                    if recommendations:
                        state = self.get_user_state(user_id)
                        state.last_ai_recommendations = recommendations
                        state.current_step = "item_selection"
                        logger.info(f"Stored {len(recommendations)} AI recommendations for user {user_id}")
                    return smart_recommendation, self.get_menu_navigation_buttons(user_id)
                
                # Add context about user's current state
                state = self.get_user_state(user_id)
                context = f"User is asking about menu items. Current cart has {len(state.cart)} items. "
                if not state.is_cart_empty():
                    context += f"Cart total: GHS {state.get_cart_total():.2f}. "
                
                # Get AI response with menu context
                ai_response = self.ai_handler.get_response(user_message, user_id, context)
                
                # Check if the response contains numbered recommendations
                if any(f"{i}." in ai_response for i in range(1, 10)):
                    # Extract recommendations and store them
                    recommendations = self.extract_recommendations_from_ai_response(ai_response)
                    if recommendations:
                        state.last_ai_recommendations = recommendations
                        state.current_step = "item_selection"
                        logger.info(f"Stored {len(recommendations)} AI recommendations for user {user_id}")
                
                return ai_response, self.get_menu_navigation_buttons(user_id)
            else:
                # For non-menu queries, use regular AI response
                logger.info("Using regular AI response for non-menu query")
                return self.ai_handler.get_response(user_message, user_id), self.get_main_menu_buttons(user_id)
                
        except Exception as e:
            logger.error(f"Error getting AI response: {e}")
            return "I'm having trouble processing your request right now. Please try again or browse our menu.", self.get_main_menu_buttons(user_id)

    def extract_recommendations_from_ai_response(self, ai_response):
        """Extract recommendations from AI response with enhanced format support"""
        recommendations = []
        
        # Split response into lines
        lines = ai_response.splitlines()
        i = 0
        
        while i < len(lines):
            line = lines[i].strip()
            
            # Try to match the new format: "1. **Item Name** - GHS 100"
            match = re.match(r'^\s*(\d+)\.\s*\*\*(.+?)\*\*\s*-\s*GHS\s*([\d./ ]+)', line)
            if match:
                item_number = int(match.group(1))
                item_name = match.group(2).strip()
                price_str = match.group(3).strip()
                
                # Convert price to float
                try:
                    # Handle price ranges like "100 / 200" by taking the first price
                    if '/' in price_str:
                        price_str = price_str.split('/')[0].strip()
                    price = float(price_str)
                except ValueError:
                    price = 0.0
                
                recommendations.append({
                    'name': item_name,
                    'price': price,
                    'number': item_number
                })
                
                # Skip the description line that follows (if any)
                if i + 1 < len(lines) and lines[i + 1].strip().startswith('   '):
                    i += 1
            
            # Also try the old format: "1. Item Name (GHS 100)"
            else:
                match = re.match(r'^\s*(\d+)\.\s+(.+?)\s+\(GHS\s*([\d./ ]+)\)', line)
                if match:
                    item_number = int(match.group(1))
                    item_name = match.group(2).strip()
                    price_str = match.group(3).strip()
                    
                    # Convert price to float
                    try:
                        if '/' in price_str:
                            price_str = price_str.split('/')[0].strip()
                        price = float(price_str)
                    except ValueError:
                        price = 0.0
                    
                    recommendations.append({
                        'name': item_name,
                        'price': price,
                        'number': item_number
                    })
            
            i += 1
        
        # If no numbered recommendations found, try to extract single recommendations
        if not recommendations:
            # Look for patterns like "I recommend **Item Name** (GHS 100)"
            single_matches = re.findall(r'\*\*(.+?)\*\*\s*\(GHS\s*([\d./ ]+)\)', ai_response)
            for name, price_str in single_matches:
                try:
                    if '/' in price_str:
                        price_str = price_str.split('/')[0].strip()
                    price = float(price_str)
                    recommendations.append({
                        'name': name.strip(),
                        'price': price,
                        'number': len(recommendations) + 1
                    })
                except ValueError:
                    continue
        
        return recommendations

    def get_greeting(self, user_id):
        """Return the initial greeting message."""
        state = self.get_user_state(user_id)
        if state.is_new_user:
            response = """👋 Welcome to Taste of Paradise!  
I can help you order food, ask questions, or check something.  
What would you like to do?"""
            
            buttons = self.generate_persistent_buttons(user_id, [
                {"id": "menu", "title": "🍽️ Browse Menu"},
                {"id": "order", "title": "🛍️ Start Order"}
            ], include_menu=False)  # Don't add another menu button since we already have one
        else:
            first_name = state.get_first_name()
            response = f"""👋 Welcome back, {first_name}!  
Ready for another great meal?"""
            
            buttons = self.generate_persistent_buttons(user_id, [
                {"id": "reorder", "title": "🔁 Reorder Last Meal"},
                {"id": "menu", "title": "🍽️ Browse Menu"},
                {"id": "status", "title": "📊 Track Order"}
            ], include_menu=False)  # Don't add another menu button since we already have one
        
        return response, buttons

    def setup_dine_in(self, user_id, table_number):
        """Setup customer for dine-in orders and immediately place the order."""
        state = self.get_user_state(user_id)
        state.order_type = "dine_in"
        state.table_number = table_number
        state.pickup_name = None
        state.setup_complete = True
        state.last_activity = datetime.now()
        # Immediately place the order
        cart_items = [item['item_number'] for item in state.cart for _ in range(item['quantity'])]
        confirmation = self.process_order(user_id, cart_items)
        state.clear_cart()
        state.current_step = 'main_menu'
        buttons = self.generate_persistent_buttons(user_id, [
            {"id": "menu", "title": "🍽️ New Order"},
            {"id": "cart", "title": "🛒 View Cart"}
        ])
        return confirmation, buttons

    def setup_takeaway(self, user_id, pickup_name):
        """Setup customer for takeaway orders and immediately place the order."""
        state = self.get_user_state(user_id)
        state.order_type = "takeaway"
        state.pickup_name = pickup_name
        state.table_number = None
        state.setup_complete = True
        state.last_activity = datetime.now()
        # Immediately place the order
        cart_items = [item['item_number'] for item in state.cart for _ in range(item['quantity'])]
        confirmation = self.process_order(user_id, cart_items)
        state.clear_cart()
        state.current_step = 'main_menu'
        buttons = self.generate_persistent_buttons(user_id, [
            {"id": "menu", "title": "🍽️ New Order"},
            {"id": "cart", "title": "🛒 View Cart"}
        ])
        return confirmation, buttons

    def can_place_order(self, user_id):
        """Check if customer can place an order"""
        state = self.get_user_state(user_id)
        
        if not state.setup_complete:
            return False, "❌ Please set up your order first!\n\nAre you dining in or taking away?\n\n• Reply 'table X' for dine-in (e.g., 'table 5')\n• Reply 'takeaway' for pickup order"
        
        if state.order_type == "dine_in" and not state.table_number:
            return False, "❌ Please provide your table number for dine-in"
        
        if state.order_type == "takeaway" and not state.pickup_name:
            return False, "❌ Please provide your name for takeaway"
        
        return True, "Ready to order"

    def get_menu_item(self, item_number):
        """Get menu item details by number"""
        try:
            with open("restaurant_menu.txt", "r", encoding="utf-8") as f:
                lines = f.readlines()
            
            for line in lines:
                line = line.strip()
                # Look for numbered menu items
                if re.match(rf'^{item_number}\.', line):
                    # Parse the simple format: "1. Item Name - GHS 100"
                    match = re.match(rf'{item_number}\.\s*(.+?)-\s*GHS\s*([\d./ ]+)', line)
                    if match:
                        item_name = match.group(1).strip()
                        price = match.group(2).strip()
                        return {
                            "number": item_number,
                            "name": item_name,
                            "price": price
                        }
            return None
        except Exception as e:
            logger.error(f"Error reading menu item: {str(e)}")
            return None

    def process_order(self, user_id, item_numbers):
        """Process customer order"""
        state = self.get_user_state(user_id)
        # Validate order setup
        can_order, message = self.can_place_order(user_id)
        if not can_order:
            return message
        # If cart is not empty, use cart items directly
        if state.cart:
            items = []
            total = 0
            for item in state.cart:
                items.append({
                    'item_number': item['item_number'],
                    'name': item['name'],
                    'price': item['price'],
                    'quantity': item['quantity']
                })
                # Convert price string to float (remove GHS and spaces)
                price_str = str(item['price']).replace('GHS', '').replace('Ghc', '').replace(' ', '').strip()
                try:
                    price = float(price_str)
                    total += price * item['quantity']
                except ValueError:
                    price = 0
            # Generate order number
            order_number = str(self.order_counter)
            self.order_counter += 1
            # Create order
            order = {
                "order_number": order_number,
                "user_id": user_id,
                "customer_phone": user_id,  # Add customer phone for notifications
                "customer_name": state.get_first_name(),  # Add customer name
                "order_type": state.order_type,
                "table_number": state.table_number,
                "pickup_name": state.pickup_name,
                "items": items,
                "total": total,
                "status": "ordered",
                "order_time": datetime.now().isoformat(),
                "estimated_time": "15 minutes" if state.order_type == "dine_in" else "20 minutes"
            }
            # Store order
            self.active_orders[order_number] = order
            # Add to customer history
            state.order_history.append(order_number)
            # Format response
            order_type_text = f"Table {state.table_number} (Dine-in)" if state.order_type == "dine_in" else f"Takeaway ({state.pickup_name})"
            response = f"🍽️ Order Confirmed!\n\n"
            response += f"📋 Your Order:\n"
            for item in items:
                response += f"• {item['quantity']}x {item['name']} - GHS {item['price']}\n"
            response += f"\n💰 Total: GHS {total:.2f}\n"
            response += f"📍 {order_type_text}\n"
            response += f"🆔 Order #: {order_number}\n"
            response += f"⏱️ Estimated time: {order['estimated_time']}\n\n"
            response += f"Your order is being prepared! 🍕"
            return response
        # Fallback: legacy/manual flow
        # Parse item numbers
        items = []
        total = 0
        for item_num in item_numbers:
            item = self.get_menu_item(item_num)
            if item:
                items.append(item)
                # Convert price string to float (remove GHS and spaces)
                price_str = item["price"].replace("GHS", "").replace(" ", "").strip()
                try:
                    price = float(price_str)
                    total += price
                except ValueError:
                    price = 0
            else:
                return f"❌ Item {item_num} doesn't exist. Please check the menu."
        if not items:
            return "❌ No valid items found. Please check the menu."
        # Generate order number
        order_number = str(self.order_counter)
        self.order_counter += 1
        # Create order
        order = {
            "order_number": order_number,
            "user_id": user_id,
            "customer_phone": user_id,
            "customer_name": state.get_first_name(),
            "order_type": state.order_type,
            "table_number": state.table_number,
            "pickup_name": state.pickup_name,
            "items": items,
            "total": total,
            "status": "ordered",
            "order_time": datetime.now().isoformat(),
            "estimated_time": "15 minutes" if state.order_type == "dine_in" else "20 minutes"
        }
        # Store order
        self.active_orders[order_number] = order
        # Add to customer history
        state.order_history.append(order_number)
        # Format response
        order_type_text = f"Table {state.table_number} (Dine-in)" if state.order_type == "dine_in" else f"Takeaway ({state.pickup_name})"
        response = f"🍽️ Order Confirmed!\n\n"
        response += f"📋 Your Order:\n"
        for item in items:
            response += f"• Item {item['number']}: {item['name']} - GHS {item['price']}\n"
        response += f"\n💰 Total: GHS {total:.2f}\n"
        response += f"📍 {order_type_text}\n"
        response += f"🆔 Order #: {order_number}\n"
        response += f"⏱️ Estimated time: {order['estimated_time']}\n\n"
        response += f"Your order is being prepared! 🍕"
        return response

    def get_order_status(self, user_id):
        """Get status of customer's active orders"""
        state = self.get_user_state(user_id)
        
        if not state.order_history:
            return "❌ You don't have any orders yet."
        
        # Get most recent order
        latest_order_num = state.order_history[-1]
        if latest_order_num not in self.active_orders:
            return "❌ Order not found or already completed."
        
        order = self.active_orders[latest_order_num]
        order_type_text = f"Table {order['table_number']} (Dine-in)" if order["order_type"] == "dine_in" else f"Takeaway ({order['pickup_name']})"
        
        # Count total items (sum of quantities)
        total_items = sum(item.get('quantity', 1) for item in order['items'])
        
        response = f"🍽️ Order #{order['order_number']} Status:\n\n"
        response += f"📍 Type: {order_type_text}\n"
        response += f"📋 Items: {total_items} total items\n"
        response += f"💰 Total: GHS {order['total']:.2f}\n"
        response += f"📊 Status: {order['status'].title()}\n"
        response += f"⏱️ Estimated ready: {order['estimated_time']}"
        
        return response

    # Advanced Guided Order Flow Methods
    
    def handle_guided_order_flow(self, user_id, message_text):
        """Main handler for guided order flow based on user's current step"""
        state = self.get_user_state(user_id)
        normalized = message_text.lower().strip()
        state.last_activity = datetime.now()
        recommendation_keywords = ['recommend', 'suggestion', 'what should i', 'what do you suggest', "what's good", "what's popular", 'best', 'favorite']
        if any(keyword in normalized for keyword in recommendation_keywords):
            logger.info(f"Recommendation request detected: {normalized}")
        # PATCH: If in category selection, do NOT check for global item numbers, only handle category selection
        if getattr(state, 'current_step', None) == 'category_selection':
            return self.handle_category_selection(user_id, message_text)
        # PATCH: If in subcategory selection, allow subcategory name or number
        if getattr(state, 'current_step', None) == 'subcategory_selection':
            return self.handle_subcategory_selection(user_id, message_text)
        # PATCH: If in item browsing, allow item number
        if getattr(state, 'current_step', None) == 'item_browsing':
            return self.handle_item_browsing(user_id, message_text)
        # PATCH: If in selecting_item, handle quantity selection
        if getattr(state, 'current_step', None) == 'selecting_item':
            # Accept both 'qty_2' and '2' as quantity
            qty = None
            if message_text.strip().startswith('qty_'):
                try:
                    qty = int(message_text.strip().replace('qty_', ''))
                except Exception:
                    pass
            else:
                try:
                    qty = int(message_text.strip())
                except Exception:
                    pass
            if qty is not None and qty > 0:
                selected = getattr(state, 'selected_item', None)
                if selected:
                    # Add to cart
                    result = state.add_to_cart(selected['number'], selected['name'], selected['price'], qty, bot=self)
                    state.current_step = 'main_menu'
                    state.selected_item = None
                    response = f"{result}\n\nWhat would you like to do next?"
                    buttons = self.generate_persistent_buttons(user_id, [
                        {"id": "menu", "title": "🍽️ Add More Items"},
                        {"id": "cart", "title": "🛒 View Cart"},
                        {"id": "checkout", "title": "💳 Checkout"}
                    ])
                    return response, buttons
                else:
                    return "❌ No item selected. Please try again.", self.get_main_menu_buttons(user_id)
            else:
                return "❌ Please enter a valid quantity (e.g., 1, 2, 3).", [
                    {"id": "qty_1", "title": "1"},
                    {"id": "qty_2", "title": "2"},
                    {"id": "qty_3", "title": "3"},
                    {"id": "back_categories", "title": "⬅️ Back"}
                ]
        # Only check for global item number selection if not in a navigation step
        try:
            item_number = int(message_text.strip())
            item = self.find_menu_item_by_number(item_number)
            if item:
                return self.select_item(user_id, item_number)
        except ValueError:
            pass
        # Always check for global commands regardless of state
        if normalized in ['menu', 'view menu', 'see menu']:
            # Directly show categories instead of asking for a choice
            return self.show_main_categories(user_id)
        if normalized in ['cart', 'my cart', 'view cart']:
            return self.show_cart(user_id)
        if normalized in ['checkout']:
            state = self.get_user_state(user_id)
            if state.is_cart_empty():
                return "🛒 Your cart is empty! Please add items before checking out.", self.generate_persistent_buttons(user_id, [
                    {"id": "menu", "title": "🍽️ Browse Menu"}
                ])
            # If already set up, place the order immediately
            can_order, _ = self.can_place_order(user_id)
            if can_order:
                cart_items = [item['item_number'] for item in state.cart for _ in range(item['quantity'])]
                confirmation = self.process_order(user_id, cart_items)
                state.clear_cart()
                state.current_step = 'main_menu'
                buttons = self.generate_persistent_buttons(user_id, [
                    {"id": "menu", "title": "🍽️ New Order"},
                    {"id": "cart", "title": "🛒 View Cart"}
                ])
                return confirmation, buttons
            else:
                return self.start_checkout(user_id)
        if normalized in ['help', 'support']:
            return self.get_help_message(user_id)
        if normalized in ['back', 'main menu', 'home']:
            return self.get_greeting(user_id)
        # PATCH: If in checkout step, handle dine-in/takeaway/table
        if getattr(state, 'current_step', None) == 'checkout':
            if normalized in ['dine_in', 'dine in', 'dine-in'] or normalized.startswith('table '):
                # Dine-in: extract table number if present
                table_number = None
                if normalized.startswith('table '):
                    try:
                        table_number = int(normalized.split('table ')[1].strip())
                    except Exception:
                        pass
                if not table_number:
                    # Ask for table number if not provided
                    return "Please reply with your table number (e.g., 'table 4').", [
                        {"id": "back", "title": "⬅️ Back"}
                    ]
                confirm = self.setup_dine_in(user_id, table_number)
                state.current_step = 'main_menu'
                buttons = self.generate_persistent_buttons(user_id, [
                    {"id": "menu", "title": "🍽️ Add More Items"},
                    {"id": "cart", "title": "🛒 View Cart"},
                    {"id": "checkout", "title": "💳 Checkout"}
                ])
                return confirm, buttons
            elif normalized == 'takeaway':
                # Ask for pickup name
                state.current_step = 'awaiting_pickup_name'
                return "Please reply with your name for pickup:", [
                    {"id": "back", "title": "⬅️ Back"}
                ]
            else:
                return "❌ Please reply 'table X' for dine-in or 'takeaway' for pickup order.", [
                    {"id": "dine_in", "title": "🍽️ Dine In"},
                    {"id": "takeaway", "title": "🥡 Takeaway"},
                    {"id": "back", "title": "⬅️ Back"}
                ]
        # PATCH: If awaiting pickup name
        if getattr(state, 'current_step', None) == 'awaiting_pickup_name':
            pickup_name = message_text.strip()
            if not pickup_name:
                return "Please enter your name for pickup:", [
                    {"id": "back", "title": "⬅️ Back"}
                ]
            confirm = self.setup_takeaway(user_id, pickup_name)
            state.current_step = 'main_menu'
            buttons = self.generate_persistent_buttons(user_id, [
                {"id": "menu", "title": "🍽️ Add More Items"},
                {"id": "cart", "title": "🛒 View Cart"},
                {"id": "checkout", "title": "💳 Checkout"}
            ])
            return confirm, buttons
        # PATCH: If in ready_to_place_order step, handle place order
        if getattr(state, 'current_step', None) == 'ready_to_place_order':
            if normalized in ['place order', 'place_order', 'confirm', 'confirm order', '✅ place order']:
                # Process the order
                cart_items = [item['item_number'] for item in state.cart for _ in range(item['quantity'])]
                confirmation = self.process_order(user_id, cart_items)
                state.clear_cart()
                state.current_step = 'main_menu'
                buttons = self.generate_persistent_buttons(user_id, [
                    {"id": "menu", "title": "🍽️ New Order"},
                    {"id": "cart", "title": "🛒 View Cart"}
                ])
                return confirmation, buttons
            else:
                # Remind user to place order
                summary = state.get_cart_summary()
                buttons = [
                    {"id": "place_order", "title": "✅ Place Order"},
                    {"id": "cart", "title": "🛒 View Cart"},
                    {"id": "menu", "title": "🍽️ Add More Items"}
                ]
                return f"Your order is ready to be placed!\n\n{summary}\n\nPress 'Place Order' to confirm.", buttons
        if normalized in ['full menu', 'full_menu', 'show full menu', 'all menu', 'see all menu']:
            try:
                with open('restaurant_menu.txt', 'r', encoding='utf-8') as f:
                    menu_text = f.read()
                # Optionally, add basic formatting
                menu_text = f"🍽️ *Full Menu* 🍽️\n\n" + menu_text
                return menu_text, self.generate_persistent_buttons(user_id, [
                    {"id": "menu", "title": "🍽️ Main Menu"},
                    {"id": "cart", "title": "🛒 View Cart"}
                ])
            except Exception as e:
                return f"❌ Could not load the full menu: {e}", self.generate_persistent_buttons(user_id)
        # ... rest of the method remains unchanged ...

    def sanitize_button_ids(self, buttons):
        """Ensure all button IDs and titles are unique to prevent WhatsApp API errors"""
        if not buttons:
            return buttons
        
        seen_ids = set()
        seen_titles = set()
        sanitized_buttons = []
        
        for button in buttons:
            original_id = button.get('id', '')
            original_title = button.get('title', '')
            
            # Handle duplicate IDs
            if original_id in seen_ids:
                counter = 1
                new_id = f"{original_id}_{counter}"
                while new_id in seen_ids:
                    counter += 1
                    new_id = f"{original_id}_{counter}"
                button['id'] = new_id
            
            # Handle duplicate titles
            if original_title in seen_titles:
                # Try to make title unique by adding a suffix
                if "View Cart" in original_title:
                    button['title'] = "🛒 Cart"
                elif "Browse Menu" in original_title:
                    button['title'] = "🍽️ Menu"
                elif "Main Menu" in original_title:
                    button['title'] = "🏠 Home"
                elif "Continue Order" in original_title:
                    button['title'] = "🔁 Continue"
                elif "Add More" in original_title:
                    button['title'] = "➕ More"
                else:
                    # Generic fallback - add number suffix
                    counter = 1
                    new_title = f"{original_title} {counter}"
                    while new_title in seen_titles:
                        counter += 1
                        new_title = f"{original_title} {counter}"
                    button['title'] = new_title
            
            seen_ids.add(button['id'])
            seen_titles.add(button['title'])
            sanitized_buttons.append(button)
        
        return sanitized_buttons

    def handle_ai_recommendation_selection(self, user_id, message):
        """Handle when user selects an item from AI recommendations"""
        state = self.get_user_state(user_id)
        
        # Extract item number from message (e.g., "1", "2", "3")
        try:
            item_number = int(message.strip())
        except ValueError:
            return None
        
        # Get the last AI recommendation context
        if not hasattr(state, 'last_ai_recommendations') or not state.last_ai_recommendations:
            return None
        
        # Find the selected item by number
        selected_item = None
        for rec in state.last_ai_recommendations:
            if rec.get('number') == item_number:
                selected_item = rec
                break
        
        # If not found by number, try by index (fallback for old format)
        if not selected_item and 1 <= item_number <= len(state.last_ai_recommendations):
            selected_item = state.last_ai_recommendations[item_number - 1]
        
        if not selected_item:
            return None
        
        # Add item to cart
        state.add_to_cart(selected_item['name'], selected_item['price'], 1, bot=self)
        
        # Generate response with immediate ordering options
        response = f"✅ Added **{selected_item['name']}** (GHS {selected_item['price']:.2f}) to your cart!\n\n"
        response += "What would you like to do next?"
        
        buttons = [
            {"id": "checkout", "title": "🛒 Checkout Now"},
            {"id": "menu", "title": "🍽️ Add More Items"},
            {"id": "cart", "title": "📋 View Cart"}
        ]
        
        # Reset the recommendation context
        state.last_ai_recommendations = []
        state.current_step = "main_menu"
        
        return response, buttons

    def get_menu_pages(self):
        """Read and parse the menu structure into categories and items."""
        try:
            with open("restaurant_menu.txt", "r", encoding="utf-8") as f:
                lines = [line.strip() for line in f.readlines() if line.strip()]
            
            # Parse menu into hierarchical structure
            menu_structure = {}
            current_main_category = None
            current_subcategory = None
            current_items = []
            
            for line in lines:
                # Check for main category headers (all caps, contains 'MENU')
                if line.isupper() and 'MENU' in line:
                    # Save previous category if exists
                    if current_main_category and current_items:
                        if current_main_category not in menu_structure:
                            menu_structure[current_main_category] = {}
                        if current_subcategory:
                            menu_structure[current_main_category][current_subcategory] = current_items
                        else:
                            menu_structure[current_main_category]["items"] = current_items
                        current_items = []
                    
                    current_main_category = line.strip()
                    current_subcategory = None
                    
                # Check for subcategory headers (title case, not main categories, not numbered items)
                # Only for MAIN MENU and DRINKS MENU, not BREAKFAST MENU
                elif (line.istitle() and 
                      not line.startswith('(') and 
                      not line.startswith('Available') and
                      not line.isupper() and
                      not re.match(r'^\d+\.', line) and
                      current_main_category and
                      'MENU' not in line and
                      current_main_category != "BREAKFAST MENU"):  # Don't create subcategories for BREAKFAST MENU
                    # Save previous subcategory items
                    if current_subcategory and current_items:
                        if current_main_category not in menu_structure:
                            menu_structure[current_main_category] = {}
                        menu_structure[current_main_category][current_subcategory] = current_items
                        current_items = []
                    current_subcategory = line.strip()
                        
                # Menu item line - parse the format "1. Item Name - Ghc Price"
                elif re.match(r'^\d+\.\s*.+-\s*Ghc\s*\d+', line):
                    # Extract item number, name, and price
                    match = re.match(r'^(\d+)\.\s*(.+?)-\s*Ghc\s*([\d,]+)', line)
                    if match:
                        item_number = match.group(1).strip()
                        item_name = match.group(2).strip()
                        price = f"Ghc {match.group(3)}"
                        current_items.append((item_number, item_name, price))
                        
                # Handle special cases like "Ask server for available options"
                elif line.startswith('Ask server') or line.startswith('Price varies'):
                    if current_items:  # Add to current items if we have a category
                        current_items.append(("", line.strip(), "Price varies"))
            
            # Add the last category
            if current_main_category and current_items:
                if current_main_category not in menu_structure:
                    menu_structure[current_main_category] = {}
                if current_subcategory:
                    menu_structure[current_main_category][current_subcategory] = current_items
                else:
                    menu_structure[current_main_category]["items"] = current_items
            
            return menu_structure
            
        except Exception as e:
            logger.error(f"Error reading menu file for hierarchical structure: {str(e)}")
            return {}

    def get_main_categories(self):
        """Get the main menu categories for navigation"""
        menu_structure = self.get_menu_pages()
        categories = []
        
        for main_category in menu_structure.keys():
            # Count total items in this category
            total_items = 0
            for subcategory, items in menu_structure[main_category].items():
                total_items += len(items)
            
            categories.append({
                'name': main_category,
                'item_count': total_items,
                'subcategories': list(menu_structure[main_category].keys())
            })
        
        return categories

    def get_category_items(self, main_category, subcategory=None):
        """Get items from a specific category"""
        menu_structure = self.get_menu_pages()
        
        if main_category not in menu_structure:
            logger.warning(f"Category {main_category} not found in menu structure")
            return []
        
        if subcategory:
            items = menu_structure[main_category].get(subcategory, [])
            logger.info(f"Found {len(items)} items in {main_category} > {subcategory}")
            return items
        else:
            # Return all items from main category
            all_items = []
            for subcat, items in menu_structure[main_category].items():
                all_items.extend(items)
            logger.info(f"Found {len(all_items)} total items in {main_category}")
            return all_items

    def get_subcategories(self, main_category):
        """Get subcategories for a main category"""
        menu_structure = self.get_menu_pages()
        
        if main_category not in menu_structure:
            return []
        
        return list(menu_structure[main_category].keys())

    def show_main_categories(self, user_id):
        """Display main menu categories for user selection"""
        categories = self.get_main_categories()
        
        message = "🍽️ *Choose a Menu Category:*\n\n"
        
        for i, category in enumerate(categories, 1):
            emoji = self.get_category_emoji(category['name'])
            message += f"{i}. {emoji} {category['name']} ({category['item_count']} items)\n"
        
        message += "\nType the number to browse that category, or use the buttons below!"
        
        # Create buttons for quick access
        buttons = [
            {"id": "search", "title": "🔍 Search"},
            {"id": "popular", "title": "⭐ Popular"},
            {"id": "help", "title": "❓ Help"}
        ]
        
        return message, buttons

    def get_category_emoji(self, category_name):
        """Get appropriate emoji for each category"""
        emoji_map = {
            "BREAKFAST MENU": "🌅",
            "MAIN MENU": "🍽️",
            "DRINKS MENU": "🍹",
            "Light Bites": "🥨",
            "Salads": "🥗",
            "Burgers": "🍔",
            "Main Meals": "🍖",
            "Pasta": "🍝",
            "Sides": "🥔",
            "Desserts": "🍰",
            "Hot Beverages": "☕",
            "Fresh Juices": "🍊",
            "Juices": "🥤",
            "Soft Drinks & Coolers": "🥤",
            "Smoothies": "🥤",
            "Beers & Ciders": "🍺",
            "Cocktails": "🍸",
            "Frozen Cocktails": "🧊",
            "Mocktails & Ice Teas": "🍹",
            "Liquors": "🥃",
            "Champagne & Sparkling Wine": "🍾",
            "Wines": "🍷"
        }
        return emoji_map.get(category_name, "🍽️")

    def show_category_items(self, user_id, category_index):
        """Show items from a specific category with pagination"""
        categories = self.get_main_categories()
        
        if category_index < 1 or category_index > len(categories):
            return "❌ Invalid category selection. Please try again.", self.get_main_menu_buttons(user_id)
        
        selected_category = categories[category_index - 1]
        category_name = selected_category['name']
        
        logger.info(f"Showing items for category: {category_name}")
        
        # Check if category has subcategories
        subcategories = self.get_subcategories(category_name)
        logger.info(f"Subcategories for {category_name}: {subcategories}")
        
        # Filter out the "items" subcategory if it exists and there are other subcategories
        if len(subcategories) > 1 and "items" in subcategories:
            subcategories = [s for s in subcategories if s != "items"]
        
        if len(subcategories) > 1:
            # Show subcategories
            logger.info(f"Showing subcategories for {category_name}")
            return self.show_subcategories(user_id, category_name)
        else:
            # Show all items from category directly
            logger.info(f"Showing all items directly for {category_name}")
            return self.show_category_items_page(user_id, category_name, 1)

    def show_subcategories(self, user_id, main_category):
        """Show subcategories for a main category (patched to only show true subcategories)"""
        state = self.get_user_state(user_id)
        subcategories = self.get_subcategories(main_category)
        # Only show true subcategories (not menu items)
        import re
        def is_true_subcategory(subcat):
            # Exclude subcategories that look like menu items (start with number and dot, or contain 'Ghc')
            if re.match(r'^\d+\.', subcat):
                return False
            if 'Ghc' in subcat:
                return False
            return True
        filtered_subcategories = [s for s in subcategories if is_true_subcategory(s)]
        message = f"🍽️ *{main_category}*\n\nChoose a subcategory:\n\n"
        for i, subcategory in enumerate(filtered_subcategories, 1):
            emoji = self.get_category_emoji(subcategory)
            items = self.get_category_items(main_category, subcategory)
            message += f"{i}. {emoji} {subcategory} ({len(items)} items)\n"
        message += "\nType the number to browse that subcategory!"
        # Set the current step and main category
        state.current_step = "subcategory_selection"
        state.current_main_category = main_category
        buttons = [
            {"id": "back_categories", "title": "⬅️ Back"},
            {"id": "search", "title": "🔍 Search"},
            {"id": "help", "title": "❓ Help"}
        ]
        return message, buttons

    def show_category_items_page(self, user_id, category_name, page_num=1, subcategory=None):
        """Show items from a category with pagination"""
        state = self.get_user_state(user_id)
        items = self.get_category_items(category_name, subcategory)
        if not items:
            return f"❌ No items found in {category_name}.", self.get_main_menu_buttons(user_id)
        # Set the current step and category info
        state.current_step = "item_browsing"
        state.current_main_category = category_name
        if subcategory:
            state.current_subcategory = subcategory
        # Pagination
        items_per_page = 6
        total_pages = (len(items) + items_per_page - 1) // items_per_page
        start_idx = (page_num - 1) * items_per_page
        end_idx = start_idx + items_per_page
        page_items = items[start_idx:end_idx]
        # Build message
        if subcategory:
            message = f"🍽️ *{category_name} - {subcategory}*\n\n"
        else:
            message = f"🍽️ *{category_name}*\n\n"
        for i, item in enumerate(page_items, start_idx + 1):
            # Support both (item_number, item_name, price) and (item_name, price)
            if len(item) == 3:
                item_number, item_name, price = item
                message += f"{item_number}. {item_name} - {price}\n"
            elif len(item) == 2:
                item_name, price = item
                message += f"{i}. {item_name} - {price}\n"
            else:
                item_name, price = str(item), ''
                message += f"{i}. {item_name} - {price}\n"
        # Add pagination info
        if total_pages > 1:
            message += f"\n📄 Page {page_num} of {total_pages}"
        # Create navigation buttons
        buttons = []
        if page_num > 1:
            buttons.append({"id": f"prev_page_{category_name}_{page_num-1}", "title": "⬅️ Previous"})
        if page_num < total_pages:
            buttons.append({"id": f"next_page_{category_name}_{page_num+1}", "title": "Next ➡️"})
        buttons.append({"id": "back_categories", "title": "⬅️ Back"})
        return message, buttons

    # Order Status Management
    def update_order_status(self, order_number: str, new_status: str, estimated_minutes: int = None):
        """Update order status and send notifications to customer"""
        try:
            order = self.active_orders.get(str(order_number))
            if order:
                order['status'] = new_status
                order['last_updated'] = datetime.now().isoformat()
                if estimated_minutes:
                    order['estimated_completion_minutes'] = estimated_minutes
                    order['estimated_completion_time'] = (datetime.now() + timedelta(minutes=estimated_minutes)).isoformat()
                self.send_order_status_notification(str(order_number), new_status, estimated_minutes)
                logger.info(f"Order {order_number} status updated to: {new_status}")
                # Move to completed_orders if delivered or completed
                if new_status in ['delivered', 'completed']:
                    self.completed_orders[str(order_number)] = order
                    self.active_orders.pop(str(order_number), None)
            else:
                logger.warning(f"Order {order_number} not found for status update")
        except Exception as e:
            logger.error(f"Error updating order status: {str(e)}")

    def send_order_status_notification(self, order_number: str, status: str, estimated_minutes: int = None):
        """Send marketing-style status notifications to customers"""
        try:
            order = self.active_orders.get(str(order_number))
            if not order:
                logger.warning(f"Could not find order {order_number} for notification")
                return
            
            # Try to get customer phone from different possible fields
            customer_phone = order.get('customer_phone') or order.get('user_id')
            if not customer_phone:
                logger.warning(f"Could not find customer phone for order {order_number}")
                return
            
            notification = self.generate_status_notification(order, status, estimated_minutes)
            if notification:
                self.send_message(customer_phone, notification)
                logger.info(f"Status notification sent to {customer_phone} for order {order_number}: {status}")
            else:
                logger.warning(f"Failed to generate notification for order {order_number}")
                
        except Exception as e:
            logger.error(f"Error sending status notification: {str(e)}")

    def generate_status_notification(self, order: dict, status: str, estimated_minutes: int = None) -> str:
        """Generate marketing-style status notifications"""
        try:
            order_number = order.get('order_number', '')
            items_text = self.format_order_items_for_notification(order.get('items', []))
            total_amount = order.get('total', 0)
            
            # Robustly convert total_amount to float for formatting
            if isinstance(total_amount, str):
                try:
                    cleaned_total = ''.join(c for c in total_amount if c.isdigit() or c == '.')
                    total_amount = float(cleaned_total) if cleaned_total else 0.0
                except (ValueError, TypeError):
                    total_amount = 0.0
            elif not isinstance(total_amount, (int, float)):
                total_amount = 0.0
            total_amount = float(total_amount)

            # Always show estimated time, default to 15 if not provided
            est_time = estimated_minutes if estimated_minutes is not None else 15
            est_time_str = f"*{est_time} minutes*"

            # Engaging, bolded status
            status_bold = f"*{status.replace('_', ' ').capitalize()}*"

            notifications = {
                'preparing': f"""🔥 *Kitchen Magic in Progress!* 🔥\n\nYour order #{order_number} is now being prepared with love! 👨‍🍳\n\n🍽️ *Your Order:*\n{items_text}\n\n\ud83d\udcca *Status:* {status_bold}\n⏰ *Estimated Time:* {est_time_str}\n💰 *Total:* GHS {total_amount:.2f}\n\nOur chefs are crafting your meal with the finest ingredients! Stay tuned for more updates! 🎉""",

                'almost_ready': f"""🚀 *Almost There! Your Food is Almost Ready!* 🚀\n\n🎯 Order #{order_number} will be ready soon!\n\n🍽️ *Your Delicious Order:*\n{items_text}\n\n\ud83d\udcca *Status:* {status_bold}\n⏰ *Estimated Time:* {est_time_str}\n💰 *Total:* GHS {total_amount:.2f}\n\nGet ready to enjoy! Your taste buds are in for a treat! 😋✨""",

                'ready': f"""🎉 *Your Order is Ready!* 🎉\n\n✅ Order #{order_number} is now ready for pickup/delivery!\n\n🍽️ *Your Perfect Meal:*\n{items_text}\n\n\ud83d\udcca *Status:* {status_bold}\n⏰ *Estimated Time:* {est_time_str}\n💰 *Total:* GHS {total_amount:.2f}\n\nThank you for choosing Taste of Paradise! Enjoy your meal! 🍴✨""",

                'delayed': f"""⏰ *Quick Update on Your Order* ⏰\n\nOrder #{order_number} is taking a bit longer than expected due to high demand.\n\n🍽️ *Your Order:*\n{items_text}\n\n\ud83d\udcca *Status:* {status_bold}\n⏰ *Estimated Time:* {est_time_str}\n💰 *Total:* GHS {total_amount:.2f}\n\nWhile you wait, why not try our refreshing drinks? 🍹\n\n*Special Offer:* 20% off on all beverages while you wait! Just ask for the 'Waiting Special'! 🎁""",

                'long_wait': f"""🍷 *Enhance Your Wait Experience!* 🍷\n\nYour order #{order_number} is being prepared with extra care!\n\n\ud83d\udcca *Status:* {status_bold}\n⏰ *Estimated Time:* {est_time_str}\n\n*While you wait, indulge in:*\n🍷 Premium Wines (GHS 45-120)\n🍹 Signature Cocktails (GHS 35-65)\n🥤 Fresh Juices & Smoothies (GHS 25-40)\n☕ Premium Coffee & Tea (GHS 20-35)\n\n*Special Waiting Discount:* 25% off all beverages! 🎁\n\nReply with 'DRINKS' to see our beverage menu! 🥂""",

                'picked_up': f"""📦 *Order Picked Up!* 📦\n\nYour order #{order_number} has been collected and is on its way to the kitchen!\n\n🍽️ *Your Order:*\n{items_text}\n\n\ud83d\udcca *Status:* {status_bold}\n⏰ *Estimated Time:* {est_time_str}\n💰 *Total:* GHS {total_amount:.2f}\n\nOur chefs are excited to prepare your meal! 👨‍🍳✨""",

                'cooking': f"""👨‍🍳 *Cooking in Progress!* 👨‍🍳\n\nYour order #{order_number} is sizzling in our kitchen!\n\n🍽️ *Your Order:*\n{items_text}\n\n\ud83d\udcca *Status:* {status_bold}\n⏰ *Estimated Time:* {est_time_str}\n💰 *Total:* GHS {total_amount:.2f}\n\nThe aroma is building up! Your meal is being crafted with passion! 🔥✨""",

                'plating': f"""🎨 *Final Touches!* 🎨\n\nYour order #{order_number} is being beautifully plated!\n\n🍽️ *Your Order:*\n{items_text}\n\n\ud83d\udcca *Status:* {status_bold}\n⏰ *Estimated Time:* {est_time_str}\n💰 *Total:* GHS {total_amount:.2f}\n\nOur chefs are adding the final artistic touches to make your meal perfect! 🎨✨""",

                'delivered': f"""🎉 *Your Order Has Been Delivered!* 🎉\n\n✅ Order #{order_number} has been successfully delivered to your table!\n\n🍽️ *Your Delicious Meal:*\n{items_text}\n\n\ud83d\udcca *Status:* {status_bold}\n⏰ *Estimated Time:* {est_time_str}\n💰 *Total:* GHS {total_amount:.2f}\n\nThank you for choosing Taste of Paradise! Enjoy your meal and have a wonderful dining experience! 🍴✨\n\nWe hope to see you again soon! Bon Appetit👋💫"""
            }
            
            return notifications.get(status, f"Order #{order_number} status: {status_bold}\n⏰ *Estimated Time:* {est_time_str}")
            
        except Exception as e:
            logger.error(f"Error generating status notification: {str(e)}")
            return f"Order #{order.get('order_number', '')} status updated to: {status}"

    def format_order_items_for_notification(self, items: list) -> str:
        """Format order items for notification display"""
        if not items:
            return "No items"
        
        formatted_items = []
        for item in items:
            name = item.get('name', 'Unknown Item')
            quantity = item.get('quantity', 1)
            price = item.get('price', 0)
            
            # Convert price to float if it's a string
            if isinstance(price, str):
                try:
                    # Remove any currency symbols and convert to float
                    cleaned_price = ''.join(c for c in price if c.isdigit() or c == '.')
                    price = float(cleaned_price) if cleaned_price else 0.0
                except (ValueError, TypeError):
                    price = 0.0
            elif not isinstance(price, (int, float)):
                price = 0.0
            
            price = float(price)
            
            if quantity > 1:
                formatted_items.append(f"• {quantity}x {name} (GHS {price:.2f} each)")
            else:
                formatted_items.append(f"• {name} (GHS {price:.2f})")
        
        return "\n".join(formatted_items)

    def check_and_send_waiting_notifications(self):
        """Check for orders that have been waiting too long and send beverage suggestions"""
        try:
            current_time = datetime.now()
            
            for order_number, order in self.active_orders.items():
                # Ensure order is a dictionary
                if not isinstance(order, dict):
                    logger.warning(f"Order {order_number} is not a dictionary: {type(order)}")
                    continue
                    
                order_time = order.get('order_time')
                status = order.get('status', 'pending')
                customer_phone = order.get('customer_phone') or order.get('user_id')
                estimated_minutes = order.get('estimated_completion_minutes')
                
                if not order_time or not customer_phone:
                    continue
                
                # Parse order time
                try:
                    order_datetime = datetime.fromisoformat(order_time)
                    wait_minutes = (current_time - order_datetime).total_seconds() / 60
                    
                    # Check if preparing/cooking status has estimated time > 30 minutes
                    if status in ['preparing', 'cooking'] and estimated_minutes and estimated_minutes > 30:
                        if 'long_prep' not in order.get('notifications_sent', set()):
                            # Send beverage suggestion for long preparation time
                            beverage_message = f"""🍷 *While Your Food is Being Prepared!* 🍷

Your order #{order_number} is being crafted with extra care and will take about {estimated_minutes} minutes.

*Enhance your wait with our premium beverages:*
🍷 Premium Wines (GHS 45-120)
🍹 Signature Cocktails (GHS 35-65)  
🥤 Fresh Juices & Smoothies (GHS 25-40)
☕ Premium Coffee & Tea (GHS 20-35)

*Special Waiting Discount: 25% off all beverages!* 🎁

Reply with 'DRINKS' to see our full beverage menu! 🥂"""

                            self.send_message(customer_phone, beverage_message)
                            
                            # Mark notification as sent
                            if 'notifications_sent' not in order:
                                order['notifications_sent'] = set()
                            order['notifications_sent'].add('long_prep')
                    
                    # Send long wait notification after 30 minutes
                    elif wait_minutes >= 30 and 'long_wait' not in order.get('notifications_sent', set()):
                        self.send_order_status_notification(str(order_number), 'long_wait', int(wait_minutes))
                        
                        # Mark notification as sent
                        if 'notifications_sent' not in order:
                            order['notifications_sent'] = set()
                        order['notifications_sent'].add('long_wait')
                        
                    # Send delayed notification after 20 minutes
                    elif wait_minutes >= 20 and 'delayed' not in order.get('notifications_sent', set()):
                        self.send_order_status_notification(str(order_number), 'delayed', int(wait_minutes))
                        
                        if 'notifications_sent' not in order:
                            order['notifications_sent'] = set()
                        order['notifications_sent'].add('delayed')
                        
                except Exception as e:
                    logger.error(f"Error processing order time for {order_number}: {str(e)}")
                    
        except Exception as e:
            logger.error(f"Error checking waiting notifications: {str(e)}")

    def handle_special_commands(self, message: str, user_id: str) -> Optional[str]:
        """Handle special commands and return response if handled"""
        message_lower = message.lower().strip()
        
        # Handle drinks menu request
        if message_lower in ['drinks', 'beverages', 'wine', 'cocktails', 'juice']:
            return self.get_beverage_menu()
        
        # Handle preset questions
        for question, answer in PRESET_QUESTIONS.items():
            if message_lower in question.lower() or question.lower() in message_lower:
                return answer
        
        return None

    def get_beverage_menu(self) -> str:
        """Get the beverage menu with marketing-style descriptions"""
        return """🍷 *Beverage Menu - Taste of Paradise* 🍷

*Premium Wines* 🍇
• Chardonnay (GHS 85) - Crisp & refreshing
• Merlot (GHS 95) - Smooth & elegant  
• Cabernet Sauvignon (GHS 120) - Rich & full-bodied
• Rosé (GHS 75) - Light & fruity

*Signature Cocktails* 🍹
• Paradise Sunset (GHS 45) - Rum, pineapple, coconut
• Tropical Breeze (GHS 50) - Vodka, mango, lime
• Berry Bliss (GHS 55) - Gin, mixed berries, mint
• Golden Hour (GHS 65) - Whiskey, honey, lemon

*Fresh Juices & Smoothies* 🥤
• Mango Tango (GHS 25) - Fresh mango & orange
• Berry Blast (GHS 30) - Mixed berries & yogurt
• Green Goddess (GHS 35) - Spinach, apple, ginger
• Tropical Paradise (GHS 40) - Pineapple, coconut, banana

*Premium Coffee & Tea* ☕
• Espresso (GHS 20) - Rich & bold
• Cappuccino (GHS 25) - Smooth & creamy
• Green Tea (GHS 22) - Fresh & calming
• Herbal Infusion (GHS 28) - Chamomile & honey

*Special Waiting Discount: 25% off all beverages!* 🎁

Reply with the item name to order, or ask for recommendations! 🥂"""

    def handle_category_selection(self, user_id, command):
        """Handle main category selection (patched to accept category names)"""
        state = self.get_user_state(user_id)
        categories = self.get_main_categories()
        category_names = [c['name'].lower() for c in categories]
        # Accept by number
        if command == "search":
            state.current_step = "search"
            return "🔍 *Search Menu*\n\nType what you're looking for:\n• Item name: 'salmon', 'burger'\n• Price range: 'under 200', 'cheap'\n• Dietary: 'vegetarian', 'gluten-free'\n• Taste: 'spicy', 'sweet'", [
                {"id": "back_categories", "title": "⬅️ Back"},
                {"id": "popular", "title": "⭐ Popular"},
                {"id": "help", "title": "❓ Help"}
            ]
        elif command == "popular":
            return self.get_popular_recommendations(user_id)
        elif command == "help":
            return self.get_help_message(), self.get_help_buttons(user_id)
        elif command == "back" or command == "back_categories":
            state.current_step = "main_menu"
            return self.get_greeting(user_id)
        elif command.isdigit():
            category_index = int(command)
            return self.show_category_items(user_id, category_index)
        else:
            # Try to match by category name (case-insensitive, ignore emoji)
            normalized_command = command.lower().strip()
            # Remove emoji from category names for matching
            def strip_emoji(text):
                return ''.join(c for c in text if c.isalnum() or c.isspace()).strip()
            for idx, cat in enumerate(categories):
                cat_name_clean = strip_emoji(cat['name'].lower())
                if normalized_command == cat_name_clean:
                    return self.show_category_items(user_id, idx + 1)
                # Also allow partial match
                if normalized_command in cat_name_clean:
                    return self.show_category_items(user_id, idx + 1)
            # Not found
            return "❌ Please select a valid category number or name.", self.show_main_categories(user_id)[1]

    def handle_subcategory_selection(self, user_id, command):
        """Handle subcategory selection"""
        state = self.get_user_state(user_id)
        
        if command == "back" or command == "back_categories":
            state.current_step = "category_selection"
            return self.show_main_categories(user_id)
        elif command == "search":
            state.current_step = "search"
            return "🔍 *Search Menu*\n\nType what you're looking for:", [
                {"id": "back_categories", "title": "⬅️ Back"},
                {"id": "help", "title": "❓ Help"}
            ]
        elif command == "help":
            return self.get_help_message(), self.get_help_buttons(user_id)
        elif command.isdigit():
            # Get the current main category from state
            if hasattr(state, 'current_main_category'):
                main_category = state.current_main_category
                subcategories = self.get_subcategories(main_category)
                if 1 <= int(command) <= len(subcategories):
                    subcategory = subcategories[int(command) - 1]
                    state.current_step = "item_browsing"
                    state.current_subcategory = subcategory
                    return self.show_category_items_page(user_id, main_category, 1, subcategory)
        
        return "Please select a subcategory number or use the buttons.", [
            {"id": "back_categories", "title": "⬅️ Back"},
            {"id": "search", "title": "🔍 Search"},
            {"id": "help", "title": "❓ Help"}
        ]

    def handle_item_browsing(self, user_id, command):
        """Handle item browsing within a category"""
        state = self.get_user_state(user_id)
        
        if command == "back" or command == "back_categories":
            # Go back to subcategories if we have them, otherwise to main categories
            if hasattr(state, 'current_main_category') and hasattr(state, 'current_subcategory'):
                state.current_step = "subcategory_selection"
                return self.show_subcategories(user_id, state.current_main_category)
            else:
                state.current_step = "category_selection"
                return self.show_main_categories(user_id)
        elif command.startswith("prev_page_") or command.startswith("next_page_"):
            # Handle pagination
            parts = command.split("_")
            if len(parts) >= 4:
                category_name = parts[2]
                page_num = int(parts[3])
                subcategory = getattr(state, 'current_subcategory', None)
                return self.show_category_items_page(user_id, category_name, page_num, subcategory)
        elif command.isdigit():
            # Handle item selection
            item_number = int(command)
            # Get current items to validate selection
            main_category = getattr(state, 'current_main_category', None)
            subcategory = getattr(state, 'current_subcategory', None)
            items = self.get_category_items(main_category, subcategory)
            if 1 <= item_number <= len(items):
                # Select the item
                selected_item = items[item_number - 1]
                # selected_item: (item_number, item_name, price)
                state.current_step = "selecting_item"
                state.selected_item = {
                    'number': selected_item[0],
                    'name': selected_item[1],
                    'price': selected_item[2]
                }
                response = f"🍽️ *{selected_item[1]}*\n"
                response += f"💰 Price: {selected_item[2]}\n\n"
                response += "How many would you like?"
                buttons = [
                    {"id": "qty_1", "title": "1"},
                    {"id": "qty_2", "title": "2"},
                    {"id": "qty_3", "title": "3"}
                ]
                return response, buttons
        
        return "Please select an item number or use the navigation buttons.", [
            {"id": "back_categories", "title": "⬅️ Back"},
            {"id": "cart", "title": "🛒 Cart"},
            {"id": "help", "title": "❓ Help"}
        ]

    def find_menu_item_by_number(self, item_number):
        """Find a menu item by its unique number across all categories and subcategories."""
        menu = self.get_menu_pages()
        for cat, subcats in menu.items():
            for subcat, items in subcats.items():
                for item in items:
                    if len(item) > 0 and item[0] == str(item_number):
                        return {
                            'number': item[0],
                            'name': item[1],
                            'price': item[2],
                            'category': cat,
                            'subcategory': subcat
                        }
        return None

    # Update select_item to use global lookup
    def select_item(self, user_id, item_number):
        """Select an item for ordering by global item number."""
        state = self.get_user_state(user_id)
        item = self.find_menu_item_by_number(item_number)
        if not item:
            return f"❌ Item {item_number} not found. Please check the menu.", self.get_menu_navigation_buttons(user_id)
        state.current_step = "selecting_item"
        state.selected_item = item
        response = f"🍽️ *{item['name']}*\n"
        response += f"💰 Price: {item['price']}\n\n"
        response += "How many would you like?"
        buttons = [
            {"id": "qty_1", "title": "1"},
            {"id": "qty_2", "title": "2"},
            {"id": "qty_3", "title": "3"}
        ]
        return response, buttons

    def start_menu_browsing(self, user_id):
        """Start menu browsing with category navigation"""
        state = self.get_user_state(user_id)
        state.current_step = "category_selection"
        return self.show_main_categories(user_id)

    def show_cart(self, user_id):
        """Show the user's cart summary and action buttons."""
        state = self.get_user_state(user_id)
        summary = state.get_cart_summary()
        buttons = self.generate_persistent_buttons(user_id, [
            {"id": "checkout", "title": "💳 Checkout"},
            {"id": "menu", "title": "🍽️ Add More Items"},
            {"id": "back", "title": "🔙 Back"}
        ])
        return summary, buttons

    def start_checkout(self, user_id):
        """Start the checkout process: show cart, ask for order type, and set up next step."""
        state = self.get_user_state(user_id)
        if state.is_cart_empty():
            return "🛒 Your cart is empty! Please add items before checking out.", self.generate_persistent_buttons(user_id, [
                {"id": "menu", "title": "🍽️ Browse Menu"}
            ])
        summary = state.get_cart_summary()
        response = f"{summary}\n\nHow would you like to receive your order?\n• Reply 'table X' for dine-in (e.g., 'table 5')\n• Reply 'takeaway' for pickup order."
        buttons = [
            {"id": "dine_in", "title": "🍽️ Dine In"},
            {"id": "takeaway", "title": "🥡 Takeaway"},
            {"id": "back", "title": "⬅️ Back"}
        ]
        state.current_step = "checkout"
        return response, buttons

    def get_help_message(self, user_id=None):
        """Return a help message and main action buttons."""
        help_text = (
            "❓ *How can I help you?*\n\n"
            "• Type 'menu' to browse categories.\n"
            "• Type a number to select a menu item.\n"
            "• Type 'cart' to view your cart.\n"
            "• Type 'checkout' to place your order.\n"
            "• Type 'back' to return to the previous menu.\n"
            "• Type 'help' to see this message again.\n\n"
            "You can also use the buttons below!"
        )
        buttons = [
            {"id": "menu", "title": "🍽️ Menu"},
            {"id": "cart", "title": "🛒 Cart"},
            {"id": "checkout", "title": "💳 Checkout"}
        ]
        return help_text, buttons

    def add_item_to_cart(self, user_id, quantity):
        """Add the selected item and quantity to the cart, return confirmation and next-step buttons."""
        state = self.get_user_state(user_id)
        selected = getattr(state, 'selected_item', None)
        if not selected:
            return "❌ No item selected. Please try again.", self.get_main_menu_buttons(user_id)
        result = state.add_to_cart(selected['number'], selected['name'], selected['price'], quantity, bot=self)
        state.current_step = 'main_menu'
        state.selected_item = None
        response = f"{result}\n\nWhat would you like to do next?"
        buttons = self.generate_persistent_buttons(user_id, [
            {"id": "menu", "title": "🍽️ Add More Items"},
            {"id": "cart", "title": "🛒 View Cart"},
            {"id": "checkout", "title": "💳 Checkout"}
        ])
        return response, buttons

# Initialize the restaurant bot
restaurant_bot = RestaurantBot()

def start_background_tasks():
    """Start background tasks for order monitoring"""
    def monitor_orders():
        while True:
            try:
                restaurant_bot.check_and_send_waiting_notifications()
                time.sleep(60)  # Check every minute
            except Exception as e:
                logger.error(f"Error in order monitoring task: {str(e)}")
                time.sleep(60)  # Wait before retrying
    
    # Start the monitoring thread
    monitor_thread = threading.Thread(target=monitor_orders, daemon=True)
    monitor_thread.start()
    logger.info("Background order monitoring started")

@app.route('/webhook', methods=['GET'])
def verify_webhook():
    """Verify webhook for Meta WhatsApp Business API"""
    try:
        mode = request.args.get('hub.mode')
        token = request.args.get('hub.verify_token')
        challenge = request.args.get('hub.challenge')
        logger.info(f"Webhook verification attempt: mode={mode}, token={token}, challenge={challenge}")
        logger.info(f"Expected verify token: {META_VERIFY_TOKEN}")
        if mode and token:
            if mode == 'subscribe' and token == META_VERIFY_TOKEN:
                logger.info("Restaurant webhook verified successfully")
                return challenge, 200
            else:
                logger.error("Webhook verification failed: token mismatch or wrong mode")
                return 'Forbidden', 403
        else:
            # Handle case where parameters are missing
            logger.warning("Webhook verification attempted without required parameters")
            return 'Bad Request - Missing parameters', 400
    except Exception as e:
        logger.error(f"Error in webhook verification: {str(e)}")
        return 'Internal Server Error', 500

@app.route('/webhook', methods=['POST'])
def webhook():
    """Handle incoming messages from WhatsApp"""
    try:
        data = request.get_json()
        logger.info(f"Received webhook data: {json.dumps(data, indent=2)}")
        
        # Extract message data
        if 'object' in data and data['object'] == 'whatsapp_business_account':
            for entry in data.get('entry', []):
                for change in entry.get('changes', []):
                    if change.get('value', {}).get('messages'):
                        for message in change['value']['messages']:
                            from_number = message['from']
                            message_id = message['id']
                            timestamp = message['timestamp']
                            message_text = None
                            # Handle text messages
                            if message.get('type') == 'text':
                                message_text = message['text']['body']
                            # Handle interactive button replies
                            elif message.get('type') == 'interactive':
                                interactive = message.get('interactive', {})
                                if interactive.get('type') == 'button_reply':
                                    button_reply = interactive.get('button_reply', {})
                                    # Try to get the button text from various possible fields
                                    message_text = (
                                        button_reply.get('id') or 
                                        button_reply.get('title') or 
                                        button_reply.get('payload') or
                                        str(button_reply)
                                    )
                                    logger.info(f"Button reply received: {button_reply}")
                                    logger.info(f"Extracted message_text: {message_text}")
                            if not message_text:
                                continue
                            logger.info(f"Received message from {from_number}: {message_text}")
                            
                            try:
                                # Process the message
                                try:
                                    # Always try guided order flow first for numeric inputs or any message
                                    guided_response = restaurant_bot.handle_guided_order_flow(from_number, message_text)
                                    if guided_response is not None:
                                        if isinstance(guided_response, tuple):
                                            response_text, buttons = guided_response
                                        else:
                                            response_text = guided_response
                                            buttons = restaurant_bot.get_main_menu_buttons(from_number)
                                        
                                        # Send the response
                                        restaurant_bot.send_message(from_number, response_text, buttons)
                                        
                                        # Log the interaction
                                        log_interaction(from_number, message_text, response_text, restaurant_bot.restaurant_name)
                                        return jsonify({"success": True, "message": "Guided flow response sent"})
                                    
                                    # If no guided flow response, use AI
                                    ai_response = restaurant_bot.get_ai_response(message_text, from_number)
                                except Exception as e:
                                    logger.error(f"Error processing guided order flow: {str(e)}")
                                    return jsonify({'success': False, 'error': str(e)}), 500
                                
                                # Handle responses that return both text and buttons
                                if isinstance(ai_response, tuple):
                                    response_text, buttons = ai_response
                                    # Ensure response_text is a string
                                    if isinstance(response_text, list):
                                        response_text = '\n'.join(str(line) for line in response_text)
                                    # Convert buttons to quick reply format
                                    quick_replies = []
                                    for button in buttons:
                                        quick_replies.append({
                                            "id": button.get("id"),
                                            "title": button.get("title")
                                        })
                                    logger.info(f"Sending guided order flow response with {len(quick_replies)} buttons to {from_number}")
                                    # Pass only the text part to send_message
                                    restaurant_bot.send_message(from_number, response_text, quick_replies)
                                    # Log only the text part of the response
                                    log_interaction(from_number, message_text, response_text, timestamp)
                                else:
                                    # Regular response with default preset buttons
                                    if ai_response:
                                        # Ensure ai_response is a string
                                        if isinstance(ai_response, list):
                                            ai_response = '\n'.join(str(line) for line in ai_response)
                                        logger.info(f"Sending response with default quick reply buttons to {from_number}")
                                        restaurant_bot.send_message(from_number, ai_response, QUICK_REPLY_BUTTONS)
                                        # Log the interaction
                                        log_interaction(from_number, message_text, ai_response, timestamp)
                            except Exception as e:
                                logger.error(f"Error processing message from {from_number}: {str(e)}")
                                # Send a fallback message
                                fallback_message = "I'm sorry, I'm having trouble processing your request right now. Please try again or call us for assistance."
                                restaurant_bot.send_message(from_number, fallback_message, QUICK_REPLY_BUTTONS)
        return 'OK', 200
    except Exception as e:
        logger.error(f"Error processing webhook: {str(e)}")
        return 'Internal Server Error', 500

def log_interaction(from_number, user_message, ai_response, timestamp):
    """Log the interaction for analytics"""
    try:
        # Handle timestamp - it could be a string or int
        if isinstance(timestamp, str):
            # If it's a string like "Taste of Paradise", use current timestamp
            if timestamp == RESTAURANT_NAME:
                timestamp = int(datetime.now().timestamp())
            else:
                # Try to convert string timestamp to int
                try:
                    timestamp = int(timestamp)
                except ValueError:
                    timestamp = int(datetime.now().timestamp())
        
        interaction = {
            'timestamp': datetime.fromtimestamp(timestamp).isoformat(),
            'from_number': from_number,
            'user_message': user_message,
            'ai_response': ai_response,
            'restaurant': RESTAURANT_NAME
        }
        
        logger.info(f"Restaurant interaction logged: {json.dumps(interaction, indent=2)}")
        
    except Exception as e:
        logger.error(f"Error logging interaction: {str(e)}")

@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'restaurant': RESTAURANT_NAME,
        'timestamp': datetime.now().isoformat(),
        'meta_api_configured': bool(META_ACCESS_TOKEN and META_PHONE_NUMBER_ID),
        'preset_questions': len(PRESET_QUESTIONS)
    })

@app.route('/preset-questions', methods=['GET'])
def get_preset_questions():
    """Get all preset questions for frontend"""
    return jsonify({
        'restaurant': RESTAURANT_NAME,
        'questions': PRESET_QUESTIONS
    })

@app.route('/test-restaurant', methods=['POST'])
def test_restaurant_message():
    """Test endpoint for restaurant bot"""
    try:
        data = request.get_json()
        user_message = data.get('message', 'Hello')
        from_number = data.get('from_number', '1234567890')
        
        logger.info(f"Restaurant test message received: {user_message} from {from_number}")
        
        # Use the same logic as the webhook - try guided flow first, then AI
        try:
            # Always try guided order flow first for any message
            guided_response = restaurant_bot.handle_guided_order_flow(from_number, user_message)
            if guided_response is not None:
                if isinstance(guided_response, tuple):
                    response_text, buttons = guided_response
                else:
                    response_text = guided_response
                    buttons = restaurant_bot.get_main_menu_buttons(from_number)
                
                # Log the interaction
                log_interaction(from_number, user_message, response_text, int(datetime.now().timestamp()))
                
                return jsonify({
                    'success': True,
                    'restaurant': RESTAURANT_NAME,
                    'user_message': user_message,
                    'ai_response': [response_text, buttons],
                    'preset_questions_available': list(PRESET_QUESTIONS.keys())
                })
            
            # If no guided flow response, use AI
            ai_response = restaurant_bot.get_ai_response(user_message, from_number)
        except Exception as e:
            logger.error(f"Error processing guided order flow: {str(e)}")
            return jsonify({'success': False, 'error': str(e)}), 500
        
        # Log the interaction
        log_interaction(from_number, user_message, ai_response, int(datetime.now().timestamp()))
        
        return jsonify({
            'success': True,
            'restaurant': RESTAURANT_NAME,
            'user_message': user_message,
            'ai_response': ai_response,
            'preset_questions_available': list(PRESET_QUESTIONS.keys())
        })
        
    except Exception as e:
        logger.error(f"Error in restaurant test endpoint: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/active-orders', methods=['GET'])
def get_active_orders():
    """Get all active orders for staff monitoring"""
    try:
        orders = []
        total_revenue = 0.0
        
        # Iterate over active orders (it's a dictionary with order_number as key)
        for order_number, order in restaurant_bot.active_orders.items():
            # Calculate total revenue
            order_total = order.get('total', 0)
            if isinstance(order_total, str):
                # Handle case where total might be a string
                try:
                    order_total = float(order_total.replace('GHS ', '').replace(',', ''))
                except:
                    order_total = 0.0
            total_revenue += order_total
            
            # Format items properly for dashboard
            items_list = []
            for item in order.get('items', []):
                if isinstance(item, dict):
                    if 'quantity' in item and 'name' in item:
                        # New cart format
                        items_list.append({
                            'quantity': item['quantity'],
                            'name': item['name'],
                            'price': item.get('price', 0)
                        })
                    elif 'number' in item and 'name' in item:
                        # Old format
                        items_list.append({
                            'quantity': 1,
                            'name': item['name'],
                            'price': item.get('price', 0)
                        })
            
            # Create order object with all required fields
            order_obj = {
                'order_number': order.get('order_number', order_number),
                'customer_name': order.get('customer_name', 'Unknown'),
                'customer_phone': order.get('customer_phone', 'Unknown'),
                'order_type': order.get('order_type', 'unknown'),
                'table_number': order.get('table_number'),
                'pickup_name': order.get('pickup_name'),
                'items': items_list,
                'total_amount': order_total,
                'status': order.get('status', 'pending'),
                'order_time': order.get('order_time'),
                'wait_minutes': 0,  # Will be calculated in frontend
                'estimated_completion_minutes': order.get('estimated_completion_minutes'),
                'last_updated': order.get('last_updated'),
                'notifications_sent': list(order.get('notifications_sent', set()))
            }
            
            orders.append(order_obj)
        
        return jsonify({
            'orders': orders,
            'total_revenue': total_revenue,
            'total_orders': len(orders)
        })
        
    except Exception as e:
        logger.error(f"Error getting active orders: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/dashboard')
def dashboard():
    """Serve the restaurant dashboard"""
    return render_template('dashboard.html')

@app.route('/update-order-status', methods=['POST'])
def update_order_status_route():
    """Update order status from dashboard"""
    try:
        data = request.get_json()
        order_number = data.get('order_number')
        new_status = data.get('status')
        estimated_minutes = data.get('estimated_minutes')
        
        if not order_number or not new_status:
            return jsonify({'error': 'Missing order_number or status'}), 400
        
        # Update the order status
        restaurant_bot.update_order_status(order_number, new_status, estimated_minutes)
        
        return jsonify({'success': True, 'message': f'Order {order_number} status updated to {new_status}'})
        
    except Exception as e:
        logger.error(f"Error updating order status: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/order-details/<order_number>')
def order_details(order_number):
    """Get detailed information about a specific order"""
    try:
        order = restaurant_bot.active_orders.get(str(order_number))
        
        if not order:
            return jsonify({'error': 'Order not found'}), 404
        
        # Calculate wait time
        order_time = datetime.fromisoformat(order.get('order_time', datetime.now().isoformat()))
        wait_minutes = int((datetime.now() - order_time).total_seconds() / 60)
        
        order_details = {
            'order_number': order.get('order_number', order_number),
            'customer_name': order.get('customer_name', 'Unknown'),
            'customer_phone': order.get('customer_phone'),
            'order_type': order.get('order_type'),
            'table_number': order.get('table_number'),
            'pickup_name': order.get('pickup_name'),
            'items': order.get('items', []),
            'total_amount': order.get('total', 0),
            'status': order.get('status', 'pending'),
            'order_time': order.get('order_time'),
            'wait_minutes': wait_minutes,
            'estimated_completion_minutes': order.get('estimated_completion_minutes'),
            'last_updated': order.get('last_updated'),
            'notifications_sent': list(order.get('notifications_sent', set()))
        }
        
        return jsonify(order_details)
        
    except Exception as e:
        logger.error(f"Error getting order details: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/send-custom-notification', methods=['POST'])
def send_custom_notification():
    """Send a custom notification to a customer"""
    try:
        data = request.get_json()
        order_number = data.get('order_number')
        message = data.get('message')
        
        if not order_number or not message:
            return jsonify({'error': 'Missing order_number or message'}), 400
        
        # Find the order and customer
        order = restaurant_bot.active_orders.get(str(order_number))
        if not order:
            return jsonify({'error': 'Order not found'}), 404
        
        customer_phone = order.get('customer_phone')
        if not customer_phone:
            return jsonify({'error': 'Customer phone not found'}), 404
        
        # Send the custom message
        restaurant_bot.send_whatsapp_message(customer_phone, message)
        
        return jsonify({'success': True, 'message': f'Custom notification sent to order {order_number}'})
        
    except Exception as e:
        logger.error(f"Error sending custom notification: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/orders', methods=['GET'])
def get_orders():
    """Get orders filtered by status: active, completed, or all"""
    try:
        status = request.args.get('status', 'active')
        orders = []
        total_revenue = 0.0

        if status == 'active':
            source = restaurant_bot.active_orders
        elif status == 'completed':
            source = restaurant_bot.completed_orders
        else:  # all
            source = {**restaurant_bot.active_orders, **restaurant_bot.completed_orders}

        for order_number, order in source.items():
            order_total = order.get('total', 0)
            if isinstance(order_total, str):
                try:
                    order_total = float(order_total.replace('GHS ', '').replace(',', ''))
                except:
                    order_total = 0.0
            total_revenue += order_total

            items_list = []
            for item in order.get('items', []):
                if isinstance(item, dict):
                    if 'quantity' in item and 'name' in item:
                        items_list.append({
                            'quantity': item['quantity'],
                            'name': item['name'],
                            'price': item.get('price', 0)
                        })
                    elif 'number' in item and 'name' in item:
                        items_list.append({
                            'quantity': 1,
                            'name': item['name'],
                            'price': item.get('price', 0)
                        })

            order_obj = {
                'order_number': order.get('order_number', order_number),
                'customer_name': order.get('customer_name', 'Unknown'),
                'customer_phone': order.get('customer_phone', 'Unknown'),
                'order_type': order.get('order_type', 'unknown'),
                'table_number': order.get('table_number'),
                'pickup_name': order.get('pickup_name'),
                'items': items_list,
                'total_amount': order_total,
                'status': order.get('status', 'pending'),
                'order_time': order.get('order_time'),
                'wait_minutes': 0,
                'estimated_completion_minutes': order.get('estimated_completion_minutes'),
                'last_updated': order.get('last_updated'),
                'notifications_sent': list(order.get('notifications_sent', set()))
            }
            orders.append(order_obj)

        return jsonify({
            'orders': orders,
            'total_revenue': total_revenue,
            'total_orders': len(orders)
        })
    except Exception as e:
        logger.error(f"Error getting orders: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/export-orders', methods=['GET'])
def export_orders():
    """Export orders as XLSX, filtered by status (active, completed, all)"""
    import pandas as pd
    from io import BytesIO
    from flask import send_file
    try:
        status = request.args.get('status', 'active')
        if status == 'active':
            source = restaurant_bot.active_orders
        elif status == 'completed':
            source = restaurant_bot.completed_orders
        else:
            source = {**restaurant_bot.active_orders, **restaurant_bot.completed_orders}

        rows = []
        for order_number, order in source.items():
            for item in order.get('items', []):
                rows.append({
                    'Order #': order.get('order_number', order_number),
                    'Customer Name': order.get('customer_name', 'Unknown'),
                    'Customer Phone': order.get('customer_phone', 'Unknown'),
                    'Order Type': order.get('order_type', 'unknown'),
                    'Table Number': order.get('table_number'),
                    'Pickup Name': order.get('pickup_name'),
                    'Item': item.get('name', ''),
                    'Quantity': item.get('quantity', 1),
                    'Price': item.get('price', 0),
                    'Total (GHS)': order.get('total', 0),
                    'Status': order.get('status', 'pending'),
                    'Order Time': order.get('order_time'),
                    'Estimated Completion (min)': order.get('estimated_completion_minutes'),
                    'Last Updated': order.get('last_updated')
                })
        if not rows:
            rows.append({'Order #': '', 'Customer Name': '', 'Customer Phone': '', 'Order Type': '', 'Table Number': '', 'Pickup Name': '', 'Item': '', 'Quantity': '', 'Price': '', 'Total (GHS)': '', 'Status': '', 'Order Time': '', 'Estimated Completion (min)': '', 'Last Updated': ''})
        df = pd.DataFrame(rows)
        output = BytesIO()
        df.to_excel(output, index=False)
        output.seek(0)
        return send_file(output, download_name=f'orders_{status}.xlsx', as_attachment=True)
    except Exception as e:
        logger.error(f"Error exporting orders: {str(e)}")
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    logger.info(f"Starting {RESTAURANT_NAME} WhatsApp AI Assistant...")
    logger.info(f"Meta Phone Number ID: {META_PHONE_NUMBER_ID}")
    logger.info(f"OpenAI Model: {OPENAI_MODEL}")
    logger.info(f"Preset Questions: {len(PRESET_QUESTIONS)}")
    
    # Start background tasks
    start_background_tasks()
    
    # Start Flask app
    app.run(host='0.0.0.0', port=5000, debug=False)
