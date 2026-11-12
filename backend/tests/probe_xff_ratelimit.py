"""Probe: is the per-IP rate limit keyed on a client-supplied X-Forwarded-For? Uses /auth/signup (30/min) with rejected gmail bodies."""
import os
import requests

API = os.environ["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
body = {"email": "probe_it17@gmail.com", "password": "Test1234!", "display_name": "Probe Person"}
codes = [requests.post(f"{API}/auth/signup", json=body, headers={"X-Forwarded-For": "198.51.100.7"}, timeout=20).status_code for _ in range(31)]
print("spoofA codes tail:", codes[-3:])
other = requests.post(f"{API}/auth/signup", json=body, headers={"X-Forwarded-For": "198.51.100.8"}, timeout=20).status_code
plain = requests.post(f"{API}/auth/signup", json=body, timeout=20).status_code
print("spoofB:", other, "no header:", plain)
