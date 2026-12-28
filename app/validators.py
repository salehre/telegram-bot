import re

# تبدیل ارقام فارسی و عربی به انگلیسی
DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def normalize_mobile(text: str) -> str | None:
    value = text.translate(DIGITS).replace(" ", "").replace("-", "")
    value = re.sub(r"^(\+98|0098|98)", "0", value)
    return value if re.fullmatch(r"09[0-9]{9}", value) else None


def normalize_national_code(text: str) -> str | None:
    value = text.translate(DIGITS).strip()
    if not re.fullmatch(r"[0-9]{10}", value) or len(set(value)) == 1:
        return None
    total = sum(int(value[i]) * (10 - i) for i in range(9))
    remainder = total % 11
    check = remainder if remainder < 2 else 11 - remainder
    return value if check == int(value[9]) else None
