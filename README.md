# rasad (رصد)

سامانه‌ی اتوماسیون برای دریافت مطالب جدید اندیشکده‌ها و موسسات پژوهشی، **ترجمه به فارسی** با مدل‌های Mistral، **دسته‌بندی هوشمند** و انتشار در وردپرس.

## نحوه کارکرد

1. یک **workflow** مدیریت‌شده در Mistral Studio هر ساعت اجرا می‌شود.
2. برای هر منبع (فهرست در `workflow/workflows/sources.py`)، فید RSS/Atom کشف و مطالب جدید خوانده می‌شود.
3. آدرس‌های تکراری با وردپرس بررسی و حذف می‌شوند (حداکثر ۳ مطلب از هر سایت و ۲۵ مطلب در هر اجرا).
4. هر مطلب جدید با `mistral-large-latest` به فارسی ترجمه و دسته‌بندی می‌شود.
5. نتیجه از طریق endpoint امن افزونه وردپرس به سایت فرستاده می‌شود: به صورت **پیش‌نویس** (پیش‌فرض) یا انتشار مستقیم (پس از فعال کردن در تنظیمات افزونه). در انتهای هر مطلب، نام منبع و لینک اصل درج می‌شود.

## ساختار مخزن

```
├── wp-plugin/rasad/     # افزونه وردپرس (endpointهای REST با توکن)
└── workflow/            # Mistral Workflows worker (Python)
    ├── entrypoints/     # نقطه ورود worker
    ├── workflows/       # تعریف workflow، فعالیت‌ها، فهرست منابع
    ├── tests/           # تست‌های pytest
    └── Dockerfile       # image برای deployment مدیریت‌شده
```

## راه‌اندازی وردپرس

1. پوشه `wp-plugin/rasad` را به `/wp-content/plugins/` سایت خود (مثلاً `https://jahanemoaser.ir`) آپلود و افزونه را فعال کنید.
2. به **تنظیمات → Rasad** بروید و یک توکن تصادفی طولانی بسازید.
3. انتشار خودکار را **خاموش** نگه دارید تا همه مطالب ابتدا پیش‌نویس شوند.

## راه‌اندازی workflow روی Mistral Studio

1. در workspace سه **workspace secret** با همین نام‌ها بسازید:
   - `RASAD_WORDPRESS_URL` — آدرس سایت وردپرس، مثلاً `https://jahanemoaser.ir`
   - `RASAD_WORDPRESS_TOKEN` — همان توکن مرحله قبل
   - `RASAD_POST_STATUS` — `draft` (پیش‌فرض و امن) یا `publish`
2. deployment مدیریت‌شده را از این repository بسازید (Mistral GitHub App باید روی مخزن نصب باشد):
   - `build_directory`: `workflow`
   - `dockerfile_path`: `Dockerfile`
   - سه secret بالا را به deployment bind کنید.
3. پس از فعال شدن deployment، یک **schedule** hourly بسازید: cron `0 * * * *` (هر ساعت، UTC) برای workflow `rasad-publish` با input `{}`.
4. قبل از schedule، یک اجرای دستی با input `{"dry_run": true}` انجام دهید و نتیجه را بررسی کنید.

جزئیات بیشتر در [workflow/README.md](workflow/README.md).

## تست محلی

```bash
cd workflow
uv sync
uv run pytest
```

## محدودیت‌ها

- فقط سایت‌هایی که فید RSS/Atom قابل کشف دارند پوشش داده می‌شوند؛ سایت‌های دیگر در گزارش اجرا با خطا علامت می‌خورند.
- متن ترجمه‌شده بر اساس محتوای فید است (معمولاً خلاصه یا متن کامل)؛ متن کامل صفحه مقاله خوانده نمی‌شود.
- حقوق انتشار مطالب ترجمه‌شده بر عهده‌ی مدیر سایت است؛ استناد به منبع در هر مطلب درج می‌شود.
