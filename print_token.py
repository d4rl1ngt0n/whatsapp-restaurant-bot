from dotenv import load_dotenv
load_dotenv()
import os
print("TOKEN:", os.getenv("META_ACCESS_TOKEN"))