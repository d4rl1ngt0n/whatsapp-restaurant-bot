#!/usr/bin/env python3
from restaurant_bot import RestaurantBot

bot = RestaurantBot()
user_id = 'test_user_1'

# 1. Show main categories
msg, buttons = bot.show_main_categories(user_id)
print('--- Main Categories ---')
print(msg)
print('Buttons:', buttons)

# 2. User selects MAIN MENU (let's assume it's category 2)
cat_index = 2
msg, buttons = bot.show_category_items(user_id, cat_index)
print(f'\n--- User selects category {cat_index} ---')
print(msg)
print('Buttons:', buttons)

# 3. User selects item 15 (Spring Rolls)
item_number = '15'
msg, buttons = bot.select_item(user_id, item_number)
print(f'\n--- User selects item {item_number} ---')
print(msg)
print('Buttons:', buttons)

# 4. User chooses quantity 2
quantity = 2
msg, buttons = bot.add_item_to_cart(user_id, quantity)
print(f'\n--- User adds {quantity} to cart ---')
print(msg)
print('Buttons:', buttons)

# 5. Show cart
msg, buttons = bot.show_cart(user_id)
print('\n--- Cart Review ---')
print(msg)
print('Buttons:', buttons) 