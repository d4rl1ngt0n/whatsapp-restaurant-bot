#!/usr/bin/env python3

import re

def debug_menu_parsing():
    """Debug the menu parsing logic"""
    try:
        with open("restaurant_menu.txt", "r", encoding="utf-8") as f:
            lines = [line.strip() for line in f.readlines() if line.strip()]
        
        print(f"Total lines: {len(lines)}")
        print("First 20 lines:")
        for i, line in enumerate(lines[:20]):
            print(f"{i+1}: '{line}'")
        
        # Parse menu into hierarchical structure
        menu_structure = {}
        current_main_category = None
        current_subcategory = None
        current_items = []
        
        for i, line in enumerate(lines):
            print(f"\nProcessing line {i+1}: '{line}'")
            
            # Check for main category headers (all caps, no numbers, not in parentheses)
            if (line.isupper() and 
                not re.match(r'^\d+', line) and 
                not line.startswith('(') and 
                not line.startswith('Available') and
                'MENU' in line):
                print(f"  -> Main category detected: {line}")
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
                
            # Check for subcategory headers (title case, no numbers, not in parentheses, not main categories)
            elif (line.istitle() and 
                  not re.match(r'^\d+', line) and 
                  not line.startswith('(') and 
                  not line.startswith('Available') and
                  not line.isupper() and
                  current_main_category):
                print(f"  -> Subcategory detected: {line}")
                # Save previous subcategory items
                if current_subcategory and current_items:
                    if current_main_category not in menu_structure:
                        menu_structure[current_main_category] = {}
                    menu_structure[current_main_category][current_subcategory] = current_items
                    current_items = []
                current_subcategory = line.strip()
                    
            # Menu item line - parse the format "Item Name - Ghc Price"
            elif re.match(r'^[A-Za-z].*-\s*Ghc\s*\d+', line):
                print(f"  -> Menu item detected: {line}")
                # Extract item name and price
                match = re.match(r'(.+?)-\s*Ghc\s*([\d,]+)', line)
                if match:
                    item_name = match.group(1).strip()
                    price = f"Ghc {match.group(2)}"
                    current_items.append((item_name, price))
                    print(f"    -> Parsed: {item_name} - {price}")
                    
            # Handle special cases like "Ask server for available options"
            elif line.startswith('Ask server') or line.startswith('Price varies'):
                if current_items:  # Add to current items if we have a category
                    current_items.append((line.strip(), "Price varies"))
                    print(f"  -> Special item: {line}")
            else:
                print(f"  -> No match for line: {line}")
        
        # Add the last category
        if current_main_category and current_items:
            if current_main_category not in menu_structure:
                menu_structure[current_main_category] = {}
            if current_subcategory:
                menu_structure[current_main_category][current_subcategory] = current_items
            else:
                menu_structure[current_main_category]["items"] = current_items
        
        print(f"\nFinal menu structure:")
        for main_cat, subcats in menu_structure.items():
            print(f"  {main_cat}:")
            for subcat, items in subcats.items():
                print(f"    {subcat}: {len(items)} items")
                for item in items[:3]:  # Show first 3 items
                    print(f"      - {item[0]} - {item[1]}")
        
        return menu_structure
        
    except Exception as e:
        print(f"Error: {str(e)}")
        import traceback
        traceback.print_exc()
        return {}

if __name__ == "__main__":
    debug_menu_parsing() 