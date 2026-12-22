import utils.db as db
from utils.telegram import send_alert
import logging

logger = logging.getLogger(__name__)


async def check_leads(bot=None):
    """Fase 4: alerta por ContactMessage sin leer (columna real: read Boolean)."""
    try:
        leads = await db.get_unread_leads()
        if leads:
            msg = f"📩 <b>Mensajes de contacto sin leer ({len(leads)})</b>\n\n"
            for l in leads[:5]:
                text = str(l["message"] or "").replace("\n", " ")[:80]
                msg += f"• <b>{l['subject']}</b> — {l['name']} ({l['email']})\n  {text}\n"
            if len(leads) > 5:
                msg += f"\n... y {len(leads) - 5} más"
            await send_alert(msg, bot=bot)
            # Fase 5: voz en alerta crítica (fail-silent, nunca rompe el monitor)
            from utils.telegram import speak
            await speak(bot=bot, text=f"Atención. Tienes {len(leads)} mensajes de contacto sin leer.")
            logger.warning(f"Leads: {len(leads)} sin leer")
        else:
            logger.info("Leads: OK")
    except Exception as e:
        logger.error(f"Leads monitor error: {e}")
