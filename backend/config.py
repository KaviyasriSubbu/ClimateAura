import os
from dotenv import load_dotenv

# Load .env file from the backend folder
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
env_path = os.path.join(BASE_DIR, ".env")
load_dotenv(env_path)

OPENWEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY", "")

if not OPENWEATHER_API_KEY:
    print("[WARNING] OPENWEATHER_API_KEY is not set. API calls will fail.")
