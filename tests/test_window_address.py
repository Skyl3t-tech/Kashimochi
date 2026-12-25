"""The window keeps its address from one start to the next, so what it remembers (localStorage) isn't lost."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import kmtest
import server

ROOT = kmtest.ROOT  # (kmtest puts app/ on the path)


class WindowAddress(unittest.TestCase):
    def test_same_port_next_time_unless_taken(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(server, "DATA", Path(d)):
            a = server.window_server()
            port = a.server_address[1]
            b = server.window_server()  # another copy is open: any other port, and the kept one stays
            self.assertNotEqual(b.server_address[1], port)
            a.server_close()
            b.server_close()
            c = server.window_server()
            self.assertEqual(c.server_address[1], port)
            c.server_close()
            (Path(d) / "window-port.txt").write_text("rubbish", encoding="ascii")
            d1 = server.window_server()
            self.assertEqual((Path(d) / "window-port.txt").read_text(), str(d1.server_address[1]))
            d1.server_close()


if __name__ == "__main__":
    unittest.main()
