import os
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _clear_cache_between_tests():
    """کش (محدودیت تعداد تلاش ثبت‌نام و ...) بین تست‌ها نشت نکند."""
    from django.core.cache import cache
    cache.clear()
    yield


@pytest.fixture(autouse=True)
def _isolated_data_root(tmp_path, settings):
    """چت و تیکت‌ها فایل‌اند؛ هر تست پوشهٔ داده و آپلود جداگانهٔ خودش را دارد."""
    settings.DATA_ROOT = tmp_path / "datastore"
    yield
