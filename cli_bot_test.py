#!/usr/bin/env python3
from restaurant_bot import RestaurantBot

bot = RestaurantBot()
user_id = 'cli_test_user'

print("Welcome to the Restaurant Bot CLI Test!")
print("Type a number, command, or menu item. Type 'exit' to quit.\n")

# Start with a greeting
msg, buttons = bot.get_greeting(user_id)
print(msg)
if buttons:
    print('Buttons:', [f"{b['id']}: {b['title']}" for b in buttons])

while True:
    user_input = input("You: ").strip()
    if user_input.lower() in ('exit', 'quit', 'q'):
        print("Goodbye!")
        break
    response = bot.handle_guided_order_flow(user_id, user_input)
    if response is None:
        print("Bot: (No response, fallback to AI or unknown command)")
        continue
    if isinstance(response, tuple):
        msg, buttons = response
    else:
        msg = response
        buttons = []
    print(f"Bot: {msg}")
    if buttons:
        print('Buttons:', [f"{b['id']}: {b['title']}" for b in buttons]) 