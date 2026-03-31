import aiogram
import aiosqlite
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

# --- إعدادات البوت والاتحاد ---
BOT_TOKEN =:"8514724554:AAGNMamA_hsRZtu5h4MRlpTfdzKpRoxv24A"
ORGANIZER_ID = '8147516847''8093554410' # ضع آيدي المنظم (أو جروب المنظمين) لاستلام التقارير النهائية

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# --- إعداد قاعدة البيانات ---
conn = sqlite3.connect('oac_matches.db', check_same_thread=False)
cursor = conn.cursor()

# جدول الكروبات الـ 72
cursor.execute('-1003707678510''-1003650824216'
CREATE TABLE IF NOT EXISTS groups (
    group_id INTEGER PRIMARY KEY,
    invite_link TEXT,
    is_active INTEGER DEFAULT 0, 
    last_match_end TIMESTAMP DEFAULT '2000-01-01 00:00:00'
)
''')

# جدول المواجهات
cursor.execute('''
CREATE TABLE IF NOT EXISTS matches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_link TEXT,
    clans TEXT,
    group_id INTEGER,
    status TEXT DEFAULT 'active'
)
''')
conn.commit()

# --- حالات البوت (FSM) ---
class MatchForm(StatesGroup):
    waiting_for_info = State()

# 1. الترحيب وشرح البوت
@dp.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    welcome_text = (
        "مرحباً بك في بوت نشر مواجهات OAC! 🏆\n\n"
        "أنا هنا لتنظيم مواجهات الكلان، وتوزيعها على الكروبات المتاحة تلقائياً.\n"
        "لبدء مواجهة جديدة، أرسل الأمر /new_match"
    )
    await message.answer(welcome_text)

# 2. طلب معلومات المواجهة
@dp.message(Command("new_match"))
async def request_match_info(message: types.Message, state: FSMContext):
    await message.answer(
        "يرجى إرسال الكلانين ورابط المنشور بهذا الشكل:\n\n"
        "CLAN NAME VS CLAN NAME\n"
        "رابط المنشور"
    )
    await state.set_state(MatchForm.waiting_for_info)

# 3 + 4 + 5 + 6 + 7. استلام البيانات ومعالجتها
@dp.message(MatchForm.waiting_for_info)
async def process_match_info(message: types.Message, state: FSMContext):
    lines = message.text.split('\n')
    if len(lines) < 2:
        await message.answer("⚠️ تنسيق خاطئ! تأكد من إرسال الأسماء في سطر، والرابط في سطر آخر.")
        return

    clans = lines[0].strip()
    post_link = lines[1].strip()

    # (نقطة 6) التحقق من عدم التكرار لنفس المواجهة
    cursor.execute("SELECT group_id FROM matches WHERE post_link = ? AND clans = ? AND status = 'active'", (post_link, clans))
    duplicate = cursor.fetchone()
    if duplicate:
        cursor.execute("SELECT invite_link FROM groups WHERE group_id = ?", (duplicate[0],))
        link = cursor.fetchone()[0]
        await message.answer(f"⚠️ هذه المواجهة مسجلة مسبقاً!\nإليك رابط المواجهة: {link}")
        await state.clear()
        return

    # (نقطة 7) التحقق من الحد الأقصى (8 كروبات لنفس رابط المنشور)
    cursor.execute("SELECT COUNT(*) FROM matches WHERE post_link = ? AND status = 'active'", (post_link,))
    count = cursor.fetchone()[0]
    if count >= 8:
        await message.answer("❌ عذراً، لقد وصل هذا المنشور للحد الأقصى (8 مواجهات نشطة).")
        await state.clear()
        return

    # (نقطة 4 و 8) البحث عن كروب متاح (لم تبدأ فيه مواجهة، ومرت 10 ساعات على آخر مواجهة)
    ten_hours_ago = datetime.now() - timedelta(hours=10)
    cursor.execute('''
        SELECT group_id, invite_link FROM groups 
        WHERE is_active = 0 AND last_match_end <= ?
        LIMIT 1
    ''', (ten_hours_ago.strftime('%Y-%m-%d %H:%M:%S'),))
    
    available_group = cursor.fetchone()

    if not available_group:
        await message.answer("⏳ عذراً، لا يوجد كروب متاح حالياً من الـ 72 كروب (إما مشغولة أو في فترة التبريد 10 ساعات). حاول لاحقاً.")
        await state.clear()
        return

    group_id, invite_link = available_group

    # (نقطة 5 و 8) حجز الكروب وبدء المواجهة
    try:
        # تغيير اسم الجروب وتثبيت المعلومات
        await bot.set_chat_title(group_id, clans)
        pinned_msg = await bot.send_message(group_id, f"🔥 مواجهة جديدة بدأت!\n\n{clans}\nرابط المنشور: {post_link}")
        await bot.pin_chat_message(group_id, pinned_msg.message_id)

        # تحديث قاعدة البيانات
        cursor.execute("UPDATE groups SET is_active = 1 WHERE group_id = ?", (group_id,))
        cursor.execute("INSERT INTO matches (post_link, clans, group_id, status) VALUES (?, ?, ?, 'active')", (post_link, clans, group_id))
        conn.commit()

        await message.answer(f"✅ تم إنشاء المواجهة بنجاح!\n\nالكروب المخصص: {clans}\nالرابط: {invite_link}")
    
    except Exception as e:
        await message.answer(f"⚠️ حدث خطأ أثناء إعداد الكروب. تأكد أن البوت أدمن ولديه الصلاحيات. الخطأ: {e}")

    await state.clear()

# 8 + 9. إنهاء المواجهة (يستخدمه أدمن الكروب)
# التنسيق: /end_match الفائز النجم الحاسم
@dp.message(Command("end_match"))
async def end_match(message: types.Message):
    group_id = message.chat.id
    
    # التأكد أن الكروب مسجل ونشط
    cursor.execute("SELECT id, post_link, clans FROM matches WHERE group_id = ? AND status = 'active'", (group_id,))
    match_data = cursor.fetchone()
    
    if not match_data:
        await message.answer("⚠️ لا توجد مواجهة نشطة في هذا الكروب لكي يتم إنهاؤها.")
        return

    match_id, post_link, clans = match_data
    args = message.text.split(' ', 1)
    
    if len(args) < 2:
        await message.answer("يرجى كتابة معلومات الإنهاء بعد الأمر. مثال:\n/end_match الفائز: كلان X | النجم: اللاعب Y | الحاسم: اللاعب Z")
        return
        
    match_result_info = args[1]

    try:
        # 1. إرجاع اسم الجروب الأصلي
        await bot.set_chat_title(group_id, "OAC MATCHES")
        
        # 2. طرد الجميع (عدا البوت والأدمنية)
        # ملاحظة: يتطلب استدعاء قائمة الأعضاء وطرد من ليس أدمن. (هنا حلقة مبسطة للطرد)
        # في التيليجرام لا يمكن جلب كل الأعضاء بسهولة، يجب استخدام نظام تخزين لمن ينضم ليتم طرده.
        # كإجراء بديل: يمكنك تغيير رابط الدعوة لكي لا يدخل أحد جديد.
        await bot.send_message(group_id, "تم انتهاء المواجهة وسيتم تفريغ الكروب وبدء فترة الانتظار (10 ساعات).")
        
        # 3. تحديث قاعدة البيانات وبدء عداد الـ 10 ساعات
        current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        cursor.execute("UPDATE groups SET is_active = 0, last_match_end = ? WHERE group_id = ?", (current_time, group_id))
        cursor.execute("UPDATE matches SET status = 'completed' WHERE id = ?", (match_id,))
        
        # جلب رابط الجروب
        cursor.execute("SELECT invite_link FROM groups WHERE group_id = ?", (group_id,))
        invite_link = cursor.fetchone()[0]
        conn.commit()

        # 4. إرسال التقرير للمنظم (نقطة 9)
        report_text = (
            "📊 **تقرير نهاية مواجهة** 📊\n\n"
            f"⚔️ المواجهة: {clans}\n"
            f"🏆 النتيجة والتفاصيل:\n{match_result_info}\n\n"
            f"🔗 رابط المنشور: {post_link}\n"
            f"🚪 رابط الكروب: {invite_link}"
        )
        await bot.send_message(ORGANIZER_ID, report_text, parse_mode="Markdown")
        await message.answer("✅ تم إنهاء المواجهة، إرسال التقرير للمنظم، وإغلاق الكروب لمدة 10 ساعات.")

    except Exception as e:
        await message.answer(f"⚠️ حدث خطأ أثناء إنهاء المواجهة: {e}")

# --- تشغيل البوت ---
async def main():
    print("Bot is running...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
