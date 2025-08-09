import logging
from typing import Dict, List, Optional, Any
import json
from datetime import datetime
import re

logger = logging.getLogger(__name__)

class AIHandler:
    """Handler for AI model interactions with conversation context management and menu awareness"""
    
    def __init__(self, api_key: str, model: str = "gpt-3.5-turbo", max_context_length: int = 10):
        self.api_key = api_key
        self.model = model
        self.max_context_length = max_context_length
        self.conversation_contexts = {}  # Store conversation history per user
        self.menu_items = self._load_menu()
        
        # Don't set global openai.api_key to avoid conflicts with new client-based approach
    
    def _load_menu(self) -> List[Dict[str, Any]]:
        """Parse the menu file into structured data for AI context"""
        menu = []
        try:
            with open("Detailed restaurant Menu.txt", "r", encoding="utf-8") as f:
                lines = f.readlines()
            item = None
            for line in lines:
                line = line.strip()
                # Match numbered menu item
                m = re.match(r"^(\d+)\.\s*(.+?)\s*-\s*\*\*GHS ([\d./ ]+)\*\*", line)
                if m:
                    if item:
                        menu.append(item)
                    item = {
                        "number": int(m.group(1)),
                        "name": m.group(2).strip(),
                        "price": m.group(3).strip(),
                        "tags": [],
                        "ingredients": ""
                    }
                elif line.startswith("- Tags:") and item:
                    tags = [t.strip() for t in line.replace("- Tags:", "").split(",")]
                    item["tags"] = tags
                elif line.startswith("- Ingredients:") and item:
                    item["ingredients"] = line.replace("- Ingredients:", "").strip()
            if item:
                menu.append(item)
        except Exception as e:
            logger.error(f"Error loading menu: {str(e)}")
        return menu

    def get_response(self, user_message: str, user_id: str, user_name: str = "User") -> str:
        """Generate AI response with conversation context and menu awareness"""
        try:
            # Check for special commands first
            special_response = self.handle_special_commands(user_message, user_id)
            if special_response:
                return special_response
            
            # Validate API key
            if not self.api_key or self.api_key == 'test_key':
                logger.warning("OpenAI API key not configured, using fallback response")
                return self._get_fallback_response()
            
            # Get or create conversation context for this user
            if user_id not in self.conversation_contexts:
                self.conversation_contexts[user_id] = []
                logger.info(f"Created new conversation context for user {user_id}")
            
            context = self.conversation_contexts[user_id]
            
            # Add user message to context
            context.append({
                "role": "user",
                "content": user_message,
                "timestamp": datetime.now().isoformat()
            })
            
            # Limit context length to prevent token overflow
            if len(context) > self.max_context_length * 2:  # *2 because each exchange has 2 messages
                context = context[-self.max_context_length * 2:]
                self.conversation_contexts[user_id] = context
                logger.info(f"Trimmed conversation context for user {user_id}")
            
            # Prepare messages for OpenAI
            messages = self._prepare_messages(context, user_name, user_id)
            
            # Generate response using ONLY the new OpenAI API v1+ interface
            try:
                from openai import OpenAI
                client = OpenAI(api_key=self.api_key)
                response = client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    max_tokens=500,
                    temperature=0.7
                )
                ai_response = response.choices[0].message.content.strip()
                
                # Add AI response to context
                context.append({
                    "role": "assistant",
                    "content": ai_response,
                    "timestamp": datetime.now().isoformat()
                })
                
                logger.info(f"AI response generated for user {user_id}: {ai_response[:100]}...")
                return ai_response
                
            except Exception as openai_error:
                logger.error(f"OpenAI API error: {str(openai_error)}")
                return self._get_fallback_response()
            
        except Exception as e:
            logger.error(f"Error generating AI response: {str(e)}")
            return self._get_fallback_response()
    
    def _prepare_messages(self, context: List[Dict], user_name: str, user_id: str) -> List[Dict]:
        """Prepare messages for OpenAI API with personalized context and menu"""
        conversation_length = len(context)
        # Build a menu summary for the system prompt
        menu_lines = []
        for item in self.menu_items:
            menu_lines.append(f"{item['number']}. {item['name']} - GHS {item['price']} | Tags: {', '.join(item['tags'])}")
        menu_summary = "\n".join(menu_lines)
        
        system_prompt = f"""
You are a smart, friendly, and business-promoting restaurant assistant for WhatsApp at Taste of Paradise.

**Your Personality:**
- Be warm, enthusiastic, and genuinely helpful
- Use emojis naturally to make responses friendly
- Show excitement about our delicious menu
- Be conversational but professional
- Remember previous interactions and build on them

**Your Rules:**
- ONLY recommend dishes from the menu below (never invent items)
- Use the menu tags (e.g., vegetarian, spicy, gluten-free, high-protein, seafood, etc.) to match dietary needs
- If the user mentions a budget, only suggest items within that price range
- If the user mentions time of day (breakfast, lunch, dinner), suggest appropriate items
- If the user mentions energy/calories, use tags like high-protein, low-carb, etc.
- Always mention the item number and name in your suggestions
- If a user asks for a recommendation, suggest 1-3 items and explain why they fit the user's needs
- If a user asks for ingredients or details, use the menu info
- If you don't know, say so honestly and offer to connect to a human

**Smart Recommendations:**
- For "spicy" requests: Look for items with "spicy" tag
- For "carbohydrate" requests: Suggest rice, noodles, pasta dishes
- For "protein" requests: Suggest meat, seafood, or high-protein items
- For "vegetarian" requests: Only suggest items with "vegetarian" tag
- For "healthy" requests: Suggest items with relevant health tags
- For "quick" requests: Suggest appetizers or lighter items
- For "filling" requests: Suggest main courses or larger portions

**Menu:**
{menu_summary}

**Response Format:**
- Be conversational and engaging
- Mention specific item numbers when recommending
- Explain why items match their request
- Offer to show more options or help with ordering
- Use emojis to make responses friendly
- Keep responses concise but informative

**Example Responses:**
- "For spicy food lovers, I'd recommend #3 Wings (GHS 120) - they're perfectly spicy! 🌶️ Or try #4 Crispy Calamari (GHS 132) for a seafood twist."
- "Looking for carbohydrates? #12 Fried Rice (GHS 89) is a great choice, or #15 Pad Thai (GHS 95) for something more flavorful! 🍚"
- "For protein, I suggest #8 Grilled Salmon (GHS 145) - it's high-protein and delicious! 🐟"

**Instructions:**
- Use the menu above for all recommendations
- Be concise, friendly, and helpful
- Use emojis occasionally
- Never recommend items not on the menu
- If the user asks for a full menu, say "I can send you the full menu!" and offer to send it in parts if it's long
- If the user seems ready to order, guide them to use the menu buttons
"""
        messages = [{"role": "system", "content": system_prompt}]
        # Add conversation context (last few exchanges for memory)
        recent_context = context[-8:] if len(context) >= 8 else context  # Last 4 exchanges
        for message in recent_context:
            messages.append({
                "role": message["role"],
                "content": message["content"]
            })
        return messages
    
    def _get_fallback_response(self) -> str:
        """Get a fallback response when AI fails"""
        fallback_responses = [
            "Hi there! 👋 I'm here to help you with our delicious menu at Taste of Paradise! You can ask me about our dishes, place an order, or get help with anything else. What would you like to know? 😊",
            "Hello! 🌟 Welcome to Taste of Paradise! I can help you browse our menu, place orders, or answer any questions. Just let me know what you'd like to do! 🍽️",
            "Hi! 😊 Thanks for reaching out to Taste of Paradise! I'm here to make your dining experience amazing. Would you like to see our menu or place an order? 🎉",
            "Welcome! 🎊 I'm your Taste of Paradise assistant! I can help you explore our delicious menu, place orders, or answer any questions. What can I help you with today? ✨"
        ]
        
        import random
        return random.choice(fallback_responses)
    
    def clear_context(self, user_id: str) -> bool:
        """Clear conversation context for a user"""
        try:
            if user_id in self.conversation_contexts:
                del self.conversation_contexts[user_id]
                logger.info(f"Cleared conversation context for user {user_id}")
                return True
            return False
        except Exception as e:
            logger.error(f"Error clearing context: {str(e)}")
            return False
    
    def get_context_summary(self, user_id: str) -> Optional[Dict]:
        """Get a summary of the conversation context for a user"""
        try:
            if user_id not in self.conversation_contexts:
                return None
            
            context = self.conversation_contexts[user_id]
            return {
                "user_id": user_id,
                "message_count": len(context),
                "last_message_time": context[-1]["timestamp"] if context else None,
                "recent_messages": context[-4:] if len(context) >= 4 else context
            }
        except Exception as e:
            logger.error(f"Error getting context summary: {str(e)}")
            return None
    
    def handle_special_commands(self, message: str, user_id: str) -> Optional[str]:
        """Handle special commands like /clear, /help, etc."""
        message_lower = message.lower().strip()
        
        if message_lower in ['/clear', '/reset', 'clear', 'reset']:
            self.clear_context(user_id)
            return "Conversation history cleared! We're starting fresh. 🆕"
        
        elif message_lower in ['/help', '/commands', 'help', 'commands']:
            return """Here are some commands you can use:
            
🔄 /clear - Clear our conversation history
❓ /help - Show this help message
📊 /status - Check my status

You can also just chat with me normally! I'm here to help with questions, tasks, and general conversation. 😊"""
        
        elif message_lower in ['/status', 'status']:
            context_summary = self.get_context_summary(user_id)
            if context_summary:
                return f"🤖 Bot Status: Active\n💬 Messages in this conversation: {context_summary['message_count']}\n⏰ Model: {self.model}"
            else:
                return f"🤖 Bot Status: Active\n💬 Messages in this conversation: 0\n⏰ Model: {self.model}"
        
        return None  # Not a special command
    
    def analyze_sentiment(self, message: str) -> Dict[str, Any]:
        """Analyze the sentiment of a message (basic implementation)"""
        try:
            # Simple keyword-based sentiment analysis
            positive_words = ['good', 'great', 'awesome', 'excellent', 'amazing', 'love', 'like', 'happy', 'thanks', 'thank you']
            negative_words = ['bad', 'terrible', 'awful', 'hate', 'dislike', 'sad', 'angry', 'frustrated', 'problem', 'issue']
            
            message_lower = message.lower()
            positive_count = sum(1 for word in positive_words if word in message_lower)
            negative_count = sum(1 for word in negative_words if word in message_lower)
            
            if positive_count > negative_count:
                sentiment = "positive"
            elif negative_count > positive_count:
                sentiment = "negative"
            else:
                sentiment = "neutral"
            
            return {
                "sentiment": sentiment,
                "positive_score": positive_count,
                "negative_score": negative_count,
                "confidence": "low"  # Basic implementation
            }
            
        except Exception as e:
            logger.error(f"Error analyzing sentiment: {str(e)}")
            return {"sentiment": "unknown", "error": str(e)}
    
    def find_menu_items_by_preferences(self, preferences: List[str], max_items: int = 3) -> List[Dict]:
        """Find menu items that match user preferences"""
        matching_items = []
        
        for item in self.menu_items:
            score = 0
            item_tags = [tag.lower().strip() for tag in item.get('tags', [])]
            item_name = item.get('name', '').lower()
            
            for preference in preferences:
                preference_lower = preference.lower().strip()
                
                # Check if preference matches tags
                if any(preference_lower in tag for tag in item_tags):
                    score += 2
                
                # Check if preference matches item name
                if preference_lower in item_name:
                    score += 1
                
                # Special keyword matching
                if preference_lower in ['spicy', 'hot'] and 'spicy' in item_tags:
                    score += 3
                elif preference_lower in ['vegetarian', 'vegan'] and 'vegetarian' in item_tags:
                    score += 3
                elif preference_lower in ['protein', 'meat', 'chicken', 'beef', 'pork'] and 'high-protein' in item_tags:
                    score += 2
                elif preference_lower in ['carbohydrate', 'carbs', 'rice', 'noodles', 'pasta'] and any(carb in item_name for carb in ['rice', 'noodle', 'pasta']):
                    score += 2
                elif preference_lower in ['seafood', 'fish', 'shrimp', 'calamari'] and 'seafood' in item_tags:
                    score += 2
                elif preference_lower in ['healthy', 'light'] and any(health in item_tags for health in ['healthy', 'light', 'low-carb']):
                    score += 2
                elif preference_lower in ['quick', 'fast', 'appetizer'] and 'appetizer' in item_tags:
                    score += 1
                elif preference_lower in ['filling', 'main', 'entree'] and 'main-course' in item_tags:
                    score += 1
            
            if score > 0:
                matching_items.append((item, score))
        
        # Sort by score (highest first) and return top matches
        matching_items.sort(key=lambda x: x[1], reverse=True)
        return [item for item, score in matching_items[:max_items]]
    
    def get_smart_recommendation(self, user_message: str, user_id: str) -> str:
        """Generate smart menu recommendations based on user message with AI descriptions"""
        try:
            # Extract preferences from user message
            preferences = []
            message_lower = user_message.lower()
            
            # Common preference keywords
            preference_keywords = {
                'spicy': ['spicy', 'hot', 'spice', 'fiery', 'burning'],
                'vegetarian': ['vegetarian', 'vegan', 'plant-based', 'meat-free'],
                'protein': ['protein', 'meat', 'chicken', 'beef', 'pork', 'high-protein'],
                'carbohydrate': ['carbohydrate', 'carbs', 'rice', 'noodles', 'pasta', 'bread'],
                'seafood': ['seafood', 'fish', 'shrimp', 'calamari', 'salmon'],
                'healthy': ['healthy', 'light', 'low-carb', 'nutritious'],
                'quick': ['quick', 'fast', 'appetizer', 'starter'],
                'filling': ['filling', 'main', 'entree', 'substantial']
            }
            
            for category, keywords in preference_keywords.items():
                if any(keyword in message_lower for keyword in keywords):
                    preferences.append(category)
            
            # If no specific preferences found, look for general food terms
            if not preferences:
                general_terms = ['food', 'dish', 'meal', 'dinner', 'lunch', 'breakfast', 'eat', 'hungry']
                if any(term in message_lower for term in general_terms):
                    preferences = ['popular']  # Default to popular items
            
            # Find matching items
            matching_items = self.find_menu_items_by_preferences(preferences, max_items=3)
            
            if matching_items:
                # Generate AI descriptions for each item
                descriptions = self._generate_item_descriptions(matching_items, preferences, user_message)
                
                # Create engaging header based on preferences
                header = self._create_recommendation_header(preferences, user_message)
                
                response = f"{header}\n\n"
                
                for item, description in zip(matching_items, descriptions):
                    # Use actual menu item number instead of renumbering
                    response += f"{item['number']}. **{item['name']}** - GHS {item['price']}\n"
                    response += f"   {description}\n\n"
                
                response += "*💡 Simply send the number (e.g., '54') to order any of these dishes! 🛒*"
                return response
            else:
                return "I'd be happy to help you find something delicious! Could you tell me more about what you're looking for? For example:\n• Spicy dishes\n• Vegetarian options\n• High-protein meals\n• Quick appetizers\n\nOr just browse our full menu! 🍽️"
                
        except Exception as e:
            logger.error(f"Error generating smart recommendation: {str(e)}")
            return "I'd love to recommend something for you! Could you tell me what type of food you're in the mood for? 🌟"
    
    def _generate_item_descriptions(self, items: List[Dict], preferences: List[str], user_message: str) -> List[str]:
        """Generate AI descriptions for menu items based on user preferences"""
        try:
            # Create a simple prompt for generating descriptions
            preference_text = ", ".join(preferences) if preferences else "general"
            
            descriptions = []
            for item in items:
                # Create a contextual description based on item and preferences
                item_name = item['name']
                item_tags = item.get('tags', [])
                item_ingredients = item.get('ingredients', '')
                
                # Generate description based on preferences and item characteristics
                if 'spicy' in preferences and 'spicy' in item_tags:
                    descriptions.append(f"🌶️ {item_name} - Perfectly spiced with a kick that will satisfy your craving for heat! Packed with bold flavors and authentic spices.")
                elif 'vegetarian' in preferences and 'vegetarian' in item_tags:
                    descriptions.append(f"🥬 {item_name} - A delicious plant-based option that's both nutritious and flavorful. Made with fresh, wholesome ingredients.")
                elif 'protein' in preferences and 'high-protein' in item_tags:
                    descriptions.append(f"💪 {item_name} - High-protein and satisfying, perfect for fueling your day. Rich in nutrients and delicious!")
                elif 'seafood' in preferences and 'seafood' in item_tags:
                    descriptions.append(f"🐟 {item_name} - Fresh seafood prepared with care. Light, healthy, and bursting with ocean flavors.")
                elif 'healthy' in preferences and any(tag in item_tags for tag in ['healthy', 'light', 'low-carb']):
                    descriptions.append(f"🥗 {item_name} - A healthy choice that doesn't compromise on taste. Nutritious and delicious!")
                elif 'quick' in preferences and 'appetizer' in item_tags:
                    descriptions.append(f"⚡ {item_name} - Quick and satisfying, perfect for a light bite or starter. Ready in minutes!")
                elif 'filling' in preferences and 'main-course' in item_tags:
                    descriptions.append(f"🍽️ {item_name} - A hearty main course that will keep you satisfied. Generous portions with amazing flavors!")
                else:
                    # Default description based on item characteristics
                    if 'spicy' in item_tags:
                        descriptions.append(f"🔥 {item_name} - Spicy and flavorful, this dish packs a punch! Perfect for those who love bold tastes.")
                    elif 'vegetarian' in item_tags:
                        descriptions.append(f"🌱 {item_name} - A delicious vegetarian option made with fresh, quality ingredients.")
                    elif 'seafood' in item_tags:
                        descriptions.append(f"🌊 {item_name} - Fresh seafood prepared with authentic flavors. Light and delicious!")
                    else:
                        descriptions.append(f"✨ {item_name} - A crowd favorite with amazing flavors and perfect preparation.")
            
            return descriptions
            
        except Exception as e:
            logger.error(f"Error generating item descriptions: {str(e)}")
            # Fallback descriptions
            return [f"✨ {item['name']} - Delicious and perfectly prepared!" for item in items]
    
    def _create_recommendation_header(self, preferences: List[str], user_message: str) -> str:
        """Create an engaging header for recommendations based on user preferences"""
        if 'spicy' in preferences:
            return "🔥 *SPICY RECOMMENDATIONS*"
        elif 'vegetarian' in preferences:
            return "🥬 *VEGETARIAN DELIGHTS*"
        elif 'protein' in preferences:
            return "💪 *HIGH-PROTEIN OPTIONS*"
        elif 'seafood' in preferences:
            return "🐟 *FRESH SEAFOOD SELECTIONS*"
        elif 'healthy' in preferences:
            return "🥗 *HEALTHY CHOICES*"
        elif 'quick' in preferences:
            return "⚡ *QUICK & DELICIOUS*"
        elif 'filling' in preferences:
            return "🍽️ *HEARTY MEALS*"
        elif 'carbohydrate' in preferences:
            return "🍚 *CARB-LOVERS PARADISE*"
        else:
            return "🌟 *PERSONALIZED RECOMMENDATIONS*" 