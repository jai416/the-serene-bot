#!/usr/bin/env python3
"""The Serene Lens — Telegram Bot de Operaciones"""

import asyncio
import logging
from telegram import Update
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes
from config.settings import TELEGRAM_TOKEN
from utils.logger import setup_logger
from utils.db import close_pool
from handlers.commands import cmd_start, cmd_help, cmd_grupo, cmd_status, cmd_pending, cmd_validated, cmd_cliente, cmd_activar, cmd_validar, cmd_cancelar, cmd_reporte
from handlers.callbacks import handle_callback
from monitors.paypal_monitor import check_paypal
from monitors.qvapay_monitor import check_qvapay
from monitors.transfer_monitor import check_transfers
from monitors.api_health import check_api_health
from monitors.lead_monitor import check_leads

logger = setup_logger("bot")


def _schedule_jobs(app: Application):
    """Fase 1: registra los monitores como jobs repetitivos del job_queue."""
    jq = app.job_queue
    if jq is None:
        logger.error(
            "job_queue es None — scheduler NO activo. "
            "Instalar python-telegram-bot[job-queue] (APScheduler)."
        )
        return
    specs = [
        ("paypal", check_paypal, 300, 60),
        ("qvapay", check_qvapay, 600, 90),
        ("transfers", check_transfers, 900, 120),
        ("health", check_api_health, 300, 150),
        ("leads", check_leads, 600, 180),
    ]
    for name, fn, interval, first in specs:
        try:
            async def _cb(context: ContextTypes.DEFAULT_TYPE, _fn=fn, _name=name):
                try:
                    await _fn(bot=context.bot)
                except Exception as e:
                    logger.error(f"Job {_name} error: {e}")
            jq.run_repeating(_cb, interval=interval, first=first, name=name)
            logger.info(f"Job '{name}' programado: cada {interval}s (first={first}s)")
        except Exception as e:
            logger.error(f"No se pudo programar el job '{name}': {e}")

async def post_init(app: Application):
    logger.info("Bot initialized")
    await app.bot.set_my_commands([
        ("grupo", "ID del grupo actual"),
        ("start", "Bienvenida y comandos"),
        ("estado", "Estado + alertas — solo admin"),
        ("pendientes", "Transfermóvil pendientes"),
        ("validados", "Transfermóvil validados"),
        ("cliente", "Buscar pedidos de un cliente"),
        ("activar", "Activar acceso — solo admin"),
        ("validar", "Validar pago — admin/validador"),
        ("cancelar", "Cancelar pedido — solo admin"),
        ("reporte", "Reporte completo — solo admin"),
    ])

async def post_shutdown(app: Application):
    await close_pool()

def main():
    if not TELEGRAM_TOKEN:
        logger.error("TELEGRAM_TOKEN no configurado"); return
    app = Application.builder().token(TELEGRAM_TOKEN).post_init(post_init).post_shutdown(post_shutdown).concurrent_updates(True).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("grupo", cmd_grupo))
    app.add_handler(CommandHandler(["ayuda","help"], cmd_help))
    app.add_handler(CommandHandler(["estado", "reporte"], cmd_status))  # Fase 2: unificados
    app.add_handler(CommandHandler("pendientes", cmd_pending))
    app.add_handler(CommandHandler("validados", cmd_validated))
    app.add_handler(CommandHandler("cliente", cmd_cliente))
    app.add_handler(CommandHandler("activar", cmd_activar))
    app.add_handler(CommandHandler("validar", cmd_validar))
    app.add_handler(CommandHandler("cancelar", cmd_cancelar))
    app.add_handler(CommandHandler("reporte", cmd_reporte))
    app.add_handler(CallbackQueryHandler(handle_callback))
    _schedule_jobs(app)  # Fase 1: tras registrar handlers, antes de run_polling
    logger.info("Starting polling...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
