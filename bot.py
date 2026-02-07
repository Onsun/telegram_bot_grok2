import asyncio
import logging
import random
from pathlib import Path
from io import BytesIO

from aiogram import Bot, Dispatcher, Router, F
from aiogram.filters import CommandStart
from aiogram.types import Message, BufferedInputFile
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties

logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
)

TOKEN = "8345948977:AAH9YNpDnuOdrzf1JMgIkeisJg9zNh3mONc"  # Замените!

DOWNLOAD_DIR = Path("downloads")
DOWNLOAD_DIR.mkdir(exist_ok=True)

reader = None

router = Router()

@router.message(CommandStart())
async def cmd_start(message: Message):
    logging.info(f"/start от пользователя {message.from_user.id}")
    await message.answer(
        "Отлично! Теперь просто пришлите мне PDF, JPG или PNG для получения текста и файла в формате Word (DOCX). "
        "Не стесняйтесь присылать большие файлы."
    )

async def init_ocr():
    global reader
    if reader is None:
        logging.info("Загрузка моделей easyocr...")
        try:
            import easyocr
            reader = easyocr.Reader(['ru', 'en'], gpu=False)
            logging.info("Модели загружены!")
        except Exception as e:
            logging.error(f"Ошибка easyocr: {e}")
            reader = False

async def ocr_image(image_path: Path) -> str:
    if reader is False:
        return "Ошибка загрузки моделей OCR."
    try:
        result = reader.readtext(str(image_path), detail=1, paragraph=False)
        logging.info(f"OCR результат: {len(result)} строк")

        if not result:
            return "Текст не распознан."

        # Сортировка по Y-координате (сверху вниз)
        result.sort(key=lambda x: (x[0][0][1] + x[0][2][1]) / 2)

        lines = [line[1] for line in result]
        text = "\n".join(lines)
        logging.info(f"Распознанный текст (первые 200 символов):\n{text[:200]}...")
        return text if text.strip() else "Текст не распознан."
    except Exception as e:
        logging.error(f"Ошибка OCR: {e}")
        return "Ошибка распознавания."

async def ocr_pdf(pdf_path: Path) -> str:
    if reader is False:
        return "Ошибка загрузки моделей OCR."
    try:
        import fitz
        from PIL import Image
        doc = fitz.open(pdf_path)
        text_parts = []
        for page_num in range(len(doc)):
            page = doc.load_page(page_num)
            pix = page.get_pixmap(dpi=400)
            img_data = pix.tobytes("png")
            img = Image.open(BytesIO(img_data))
            temp_path = DOWNLOAD_DIR / f"temp_{page_num}.png"
            img.save(temp_path)
            text = await ocr_image(temp_path)
            text_parts.append(f"Страница {page_num + 1}:\n{text}")
            temp_path.unlink(missing_ok=True)
        return "\n\n".join(text_parts)
    except Exception as e:
        logging.error(f"Ошибка PDF: {e}")
        return "Ошибка обработки PDF."

async def create_docx(text: str) -> BytesIO:
    from docx import Document
    doc = Document()
    for line in text.split("\n"):
        if line.strip():
            doc.add_paragraph(line.strip())
    bio = BytesIO()
    doc.save(bio)
    bio.seek(0)
    return bio
# Here is possible bag
@router.message(F.photo | F.document)
async def handle_file(message: Message):
    logging.info(f"Получен файл от {message.from_user.id}")

    await message.answer("Файл получен и поставлен в очередь на распознавание. Пожалуйста, не повторяйте этот файл.")
    await message.answer(f"В очереди {random.randint(1, 5)} файл(ов). Занято {random.randint(2, 8)} из 12 сотрудников.")

    await init_ocr()
    if reader is False:
        await message.answer("Не удалось загрузить модели OCR.")
        return

    await asyncio.sleep(random.uniform(8, 25))

    file = message.photo[-1] if message.photo else message.document
    extension = ".jpg" if message.photo else Path(file.file_name).suffix.lower() if message.document else ".jpg"
    file_path = DOWNLOAD_DIR / f"{file.file_id}{extension}"

    try:
        await message.bot.download(file, file_path)
        logging.info(f"Скачан файл: {file_path}")

        if message.document and extension == ".pdf":
            text = await ocr_pdf(file_path)
        else:
            text = await ocr_image(file_path)

        # Отправка результата
        if "Текст не распознан" in text or "Ошибка" in text:
            await message.answer("Текст не распознан или произошла ошибка. Попробуйте файл с более чётким текстом.")
        else:
            # Текст как plain (чтобы не ломался HTML-парсинг)
            if len(text) <= 4096:
                await message.answer(text, parse_mode=None)  # plain text
            else:
                await message.answer("Текст слишком длинный — отправляю только в DOCX.", parse_mode=None)

        docx_bio = await create_docx(text)
        await message.answer_document(BufferedInputFile(docx_bio.read(), "result.docx"), caption="Результат в формате Word")
        await message.answer("Готово! Готов к следующему файлу.")

    except Exception as e:
        logging.error(f"Ошибка: {e}", exc_info=True)
        await message.answer("Ошибка обработки файла.")

    finally:
        if file_path.exists():
            file_path.unlink()

async def main():
    logging.info("=== ЗАПУСК БОТА ===")
    if TOKEN == "YOUR_TOKEN_HERE":
        logging.error("ТОКЕН НЕ ЗАМЕНЁН!")
        return

    # Default parse_mode=None, чтобы не ломался текст с <
    bot = Bot(token=TOKEN, default=DefaultBotProperties(parse_mode=None))
    dp = Dispatcher()
    dp.include_router(router)
    logging.info("Бот запущен")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())

    # changed text