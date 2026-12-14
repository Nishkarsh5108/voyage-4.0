"""Read-only client for the TBO Holidays Hotel API (staging), as documented at https://apidoc.tektravels.com/hotelnew/.

Only static-content and search methods are wrapped: CountryList, CityList, TBOHotelCodeList, HotelCodeList, HotelDetails,
Search. PreBook, Book, voucher and cancel methods are deliberately absent: they hold or create bookings.

Credentials are never in the repository. They are read from an env-style file (default `~/.tbo/hackathon.env`, override with
the TBO_ENV_FILE environment variable) with the keys TBO_HOTEL_URL, TBO_HOTEL_USER, TBO_HOTEL_PASS. Requests use HTTP Basic
auth over HTTPS (the docs require HTTPS; the http URL from the organisers is upgraded) and ask for gzip.
"""
from __future__ import annotations

import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

MAX_CODES_PER_SEARCH = 100  # documented limit: at most 100 hotel codes per Search request, chunks searched in parallel


def _load_env(path: str | os.PathLike | None = None) -> dict:
    p = Path(path or os.environ.get("TBO_ENV_FILE") or Path.home() / ".tbo" / "hackathon.env")
    if not p.exists():
        raise FileNotFoundError(f"TBO credentials file not found: {p} (see canon/tbo.py)")
    env = {}
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


class TBOError(RuntimeError):
    pass


class TBOHotelClient:
    def __init__(self, env_file=None, timeout: float = 60.0, https: bool = True):
        env = _load_env(env_file)
        base = env["TBO_HOTEL_URL"].rstrip("/")
        if https and base.startswith("http://"):
            base = "https://" + base[len("http://"):]
        self.base = base
        self.timeout = timeout
        self.s = requests.Session()
        self.s.auth = (env["TBO_HOTEL_USER"], env["TBO_HOTEL_PASS"])
        self.s.headers.update({"Accept-Encoding": "gzip, deflate", "Content-Type": "application/json"})
        self.calls = []  # (method, seconds, http status, bytes): request log for latency reporting; never holds credentials

    def __repr__(self):  # keep credentials out of any printed object
        return f"TBOHotelClient(base={self.base!r})"

    def _call(self, method: str, body: dict | None = None, get: bool = False) -> dict:
        url = f"{self.base}/{method}"
        t = time.perf_counter()
        r = self.s.get(url, timeout=self.timeout) if get else self.s.post(url, json=body or {}, timeout=self.timeout)
        dt = time.perf_counter() - t
        self.calls.append((method, dt, r.status_code, len(r.content)))
        if r.status_code != 200:
            raise TBOError(f"{method}: HTTP {r.status_code}: {r.text[:300]}")
        data = r.json()
        st = data.get("Status") or {}
        if isinstance(st, dict) and st.get("Code") not in (None, 200):
            raise TBOError(f"{method}: status {st.get('Code')} {st.get('Description')}")
        return data

    # static content
    def country_list(self) -> list[dict]:
        return self._call("CountryList", get=True).get("CountryList", [])

    def city_list(self, country_code: str) -> list[dict]:
        return self._call("CityList", {"CountryCode": country_code}).get("CityList", [])

    def tbo_hotel_codes(self, city_code: str | int) -> list[dict]:
        # CityCode must be a string; a JSON boolean IsDetailedResponse makes staging answer 400 (checked 14 Dec)
        return self._call("TBOHotelCodeList", {"CityCode": str(city_code)}).get("Hotels", [])

    def all_hotel_codes(self) -> list:
        return self._call("hotelcodelist", get=True).get("HotelCodes", [])

    def hotel_details(self, codes, rooms: bool = True, language: str = "EN") -> list[dict]:
        codes = ",".join(map(str, codes)) if not isinstance(codes, (str, int)) else str(codes)
        body = {"Hotelcodes": codes, "Language": language, "IsRoomDetailRequired": rooms}
        return self._call("Hoteldetails", body).get("HotelDetails", [])

    # availability
    def search(self, codes, check_in: str, check_out: str, adults: int = 2, nationality: str = "IN",
               response_time: float = 23.0, detailed: bool = True) -> list[dict]:
        codes = list(map(str, codes))
        if len(codes) > MAX_CODES_PER_SEARCH:
            raise ValueError(f"at most {MAX_CODES_PER_SEARCH} hotel codes per Search request")
        body = {"CheckIn": check_in, "CheckOut": check_out, "HotelCodes": ",".join(codes), "GuestNationality": nationality,
                "PaxRooms": [{"Adults": adults, "Children": 0, "ChildrenAges": None}], "ResponseTime": response_time,
                "IsDetailedResponse": detailed, "Filters": {"Refundable": False, "NoOfRooms": 0, "MealType": "All"}}
        try:
            return self._call("search", body).get("HotelResult", []) or []
        except TBOError as e:
            if "201" in str(e) or "No Available rooms" in str(e):  # no availability is an empty result, not a failure
                return []
            raise

    def search_city(self, codes, check_in: str, check_out: str, workers: int = 4, **kw) -> list[dict]:
        """The documented fan-out: chunks of 100 codes searched in parallel. Keep `workers` small on staging."""
        codes = list(map(str, codes))
        chunks = [codes[i:i + MAX_CODES_PER_SEARCH] for i in range(0, len(codes), MAX_CODES_PER_SEARCH)]
        with ThreadPoolExecutor(max_workers=workers) as ex:
            parts = list(ex.map(lambda c: self.search(c, check_in, check_out, **kw), chunks))
        return [h for p in parts for h in p]
