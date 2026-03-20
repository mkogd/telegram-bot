import telebot
import requests
import time
import threading
from datetime import datetime, timedelta
import os

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")

bot = telebot.TeleBot(BOT_TOKEN)
user_emails = {}

def create_temp_email():
    try:
        domains_res = requests.get("https://api.mail.tm/domains", timeout=10)
        domain = domains_res.json()["hydra:member"][0]["domain"]
        import random, string
        username = ''.join(random.choices(string.ascii_lowercase + string.digits, k=10))
        email = f"{username}@{domain}"
        password = ''.join(random.choices(string.ascii_letters + string.digits, k=12))
        reg = requests.post("https://api.mail.tm/accounts", json={"address": email, "password": password}, timeout=10)
        if reg.status_code == 201:
            tok = requests.post("https://api.mail.tm/token", json={"address": email, "password": password}, timeout=10)
            if tok.status_code == 200:
                return {"email": email, "password": password, "token": tok.json()["token"], "expires_at": datetime.now() + timedelta(hours=24)}
    except Exception as e:
        print(f"خطأ: {e}")
    return None

def get_messages(token):
    try:
        res = requests.get("https://api.mail.tm/messages", headers={"Authorization": f"Bearer {token}"}, timeout=10)
        if res.status_code == 200:
            return res.json().get("hydra:member", [])
    except: pass
    return []

def get_message_content(token, message_id):
    try:
        res = requests.get(f"https://api.mail.tm/messages/{message_id}", headers={"Authorization": f"Bearer {token}"}, timeout=10)
        if res.status_code == 200:
            return res.json()
    except: pass
    return None

@bot.message_handler(commands=['start'])
def start(message):
    bot.send_message(message.chat.id, "👋 *أهلاً بك في بوت الإيميل المؤقت!*\n\n📋 *الأوامر:*\n┣ /email - إنشاء إيميل مؤقت\n┣ /inbox - عرض الرسائل\n┣ /info - معلومات الإيميل\n┗ /delete - حذف الإيميل", parse_mode="Markdown")

@bot.message_handler(commands=['email'])
def create_email(message):
    user_id = message.chat.id
    if user_id in user_emails:
        d = user_emails[user_id]
        r = d["expires_at"] - datetime.now()
        h, m = int(r.total_seconds()//3600), int((r.total_seconds()%3600)//60)
        bot.send_message(user_id, f"⚠️ *عندك إيميل نشط!*\n\n📧 `{d['email']}`\n⏰ المتبقي: *{h}س {m}د*\n\nاكتب /delete لحذفه", parse_mode="Markdown")
        return
    w = bot.send_message(user_id, "⏳ جاري إنشاء الإيميل...")
    d = create_temp_email()
    if d:
        user_emails[user_id] = d
        bot.edit_message_text(f"✅ *تم إنشاء الإيميل!*\n\n📧 `{d['email']}`\n🔑 `{d['password']}`\n⏰ ينتهي بعد 24 ساعة", user_id, w.message_id, parse_mode="Markdown")
    else:
        bot.edit_message_text("❌ حدث خطأ، حاول لاحقاً.", user_id, w.message_id)

@bot.message_handler(commands=['inbox'])
def check_inbox(message):
    user_id = message.chat.id
    if user_id not in user_emails:
        bot.send_message(user_id, "❌ ليس لديك إيميل!\nاكتب /email لإنشاء واحد.")
        return
    if datetime.now() > user_emails[user_id]["expires_at"]:
        del user_emails[user_id]
        bot.send_message(user_id, "⏰ انتهت صلاحية الإيميل!")
        return
    w = bot.send_message(user_id, "📬 جاري جلب الرسائل...")
    msgs = get_messages(user_emails[user_id]["token"])
    if not msgs:
        bot.edit_message_text(f"📭 صندوق الوارد فارغ\n\n📧 `{user_emails[user_id]['email']}`", user_id, w.message_id, parse_mode="Markdown")
        return
    bot.edit_message_text(f"📬 *لديك {len(msgs)} رسالة:*", user_id, w.message_id, parse_mode="Markdown")
    for i, msg in enumerate(msgs[:10], 1):
        sender = msg.get("from", {}).get("address", "مجهول")
        subject = msg.get("subject", "بدون موضوع")
        kb = telebot.types.InlineKeyboardMarkup()
        kb.add(telebot.types.InlineKeyboardButton("📖 قراءة", callback_data=f"read_{msg.get('id','')}"))
        bot.send_message(user_id, f"📩 *رسالة {i}*\n👤 `{sender}`\n📌 *{subject}*", parse_mode="Markdown", reply_markup=kb)

@bot.callback_query_handler(func=lambda call: call.data.startswith("read_"))
def read_message(call):
    user_id = call.message.chat.id
    if user_id not in user_emails:
        bot.answer_callback_query(call.id, "❌ انتهت جلستك!")
        return
    content = get_message_content(user_emails[user_id]["token"], call.data.replace("read_", ""))
    if content:
        body = content.get("text", content.get("html", "لا يوجد محتوى"))
        if "<" in body:
            import re
            body = re.sub('<[^<]+?>', '', body)
        bot.send_message(user_id, f"📨 *محتوى الرسالة*\n\n👤 `{content.get('from',{}).get('address','')}`\n📌 *{content.get('subject','')}*\n\n{body[:2000]}", parse_mode="Markdown")
        bot.answer_callback_query(call.id, "✅ تم")
    else:
        bot.answer_callback_query(call.id, "❌ تعذر التحميل")

@bot.message_handler(commands=['info'])
def email_info(message):
    user_id = message.chat.id
    if user_id not in user_emails:
        bot.send_message(user_id, "❌ ليس لديك إيميل!")
        return
    d = user_emails[user_id]
    r = d["expires_at"] - datetime.now()
    h, m = int(r.total_seconds()//3600), int((r.total_seconds()%3600)//60)
    bot.send_message(user_id, f"ℹ️ *معلومات الإيميل*\n\n📧 `{d['email']}`\n🔑 `{d['password']}`\n⏰ المتبقي: {h}س {m}د", parse_mode="Markdown")

@bot.message_handler(commands=['delete'])
def delete_email(message):
    user_id = message.chat.id
    if user_id not in user_emails:
        bot.send_message(user_id, "❌ ليس لديك إيميل!")
        return
    email = user_emails[user_id]["email"]
    del user_emails[user_id]
    bot.send_message(user_id, f"🗑️ *تم الحذف!*\n\n`{email}`", parse_mode="Markdown")

def cleanup():
    while True:
        time.sleep(3600)
        expired = [uid for uid, d in user_emails.items() if datetime.now() > d["expires_at"]]
        for uid in expired:
            del user_emails[uid]

threading.Thread(target=cleanup, daemon=True).start()
print("🤖 البوت يعمل...")
bot.infinity_polling()
