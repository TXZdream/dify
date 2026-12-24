import os
from threading import Barrier
from unittest import TestCase, main
from unittest.mock import patch

import fc_warm


class WarmupTests(TestCase):
    @patch("fc_warm.HTTPSConnection")
    def test_no_untrusted_targets(self, connect):
        for url in ("https://example.org/health", "https://user@f.cn-shenzhen-vpc.fcapp.run/health",
                    "https://f.cn-shenzhen-vpc.fcapp.run/health?token=1", "http://f.cn-shenzhen-vpc.fcapp.run/health"):
            fc_warm.probe(0, url)
        connect.assert_not_called()

    @patch("fc_warm.HTTPSConnection")
    @patch.dict(os.environ, DIFY_WARMUP_ENDPOINTS='["https://a.cn-shenzhen-vpc.fcapp.run/health",'
                '"https://b.cn-shenzhen-vpc.fcapp.run/readyz"]')
    def test_parallel_get(self, connect):
        barrier = Barrier(3, timeout=5)
        def request(method, path):
            self.assertEqual(method, "GET")
            barrier.wait()
        connect.return_value.request.side_effect = request
        connect.return_value.getresponse.return_value.status = 200
        fc_warm.main()
        barrier.wait()
        self.assertEqual(connect.call_count, 2)


if __name__ == "__main__":
    main()
