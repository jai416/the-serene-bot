import utils.db as db
from utils.telegram import send_alert
from config.settings import QVAPAY_TIMEOUT_MINUTES
import logging

logger = logging.getLogger(__name__)

async def check_qvapay(bot=None):
    try:
        # Fase 3: timeout stale en vez de sondear todos los pending.
        payments = await db.get_stale_qvapay_payments(QVAPAY_TIMEOUT_MINUTES)
        if payments:
            msg = f"🟡 <b>QvaPay sin confirmar ({len(payments)})</b>\nLímite: {QVAPAY_TIMEOUT_MINUTES} min\n\n"
            for p in payments[:5]:
                msg += f"• {p.get('qvapayId','N/A')} | ${p['amount']:.2f} | {p.get('user_email','?')}\n"
            if len(payments) > 5: msg += f"\n... y {len(payments)-5} más"
            await send_alert(msg, bot=bot)
            logger.info(f"QvaPay: {len(payments)} pending")
        else:
            logger.info("QvaPay: OK")
    except Exception as e:
        logger.error(f"QvaPay error: {e}")
