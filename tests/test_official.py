import io
import unittest
from email.message import Message

from official import OTA_SIZE, read_range


class Response(io.BytesIO):
    def __init__(self, status, content_range, body=b"abc"):
        super().__init__(body)
        self.status = status
        self.headers = Message()
        self.headers["Content-Range"] = content_range
        self.bytes_read = 0

    def read(self, n=-1):
        data = super().read(n)
        self.bytes_read += len(data)
        return data


class PartialDownloadTests(unittest.TestCase):
    def read(self, response):
        def open_url(request, timeout):
            self.assertEqual(request.get_header("Range"), "bytes=0-2")
            return response
        return read_range(open_url, "cdnorg.d.miui.com", 0, 3)

    def test_server_ignores_range(self):
        response = Response(200, "")
        with self.assertRaises(ValueError):
            self.read(response)
        self.assertEqual(response.bytes_read, 0)

    def test_wrong_object_length(self):
        response = Response(206, "bytes 0-2/999")
        with self.assertRaises(ValueError):
            self.read(response)
        self.assertEqual(response.bytes_read, 0)

    def test_exact_payload(self):
        self.assertEqual(self.read(Response(206, f"bytes 0-2/{OTA_SIZE}")), b"abc")

    def test_short_or_long_payload(self):
        for body in (b"ab", b"abcdef"):
            response = Response(206, f"bytes 0-2/{OTA_SIZE}", body)
            with self.assertRaises(ValueError):
                self.read(response)
            self.assertLessEqual(response.bytes_read, 4)
