import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timezone
from yujian_wake import EVENT, WakeEngine, WakeError


def at(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat()


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.now = 1800000000.0
        self.path = Path(self.temp.name) / "state.json"
        self.engine = WakeEngine(self.path, clock=lambda: self.now)

    def arrange(self):
        self.engine.resume()
        self.engine.schedule(at(self.now + 30))
        self.now += 30
        event = self.engine.tick()
        self.engine.delivery_result(event["data"]["wake_id"], 202)
        return event["data"]["wake_id"]

    def test_silent_and_reschedule(self):
        wake_id = self.arrange()
        result = self.engine.decide(wake_id, "silent", next_at=at(self.now + 120))
        self.assertFalse(result["may_contact"])
        self.assertEqual(result["next_at"], at(self.now + 120).replace("+00:00", "Z"))
        with self.assertRaises(WakeError):
            self.engine.decide(wake_id, "contact")

    def test_one_contact_after_delivery(self):
        wake_id = self.arrange()
        result = self.engine.decide(wake_id, "contact")
        self.assertTrue(result["may_contact"])
        self.assertIsNone(self.engine.status()["plan"])
        with self.assertRaises(WakeError):
            self.engine.decide(wake_id, "contact")

    def test_delivery_retry_no_new_id(self):
        self.engine.resume()
        self.engine.schedule(at(self.now + 30))
        self.now += 30
        first = self.engine.tick()
        self.assertEqual(first["event"], EVENT)
        self.engine.delivery_result(first["data"]["wake_id"], 503)
        self.assertIsNone(self.engine.tick())
        self.now += 15
        second = self.engine.tick()
        self.assertEqual(first["data"], second["data"])
        self.engine.delivery_result(second["data"]["wake_id"], 200)
        self.assertIsNone(self.engine.tick())

    def test_pause_and_no_replay(self):
        self.engine.resume()
        self.engine.schedule(at(self.now + 30))
        self.engine.pause()
        self.now += 30
        self.engine.resume()
        self.assertIsNone(self.engine.tick())

    def test_expired_dropped(self):
        self.engine.resume()
        self.engine.schedule(at(self.now + 30))
        self.now += 331
        self.assertIsNone(self.engine.tick())
        self.assertIsNone(self.engine.status()["plan"])

    def test_restart_persistence(self):
        wake_id = self.arrange()
        restored = WakeEngine(self.path, clock=lambda: self.now)
        self.assertTrue(restored.decide(wake_id, "silent")["accepted"])
        with self.assertRaises(WakeError):
            restored.decide(wake_id, "silent")

    def test_throttle_contact(self):
        first = self.arrange()
        self.assertTrue(self.engine.decide(first, "contact", next_at=at(self.now + 60))["may_contact"])
        self.now += 60
        event = self.engine.tick()
        self.engine.delivery_result(event["data"]["wake_id"], 200)
        self.assertFalse(self.engine.decide(event["data"]["wake_id"], "contact")["may_contact"])

    def test_validation(self):
        with self.assertRaises(WakeError):
            self.engine.schedule(at(self.now + 30))  # paused
        self.engine.resume()
        with self.assertRaises(WakeError):
            self.engine.schedule("2027-01-01T12:00:00")  # missing timezone


if __name__ == "__main__":
    unittest.main()
