import os, json, time
from playwright.sync_api import sync_playwright
from google import genai
from google.genai import types
import firebase_admin
from firebase_admin import credentials, firestore

# إحداثيات مأرب وحدود الصورة
CENTER_LAT, CENTER_LON, ZOOM = 15.462, 45.325, 9
BBOX = {"north": 16.35, "south": 14.55, "west": 44.20, "east": 46.45}

LAYERS = {
    "rain": f"https://windy.com,{CENTER_LAT},{CENTER_LON},{ZOOM}",
    "thunder": f"https://windy.com,{CENTER_LAT},{CENTER_LON},{ZOOM}",
    "clouds": f"https://windy.com,{CENTER_LAT},{CENTER_LON},{ZOOM}",
    "rainAccu": f"https://windy.comAccu,{CENTER_LAT},{CENTER_LON},{ZOOM}"
}

ai_client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))
cred = credentials.Certificate(json.loads(os.environ.get("FIREBASE_CREDENTIALS")))
firebase_admin.initialize_app(cred)
db = firestore.client()

def run():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_context(viewport={"width": 1280, "height": 720}).new_page()

        for name, url in LAYERS.items():
            try:
                page.goto(url, wait_until="networkidle", timeout=60000)
                time.sleep(6)
                page.evaluate("document.querySelectorAll('#search, #rhpane, #bottom, #logo').forEach(e => e.style.display = 'none')")
                time.sleep(1)
                img_bytes = page.screenshot()

                prompt = f"""حلل صورة طقس ({name}). حدود الصورة: شمال {BBOX['north']}, جنوب {BBOX['south']}, غرب {BBOX['west']}, شرق {BBOX['east']}.
                استخرج أماكن الظاهرة فقط بصيغة GeoJSON FeatureCollection صالحة 100%.
                للبرق 'thunder' استخدم Point. لباقي الطبقات استخدم Polygon مع تحديد intensity (خفيف، متوسط، غزير) في properties. إذا كانت صافية أرجع features فارغة."""

                res = ai_client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=[types.Part.from_bytes(data=img_bytes, mime_type="image/png"), prompt],
                    config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.1)
                )
                
                db.collection("weather_layers").document(name).set({
                    "geojson_string": res.text,
                    "updated_at": firestore.SERVER_TIMESTAMP
                })
                print(f"✅ تم تحديث {name}")
            except Exception as e:
                print(f"❌ خطأ في {name}: {e}")
        browser.close()

if __name__ == "__main__":
    run()
  
