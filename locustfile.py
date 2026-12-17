from locust import HttpUser, task, between


class NexusUser(HttpUser):
    wait_time = between(1, 3)

    @task
    def health_check(self):
        with self.client.get("/api/health", catch_response=True) as response:
            if response.status_code != 200:
                response.failure("Server unavailable")
            elif response.json().get("status") != "online":
                response.failure("Unexpected response")
