import unittest
from forge.world_bench import stats

class BenchmarkTests(unittest.TestCase):
    def test_nearest_rank_includes_slowest_sample(self):
        s=stats(list(range(1,21)))
        self.assertEqual((s["p95_ms"],s["p99_ms"],s["median_ms"]),(19,20,10.5))
        self.assertIsNone(stats([]))

if __name__=="__main__":unittest.main()
