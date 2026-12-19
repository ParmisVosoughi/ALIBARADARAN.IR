# سئو

## تنظیمات محیطی (.env)
- `SITE_URL=https://دامنه-واقعی-شما` (بدون اسلش آخر): canonical، og:image، sitemap و JSON-LD از این آدرس ساخته می‌شوند. اگر خالی باشد از هاست درخواست استفاده می‌شود.
- `GOOGLE_SITE_VERIFICATION=` و `BING_SITE_VERIFICATION=`: فقط مقدار content تگ تأیید مالکیت.
- `DJANGO_ALLOWED_HOSTS` را با دامنه واقعی پر کنید.

## بعد از دیپلوی
1. سایت را در Google Search Console (نوع Domain) ثبت و تأیید کنید.
2. در بخش Sitemaps آدرس `/sitemap.xml` را ثبت کنید.
3. در URL Inspection آدرس صفحه اصلی را «Request indexing» بزنید.
4. همین کار را در Bing Webmaster Tools انجام دهید.

## دامنه فعلی
`SITE_URL=http://dralibaradaran.ir` در `.env` و `.env.example` تنظیم شده است. پس از فعال شدن HTTPS مقدار را به `https://dralibaradaran.ir` تغییر دهید و `DJANGO_SECURE_COOKIES=1` و `SECURE_HSTS_SECONDS` را فعال کنید.
