import unittest

from ratelimit import TokenBucket


class FakeClock:
    def __init__(self, now=100.0):
        self.now = now

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class TokenBucketTest(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()

    def bucket(self, capacity=3, rate=1.0):
        return TokenBucket(capacity, rate, clock=self.clock)

    def test_starts_full_and_takes_exactly_capacity(self):
        b = self.bucket(capacity=3)
        self.assertEqual(b.available(), 3)
        self.assertTrue(b.try_acquire(3))
        self.assertFalse(b.try_acquire())

    def test_acquire_exactly_available_after_refill(self):
        b = self.bucket(capacity=2, rate=2.0)
        self.assertTrue(b.try_acquire(2))
        self.clock.advance(0.5)
        self.assertTrue(b.try_acquire(1))
        self.assertAlmostEqual(b.available(), 0)

    def test_failed_acquire_takes_nothing(self):
        b = self.bucket(capacity=3)
        self.assertTrue(b.try_acquire(2))
        self.assertFalse(b.try_acquire(2))
        self.assertAlmostEqual(b.available(), 1)
        self.assertTrue(b.try_acquire(1))

    def test_refill_is_capped(self):
        b = self.bucket(capacity=3, rate=1.0)
        b.try_acquire(1)
        self.clock.advance(1000)
        self.assertEqual(b.available(), 3)
        self.assertTrue(b.try_acquire(3))
        self.assertFalse(b.try_acquire(1))

    def test_fractional_refill(self):
        b = self.bucket(capacity=5, rate=2.0)
        b.try_acquire(5)
        self.clock.advance(0.25)
        self.assertAlmostEqual(b.available(), 0.5)
        self.assertFalse(b.try_acquire(1))

    def test_wait_time(self):
        b = self.bucket(capacity=4, rate=2.0)
        self.assertEqual(b.wait_time(4), 0.0)
        b.try_acquire(4)
        self.assertAlmostEqual(b.wait_time(1), 0.5)
        self.clock.advance(0.5)
        self.assertAlmostEqual(b.wait_time(3), 1.0)
        self.assertAlmostEqual(b.available(), 1.0)

    def test_n_out_of_range(self):
        b = self.bucket(capacity=3)
        for n in (0, -1, 4):
            with self.assertRaises(ValueError):
                b.try_acquire(n)
            with self.assertRaises(ValueError):
                b.wait_time(n)

    def test_constructor_errors(self):
        with self.assertRaises(ValueError):
            TokenBucket(0, 1.0, clock=self.clock)
        with self.assertRaises(ValueError):
            TokenBucket(1, 0, clock=self.clock)


if __name__ == "__main__":
    unittest.main()
