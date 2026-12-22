"""Deterministic Haversine ETA model; not a real routing system."""
import math

SPEED_KMH = 18.0


def distance_km(lat1, lng1, lat2, lng2):
    a, b = math.radians(lat1), math.radians(lat2)
    dlat, dlng = b - a, math.radians(lng2 - lng1)
    value = math.sin(dlat / 2)**2 + math.cos(a) * math.cos(b) * math.sin(dlng / 2)**2
    return 6371 * 2 * math.asin(math.sqrt(min(1.0, max(0.0, value))))


def delivery_eta(profile, restaurant, prep_minutes):
    distance = distance_km(profile.lat, profile.lng, restaurant.lat, restaurant.lng)
    travel = math.ceil(distance / SPEED_KMH * 60)
    return prep_minutes + travel, round(distance, 2)
