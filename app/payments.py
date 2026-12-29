import logging
from datetime import datetime, timedelta, timezone

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    CopyTextButton,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from sqlalchemy.exc import IntegrityError

from app import database as db
from app import keyboards as kb
from app.config import ADMIN_ID, CARD

router = Router()
router.message.filter(F.chat.type == "private")

STATUS = {"pending": "⏳ در انتظار بررسی", "approved": "✅ تأیید شده", "rejected": "❌ رد شده"}


TEHRAN = timezone(timedelta(hours=3, minutes=30))  # ایران ساعت تابستانی ندارد
WORK_START, WORK_END = 9, 18
OFF_HOURS = ("🕘 رسیدها فقط از ساعت ۹ تا ۱۸ بررسی می‌شوند.\n"
             "در این بازه، در اسرع وقت به فیش شما رسیدگی می‌شود.")


WAIT_NOTE = ("با توجه به حجم بالای ورود، پردازش هر واریز ممکن است طول بکشد. "
             "پس از اعلام ثبت رسید، نیازی به ارسال دوباره نیست. لطفاً صبر کنید.")


class Pay(StatesGroup):
    receipt = State()


def inline(*rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=list(rows))


async def can_pay(telegram_id: int) -> str | None:
    """اگر کاربر نباید پرداخت کند، دلیلش را برمی‌گرداند."""
    user = await db.get_user(telegram_id)
    if not user:
        return "اول ثبت‌نام کنید."
    if user.code:
        return f"پرداخت شما تأیید شده است. کد شما: {user.code}"
    if await db.get_payments(telegram_id, "pending"):
        return f"⏳ رسید شما ثبت شده و در انتظار بررسی است.\n\n{WAIT_NOTE}"
    return None


@router.message(F.text == kb.PAY)
async def show_card(message: Message, state: FSMContext):
    await state.clear()
    if reason := await can_pay(message.from_user.id):
        await message.answer(reason)
        return
    card = CARD
    user = await db.get_user(message.from_user.id)
    rial = user.amount * 10
    await state.set_state(Pay.receipt)
    await state.update_data(card_number=card["number"])
    line = "ـــــــــــــــــــــــــــــــ"
    await message.answer(
        f"مبلغ <b>{user.amount:,} تومان</b> ({rial:,} ریال) را به کارت زیر "
        "واریز کنید و سپس رسید را بفرستید (عکس یا متن پیام رسید) 👇\n\n"
        f"{line}\n"
        f"<code>{card['number']}</code>\n"
        f"{card['owner']} - {card['bank']}\n"
        f"{line}\n\n"
        "❗️ <b>مبلغ را دقیقاً همین عدد (تا رقم آخر) واریز کنید و رند نکنید.</b>\n"
        "❗️ مسئولیت واریز اشتباه بر عهده کاربر است.\n"
        "❗️ کد شما پس از بررسی و تأیید رسید صادر می‌شود.",
        parse_mode="HTML",
        reply_markup=inline(
            [  # دو دکمه کنار هم
                InlineKeyboardButton(text="کپی شماره کارت",
                                     copy_text=CopyTextButton(text=card["number"])),
                InlineKeyboardButton(text="کپی مبلغ",
                                     copy_text=CopyTextButton(text=str(rial))),
            ],
            [InlineKeyboardButton(text="ارسال رسید پرداخت", callback_data="send_receipt")],
            [InlineKeyboardButton(text="↪️ بازگشت", callback_data="back", style="primary")],
        ),
    )


@router.callback_query(F.data == "send_receipt")
async def ask_receipt(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    if reason := await can_pay(callback.from_user.id):
        await callback.message.answer(reason)
        return
    await state.set_state(Pay.receipt)
    await state.update_data(card_number=CARD["number"])
    await callback.message.answer("🧾 عکس رسید یا متن پیامک واریز را همین‌جا بفرستید.")


@router.callback_query(F.data == "back")
async def back(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.answer()
    await callback.message.delete()  # منوی پایین صفحه سر جایش است


TEXT_PREFIX = "text:"  # رسید متنی با این پیشوند ذخیره می‌شود


async def send_to_admin(bot: Bot, payment) -> None:
    user = await db.get_user(payment.telegram_id)
    info = (f"رسید #{payment.id} | {STATUS[payment.status]}\n👤 {user.full_name}\n"
            f"📱 {user.mobile}\n💰 {payment.amount:,} تومان")
    markup = None
    if payment.status == "pending":
        markup = inline([
            InlineKeyboardButton(text="✅ تأیید", callback_data=f"ok:{payment.id}", style="success"),
            InlineKeyboardButton(text="❌ رد", callback_data=f"no:{payment.id}", style="danger"),
        ])
    receipt = payment.receipt_file_id
    if receipt.startswith(TEXT_PREFIX):
        await bot.send_message(ADMIN_ID, f"{info}\n\n📝 متن رسید:\n{receipt[len(TEXT_PREFIX):]}",
                               reply_markup=markup)
    else:
        await bot.send_photo(ADMIN_ID, receipt, caption=info, reply_markup=markup)


MENU = {kb.REGISTER, kb.PAY, kb.TRACK, kb.CODES, kb.RECEIPTS, kb.HELP}


@router.message(Pay.receipt, F.photo)
@router.message(Pay.receipt, F.text, ~F.text.in_(MENU), ~F.text.startswith("/"))
async def get_receipt(message: Message, state: FSMContext, bot: Bot):
    if message.photo:
        receipt = message.photo[-1].file_id  # بزرگ‌ترین سایز عکس
    else:
        if not 10 <= len(message.text) <= 800 or not any(c.isdigit() for c in message.text):
            await message.answer("متن کامل پیامک رسید را بفرستید (شامل مبلغ و شماره پیگیری).")
            return
        receipt = TEXT_PREFIX + message.text
    data = await state.get_data()
    user = await db.get_user(message.from_user.id)
    try:
        payment = await db.create_payment(
            telegram_id=message.from_user.id,
            amount=user.amount,
            card_number=data["card_number"],
            receipt_file_id=receipt,
        )
    except IntegrityError:
        await message.answer("رسید قبلی شما در انتظار بررسی است.")
        return
    await state.clear()
    await message.answer("✅ <b>رسید شما دریافت شد.</b>\n\n"
        f"⏳ در سریع‌ترین زمان ممکن رسیدگی می‌شود.\n\n{WAIT_NOTE}",
        parse_mode="HTML",
    )
    try:
        await send_to_admin(bot, payment)
    except Exception:  # رسید ذخیره شده و از «رسیدها» در پنل ادمین دیده می‌شود
        logging.exception("could not notify admin")


@router.message(Pay.receipt, ~F.text)
async def wrong_type(message: Message):
    await message.answer("رسید را به صورت عکس یا متن بفرستید (نه فایل).")


@router.message(F.text.in_({kb.TRACK, kb.RECEIPTS}))
async def my_payments(message: Message, state: FSMContext):
    await state.clear()
    if message.text == kb.TRACK and not WORK_START <= datetime.now(TEHRAN).hour < WORK_END:
        await message.answer(OFF_HOURS)
    payments = await db.get_payments(message.from_user.id)
    if not payments:
        await message.answer("هنوز واریزی ثبت نشده است.")
        return
    lines = [f"رسید #{p.id} | {p.amount:,} تومان | {STATUS[p.status]}" for p in payments[-10:]]
    if any(p.status == "pending" for p in payments):
        lines.append(f"\n{WAIT_NOTE}")
    await message.answer("\n".join(lines))


# ---------- ادمین ----------

@router.callback_query(F.data.regexp(r"^(ok|no):\d+$"), F.from_user.id == ADMIN_ID)
async def review(callback: CallbackQuery, bot: Bot):
    action, payment_id = callback.data.split(":")
    approve = action == "ok"
    result = await db.review_payment(int(payment_id), approve)
    if result is None:
        await callback.answer("این رسید قبلاً بررسی شده است.", show_alert=True)
        return
    telegram_id, code = result
    await callback.answer("ثبت شد.")
    result_line = f"\n\n{STATUS['approved' if approve else 'rejected']}"
    if callback.message.photo:
        await callback.message.edit_caption(caption=callback.message.caption + result_line)
    else:
        await callback.message.edit_text(callback.message.text + result_line)
    text = (f"✅ پرداخت شما تأیید شد.\n🎫 کد شما: {code}" if approve
            else "❌ رسید شما تأیید نشد. می‌توانید دوباره از «واریز» رسید بفرستید.")
    try:
        await bot.send_message(telegram_id, text)
    except Exception:
        logging.exception("could not notify user")