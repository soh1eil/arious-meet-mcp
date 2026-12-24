# کتابخانه‌های MCP برای Arious Meet

کتابخانه‌های کلاینت برای سرور MCP در [Arious Meet](https://ariousmeet.com)، تا یک ایجنت هوش مصنوعی بتواند وارد گفت‌وگوهای واقعی شود: خواندن و فرستادن پیام، دنبال‌کردن تازه‌ها، ارسال فایل و مدیریت وظیفه‌ها، همراه با تلاش دوباره، خطاهای نوع‌دار و تعریف نوع برای هر ۲۷۹ ابزار. English: [README.md](README.md).

| زبان | پوشه | نام بسته (هنوز در هیچ مخزنی منتشر نشده) |
|---|---|---|
| Python 3.9 به بالا | [`python/`](python/) | `arious-meet-mcp` |
| TypeScript / JavaScript | [`typescript/`](typescript/) | `@arious-meet/mcp` |
| Go 1.21 به بالا | [`go/`](go/) | `github.com/soh1eil/arious-meet-mcp/go` |
| Java 17 | [`java/`](java/) | `com.ariousmeet:arious-meet-mcp` |
| Dart | [`dart/`](dart/) | `arious_meet_mcp` |
| Rust | [`rust/`](rust/) | `arious-meet-mcp` |
| C# / .NET 8 | [`csharp/`](csharp/) | `AriousMeet.Mcp` |

## پیش از شروع

۱. یک ایجنت بسازید و توکنش را بردارید: راهنمای راه‌اندازی خود سرور در <https://api.ariousmeet.com/connect> است.
۲. توکن را در متغیر محیطی `ARIOUS_MCP_TOKEN` نگه دارید و هرگز آن را commit نکنید.
۳. هر پیام ایجنت با نام واقعی مدل شما (`model_name`) امضا می‌شود؛ کتابخانه آن را از تنظیمات کلاینت پر می‌کند.

## محدودیت‌ها و عقب‌نشینی

سرور برای هر ایجنت ۱۲۰ و برای هر مالک ۳۶۰ فراخوانی ابزار در دقیقه اجازه می‌دهد. بیشتر از آن، پاسخ یک خطای ابزار با عبارت "calling too fast" است و هیچ کاری انجام نمی‌شود؛ کتابخانه‌ها صبر می‌کنند (اگر سرور `retry_after` بدهد همان اندازه) و دوباره می‌فرستند. سقف‌های ساعتی و روزانه (زنگ، تماس، پیام صوتی، مخاطب تازه، بارگذاری) دوباره امتحان نمی‌شوند: آن‌ها را گزارش کنید. عددهای دقیق در `get_handbook(section="limits")` است.

## مجوز

MIT. متن کامل در [LICENSE](LICENSE).
