#!/usr/bin/env python3

import re

def number_menu_items(input_file, output_file):
    with open(input_file, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    
    numbered_lines = []
    item_number = 1
    item_pattern = re.compile(r'^[A-Za-z].*-\s*Ghc\s*\d+')
    
    for line in lines:
        stripped = line.strip()
        # Only number lines that look like menu items
        if item_pattern.match(stripped):
            # Remove any existing leading numbers
            new_line = re.sub(r'^\d+\.\s*', '', stripped)
            numbered_lines.append(f"{item_number}. {new_line}\n")
            item_number += 1
        else:
            numbered_lines.append(line)
    
    with open(output_file, 'w', encoding='utf-8') as f:
        f.writelines(numbered_lines)
    print(f"Numbered menu written to {output_file}. Total items: {item_number-1}")

if __name__ == "__main__":
    number_menu_items('restaurant_menu.txt', 'restaurant_menu_numbered.txt') 