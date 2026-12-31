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

from app import database as db
from app import keyboards as kb
from app.config import ADMIN_ID, CARD

router = Router()
router.message.filter(F.chat.type == "private")

STATUS = {"awaiting": "💤 منتظر واریز", "pending": "⏳ در انتظار بررسی", "approved": "✅ تأیید شده", "rejected": "❌ رد شده"}


TEHRAN = timezone(timedelta(hours=3, minutes=30))  # ایران ساعت تابستانی ندارد
WORK_START, WORK_END = 9, 18
OFF_HOURS = ("🕘 رسیدها فقط از ساعت ۹ تا ۱۸ بررسی می‌شوند.\n"
             "در این بازه، در اسرع وقت به فیش شما رسیدگی می‌شود.")


WAIT_NOTE = ("با توجه به حجم بالای ورود، پردازش هر واریز ممکن است طول بکشد. "
             "پس از اعلام ثبت رسید، نیازی به ارسال دوباره نیست. لطفاً صبر کنید.")


class Pay(StatesGroup):
    receipt = State()


class Review(StatesGroup):
    reason = State()  # ادمین در حال نوشتن دلیل رد


def inline(*rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=list(rows))


@router.message(F.text == kb.PAY)
async def choose_plan(message: Message, state: FSMContext):
    await state.clear()
    if not await db.get_user(message.from_user.id):
        await message.answer("اول ثبت‌نام کنید.")
        return
    plans = await db.fetch(db.Plan, db.Plan.active)
    if not plans:
        await message.answer("در حال حاضر قرعه‌کشی فعالی نداریم.")
    elif len(plans) == 1:
        await show_card(message, state, message.from_user.id, plans[0].id)
    else:
        rows = [[InlineKeyboardButton(text=f"🎟 {p.title} - {p.price:,} تومان",
                                      callback_data=f"plan:{p.id}", style="primary")]
                for p in plans]
        await message.answer("قرعه‌کشی را انتخاب کنید:", reply_markup=inline(*rows))


@router.callback_query(F.data.startswith("plan:"))
async def pick_plan(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.answer()
    await show_card(callback.message, state, callback.from_user.id, int(callback.data.split(":")[1]))


async def show_card(message: Message, state: FSMContext, telegram_id: int, plan_id: int):
    order, reason = await db.get_or_create_order(telegram_id, plan_id)
    if reason:
        if reason == "pending":
            reason = f"⏳ رسید شما ثبت شده و در انتظار بررسی است.\n\n{WAIT_NOTE}"
        await message.answer(reason)
        return
    card = CARD
    rial = order.amount * 10
    await state.set_state(Pay.receipt)
    await state.update_data(order_id=order.id)
    line = "ـــــــــــــــــــــــــــــــ"
    await message.answer(
        f"مبلغ <b>{order.amount:,} تومان</b> ({rial:,} ریال) را به کارت زیر "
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
            [InlineKeyboardButton(text="ارسال رسید پرداخت", callback_data=f"send_receipt:{order.id}")],
            [InlineKeyboardButton(text="↪️ بازگشت", callback_data="back", style="primary")],
        ),
    )


@router.callback_query(F.data.startswith("send_receipt:"))
async def ask_receipt(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    order = await db.get(db.Order, int(callback.data.split(":")[1]))
    if not order or order.telegram_id != callback.from_user.id \
            or order.status not in ("awaiting", "rejected"):
        await callback.message.answer("برای این سفارش نیازی به ارسال رسید نیست.")
        return
    await state.set_state(Pay.receipt)
    await state.update_data(order_id=order.id)
    await callback.message.answer("🧾 عکس رسید یا متن پیامک واریز را همین‌جا بفرستید.")


@router.callback_query(F.data == "back")
async def back(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.answer()
    await callback.message.delete()  # منوی پایین صفحه سر جایش است


TEXT_PREFIX = "text:"  # رسید متنی با این پیشوند ذخیره می‌شود


async def send_to_admin(bot: Bot, order) -> None:
    user = await db.get_user(order.telegram_id)
    plan = await db.get(db.Plan, order.plan_id)
    info = (f"رسید #{order.id} | {STATUS[order.status]}\n🎟 {plan.title}\n👤 {user.full_name}\n"
            f"📱 {user.mobile}\n💰 {order.amount:,} تومان")
    markup = None
    if order.status == "pending":
        markup = inline([
            InlineKeyboardButton(text="✅ تأیید", callback_data=f"ok:{order.id}", style="success"),
            InlineKeyboardButton(text="❌ رد", callback_data=f"no:{order.id}", style="danger"),
        ])
    if order.receipt.startswith(TEXT_PREFIX):
        await bot.send_message(ADMIN_ID, f"{info}\n\n📝 متن رسید:\n{order.receipt[len(TEXT_PREFIX):]}",
                               reply_markup=markup)
    else:
        await bot.send_photo(ADMIN_ID, order.receipt, caption=info, reply_markup=markup)


@router.message(Pay.receipt, F.photo)
@router.message(Pay.receipt, F.text, ~F.text.in_(kb.USER_BUTTONS), ~F.text.startswith("/"))
async def get_receipt(message: Message, state: FSMContext, bot: Bot):
    if message.photo:
        receipt = message.photo[-1].file_id  # بزرگ‌ترین سایز عکس
    else:
        if not 10 <= len(message.text) <= 800 or not any(c.isdigit() for c in message.text):
            await message.answer("متن کامل پیامک رسید را بفرستید (شامل مبلغ و شماره پیگیری).")
            return
        receipt = TEXT_PREFIX + message.text
    order_id = (await state.get_data())["order_id"]
    order = await db.submit_receipt(order_id, receipt)
    if order is None:
        await state.clear()
        await message.answer("رسید این سفارش قبلاً ثبت شده است.")
        return
    await state.clear()
    await message.answer("✅ <b>رسید شما دریافت شد.</b>\n\n"
        f"⏳ در سریع‌ترین زمان ممکن رسیدگی می‌شود.\n\n{WAIT_NOTE}",
        parse_mode="HTML",
    )
    try:
        await send_to_admin(bot, order)
    except Exception:  # رسید ذخیره شده و از «رسیدها» در پنل ادمین دیده می‌شود
        logging.exception("could not notify admin")


@router.message(Pay.receipt, ~F.text)
async def wrong_type(message: Message):
    await message.answer("رسید را به صورت عکس یا متن بفرستید (نه فایل).")


@router.message(F.text == kb.TRACK)
async def my_payments(message: Message, state: FSMContext):
    await state.clear()
    if not WORK_START <= datetime.now(TEHRAN).hour < WORK_END:
        await message.answer(OFF_HOURS)
    orders = await db.fetch(db.Order, db.Order.telegram_id == message.from_user.id,
                            db.Order.status != "awaiting")
    if not orders:
        await message.answer("هنوز واریزی ثبت نشده است.")
        return
    lines = []
    for o in orders[-10:]:
        plan = await db.get(db.Plan, o.plan_id)
        lines.append(f"{plan.title} | {o.amount:,} تومان | {STATUS[o.status]}")
        if o.reject_reason:
            lines.append(f"📝 دلیل رد: {o.reject_reason}")
    if any(o.status == "pending" for o in orders):
        lines.append(f"\n{WAIT_NOTE}")
    await message.answer("\n".join(lines))


# ---------- ادمین ----------

async def finish_review(bot: Bot, order_id: int, approve: bool, reason: str | None = None):
    """True یا False (قبلاً بررسی شده) یا "full"."""
    order = await db.review_order(order_id, approve, reason)
    if order is None:
        return False
    if order == "full":
        return "full"
    if approve:
        text = f"✅ پرداخت شما تأیید شد.\n🎫 کد شما: {order.code}"
    else:
        text = "❌ رسید شما تأیید نشد."
        if reason:
            text += f"\n📝 دلیل: {reason}"
        text += "\nمی‌توانید دوباره از «واریز» رسید بفرستید."
    try:
        await bot.send_message(order.telegram_id, text)
    except Exception:
        logging.exception("could not notify user")
    return True


@router.callback_query(F.data.regexp(r"^ok:\d+$"), F.from_user.id == ADMIN_ID)
async def approve_payment(callback: CallbackQuery, bot: Bot):
    done = await finish_review(bot, int(callback.data.split(":")[1]), approve=True)
    if done == "full":
        await callback.answer("ظرفیت پر است. مبلغ را برگردانید و رسید را رد کنید.", show_alert=True)
        return
    if not done:
        await callback.answer("این رسید قبلاً بررسی شده است.", show_alert=True)
        return
    await callback.answer("تأیید شد.")
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.reply(STATUS["approved"])


@router.callback_query(F.data.regexp(r"^no:\d+$"), F.from_user.id == ADMIN_ID)
async def ask_reason(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    order_id = int(callback.data.split(":")[1])
    await state.set_state(Review.reason)
    await state.update_data(order_id=order_id)
    await callback.message.answer(
        f"دلیل رد رسید #{order_id} را بنویسید (برای لغو /cancel):",
        reply_markup=inline([InlineKeyboardButton(text="رد بدون توضیح", style="danger",
                                                  callback_data=f"noreason:{order_id}")]),
    )


@router.message(Review.reason, F.from_user.id == ADMIN_ID, F.text,
                ~F.text.in_(kb.USER_BUTTONS), ~F.text.startswith("/"))
async def reject_with_reason(message: Message, state: FSMContext, bot: Bot):
    if len(message.text) > 500:
        await message.answer("دلیل را کوتاه‌تر بنویسید (حداکثر ۵۰۰ حرف).")
        return
    order_id = (await state.get_data())["order_id"]
    await state.clear()
    done = await finish_review(bot, order_id, approve=False, reason=message.text)
    await message.answer(f"رسید #{order_id} رد شد." if done else "این رسید قبلاً بررسی شده است.")


@router.callback_query(F.data.startswith("noreason:"), F.from_user.id == ADMIN_ID)
async def reject_without_reason(callback: CallbackQuery, state: FSMContext, bot: Bot):
    await state.clear()
    done = await finish_review(bot, int(callback.data.split(":")[1]), approve=False)
    await callback.answer()
    await callback.message.edit_text("رسید رد شد." if done else "این رسید قبلاً بررسی شده است.")