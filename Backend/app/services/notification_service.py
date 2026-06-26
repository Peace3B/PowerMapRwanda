"""Push notifications with SMS fallback (FR-10, FR-11)."""

import logging
from datetime import datetime, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.entities import NotificationQueue, User
from app.services.sms_service import send_sms

logger = logging.getLogger("powermap.notifications")


async def _send_push(push_token: str, message: str) -> bool:
    if settings.fcm_server_key and push_token.startswith("fcm:"):
        token = push_token[4:]
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.post(
                    "https://fcm.googleapis.com/fcm/send",
                    headers={"Authorization": f"key={settings.fcm_server_key}"},
                    json={"to": token, "notification": {"title": "PowerMap Rwanda", "body": message}},
                )
                return resp.status_code == 200
        except Exception as exc:
            logger.error("FCM push failed: %s", exc)
            return False
    logger.info("PUSH (mock) token=%s: %s", push_token[:20], message)
    return True


async def queue_notification(
    db: AsyncSession,
    user_id,
    message: str,
    prefer_push: bool = True,
) -> None:
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        return

    channel = "push" if (prefer_push and user.push_token) else "sms"
    db.add(NotificationQueue(user_id=user_id, channel=channel, message=message, status="pending"))


async def send_inactive_reminders(db: AsyncSession, inactive_days: int = 7) -> int:
    from datetime import timedelta
    cutoff = datetime.now(timezone.utc) - timedelta(days=inactive_days)
    result = await db.execute(
        select(User).where(
            User.role == "citizen",
            (User.last_active_at < cutoff) | (User.last_active_at.is_(None)),
        )
    )
    users = result.scalars().all()
    for user in users:
        msg = (
            "PowerMap Rwanda: Raporo umuriro mu karere kawe!"
            if user.language == "rw"
            else "PowerMap Rwanda: Report outages in your area to help your community!"
        )
        await queue_notification(db, user.id, msg)
    return len(users)


async def process_pending_notifications(db: AsyncSession) -> dict:
    result = await db.execute(
        select(NotificationQueue).where(NotificationQueue.status == "pending").limit(100)
    )
    pending = result.scalars().all()
    sent_push, sent_sms, failed = 0, 0, 0

    for notif in pending:
        user_result = await db.execute(select(User).where(User.id == notif.user_id))
        user = user_result.scalar_one_or_none()
        if not user:
            notif.status = "failed"
            failed += 1
            continue

        delivered = False
        if notif.channel == "push" and user.push_token:
            delivered = await _send_push(user.push_token, notif.message)
            if not delivered:
                delivered = await send_sms(user.phone_encrypted, notif.message)
                if delivered:
                    notif.channel = "sms"

        if not delivered and notif.channel == "sms":
            delivered = await send_sms(user.phone_encrypted, notif.message)

        if delivered:
            notif.status = "sent"
            notif.sent_at = datetime.now(timezone.utc)
            if notif.channel == "push":
                sent_push += 1
            else:
                sent_sms += 1
        else:
            notif.status = "failed"
            failed += 1

    return {"sent_push": sent_push, "sent_sms": sent_sms, "failed": failed}
