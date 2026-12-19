"""تست‌های هستهٔ پیامک (بدون نیاز به دیتابیس/Django)."""
import json
import urllib.parse

from platform_core import sms


# ------------------------------------------------------------------ شماره
def test_normalize_phone_accepts_common_forms():
    for raw in ["09123456789", "۰۹۱۲۳۴۵۶۷۸۹", "+989123456789", "00989123456789", "9123456789", "0912 345 6789", "0912-345-6789"]:
        assert sms.normalize_phone(raw) == "09123456789", raw


def test_normalize_phone_rejects_garbage_and_emails():
    for raw in ["", None, "0912345678", "091234567890", "08123456789", "abc", "user09123456789@x.com", "a09123456789"]:
        assert sms.normalize_phone(raw) is None, raw


# ------------------------------------------------------------------ متن و بخش‌ها
def test_clean_body():
    assert sms.clean_body("  سلام\r\n\r\n\r\n\r\nخداحافظ \x00 ") == "سلام\n\nخداحافظ"
    assert sms.clean_body(None) == ""


def test_segments_persian():
    assert sms.count_segments("")["parts"] == 0
    assert sms.count_segments("س" * 70)["parts"] == 1
    assert sms.count_segments("س" * 71)["parts"] == 2
    assert sms.count_segments("س" * 134)["parts"] == 2
    assert sms.count_segments("س" * 135)["parts"] == 3
    assert sms.count_segments("س")["unicode"] is True


def test_segments_latin_and_emoji():
    assert sms.count_segments("a" * 160) == {"length": 160, "parts": 1, "unicode": False, "per_part": 160}
    assert sms.count_segments("a" * 161)["parts"] == 2
    # ایموجی دو واحد UTF-16 است و پیام را یونیکد می‌کند
    info = sms.count_segments("😀" * 35)
    assert info["length"] == 70 and info["unicode"] is True and info["parts"] == 1
    assert sms.count_segments("😀" * 36)["parts"] == 2


# ------------------------------------------------------------------ پیکربندی
def test_get_backend_requires_configuration():
    import pytest

    with pytest.raises(sms.SmsError):
        sms.get_backend(sms.SmsConfig())
    with pytest.raises(sms.SmsError):
        sms.get_backend(sms.SmsConfig(provider="nope"))
    with pytest.raises(sms.SmsError):
        sms.get_backend(sms.SmsConfig(provider="kavenegar"))
    with pytest.raises(sms.SmsError):
        sms.get_backend(sms.SmsConfig(provider="smsir", api_key="k"))
    with pytest.raises(sms.SmsError):
        sms.get_backend(sms.SmsConfig(provider="melipayamak", username="u"))
    assert sms.get_backend(sms.SmsConfig(provider="console")).name == "console"
    assert sms.provider_status(sms.SmsConfig())["ready"] is False
    status = sms.provider_status(sms.SmsConfig(provider="console"))
    assert status["ready"] and status["simulated"]


# ------------------------------------------------------------------ ارسال
def _fake_post(monkeypatch, status, payload, calls):
    def fake(url, data, headers, timeout):
        calls.append({"url": url, "data": data, "headers": headers, "timeout": timeout})
        return status, payload if isinstance(payload, str) else json.dumps(payload)

    monkeypatch.setattr(sms, "_post", fake)


def test_console_backend_sends_all():
    backend = sms.get_backend(sms.SmsConfig(provider="console"))
    out = sms.send_bulk(backend, ["09120000001", "09120000002", "09120000001"], "سلام")
    assert set(out) == {"09120000001", "09120000002"}  # تکراری‌ها یک‌بار
    assert all(r.ok for r in out.values())


def test_kavenegar_success_and_request_shape(monkeypatch):
    calls = []
    _fake_post(monkeypatch, 200, {
        "return": {"status": 200, "message": "تایید شد"},
        "entries": [{"messageid": 111, "receptor": "09120000001"}, {"messageid": 222, "receptor": "09120000002"}],
    }, calls)
    backend = sms.get_backend(sms.SmsConfig(provider="kavenegar", api_key="KEY/1", sender="10008"))
    out = sms.send_bulk(backend, ["09120000001", "09120000002"], "سلام دنیا")
    assert out["09120000001"].ok and out["09120000001"].message_id == "111"
    assert out["09120000002"].message_id == "222"
    assert len(calls) == 1
    assert calls[0]["url"] == "https://api.kavenegar.com/v1/KEY%2F1/sms/send.json"
    form = urllib.parse.parse_qs(calls[0]["data"].decode())
    assert form["receptor"] == ["09120000001,09120000002"]
    assert form["message"] == ["سلام دنیا"] and form["sender"] == ["10008"]


def test_kavenegar_api_error_marks_chunk_failed_without_leaking_key(monkeypatch):
    calls = []
    _fake_post(monkeypatch, 400, {"return": {"status": 412, "message": "اعتبار کافی نیست"}}, calls)
    backend = sms.get_backend(sms.SmsConfig(provider="kavenegar", api_key="SECRETKEY"))
    out = sms.send_bulk(backend, ["09120000001"], "x")
    assert not out["09120000001"].ok
    assert "اعتبار" in out["09120000001"].error and "SECRETKEY" not in out["09120000001"].error


def test_chunking_and_network_abort(monkeypatch):
    seen = []

    class Flaky(sms.BaseBackend):
        name = "flaky"
        chunk_size = 2

        def send_chunk(self, phones, text):
            seen.append(list(phones))
            if len(seen) == 2:
                return sms.ChunkResult(False, "قطع ارتباط", fatal=True)
            return sms.ChunkResult(True)

    phones = [f"0912000000{i}" for i in range(7)]
    out = sms.send_bulk(Flaky(sms.SmsConfig()), phones, "x")
    assert len(seen) == 2  # بعد از خطای شبکه دیگر تلاش نمی‌شود
    assert [out[p].ok for p in phones] == [True, True, False, False, False, False, False]
    assert out[phones[6]].error == "قطع ارتباط"


def test_api_error_does_not_abort_following_chunks():
    class OneBad(sms.BaseBackend):
        name = "onebad"
        chunk_size = 1

        def send_chunk(self, phones, text):
            return sms.ChunkResult(phones[0] != "09120000002", "شماره نامعتبر")

    out = sms.send_bulk(OneBad(sms.SmsConfig()), ["09120000001", "09120000002", "09120000003"], "x")
    assert [out[p].ok for p in out] == [True, False, True]


def test_backend_crash_is_contained():
    class Boom(sms.BaseBackend):
        name = "boom"

        def send_chunk(self, phones, text):
            raise RuntimeError("secret internals")

    out = sms.send_bulk(Boom(sms.SmsConfig()), ["09120000001"], "x")
    assert not out["09120000001"].ok and "secret internals" not in out["09120000001"].error


def test_smsir_payload_and_status(monkeypatch):
    calls = []
    _fake_post(monkeypatch, 200, {"status": 1, "message": "موفق", "data": {"messageIds": [5, 6], "cost": 2}}, calls)
    backend = sms.get_backend(sms.SmsConfig(provider="smsir", api_key="K", sender="3000 1234"))
    out = sms.send_bulk(backend, ["09120000001", "09120000002"], "سلام")
    sent = json.loads(calls[0]["data"])
    assert sent == {"lineNumber": 30001234, "messageText": "سلام", "mobiles": ["09120000001", "09120000002"], "sendDateTime": None}
    assert calls[0]["headers"]["X-API-KEY"] == "K"
    assert out["09120000002"].message_id == "6"
    _fake_post(monkeypatch, 200, {"status": 0, "message": "خط نامعتبر"}, [])
    assert not sms.send_bulk(backend, ["09120000001"], "x")["09120000001"].ok


def test_melipayamak(monkeypatch):
    calls = []
    _fake_post(monkeypatch, 200, {"Value": "987654", "RetStatus": 1, "StrRetStatus": "Ok"}, calls)
    backend = sms.get_backend(sms.SmsConfig(provider="melipayamak", username="u", password="p", sender="5000"))
    out = sms.send_bulk(backend, ["09120000001"], "سلام")
    assert out["09120000001"].ok and out["09120000001"].message_id == "987654"
    form = urllib.parse.parse_qs(calls[0]["data"].decode())
    assert form["to"] == ["09120000001"] and form["from"] == ["5000"] and form["username"] == ["u"]
    _fake_post(monkeypatch, 200, {"Value": "0", "RetStatus": 2, "StrRetStatus": "InvalidData"}, [])
    assert not sms.send_bulk(backend, ["09120000001"], "x")["09120000001"].ok


def test_network_error_is_fatal_and_generic(monkeypatch):
    def boom(url, data, headers, timeout):
        raise sms.NetworkError("TimeoutError")

    monkeypatch.setattr(sms, "_post", boom)
    backend = sms.get_backend(sms.SmsConfig(provider="kavenegar", api_key="SECRETKEY"))
    out = sms.send_bulk(backend, ["09120000001"], "x")
    assert not out["09120000001"].ok and "SECRETKEY" not in out["09120000001"].error


def test_parsian(monkeypatch):
    import json as _json

    import pytest
    calls = []
    cfg = sms.SmsConfig(provider="parsian", username="u", password="p", sender="3000", api_url="http://example.test/send")
    _fake_post(monkeypatch, 200, {"ErrCode": "0", "result": ["11", "12"]}, calls)
    backend = sms.get_backend(cfg)
    out = sms.send_bulk(backend, ["09120000001", "09120000002", "09120000001"], "سلام")
    assert out["09120000001"].ok and out["09120000001"].message_id == "11" and out["09120000002"].message_id == "12"
    payload = _json.loads(calls[0]["data"])
    assert payload["user"] == "u" and payload["pass"] == "p" and payload["fromNum"] == "3000"
    assert payload["toNum"] == ["09120000001", "09120000002"] and payload["messageContent"] == "سلام"
    _fake_post(monkeypatch, 200, {"ErrCode": -5, "result": "x"}, [])
    bad = sms.send_bulk(backend, ["09120000001"], "x")["09120000001"]
    assert not bad.ok and "شمارهٔ ارسال" in bad.error
    _fake_post(monkeypatch, 200, {"nope": 1}, [])
    assert not sms.send_bulk(backend, ["09120000001"], "x")["09120000001"].ok
    # کلید با حرف کوچک (همان‌طور که پنل واقعی برمی‌گرداند)
    _fake_post(monkeypatch, 200, {"errCode": 0, "result": ["77"]}, [])
    low = sms.send_bulk(backend, ["09120000001"], "x")["09120000001"]
    assert low.ok and low.message_id == "77"
    _fake_post(monkeypatch, 200, {"errCode": -100, "result": "JSON_ERROR"}, [])
    assert not sms.send_bulk(backend, ["09120000001"], "x")["09120000001"].ok
    for bad_cfg in (sms.SmsConfig(provider="parsian", username="u", password="p", sender="3000"),
                    sms.SmsConfig(provider="parsian", username="u", api_url="http://x")):
        with pytest.raises(sms.SmsError):
            sms.get_backend(bad_cfg)
    assert len(sms.send_bulk(backend, [f"0912000{i:04d}" for i in range(130)], "x")) == 130


DUMP_OK = """array(4) {
  ["state"]=>
  string(4) "done"
  ["message"]=>
  string(14) "Added to Queue"
  ["errnum"]=>
  string(3) "100"
  ["unique_ids"]=>
  array(1) {
    [0]=>
    string(9) "375412933"
  }
}
"""


def test_parsian_url(monkeypatch):
    import pytest
    calls = []

    def fake_get(url, params, timeout):
        calls.append({"url": url, "params": params})
        return 200, DUMP_OK

    monkeypatch.setattr(sms, "_get", fake_get)
    cfg = sms.SmsConfig(provider="parsian_url", username="u", password="p", sender="+9810000101",
                        api_url="http://x.test/class/sms/webservice/send_url.php")
    backend = sms.get_backend(cfg)
    out = sms.send_bulk(backend, ["09120000001", "09120000002"], "سلام")
    assert all(r.ok for r in out.values()) and len(calls) == 2
    assert calls[0]["params"] == {"from": "+9810000101", "to": "989120000001", "msg": "سلام", "uname": "u", "pass": "p"}
    new_cfg = sms.SmsConfig(provider="parsian_url", username="u", password="p", sender="10000101",
                            api_url="http://x.test/tools/urlservice/newsend/")
    sms.send_bulk(sms.get_backend(new_cfg), ["09120000001"], "x")
    assert calls[-1]["params"] == {"username": "u", "password": "p", "from": "10000101", "to": "09120000001", "message": "x"}
    # الگوی پاسخ موفق
    strict = sms.SmsConfig(provider="parsian_url", username="u", password="p", sender="1", api_url="http://x.test/a",
                           ok_pattern=r"^\d{6,}$")
    monkeypatch.setattr(sms, "_get", lambda *a, **k: (200, "ERR 5"))
    assert sms.send_bulk(sms.get_backend(strict), ["09120000001"], "x")["09120000001"].ok is False
    monkeypatch.setattr(sms, "_get", lambda *a, **k: (200, "1234567"))
    assert sms.send_bulk(sms.get_backend(strict), ["09120000001"], "x")["09120000001"].ok
    monkeypatch.setattr(sms, "_get", lambda *a, **k: (200, ""))
    assert not sms.send_bulk(backend, ["09120000001"], "x")["09120000001"].ok
    # پاسخ واقعی پنل: شناسهٔ پیگیری ذخیره می‌شود؛ غیر از state=done یا متن نامربوط ناموفق است
    monkeypatch.setattr(sms, "_get", lambda *a, **k: (200, DUMP_OK))
    assert sms.send_bulk(backend, ["09120000001"], "x")["09120000001"].message_id == "375412933"
    bad = DUMP_OK.replace('"done"', '"error"').replace("Added to Queue", "Bad user")
    monkeypatch.setattr(sms, "_get", lambda *a, **k: (200, bad))
    r = sms.send_bulk(backend, ["09120000001"], "x")["09120000001"]
    assert not r.ok and "Bad user" in r.error
    monkeypatch.setattr(sms, "_get", lambda *a, **k: (200, "Invalid login"))
    assert not sms.send_bulk(backend, ["09120000001"], "x")["09120000001"].ok
    with pytest.raises(sms.SmsError):
        sms.get_backend(sms.SmsConfig(provider="parsian_url", username="u", password="p", sender="1"))


def test_get_helper_encodes_plus(monkeypatch):
    seen = {}

    class R:
        status = 200
        def read(self): return b"ok"
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def fake_open(req, timeout=None):
        seen["url"] = req.full_url
        return R()

    monkeypatch.setattr(sms.urllib.request, "urlopen", fake_open)
    assert sms._get("http://x.test/s.php", {"from": "+98100", "msg": "a b"}, 5) == (200, "ok")
    assert "from=%2B98100" in seen["url"] and "msg=a+b" in seen["url"]


def test_parsian_getdata_uses_uname_and_new_codes(monkeypatch):
    import json as _json
    calls = []
    cfg = sms.SmsConfig(provider="parsian", username="u", password="p", sender="3000",
                        api_url="http://smswbs.ir/class/sms/restful/getData.php")
    _fake_post(monkeypatch, 200, {"errCode": 0, "result": ["5"]}, calls)
    out = sms.send_bulk(sms.get_backend(cfg), ["09120000001"], "x")["09120000001"]
    payload = _json.loads(calls[0]["data"])
    assert out.ok and payload["uname"] == "u" and "user" not in payload and payload["pass"] == "p"
    # override دستی
    cfg2 = sms.SmsConfig(provider="parsian", username="u", password="p", sender="3000",
                         api_url="http://smswbs.ir/class/sms/restful/getData.php", user_key="user")
    calls.clear()
    sms.send_bulk(sms.get_backend(cfg2), ["09120000001"], "x")
    assert "user" in _json.loads(calls[0]["data"])
    # کد -106 مشکل حساب است و ادامهٔ ارسال را متوقف می‌کند؛ -109 متن خود پنل را نشان می‌دهد
    _fake_post(monkeypatch, 200, {"errCode": -106, "result": "x"}, [])
    phones = [f"0912000{i:04d}" for i in range(130)]
    res = sms.send_bulk(sms.get_backend(cfg), phones, "x")
    assert not any(r.ok for r in res.values()) and "رمز" in res[phones[0]].error
    _fake_post(monkeypatch, 200, {"errCode": -109, "result": "اعتبار کافی نیست"}, [])
    assert "اعتبار کافی نیست" in sms.send_bulk(sms.get_backend(cfg), ["09120000001"], "x")["09120000001"].error
