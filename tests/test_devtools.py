import base64
import json
import sys
import unittest
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "workflow"))
import devtools  # noqa: E402


class TestDevTools(unittest.TestCase):
    def test_uuid_default(self):
        items = devtools.handle_uuid("")
        self.assertGreaterEqual(len(items), 6)
        u4 = uuid.UUID(items[0]["arg"])
        self.assertEqual(u4.version, 4)
        u7 = uuid.UUID(items[1]["arg"])
        self.assertEqual(u7.version, 7)

    def test_uuid_bulk(self):
        items = devtools.handle_uuid("5")
        self.assertEqual(len(items), 2)
        v4s = items[0]["arg"].splitlines()
        self.assertEqual(len(v4s), 5)
        for val in v4s:
            self.assertEqual(uuid.UUID(val).version, 4)

    def test_ts_now(self):
        items = devtools.handle_ts("")
        self.assertEqual(len(items), 6)
        self.assertTrue(items[0]["arg"].isdigit())

    def test_ts_seconds_and_millis(self):
        items_s = devtools.handle_ts("1700000000")
        self.assertEqual(items_s[0]["arg"], "1700000000")
        self.assertEqual(items_s[3]["arg"], "2023-11-14T22:13:20Z")

        items_ms = devtools.handle_ts("1700000000000")
        self.assertEqual(items_ms[0]["arg"], "1700000000")
        self.assertEqual(items_ms[3]["arg"], "2023-11-14T22:13:20Z")

    def test_ts_date_string(self):
        items = devtools.handle_ts("2023-11-14T22:13:20Z")
        self.assertEqual(items[0]["arg"], "1700000000")

    def test_ts_invalid(self):
        items = devtools.handle_ts("not-a-date")
        self.assertFalse(items[0]["valid"])

    def test_json_valid(self):
        items = devtools.handle_json('{"b":1,"a":2}')
        titles = [i["title"] for i in items]
        self.assertIn("Pretty-Print JSON (2 spaces)", titles)
        self.assertIn("Minify JSON (compact)", titles)
        minified = next(i["arg"] for i in items if i["title"] == "Minify JSON (compact)")
        self.assertEqual(minified, '{"b":1,"a":2}')
        sorted_json = next(
            i["arg"] for i in items if i["title"] == "Pretty-Print with Sorted Keys"
        )
        self.assertEqual(list(json.loads(sorted_json).keys()), ["a", "b"])

    def test_json_unescape(self):
        escaped = json.dumps('{"hello":"world"}')
        items = devtools.handle_json(escaped)
        self.assertEqual(items[0]["title"], "Unescape & Pretty-Print (2 spaces)")
        self.assertEqual(json.loads(items[0]["arg"]), {"hello": "world"})

    def test_json_invalid(self):
        items = devtools.handle_json('{"broken": }')
        self.assertFalse(items[0]["valid"])
        self.assertIn("Line 1", items[0]["subtitle"])

    def test_b64_encode_decode(self):
        items = devtools.handle_b64("hello world")
        encoded = next(i["arg"] for i in items if "Base64 Encode" in i["subtitle"])
        self.assertEqual(encoded, "aGVsbG8gd29ybGQ=")

        decoded_items = devtools.handle_b64("aGVsbG8gd29ybGQ=")
        self.assertEqual(decoded_items[0]["arg"], "hello world")

    def test_url_encode_decode(self):
        items = devtools.handle_url("hello world&a=1")
        encoded = next(i["arg"] for i in items if "percent" in i["subtitle"])
        self.assertEqual(encoded, "hello%20world%26a%3D1")

        decoded_items = devtools.handle_url("hello%20world%26a%3D1")
        self.assertEqual(decoded_items[0]["arg"], "hello world&a=1")

    def test_hash(self):
        items = devtools.handle_hash("hello")
        sha256 = items[0]["arg"]
        self.assertEqual(
            sha256,
            "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824",
        )

    def test_jwt_decode(self):
        header = base64.urlsafe_b64encode(b'{"alg":"HS256","typ":"JWT"}').decode().rstrip("=")
        payload = base64.urlsafe_b64encode(b'{"sub":"123","exp":1700000000}').decode().rstrip("=")
        token = f"{header}.{payload}.sig"
        items = devtools.handle_jwt(token)
        self.assertIn("EXPIRED", items[0]["title"])
        payload_item = next(i for i in items if i["title"] == "Copy JWT Payload (JSON)")
        self.assertEqual(json.loads(payload_item["arg"])["sub"], "123")

    def test_case_converter(self):
        items = devtools.handle_case("myHTTPResponseCode")
        results = [i["arg"] for i in items]
        self.assertEqual(
            results,
            [
                "myHttpResponseCode",
                "MyHttpResponseCode",
                "my_http_response_code",
                "MY_HTTP_RESPONSE_CODE",
                "my-http-response-code",
                "My Http Response Code",
            ],
        )

    def test_cidr_ipv4_and_bare_ip(self):
        items = devtools.handle_cidr("10.0.0.5/24")
        self.assertEqual(items[0]["arg"], "10.0.0.0/24")
        self.assertEqual(items[1]["arg"], "10.0.0.1 - 10.0.0.254")
        self.assertEqual(items[2]["arg"], "255.255.255.0")
        self.assertEqual(items[4]["arg"], "10.0.0.255")

        bare = devtools.handle_cidr("192.168.1.1")
        self.assertEqual(bare[0]["arg"], "192.168.1.1")
        self.assertIn("Private", bare[0]["subtitle"])

    def test_cidr_ipv6(self):
        items = devtools.handle_cidr("2001:db8::/32")
        self.assertEqual(items[0]["arg"], "2001:db8::/32")

    def test_http_lookup(self):
        items = devtools.handle_http("429")
        self.assertEqual(items[0]["arg"], "429 Too Many Requests")

        gw = devtools.handle_http("gateway")
        codes = [i["arg"] for i in gw]
        self.assertIn("502 Bad Gateway", codes)
        self.assertIn("504 Gateway Timeout", codes)

    def test_pw_generator(self):
        items = devtools.handle_pw("24")
        self.assertEqual(len(items), 5)
        self.assertEqual(len(items[0]["arg"]), 24)
        self.assertEqual(len(items[1]["arg"]), 24)

        bad = devtools.handle_pw("abc")
        self.assertFalse(bad[0]["valid"])

    def test_cron_explainer(self):
        items = devtools.handle_cron("*/15 9-17 * * 1-5")
        self.assertEqual(len(items), 6)  # summary + 5 next runs
        self.assertIn("Monday through Friday", items[0]["title"])

        daily = devtools.handle_cron("@daily")
        self.assertEqual(daily[0]["title"], "At 00:00")

        bad = devtools.handle_cron("99 * * * *")
        self.assertFalse(bad[0]["valid"])


if __name__ == "__main__":
    unittest.main()
