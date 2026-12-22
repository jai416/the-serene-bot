from telegram import Update
from telegram.ext import ContextTypes
import utils.db as db
from utils.telegram import reply, format_payment_row
from config.settings import ADMIN_TELEGRAM_IDS
import logging

logger = logging.getLogger(__name__)

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    role = await db.get_user_role(user.id)
    if not role:
        await reply(update, "❌ No tienes acceso. Tu Telegram ID no está registrado.")
        return
    text = (
        f"👋 <b>Bienvenido, {user.first_name}!</b>\nRol: {role}\n\n"
        f"<b>Comandos:</b>\n"
        f"/grupo — ID de este chat\n"
        f"/estado — Resumen del día\n"
        f"/pendientes — Transfermóvil pendientes\n"
        f"/validados — Transfermóvil validados\n"
        f"/cliente [email] — Buscar pedidos\n"
    )
    if role == "ADMIN":
        text += f"/activar [ref] — Activar acceso\n/cancelar [ref] — Cancelar\n/reporte — Reporte completo\n"
    if role in ("ADMIN", "VALIDATOR"):
        text += f"/validar [ref] — Validar pago\n"
    await reply(update, text)

async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await cmd_start(update, context)

async def cmd_grupo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    await reply(update, f"📌 ID de este chat: <code>{chat.id}</code>\nTipo: {chat.type}\nTítulo: {chat.title or '—'}")

async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Fase 2: /estado + /reporte unificados. ADMIN-only (settings + rol en DB).
    uid = update.effective_user.id
    role = await db.get_user_role(uid)
    if not (uid in ADMIN_TELEGRAM_IDS or role == "ADMIN"):
        await reply(update, "❌ Solo admin."); return
    lines = ["📊 <b>Estado del negocio</b>\n"]
    # Pagos hoy
    try:
        s = await db.get_today_summary()
        if s:
            lines.append(
                f"<b>Hoy:</b>\n"
                f"💳 Pagos: {s['payments_today']} | 💰 ${float(s['revenue_today']):.2f}\n"
                f"👥 Usuarios nuevos: {s['new_users']}\n"
                f"🏦 Transfer: {s['transfer_today']} ({s['transfer_pending']} pend, {s['transfer_validated']} val)\n"
            )
    except Exception as e:
        logger.error(f"cmd_status today: {e}"); lines.append("⚠️ Error en resumen del día\n")
    # 7 días
    try:
        w = await db.get_period_summary("CURRENT_DATE - interval '7 days'")
        if w:
            lines.append(
                f"<b>Últimos 7 días:</b>\n"
                f"Pagos: {w['total_payments']} | ${float(w['total_revenue']):.2f}\n"
                f"Nuevos: {w['new_users']} | Pagaron: {w['paying_users']}\n"
                f"Transfer: {w['total_transfers']} | Activados: {w['transfers_activated']}\n"
            )
    except Exception as e:
        logger.error(f"cmd_status 7d: {e}"); lines.append("⚠️ Error en resumen 7 días\n")
    # Análisis 24h
    try:
        q = await db.get_queue_stats()
        if q:
            lines.append(
                f"<b>Análisis 24h:</b>\n"
                f"🧠 Jobs: {q['jobs_24h']} | Pend: {q['pending']} | Proc: {q['processing']} | Fallidos: {q['failed_24h']}\n"
            )
    except Exception as e:
        logger.error(f"cmd_status queue: {e}"); lines.append("⚠️ Error en estadísticas de análisis\n")
    # Alertas
    alertas = []
    try:
        from config.settings import PAYPAL_TIMEOUT_MINUTES, QVAPAY_TIMEOUT_MINUTES, TRANSFER_PENDING_TIMEOUT_HOURS
        pp = await db.get_stale_paypal_payments(PAYPAL_TIMEOUT_MINUTES)
        if pp: alertas.append(f"💳 PayPal stale (> {PAYPAL_TIMEOUT_MINUTES} min): {len(pp)}")
        qq = await db.get_stale_qvapay_payments(QVAPAY_TIMEOUT_MINUTES)
        if qq: alertas.append(f"🟡 QvaPay stale (> {QVAPAY_TIMEOUT_MINUTES} min): {len(qq)}")
        tt = await db.get_stale_transfer_payments(TRANSFER_PENDING_TIMEOUT_HOURS)
        if tt: alertas.append(f"🏦 Transfer pendientes (> {TRANSFER_PENDING_TIMEOUT_HOURS}h): {len(tt)}")
        va = await db.get_validated_transfers()
        if va: alertas.append(f"🔓 Transfer validados sin activar: {len(va)}")
        ld = await db.get_unread_leads()
        if ld: alertas.append(f"📩 ContactMessage sin leer: {len(ld)}")
        fj = await db.get_failed_analysis_24h()
        if len(fj) > 3: alertas.append(f"🧠 AnalysisJob fallidos 24h: {len(fj)}")
    except Exception as e:
        logger.error(f"cmd_status alertas: {e}"); alertas.append("⚠️ Error calculando alertas")
    lines.append("\n<b>🚨 Alertas:</b>\n" + ("\n".join(f"• {a}" for a in alertas) if alertas else "✅ Sin alertas"))
    await reply(update, "\n".join(lines))

async def cmd_reporte(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Fase 2: /reporte es alias de /estado unificado.
    await cmd_status(update, context)

async def cmd_pending(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await db.get_user_role(update.effective_user.id):
        await reply(update, "❌ No autorizado."); return
    t = await db.get_pending_transfers()
    p = await db.get_pending_paypal()
    q = await db.get_pending_qvapay()
    lines = [f"📋 <b>Pendientes</b>\n💳 PayPal: {len(p)} | QvaPay: {len(q)} | Transfer: {len(t)}\n"]
    if t:
        lines.append(f"\n🏦 <b>Transfermóvil ({len(t)})</b>")
        for r in t[:10]: lines.append(format_payment_row(r))
    if p:
        lines.append(f"\n💳 <b>PayPal ({len(p)})</b>")
        for r in p[:5]: lines.append(f"• {r.get('paypalOrderId','N/A')} | ${r['amount']:.2f} | {r.get('user_email','?')}")
    await reply(update, "\n".join(lines))

async def cmd_validated(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await db.get_user_role(update.effective_user.id):
        await reply(update, "❌ No autorizado."); return
    t = await db.get_validated_transfers()
    if not t:
        await reply(update, "✅ No hay Transfermóvil validados esperando activación."); return
    await reply(update, f"🔓 <b>Transfermóvil Validados ({len(t)})</b>\n" + "\n".join(format_payment_row(r) for r in t[:10]))

async def cmd_cliente(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await db.get_user_role(update.effective_user.id):
        await reply(update, "❌ No autorizado."); return
    if not context.args:
        await reply(update, "Uso: /cliente email@ejemplo.com"); return
    email = context.args[0]
    user = await db.get_user_by_email(email)
    if not user:
        await reply(update, f"❌ Usuario no encontrado: {email}"); return
    p, m = await db.get_payments_by_user(email)
    text = f"👤 <b>Cliente:</b> {user['name'] or '?'} ({email})\n📋 Plan: {user['plan']} | Rol: {user['role']}\n\n<b>Pagos ({len(p)}):</b>\n"
    for r in p[:10]: text += f"• {r['provider']} | {r['plan']} | ${r['amount']:.2f} | {r['status']}\n"
    text += f"\n<b>Transfer ({len(m)}):</b>\n"
    for r in m[:10]: text += f"• {r.get('referenceCode','N/A')} | ${r['amount']:.2f} | {r['status']}\n"
    await reply(update, text)

async def cmd_activar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await db.get_user_role(update.effective_user.id) != "ADMIN":
        await reply(update, "❌ Solo admin."); return
    if not context.args: await reply(update, "Uso: /activar TRF-..."); return
    ref = context.args[0]
    pay = await db.get_payment_by_ref(ref)
    if not pay: await reply(update, f"❌ No encontrado: {ref}"); return
    if pay["status"] != "validated": await reply(update, f"⚠️ Estado actual: {pay['status']}"); return
    u = await db.get_user_by_telegram(update.effective_user.id)
    await db.activate_transfer(ref, u["id"])
    await db.add_audit_log(u["id"], "activate", pay["id"])
    logger.info(f"Admin {u['id']} activated {ref}")
    await reply(update, f"✅ Acceso activado: {ref}")

async def cmd_validar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    role = await db.get_user_role(update.effective_user.id)
    if role not in ("ADMIN", "VALIDATOR"): await reply(update, "❌ No autorizado."); return
    if not context.args: await reply(update, "Uso: /validar TRF-..."); return
    ref = context.args[0]
    pay = await db.get_payment_by_ref(ref)
    if not pay: await reply(update, f"❌ No encontrado: {ref}"); return
    if pay["status"] != "pending": await reply(update, f"⚠️ Estado actual: {pay['status']}"); return
    u = await db.get_user_by_telegram(update.effective_user.id)
    await db.validate_transfer(ref, u["id"])
    await db.add_audit_log(u["id"], "validate", pay["id"])
    logger.info(f"User {u['id']} validated {ref}")
    await reply(update, f"✅ Pago validado: {ref}\nAdmin debe activar con /activar {ref}")

async def cmd_cancelar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await db.get_user_role(update.effective_user.id) != "ADMIN": await reply(update, "❌ Solo admin."); return
    if not context.args: await reply(update, "Uso: /cancelar TRF-..."); return
    ref = context.args[0]
    pay = await db.get_payment_by_ref(ref)
    if not pay: await reply(update, f"❌ No encontrado: {ref}"); return
    u = await db.get_user_by_telegram(update.effective_user.id)
    await db.cancel_transfer(ref, u["id"])
    await db.add_audit_log(u["id"], "cancel", pay["id"])
    logger.info(f"Admin {u['id']} cancelled {ref}")
    await reply(update, f"✅ Cancelado: {ref}")

async def cmd_reporte(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await db.get_user_role(update.effective_user.id) != "ADMIN": await reply(update, "❌ Solo admin."); return
    s = await db.get_today_summary()
    w = await db.get_period_summary("CURRENT_DATE - interval '7 days'")
    text = (
        f"📈 <b>Reporte del día</b>\n\n<b>Hoy:</b>\n"
        f"Pagos: {s['payments_today']} | ${float(s['revenue_today']):.2f}\n"
        f"Usuarios nuevos: {s['new_users']}\n"
        f"Transfer: {s['transfer_today']} ({s['transfer_pending']} pend, {s['transfer_validated']} val)\n\n"
    )
    if w:
        text += (
            f"<b>Últimos 7 días:</b>\n"
            f"Pagos: {w['total_payments']} | ${float(w['total_revenue']):.2f}\n"
            f"Nuevos: {w['new_users']} | Pagaron: {w['paying_users']}\n"
            f"Transfer: {w['total_transfers']} | Activados: {w['transfers_activated']}\n"
        )
    await reply(update, text)
