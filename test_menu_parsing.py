#!/usr/bin/env python3
from restaurant_bot import RestaurantBot

bot = RestaurantBot()
menu = bot.get_menu_pages()

print('All categories:', list(menu.keys()))
for cat, subcats in menu.items():
    print(f'Category: {cat}')
    for subcat, items in subcats.items():
        print(f'  Subcategory: {subcat}, Items: {len(items)}')
        for item in items[:3]:
            print(f'    {item}') 