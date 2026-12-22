import logging
from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ParseMode
from config.settings import TELEGRAM_GROUP_ID, TELEGRAM_TOKEN

logger = logging.getLogger(__name__)

_bot_instance = None

def _get_bot(bot_or_app=None):
    global _bot_instance
    if bot_or_app:
        return bot_or_app.bot if hasattr(bot_or_app, 'bot') else bot_or_app
    if _bot_instance is None:
        _bot_instance = Bot(token=TELEGRAM_TOKEN)
    return _bot_instance

async def send_message(bot_or_app, text: str, reply_markup=None, chat_id: int = None):
    target = chat_id or TELEGRAM_GROUP_ID
    if not target:
        logger.warning("TELEGRAM_GROUP_ID not set")
        return
    try:
        bot = _get_bot(bot_or_app)
        await bot.send_message(chat_id=target, text=text, parse_mode=ParseMode.HTML, reply_markup=reply_markup)
    except Exception as e:
        logger.error(f"Error sending to {target}: {e}")

async def reply(update, text: str, reply_markup=None):
    try:
        await update.message.reply_text(text, parse_mode=ParseMode.HTML, reply_markup=reply_markup)
    except Exception as e:
        logger.error(f"Error replying: {e}")

async def send_alert(text: str, buttons: list = None, bot=None):
    reply_markup = None
    if buttons:
        keyboard = [[InlineKeyboardButton(b["text"], callback_data=b["callback_data"])] for b in buttons]
        reply_markup = InlineKeyboardMarkup(keyboard)
    await send_message(bot, f"⚠️ <b>Alerta</b>\n\n{text}", reply_markup=reply_markup)

def format_payment_row(p) -> str:
    return (
        f"• <b>{p.get('referenceCode', p.get('id', '?'))}</b>\n"
        f"  Usuario: {p.get('user_name', '?')} ({p.get('user_email', '?')})\n"
        f"  Monto: ${p['amount']:.2f} | Tipo: {p.get('productType', p.get('plan', 'N/A'))}\n"
        f"  Creado: {p['createdAt'].strftime('%Y-%m-%d %H:%M') if p.get('createdAt') else '?'}\n"
    )


# ── Fase 5: voz (edge-tts + ffmpeg), fail-silent ──────────────────

async def speak(bot_or_app=None, chat_id: int = None, text: str = "", voice: str = "es-ES-AlvaroNeural"):
    """Envía un mensaje de voz con edge-tts. NUNCA lanza excepciones:
    si falta una dependencia o falla la conversión, solo registra y retorna."""
    try:
        import edge_tts  # noqa: F401
    except ImportError as e:
        logger.info(f"speak omitido (edge-tts no instalado): {e}")
        return
    try:
        import asyncio
        import tempfile
        import os
        import subprocess
        import imageio_ffmpeg
        ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        import shutil
        ffmpeg_bin = shutil.which("ffmpeg")
        if not ffmpeg_bin:
            logger.info("speak omitido (ni imageio-ffmpeg ni ffmpeg del sistema)")
            return
    except Exception as e:
        logger.info(f"speak omitido ({e})")
        return
    mp3_path = ogg_path = None
    try:
        import edge_tts
        communicate = edge_tts.Communicate(text, voice)
        fd, mp3_path = tempfile.mkstemp(suffix=".mp3")
        os.close(fd)
        await communicate.save(mp3_path)
        ogg_path = mp3_path + ".ogg"
        proc = await asyncio.create_subprocess_exec(
            ffmpeg_bin, "-y", "-loglevel", "error", "-i", mp3_path,
            "-c:a", "libopus", "-b:a", "32k", ogg_path,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
        await asyncio.wait_for(proc.wait(), timeout=60)
        if proc.returncode != 0:
            logger.warning("speak: ffmpeg falló"); return
        bot = _get_bot(bot_or_app)
        target = chat_id or TELEGRAM_GROUP_ID
        if not target:
            logger.warning("speak: sin chat_id ni TELEGRAM_GROUP_ID"); return
        with open(ogg_path, "rb") as f:
            await bot.send_voice(chat_id=target, voice=f)
        logger.info(f"speak OK: {text[:40]!r}")
    except Exception as e:
        logger.warning(f"speak falló (silencioso): {e}")
    finally:
        for p in (mp3_path, ogg_path):
            if p:
                try: os.unlink(p)
                except Exception: pass
