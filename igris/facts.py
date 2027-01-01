"""Things that need no thinking and no helper: the weather, straight from a free weather service (open-meteo.com, no key),
and the first video for some words."""
import gzip
import json
import re
import time
import urllib.request
from urllib.parse import quote, quote_plus

_SKY = {0: "clear sky", 1: "mostly clear", 2: "some clouds", 3: "cloudy", 45: "fog", 48: "fog", 51: "light drizzle", 53: "drizzle", 55: "drizzle", 56: "icy drizzle", 57: "icy drizzle", 61: "light rain", 63: "rain",
        65: "heavy rain", 66: "icy rain", 67: "icy rain", 71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow", 80: "light showers", 81: "showers", 82: "heavy showers", 85: "snow showers", 86: "snow showers",
        95: "a thunderstorm", 96: "a thunderstorm with hail", 97: "a heavy thunderstorm", 99: "a thunderstorm with hail"}
_kept = {}  # place -> (time, words)


def weather(place: str, lines) -> str:
    """The weather in two sentences. Raises OSError when the service cannot be reached."""
    place = " ".join(place.split())[:80]
    at, words = _kept.get(place.lower(), (0, ""))
    if time.time() - at < 900:
        return words

    def get(url):
        try:
            code, _, data = lines.ask(url, {"User-Agent": "Igris/3"}, None, 2.5)
        except OSError:  # nearly always there in half a second, so a second try is quicker than a long wait
            code, _, data = lines.ask(url, {"User-Agent": "Igris/3"}, None, 6)
        if code != 200:
            raise OSError("the weather service did not answer")
        return json.loads(data)
    name, *rest = [p.strip() for p in re.split(r",| in ", place) if p.strip()] or [""]
    found = get(f"https://geocoding-api.open-meteo.com/v1/search?name={quote(name)}&count=10&language=en&format=json").get("results") or []
    wish = " ".join(rest).lower()
    here = next((r for r in found if wish and any(wish in str(r.get(k, "")).lower() for k in ("country", "admin1", "admin2", "country_code"))), found[0] if found else None)
    if not here:
        return f"I found no place named {place} for the weather."
    d = get(f"https://api.open-meteo.com/v1/forecast?latitude={here['latitude']}&longitude={here['longitude']}&current=temperature_2m,apparent_temperature,weather_code"
            "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max&timezone=auto&forecast_days=2")
    now, day = d["current"], d["daily"]
    feels = f", it feels like {now['apparent_temperature']:.0f}" if abs(now["apparent_temperature"] - now["temperature_2m"]) > 2.5 else ""
    rain = lambda i: f", {day['precipitation_probability_max'][i]}% chance of rain" if day["precipitation_probability_max"][i] is not None else ""
    words = (f"{here['name']}, {here.get('country', '')}: {now['temperature_2m']:.0f} degrees now, {_SKY.get(now['weather_code'], 'mixed weather')}{feels}. "
             f"Today {day['temperature_2m_min'][0]:.0f} to {day['temperature_2m_max'][0]:.0f} degrees{rain(0)}. "
             f"Tomorrow {day['temperature_2m_min'][1]:.0f} to {day['temperature_2m_max'][1]:.0f} degrees{rain(1)}, {_SKY.get(day['weather_code'][1], 'mixed weather')}.")
    _kept[place.lower()] = time.time(), words
    return words


def video(what: str):
    """(address, True) of the first video for these words, or (the list of videos, False) when it cannot be found out quickly."""
    found = "https://www.youtube.com/results?search_query=" + quote_plus(what)
    try:
        req = urllib.request.Request(found, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Accept-Language": "en", "Accept-Encoding": "gzip"})
        with urllib.request.urlopen(req, timeout=4) as r:
            data = r.read(4_000_000)
            page = (gzip.decompress(data) if r.headers.get("Content-Encoding") == "gzip" else data).decode("utf-8", "replace")
        m = re.search(r'"videoRenderer":\{"videoId":"([\w-]{11})"', page)
        return (f"https://www.youtube.com/watch?v={m[1]}", True) if m else (found, False)
    except (OSError, EOFError, ValueError):
        return found, False
