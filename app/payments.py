import logging

from aiogram import Bot, F, Router
from aiogram.filters import Command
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
from app.config import ADMIN_ID, CARD, PRICE_TOMAN

router = Router()
router.message.filter(F.chat.type == "private")

STATUS = {"pending": "⏳ در انتظار بررسی", "approved": "✅ تأیید شده", "rejected": "❌ رد شده"}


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
        return "رسید شما در انتظار بررسی است."
    return None


@router.message(F.text == kb.PAY)
async def show_card(message: Message, state: FSMContext):
    await state.clear()
    if reason := await can_pay(message.from_user.id):
        await message.answer(reason)
        return
    card = CARD
    rial = PRICE_TOMAN * 10
    await state.set_state(Pay.receipt)
    await state.update_data(card_number=card["number"])
    line = "ـــــــــــــــــــــــــــــــ"
    await message.answer(
        f"مبلغ <b>{PRICE_TOMAN:,} تومان</b> ({rial:,} ریال) را به کارت زیر "
        "واریز کنید و سپس عکس رسید را بفرستید 👇\n\n"
        f"{line}\n"
        f"<code>{card['number']}</code>\n"
        f"{card['owner']} - {card['bank']}\n"
        f"{line}\n\n"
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
    await callback.message.answer("📸 عکس رسید واریز را همین‌جا بفرستید.")


@router.callback_query(F.data == "back")
async def back(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.answer()
    await callback.message.delete()  # منوی پایین صفحه سر جایش است


async def send_to_admin(bot: Bot, payment) -> None:
    user = await db.get_user(payment.telegram_id)
    await bot.send_photo(
        ADMIN_ID,
        payment.receipt_file_id,
        caption=(f"رسید #{payment.id}\n👤 {user.full_name}\n📱 {user.mobile}\n"
                 f"💰 {payment.amount:,} تومان\n💳 کارت مقصد: {payment.card_number}"),
        reply_markup=inline([
            InlineKeyboardButton(text="✅ تأیید", callback_data=f"ok:{payment.id}", style="success"),
            InlineKeyboardButton(text="❌ رد", callback_data=f"no:{payment.id}", style="danger"),
        ]),
    )


@router.message(Pay.receipt, F.photo)
async def get_receipt(message: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    try:
        payment = await db.create_payment(
            telegram_id=message.from_user.id,
            amount=PRICE_TOMAN,
            card_number=data["card_number"],
            receipt_file_id=message.photo[-1].file_id,  # بزرگ‌ترین سایز عکس
        )
    except IntegrityError:
        await message.answer("رسید قبلی شما در انتظار بررسی است.")
        return
    await state.clear()
    await message.answer("✅ رسید دریافت شد. بعد از بررسی به شما خبر می‌دهیم.")
    try:
        await send_to_admin(bot, payment)
    except Exception:  # رسید ذخیره شده و با /pending دوباره دیده می‌شود
        logging.exception("could not notify admin")


MENU = {kb.REGISTER, kb.PAY, kb.TRACK, kb.CODES, kb.RECEIPTS, kb.HELP}


@router.message(Pay.receipt, ~F.text.in_(MENU), ~F.text.startswith("/"))
async def not_a_photo(message: Message):
    await message.answer("لطفاً رسید را به صورت عکس بفرستید (نه فایل).")


@router.message(F.text.in_({kb.TRACK, kb.RECEIPTS}))
async def my_payments(message: Message, state: FSMContext):
    await state.clear()
    payments = await db.get_payments(message.from_user.id)
    if not payments:
        await message.answer("هنوز واریزی ثبت نشده است.")
        return
    lines = [f"رسید #{p.id} | {p.amount:,} تومان | {STATUS[p.status]}" for p in payments[-10:]]
    await message.answer("\n".join(lines))


# ---------- ادمین ----------

@router.message(Command("pending"), F.from_user.id == ADMIN_ID)
async def pending(message: Message, bot: Bot):
    payments = await db.get_payments(status="pending")
    if not payments:
        await message.answer("رسیدی در انتظار نیست.")
    for payment in payments[:10]:
        await send_to_admin(bot, payment)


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
    await callback.message.edit_caption(
        caption=f"{callback.message.caption}\n\n{STATUS['approved' if approve else 'rejected']}"
    )
    text = (f"✅ پرداخت شما تأیید شد.\n🎫 کد شما: {code}" if approve
            else "❌ رسید شما تأیید نشد. می‌توانید دوباره از «واریز» رسید بفرستید.")
    try:
        await bot.send_message(telegram_id, text)
    except Exception:
        logging.exception("could not notify user")