import asyncio
import logging
import os
from dotenv import load_dotenv

from aiogram import Bot, Dispatcher, F, types, BaseMiddleware
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove

from google import genai
from google.genai import types as genai_types
import gspread
from oauth2client.service_account import ServiceAccountCredentials

# Envs load
load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = os.getenv("ADMIN_ID")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GOOGLE_CREDENTIALS_FILE = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
GOOGLE_SHEET_URL = os.getenv("GOOGLE_SHEET_URL")

# AI Setup
if GEMINI_API_KEY and GEMINI_API_KEY != "your_gemini_api_key_here":
    ai_client = genai.Client(api_key=GEMINI_API_KEY)
else:
    ai_client = None

# Aiogram setup
if not BOT_TOKEN or BOT_TOKEN == "your_telegram_bot_token_here":
    raise ValueError("Iltimos, .env faylini yarating va BOT_TOKEN ni o'rnating! Hozir token topilmadi.")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
logging.basicConfig(level=logging.INFO)

# --- Bad words config ---
bad_words = ["jinni", "ahmoq", "jallab", "haromi", "kot", "qotoq", "sokin1", "sokin2", "sokin3"]
user_warnings = {}
blocked_users = set()

def contains_bad_word(text):
    text = text.lower()
    return any(word in text for word in bad_words)

def check_user_message(user_id, text):
    if user_id in blocked_users:
        return "⛔ Siz vaqtincha cheklangansiz. Batafsil ma’lumot uchun administrator bilan bog‘laning."

    if contains_bad_word(text):
        user_warnings[user_id] = user_warnings.get(user_id, 0) + 1

        if user_warnings[user_id] == 1:
            return "⚠️ Iltimos, madaniyat doirasida yozing. Men sizga o‘quv markaz bo‘yicha mamnuniyat bilan yordam beraman."
        elif user_warnings[user_id] == 2:
            return "🚫 Iltimos, haqoratli yoki nojo‘ya so‘z ishlatmang. Aks holda bot sizga javob bermaydi."
        else:
            blocked_users.add(user_id)
            return "⛔ Siz nojo‘ya so‘z ishlatganingiz sababli vaqtincha cheklab qo‘yildingiz."

    return None

class BadWordMiddleware(BaseMiddleware):
    async def __call__(self, handler, event: types.Message, data: dict):
        if event.text:
            warn_msg = check_user_message(event.from_user.id, event.text)
            if warn_msg:
                await event.answer(warn_msg)
                return
        return await handler(event, data)

dp.message.middleware(BadWordMiddleware())
# ------------------------

# Google Sheets Setup
def get_sheet():
    try:
        scope = ['https://spreadsheets.google.com/feeds',
                 'https://www.googleapis.com/auth/drive']
        creds = ServiceAccountCredentials.from_json_keyfile_name(GOOGLE_CREDENTIALS_FILE, scope)
        client = gspread.authorize(creds)
        spreadsheet = client.open_by_url(GOOGLE_SHEET_URL)
        sheet = spreadsheet.sheet1
        return sheet
    except Exception as e:
        logging.error(f"Google Sheet error: {e}")
        return None

# States
class Registration(StatesGroup):
    name = State()
    phone = State()
    course = State()

# Keyboards
def main_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📝 Ro'yxatdan o'tish")],
            [KeyboardButton(text="📞 Biz bilan aloqa"), KeyboardButton(text="ℹ️ Markaz haqida")]
        ],
        resize_keyboard=True
    )

def phone_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📱 Telefon raqamni yuborish", request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True
    )

def courses_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🇬🇧 Ingliz tili"), KeyboardButton(text="🇷🇺 Rus tili")],
            [KeyboardButton(text="💻 IT va Dasturlash"), KeyboardButton(text="📐 Matematika")],
            [KeyboardButton(text="❌ Bekor qilish")]
        ],
        resize_keyboard=True,
        one_time_keyboard=True
    )

@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    await message.answer(
        f"Assalomu alaykum, {message.from_user.full_name}!\n\n"
        f"O'quv markazimizning rasmiy botiga xush kelibsiz. Men sun'iy intellekt menejeri bo'laman. "
        f"Savollaringiz bo'lsa beravering yoki quyidagi tugmalardan foydalaning.",
        reply_markup=main_keyboard()
    )

@dp.message(F.text == "📝 Ro'yxatdan o'tish")
async def start_registration(message: types.Message, state: FSMContext):
    await message.answer("Iltimos, ism va familiyangizni kiriting:", reply_markup=ReplyKeyboardRemove())
    await state.set_state(Registration.name)

@dp.message(F.text == "❌ Bekor qilish")
async def cancel_registration(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer("Ro'yxatdan o'tish bekor qilindi.", reply_markup=main_keyboard())

@dp.message(Registration.name)
async def process_name(message: types.Message, state: FSMContext):
    await state.update_data(name=message.text)
    await message.answer("Rahmat! Endi telefon raqamingizni yuboring:", reply_markup=phone_keyboard())
    await state.set_state(Registration.phone)

@dp.message(Registration.phone, F.contact)
async def process_phone_contact(message: types.Message, state: FSMContext):
    await state.update_data(phone=message.contact.phone_number)
    await message.answer("Qaysi kursimizga qatnashmoqchisiz?", reply_markup=courses_keyboard())
    await state.set_state(Registration.course)

@dp.message(Registration.phone)
async def process_phone_text(message: types.Message, state: FSMContext):
    await state.update_data(phone=message.text)
    await message.answer("Qaysi kursimizga qatnashmoqchisiz?", reply_markup=courses_keyboard())
    await state.set_state(Registration.course)

@dp.message(Registration.course)
async def process_course(message: types.Message, state: FSMContext):
    course = message.text
    if course == "❌ Bekor qilish":
        await cancel_registration(message, state)
        return
        
    user_data = await state.get_data()
    name = user_data['name']
    phone = user_data['phone']
    username = f"@{message.from_user.username}" if message.from_user.username else "-"
    
    # Send to admin
    try:
         text = (
            f"🔔 YANgi LEAD!\n\n"
            f"👤 Ismi: {name}\n"
            f"📞 Tel: {phone}\n"
            f"📚 Kurs: {course}\n"
            f"🔗 Username: {username}"
         )
         if ADMIN_ID:
             await bot.send_message(chat_id=ADMIN_ID, text=text)
    except Exception as e:
        logging.error(f"Failed to send to admin: {e}")

    # Save to Google Sheets
    sheet = get_sheet()
    if sheet:
        try:
            # Assuming columns: Sana | Ism | Telefon | Kurs | Username
            from datetime import datetime
            date_now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            sheet.append_row([date_now, name, f"'{phone}", course, username])
        except Exception as e:
            logging.error(f"Failed to append to Google sheet: {e}")

    await message.answer(
        "Arizangiz qabul qilindi! Tez orada menejerlarimiz siz bilan bog'lanishadi.",
        reply_markup=main_keyboard()
    )
    await state.clear()

@dp.message(F.text == "📞 Biz bilan aloqa")
async def contact_us(message: types.Message):
    await message.answer("📍 Manzilimiz: Toshkent shahri, ... (manzilni kiriting)\n"
                         "📞 Telefon: +998 90 123 45 67\n"
                         "⏰ Ish vaqti: 09:00 - 20:00")

@dp.message(F.text == "ℹ️ Markaz haqida")
async def about_center(message: types.Message):
    await message.answer("Bizning o'quv markazimiz 5 yildan beri sifatli ta'lim berib kelmoqda. "
                         "Eng tajribali ustozlar va zamonaviy metodikalar bilan o'qitamiz.")

@dp.message()
async def chat_with_ai(message: types.Message):
    if not ai_client:
         await message.answer("AI hozircha ish faoliyatida emas. Iltimos, administratorga xabar bering.")
         return
         
    # Send user msg to AI using gemini chat session
    # Simple generate content (without heavy memory context for simplicity)
    # Read instructions from prompt.txt
    try:
        with open("prompt.txt", "r", encoding="utf-8") as file:
            system_instruction = file.read()
    except FileNotFoundError:
        system_instruction = "Sen yaxshi bot san."
        
    try:
        response = ai_client.models.generate_content(
            model='gemini-2.5-flash',
            contents=message.text,
            config=genai_types.GenerateContentConfig(
                temperature=0.7,
                system_instruction=system_instruction,
            ),
        )
        await message.answer(response.text)
    except Exception as e:
        logging.error(f"AI response error: {e}")
        await message.answer("Kechirasiz, sun'iy intellekt javob berishda xatolikka uchradi.")

async def main():
    print("Bot ishga tushdi...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
