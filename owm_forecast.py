"""Hourly forecast built from the free OpenWeatherMap endpoints.

One Call 2.5 was shut down in 2024 and One Call 3.0 needs its own subscription.
The free plan offers the current weather and a forecast in 3-hour steps, so the
hours in between are interpolated. The result has the same layout as the
"hourly" list of the One Call API.
"""
import time

import requests

BASE_URL = "https://api.openweathermap.org/data/2.5/"
HOUR = 3600


def get_hourly(latitude, longitude, api_key, units=None, hours=13):
    """Return {"hourly": [...]}, where item 0 is the current hour.

    13 hours: at 12 o'clock the clock can also ask for the hour 12 hours ahead.
    """
    params = {"lat": latitude, "lon": longitude, "appid": api_key}
    if units:
        params["units"] = units

    current = _fetch("weather", params)
    # 3-hour steps: enough to pass the last hour, plus one spare
    forecast = _fetch("forecast", dict(params, cnt=hours // 3 + 2))
    return {"hourly": build_hourly(current, forecast["list"], time.time(), hours)}


def _fetch(endpoint, params):
    res = requests.get(BASE_URL + endpoint, params=params, timeout=15)
    if not res.ok:
        # Not raise_for_status(): that would print the API key in the error
        raise requests.HTTPError(
            f"OpenWeatherMap '{endpoint}': {res.status_code} {res.text}", response=res)
    return res.json()


def build_hourly(current, slots, now, hours):
    slots = [slot for slot in slots if slot["dt"] > current["dt"]]
    points = [current] + slots
    first_hour = int(now // HOUR) * HOUR

    hourly = []
    for i in range(hours):
        dt = first_hour + i * HOUR
        # Rain and probability of a slot apply to the 3 hours before its "dt"
        slot = next((s for s in slots if s["dt"] > dt), slots[-1])
        item = {
            "dt": dt,
            "temp": _interpolate(points, dt, "main", "temp"),
            "feels_like": _interpolate(points, dt, "main", "feels_like"),
            "wind_speed": _interpolate(points, dt, "wind", "speed"),
            "pop": slot.get("pop", 0),
            "weather": current["weather"] if i == 0 else _day_or_night(slot["weather"], dt, current),
        }
        rain = slot.get("rain", {}).get("3h")
        if rain:
            item["rain"] = {"1h": round(rain / 3, 2)}
        hourly.append(item)
    return hourly


def _day_or_night(weather, dt, current):
    """Set the last letter of the icon code ("d" or "n") for this hour.

    The letter of a slot belongs to its own "dt", up to 3 hours later.
    """
    sun = current.get("sys", {})
    sunrise, sunset = sun.get("sunrise"), sun.get("sunset")
    if not sunrise or not sunset:  # polar day or night
        return weather
    # Today's times are close enough for the first hours of tomorrow
    is_day = (dt - sunrise) % (24 * HOUR) < sunset - sunrise
    letter = "d" if is_day else "n"
    return [dict(item, icon=item["icon"][:-1] + letter) for item in weather]


def _interpolate(points, dt, group, key):
    if dt <= points[0]["dt"]:
        return points[0][group][key]
    for a, b in zip(points, points[1:]):
        if dt <= b["dt"]:
            part = (dt - a["dt"]) / (b["dt"] - a["dt"])
            return round(a[group][key] + part * (b[group][key] - a[group][key]), 2)
    return points[-1][group][key]
