from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, ReplyKeyboardRemove
from sqlalchemy.exc import IntegrityError

from app import database as db
from app import keyboards as kb
from app import texts
from app.keyboards import contact_kb, main_menu
from app.validators import normalize_mobile, normalize_national_code

router = Router()
router.message.filter(F.chat.type == "private")  # فقط چت خصوصی


class Register(StatesGroup):  # مراحل فرم
    full_name = State()
    mobile = State()
    national_code = State()


@router.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.clear()
    user = await db.get_user(message.from_user.id)
    await message.answer(texts.WELCOME.format(name=message.from_user.first_name),
                         reply_markup=main_menu(registered=user is not None))


@router.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext):
    await state.clear()
    user = await db.get_user(message.from_user.id)
    await message.answer("لغو شد.", reply_markup=main_menu(registered=user is not None))


# دکمه‌های منو باید قبل از مراحل فرم باشند،
# وگرنه وسط ثبت‌نام، متن دکمه به عنوان نام خوانده می‌شود
@router.message(F.text == kb.REGISTER)
async def register(message: Message, state: FSMContext):
    await state.clear()
    if await db.get_user(message.from_user.id):
        await message.answer("شما قبلاً ثبت‌نام کرده‌اید.",
                             reply_markup=main_menu(registered=True))
        return
    if (await db.get_stats())[2] == 0:
        await message.answer("ظرفیت ثبت‌نام تکمیل شده است.")
        return
    await state.set_state(Register.full_name)
    await message.answer("نام و نام خانوادگی خود را بنویسید:",
                         reply_markup=ReplyKeyboardRemove())


@router.message(F.text == kb.CODES)
async def codes(message: Message, state: FSMContext):
    await state.clear()
    user = await db.get_user(message.from_user.id)
    if user and user.code:
        await message.answer(f"🎫 کد شما: {user.code}")
    else:
        await message.answer("هنوز کدی برای شما صادر نشده است.")


@router.message(F.text == kb.HELP)
async def help_(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(texts.HELP)


@router.message(Register.full_name, F.text)
async def get_name(message: Message, state: FSMContext):
    name = message.text.strip()
    if not 3 <= len(name) <= 100 or name.startswith("/"):
        await message.answer("نام باید بین ۳ تا ۱۰۰ حرف باشد:")
        return
    await state.update_data(full_name=name)
    await state.set_state(Register.mobile)
    await message.answer("شماره موبایل را بفرستید یا دکمه زیر را بزنید:",
                         reply_markup=contact_kb)


@router.message(Register.mobile, F.contact | F.text)
async def get_mobile(message: Message, state: FSMContext):
    if message.contact:
        if message.contact.user_id != message.from_user.id:
            await message.answer("لطفاً شماره خودتان را بفرستید.")
            return
        raw = message.contact.phone_number
    else:
        raw = message.text
    mobile = normalize_mobile(raw)
    if not mobile:
        await message.answer("شماره معتبر نیست. مثال: 09123456789")
        return
    await state.update_data(mobile=mobile)
    await state.set_state(Register.national_code)
    await message.answer("کد ملی ۱۰ رقمی را وارد کنید:",
                         reply_markup=ReplyKeyboardRemove())


@router.message(Register.national_code, F.text)
async def get_national_code(message: Message, state: FSMContext):
    national_code = normalize_national_code(message.text)
    if not national_code:
        await message.answer("کد ملی معتبر نیست. دوباره وارد کنید:")
        return
    data = await state.get_data()
    try:
        created = await db.create_user(telegram_id=message.from_user.id,
                             national_code=national_code, **data)
    except IntegrityError:  # نقض unique
        await message.answer("این کد ملی قبلاً ثبت شده است.")
        return
    if not created:
        await state.clear()
        await message.answer("ظرفیت ثبت‌نام تکمیل شده است.",
                             reply_markup=main_menu(registered=False))
        return
    await state.clear()
    await message.answer("✅ مشخصات شما ثبت شد. برای تکمیل، پرداخت کنید:",
                         reply_markup=main_menu(registered=True))