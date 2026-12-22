from locust import HttpUser, task, between


class NexusUser(HttpUser):
    wait_time = between(1, 3)

    @task
    def unpaired_health_check(self):
        with self.client.get("/api/health", catch_response=True, allow_redirects=False) as response:
            if response.status_code == 401:
                response.success()
            else:
                response.failure("Expected a pairing challenge")
