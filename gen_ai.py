import google.generativeai as genai
import os
from dotenv import load_dotenv
import re
import json as pyjson
import logging

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# Load environment variables and configure the Gemini API key
load_dotenv()
try:
    genai.configure(api_key=os.getenv('GEMINI_API_KEY'))
    logging.info("Gemini API configured successfully.")
except Exception as e:
    logging.error(f"Error configuring Gemini API: {e}")

def parse_natural_language_query(query: str) -> dict:
    """
    Parses a natural language query to extract parameters for a Vehicle Routing Problem (VRP).
    """
    logging.info(f"Received query for AI parsing: '{query}'")
    prompt = f"""
Analyze the user's transportation request and extract the specified parameters into a structured JSON object.

**Instructions:**
1.  **Geocode Locations:** You MUST find and include the geographical coordinates in the format [latitude, longitude] for the source and all destination locations.
2.  **Strict JSON Format:** Your output must be ONLY a single, valid JSON object. Do not include markdown formatting or any text before or after the JSON.
3.  **Use Defined Keys:** Adhere strictly to the keys and structure defined below.
4.  **Handle Missing Information:** If a value is not mentioned, use a sensible default (e.g., 1 for num_vehicles) or an empty value (e.g., [] for lists). Do not omit keys.

**JSON Structure and Keys:**
- "source": (object) The starting location.
    - "name": (string) The name of the location.
    - "coords": (list of two numbers) The [latitude, longitude].
- "destinations": (list of objects) Each object must contain:
    - "name": (string) The name of the destination.
    - "coords": (list of two numbers) The [latitude, longitude].
- "loads": (list of numbers) The load/weight for each corresponding destination. Must be the same length as "destinations". Use 0 if no load is specified.
- "fleet": (object) An object describing the vehicle fleet.
    - "num_vehicles": (number) The total number of vehicles mentioned. Default to 1 if not specified.
    - "capacities": (list of numbers) The capacity for each vehicle. The list length must match "num_vehicles". Default to [1500] if not specified.
- "constraints": (list of strings) Any other routing constraints mentioned.

**Example 1 (Multi-Vehicle):**
User Request: "Plan a delivery from Ernakulam to Alappuzha (50kg) and Kollam (20kg). Use two vans, one can hold 100kg and the other 80kg."
Expected JSON Output:
{{
  "source": {{ "name": "Ernakulam", "coords": [9.9816, 76.2999] }},
  "destinations": [
    {{ "name": "Alappuzha", "coords": [9.4981, 76.3388] }},
    {{ "name": "Kollam", "coords": [8.8932, 76.6141] }}
  ],
  "loads": [50, 20],
  "fleet": {{
    "num_vehicles": 2,
    "capacities": [100, 80]
  }},
  "constraints": []
}}

**Example 2 (Single Vehicle):**
User Request: "Take me from Mavelikara to Trivandrum with a 10kg load."
Expected JSON Output:
{{
  "source": {{ "name": "Mavelikara", "coords": [9.2475, 76.5428] }},
  "destinations": [
    {{ "name": "Trivandrum", "coords": [8.5241, 76.9366] }}
  ],
  "loads": [10],
  "fleet": {{
    "num_vehicles": 1,
    "capacities": [1500]
  }},
  "constraints": []
}}

---
User Request: {query}
"""
    try:
        model = genai.GenerativeModel('models/gemini-1.5-flash-latest')
        response = model.generate_content([prompt])
        logging.info(f"Raw AI response received.")
        # Using regex to extract the JSON block robustly
        match = re.search(r'```json\s*(\{.*?\})\s*```', response.text, re.DOTALL)
        if not match:
            match = re.search(r'(\{.*?\})', response.text, re.DOTALL)

        if match:
            json_str = match.group(1)
            try:
                result = pyjson.loads(json_str)
                logging.info(f"Successfully parsed JSON from AI response: {result}")
            except pyjson.JSONDecodeError as json_err:
                logging.error(f"JSONDecodeError while parsing AI response: {json_err}")
                result = {"error": f"Could not parse JSON from the AI response. Error: {json_err}", "raw_response": response.text}
        else:
            logging.warning("Could not find a JSON block in the AI response.")
            result = {"error": "Could not parse JSON from the AI response.", "raw_response": response.text}
    except Exception as e:
        logging.error(f"An error occurred while communicating with the Gemini API: {e}")
        result = {"error": f"An error occurred while communicating with the Gemini API: {str(e)}"}
    return result