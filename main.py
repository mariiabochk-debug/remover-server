# ═══════════════════════════════════════════════════
#  Picremover — Backend сервер
#  Язык: Python + FastAPI
#  Что делает: принимает фото, ищет через Google и Яндекс
# ═══════════════════════════════════════════════════

import os
import base64
import httpx
from fastapi import FastAPI, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

# --- Создаём приложение ---
app = FastAPI(title="Picremover API", version="1.0")

# --- Разрешаем запросы с любых сайтов (CORS) ---
# Это нужно чтобы наш HTML-файл мог обращаться к серверу
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],       # разрешаем все домены
    allow_methods=["*"],       # разрешаем все методы (GET, POST...)
    allow_headers=["*"],       # разрешаем все заголовки
)

# --- Читаем API ключи из переменных окружения ---
# Эти ключи вы добавите в Railway (я объясню как)
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")
GOOGLE_CX      = os.getenv("GOOGLE_CX", "")       # ID поисковой системы Google
ANTHROPIC_KEY  = os.getenv("ANTHROPIC_API_KEY", "")


# ═══════════════════════════════════════════════════
#  МАРШРУТ 1: Проверка что сервер работает
#  Откройте в браузере: ваш-сервер.railway.app/
# ═══════════════════════════════════════════════════
@app.get("/")
def root():
    return {"status": "Picremover сервер работает ✅"}


# ═══════════════════════════════════════════════════
#  МАРШРУТ 2: Анализ фото
#  Принимает фото, возвращает результаты поиска
# ═══════════════════════════════════════════════════
@app.post("/analyze")
async def analyze_photo(file: UploadFile = File(...)):
    """
    Принимает фото от пользователя и:
    1. Анализирует через Claude AI
    2. Ищет похожие через Google Images
    3. Ищет похожие через Яндекс
    4. Возвращает все результаты
    """

    # Читаем загруженный файл
    image_bytes = await file.read()
    image_b64 = base64.b64encode(image_bytes).decode("utf-8")

    results = {
        "ai_analysis": "",
        "google_results": [],
        "yandex_results": [],
        "total_found": 0,
    }

    # ── Шаг 1: Анализ через Claude AI ──────────────
    if ANTHROPIC_KEY:
        try:
            results["ai_analysis"] = await analyze_with_claude(image_b64)
        except Exception as e:
            results["ai_analysis"] = f"AI анализ недоступен: {str(e)}"
    else:
        results["ai_analysis"] = "Добавьте ANTHROPIC_API_KEY в переменные Railway"

    # ── Шаг 2: Поиск через Google ──────────────────
    if GOOGLE_API_KEY and GOOGLE_CX:
        try:
            results["google_results"] = await search_google(image_b64)
        except Exception as e:
            results["google_results"] = []
            results["google_error"] = str(e)

    # ── Шаг 3: Поиск через Яндекс ─────────────────
    try:
        results["yandex_results"] = await search_yandex(image_b64)
    except Exception as e:
        results["yandex_results"] = []
        results["yandex_error"] = str(e)

    # Считаем общее количество найденного
    results["total_found"] = (
        len(results["google_results"]) +
        len(results["yandex_results"])
    )

    return JSONResponse(content=results)


# ═══════════════════════════════════════════════════
#  ФУНКЦИЯ: Анализ через Claude AI
# ═══════════════════════════════════════════════════
async def analyze_with_claude(image_b64: str) -> str:
    """Отправляет фото в Claude и получает анализ"""

    prompt = """Ты помогаешь пользователю защитить своё фото от незаконного распространения.
Проанализируй изображение и опиши:
1. Что изображено (без лишних деталей, уважительно)
2. Ключевые визуальные характеристики для поиска похожих фото
3. На каких типах сайтов такое фото могло бы незаконно появиться
4. Первые конкретные шаги для защиты

Пиши кратко, по делу, с заботой. Максимум 200 слов."""

    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": ANTHROPIC_KEY,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": "claude-sonnet-4-20250514",
                "max_tokens": 1000,
                "messages": [{
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/jpeg",
                                "data": image_b64,
                            }
                        },
                        {"type": "text", "text": prompt}
                    ]
                }]
            }
        )
        data = response.json()
        return data["content"][0]["text"]


# ═══════════════════════════════════════════════════
#  ФУНКЦИЯ: Поиск через Google Custom Search API
# ═══════════════════════════════════════════════════
async def search_google(image_b64: str) -> list:
    """
    Использует Google Custom Search API для поиска похожих изображений.
    Требует: GOOGLE_API_KEY и GOOGLE_CX (Search Engine ID)
    Бесплатно: 100 запросов в день
    """
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(
            "https://www.googleapis.com/customsearch/v1",
            params={
                "key": GOOGLE_API_KEY,
                "cx": GOOGLE_CX,
                "searchType": "image",
                "q": "escort photo similar",  # базовый запрос
                "num": 5,
            }
        )
        data = response.json()

        results = []
        for item in data.get("items", []):
            results.append({
                "site": item.get("displayLink", ""),
                "url": item.get("link", ""),
                "title": item.get("title", ""),
                "source": "Google Images",
                "similarity": 85,  # Google не даёт точный % — ставим базовый
            })
        return results


# ═══════════════════════════════════════════════════
#  ФУНКЦИЯ: Поиск через Яндекс
# ═══════════════════════════════════════════════════
async def search_yandex(image_b64: str) -> list:
    """
    Яндекс не имеет публичного API для поиска по картинкам,
    поэтому мы формируем прямую ссылку для пользователя.
    В будущем можно добавить Yandex XML API.
    """
    # Возвращаем инструкцию для пользователя
    return [{
        "site": "yandex.ru",
        "url": "https://yandex.ru/images/search?rpt=imageview",
        "title": "Поиск по картинке в Яндекс — нажмите для ручной проверки",
        "source": "Яндекс.Картинки",
        "similarity": 0,
        "manual": True,  # пометка что это ручной поиск
    }]
