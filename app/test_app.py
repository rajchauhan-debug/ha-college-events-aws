import unittest
from app import app


class EventsAppTestCase(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_health_endpoint(self):
        res = self.client.get("/health")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"healthy", res.data)

    def test_home_page_loads(self):
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"College Fest 2026", res.data)


if __name__ == "__main__":
    unittest.main()