from pyrogram import Client, filters
from pyrogram.types import Message
import youtube_dl

# إعدادات البوت
api_id = 123456  # حط رقم API مالك
api_hash = "YOUR_API_HASH"
bot_token = "8300386471:AAHHEeHVN_3PRs6js1FnpniImwzULUSYQEM"

app = Client("social_downloader_bot", api_id=api_id, api_hash=api_hash, bot_token=bot_token)

# أمر لتحميل رابط
@app.on_message(filters.command("download") & filters.private)
async def download_media(client, message: Message):
    if len(message.command) < 2:
        await message.reply_text("📌 ارجوك ارسل رابط التحميل بعد الامر /download")
        return

    url = message.command[1]
    await message.reply_text("⏳ جاري التحميل...")

    try:
        ydl_opts = {
            'outtmpl': '%(title)s.%(ext)s',
            'format': 'best'
        }
        with youtube_dl.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            file_name = ydl.prepare_filename(info)

        await message.reply_document(file_name)
    except Exception as e:
        await message.reply_text(f"❌ حصل خطأ: {e}")

app.run()
