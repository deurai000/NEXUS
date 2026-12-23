import secrets
import time
from threading import Lock


class PairingManager:

    def __init__(self):
        self.token = None
        self.expires_at = 0
        self.requests = {}
        self.lock = Lock()

    def cleanup(self):
        now = time.time()

        expired = [
            request_id
            for request_id, data in self.requests.items()
            if data["expires_at"] <= now
        ]

        for request_id in expired:
            del self.requests[request_id]

    def generate(self, server_url):
        with self.lock:
            self.cleanup()

            self.token = secrets.token_urlsafe(32)
            self.expires_at = time.time() + 120

            return {
                "application": "NEXUS",
                "version": 1,
                "server": server_url,
                "token": self.token,
                "expires_at": int(self.expires_at),
            }

    def create_request(self, token, device_name):
        with self.lock:
            self.cleanup()

            if not isinstance(token, str) or not token.isascii():
                return None

            if not isinstance(device_name, str):
                return None

            device_name = device_name.strip()

            if not device_name or len(device_name) > 64 or not device_name.isprintable():
                return None

            if not self.token:
                return None

            if time.time() >= self.expires_at:
                return None

            if not secrets.compare_digest(self.token, token):
                return None

            request_id = secrets.token_urlsafe(32)
            request_secret = secrets.token_urlsafe(32)

            self.requests[request_id] = {
                "device_name": device_name,
                "secret": request_secret,
                "status": "pending",
                "expires_at": time.time() + 180,
            }

            self.token = None
            self.expires_at = 0

            return {"request_id": request_id, "request_secret": request_secret}

    def get_pending_requests(self):
        with self.lock:
            self.cleanup()

            return [
                {"request_id": request_id, "device_name": data["device_name"]}
                for request_id, data in self.requests.items()
                if data["status"] == "pending"
            ]

    def decide(self, request_id, approved, read_only=False):
        with self.lock:
            self.cleanup()

            data = self.requests.get(request_id)

            if not data or data["status"] != "pending":
                return False

            data["read_only"] = read_only
            data["status"] = "approved" if approved else "rejected"

            return True

    def get_status(self, request_id, request_secret):
        with self.lock:
            self.cleanup()

            data = self.requests.get(request_id)

            if not data or not isinstance(request_secret, str) or not request_secret.isascii():
                return "invalid"

            if not secrets.compare_digest(data["secret"], request_secret):
                return "invalid"

            return data["status"]

    def consume_approved(self, request_id, request_secret):
        with self.lock:
            self.cleanup()

            data = self.requests.get(request_id)

            if not data or not isinstance(request_secret, str) or not request_secret.isascii():
                return None

            if not secrets.compare_digest(data["secret"], request_secret):
                return None

            if data["status"] != "approved":
                return None

            device_name = data["device_name"]

            del self.requests[request_id]

            return device_name, data["read_only"]
