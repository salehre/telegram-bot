from io import BytesIO

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import BufferedInputFile, Message
from openpyxl import Workbook
from openpyxl.styles import Font
from sqlalchemy import select

from app.config import ADMIN_ID
from app.database import Session, User

router = Router()
# فقط ادمین و فقط در چت خصوصی
router.message.filter(F.chat.type == "private", F.from_user.id == ADMIN_ID)


def build_excel(users) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "کاربران"
    sheet.sheet_view.rightToLeft = True

    sheet.append(["ردیف", "نام", "موبایل", "کد ملی", "کد اختصاصی", "آیدی تلگرام"])
    for index, user in enumerate(users, start=1):
        sheet.append([index, user.full_name, user.mobile, user.national_code,
                      user.code, user.telegram_id])
        # نام را همیشه متن در نظر بگیر تا چیزی مثل =1+1 فرمول اجرا نشود
        sheet.cell(row=sheet.max_row, column=2).data_type = "s"

    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for column, width in zip("ABCDEF", (8, 30, 16, 16, 16, 18)):
        sheet.column_dimensions[column].width = width

    buffer = BytesIO()  # فایل در حافظه ساخته می‌شود، نه روی دیسک
    workbook.save(buffer)
    return buffer.getvalue()


@router.message(Command("export"))
async def export(message: Message):
    async with Session() as session:
        users = (await session.scalars(select(User).order_by(User.id))).all()
    file = BufferedInputFile(build_excel(users), filename="users.xlsx")
    await message.answer_document(file, caption=f"تعداد کاربران: {len(users)}")