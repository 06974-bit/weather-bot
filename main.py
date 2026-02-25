import os
import requests
import sqlite3
import pandas as pd
from fastapi import FastAPI
from datetime import datetime

OPENWEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY")
LINE_CHANNEL_ACCESS_TOKEN = os.getenv("LINE_CHANNEL_ACCESS_TOKEN")
USER_ID = os.getenv("LINE_USER_ID")
CITY = "Bangkok"

app = FastAPI()

# =========================
# DATABASE
# =========================
def init_db():
    conn = sqlite3.connect("weather.db")
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS weather_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT,
            rain_probability REAL,
            rain_actual INTEGER
        )
    """)
    conn.commit()
    conn.close()

init_db()

# =========================
# WEATHER
# =========================
def get_weather():
    url = f"https://api.openweathermap.org/data/2.5/forecast?q={CITY}&appid={OPENWEATHER_API_KEY}&units=metric"
    res = requests.get(url, timeout=10)
    res.raise_for_status()
    data = res.json()

    rain_prob = data["list"][0]["pop"] * 100
    weather_desc = data["list"][0]["weather"][0]["main"].lower()
    rain_actual = 1 if "rain" in weather_desc else 0

    return rain_prob, rain_actual

# =========================
# SAVE
# =========================
def save_weather(rain_prob, rain_actual):
    conn = sqlite3.connect("weather.db")
    c = conn.cursor()
    c.execute("""
        INSERT INTO weather_history (timestamp, rain_probability, rain_actual)
        VALUES (?, ?, ?)
    """, (datetime.now().isoformat(), rain_prob, rain_actual))
    conn.commit()
    conn.close()

# =========================
# THRESHOLD
# =========================
def calculate_best_threshold():
    conn = sqlite3.connect("weather.db")
    df = pd.read_sql_query("SELECT * FROM weather_history", conn)
    conn.close()

    if len(df) < 20:
        return 70

    df["range"] = pd.cut(df["rain_probability"], bins=[0,30,50,70,100])
    grouped = df.groupby("range")["rain_actual"].mean()
    best_range = grouped.idxmax()
    return best_range.left

# =========================
# PUSH MESSAGE
# =========================
def push_line_message(text):
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {LINE_CHANNEL_ACCESS_TOKEN}"
    }

    body = {
        "to": USER_ID,
        "messages": [{"type": "text", "text": text}]
    }

    requests.post(
        "https://api.line.me/v2/bot/message/push",
        headers=headers,
        json=body
    )

# =========================
# MAIN JOB
# =========================
def run_weather_job():
    rain_prob, rain_actual = get_weather()
    save_weather(rain_prob, rain_actual)
    threshold = calculate_best_threshold()

    if rain_prob >= threshold:
        message = f"☔ วันนี้โอกาสฝนตก {rain_prob:.0f}%\nแนะนำพกร่ม"
    else:
        message = f"🌤 วันนี้โอกาสฝนตก {rain_prob:.0f}%\nอากาศปกติ"

    push_line_message(message)

# =========================
# HEALTH CHECK
# =========================
@app.get("/")
def home():
    return {"status": "running"}

# =========================
# CRON ENTRY POINT
# =========================
if __name__ == "__main__":
    run_weather_job()