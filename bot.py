import os
import re
import logging
import pandas as pd
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters

TOKEN = os.getenv("BOT_TOKEN", "").strip()
ALLOWED_IDS_RAW = os.getenv("ALLOWED_USER_IDS", "").strip()
ALLOWED_IDS = {int(x.strip()) for x in ALLOWED_IDS_RAW.split(",") if x.strip().isdigit()}

DATA_FILE = os.getenv("DATA_FILE", "database.xlsx")
SHEET_NAME = os.getenv("SHEET_NAME", "البيانات")
NAME_COLUMN = "الاسم الرباعي واللقب"

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
log = logging.getLogger(__name__)

def normalize(value):
    value = str(value or "").strip().lower()
    value = re.sub(r"[إأآٱ]", "ا", value)
    value = value.replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي")
    value = re.sub(r"[ًٌٍَُِّْـ]", "", value)
    value = re.sub(r"[^\w\s]", " ", value)
    return " ".join(value.split())

def load_database():
    df = pd.read_excel(DATA_FILE, sheet_name=SHEET_NAME, dtype=str).fillna("")
    if NAME_COLUMN not in df.columns:
        raise ValueError(f"لم يتم العثور على عمود الاسم: {NAME_COLUMN}")
    df["_normalized_name"] = df[NAME_COLUMN].map(normalize)
    return df

DB = load_database()

def allowed(user_id):
    # Fail closed: لا يعمل البحث حتى تضيف معرفات المستخدمين المسموح لهم.
    return bool(ALLOWED_IDS) and user_id in ALLOWED_IDS

def format_row(row):
    fields = [
        ("الاسم الرباعي واللقب", NAME_COLUMN),
        ("اسم الأم", "اسم الأم"),
        ("الشهادة المعتمدة", "الشهادة المعتمدة"),
        ("التخصص", "التخصص"),
    ]
    lines = ["تم العثور على سجل مطابق:"]
    for label, col in fields:
        value = str(row.get(col, "")).strip()
        if value and value.lower() != "nan":
            lines.append(f"{label}: {value}")
    return "\n".join(lines)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not allowed(update.effective_user.id):
        await update.message.reply_text("هذا البوت مخصص للمستخدمين المصرح لهم فقط.")
        return
    await update.message.reply_text(
        "أهلاً بك في بوت البحث عن الأسماء.\n"
        "أرسل الاسم الثلاثي أو الرباعي للبحث في قاعدة البيانات."
    )

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not allowed(update.effective_user.id):
        await update.message.reply_text("هذا البوت مخصص للمستخدمين المصرح لهم فقط.")
        return
    await update.message.reply_text("أرسل الاسم الثلاثي أو الرباعي كما هو، وسأعرض البيانات المطابقة.")

async def search_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not allowed(user_id):
        await update.message.reply_text("غير مصرح لك باستخدام البحث في هذا البوت.")
        return

    query = normalize(update.message.text)
    tokens = query.split()
    if len(tokens) < 3:
        await update.message.reply_text("يرجى كتابة الاسم الثلاثي أو الرباعي على الأقل.")
        return
    if len(query) > 120:
        await update.message.reply_text("الاسم المدخل طويل جداً. أرسل الاسم فقط.")
        return

    # Match all entered name parts against the full-name field, regardless of order.
    matches = DB[DB["_normalized_name"].apply(
        lambda full: all(token in full.split() for token in tokens)
    )]

    if matches.empty:
        await update.message.reply_text("لم يتم العثور على الاسم في قاعدة البيانات.")
        return

    if len(matches) > 8:
        await update.message.reply_text(
            f"وجدت {len(matches)} نتيجة. يرجى إضافة الاسم الرابع أو اللقب لتحديد الشخص."
        )
        return

    for _, row in matches.iterrows():
        await update.message.reply_text(format_row(row))

def main():
    if not TOKEN:
        raise RuntimeError("يرجى ضبط BOT_TOKEN في متغيرات البيئة.")
    if not ALLOWED_IDS:
        log.warning("ALLOWED_USER_IDS فارغ؛ لن يُسمح لأي مستخدم بالبحث حتى تضيف معرفات مصرحاً بها.")
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, search_name))
    log.info("Loaded %s rows", len(DB))
    app.run_polling()

if __name__ == "__main__":
    main()
