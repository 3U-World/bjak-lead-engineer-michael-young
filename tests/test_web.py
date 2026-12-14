import json
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

from assistant.web import Handler, ask_dict, parse_multipart


class WebTests(unittest.TestCase):
    def test_staff_question_cites_the_conflict(self):
        payload = ask_dict("Are you a Staff Software Engineer?")
        ids = [source["id"] for source in payload["sources"]]
        self.assertIn("conflict.title", ids)
        self.assertIn("hdr.title", ids)
        self.assertFalse(payload["refused"])
        self.assertEqual(payload["fallback"], None)
        self.assertEqual(payload["loaded"]["resume"], "worked example")

    def test_compensation_cites_nothing(self):
        payload = ask_dict("What was your compensation at Netflix?")
        self.assertTrue(payload["refused"])
        self.assertEqual(payload["sources"], [])
        self.assertEqual(payload["fallback"], "absent")
        self.assertNotIn("32%", payload["answer"])

    def test_multipart_round_trip(self):
        boundary = "----webtest"
        body = (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="question"\r\n\r\n'
            "What was your compensation at Netflix?\r\n"
            f"--{boundary}--\r\n"
        ).encode()
        fields = parse_multipart(body, boundary)
        self.assertEqual(fields["question"], "What was your compensation at Netflix?")

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        port = server.server_address[1]
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/") as response:
                page = response.read().decode("utf-8")
            self.assertIn("Interview assistant", page)
            request = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/ask",
                data=body,
                headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
            )
            with urllib.request.urlopen(request) as response:
                payload = json.loads(response.read().decode("utf-8"))
            self.assertTrue(payload["refused"])
            self.assertEqual(payload["sources"], [])
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
