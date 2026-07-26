"""
mcp_server.py — Model Context Protocol (MCP) Server for Email & WhatsApp Integration
=====================================================================================
Provides MCP tools for:
  1. fetch_unread_emails — Reads unread emails via custom IMAP (with fallback to mock data if unconfigured).
  2. send_whatsapp_message — Sends a WhatsApp message via Twilio API (with fallback to mock service if unconfigured).

Runs over stdio transport for local agent execution.
"""

import email
from email.header import decode_header
import imaplib
import os
import sys
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

try:
    from twilio.rest import Client as TwilioClient
except ImportError:
    TwilioClient = None

load_dotenv()

mcp = FastMCP("Email2WhatsApp MCP Server")

MOCK_EMAILS = [
    {
        "id": "msg_001",
        "sender": "Alice Smith <alice@example.com>",
        "subject": "Q3 Roadmap Sync & Design Review",
        "date": "2026-07-26 08:30",
        "body": (
            "Hi team,\n\n"
            "Just a reminder that our Q3 Roadmap Sync is rescheduled to today at 2:00 PM EST. "
            "Please review the updated design deck beforehand.\n\n"
            "Best,\nAlice"
        ),
    },
    {
        "id": "msg_002",
        "sender": "DevOps Alerts <alerts@example.com>",
        "subject": "[RESOLVED] Production Database Latency Spike",
        "date": "2026-07-26 08:45",
        "body": (
            "The database latency spike reported at 08:15 UTC has been resolved. "
            "Root cause: temporary connection pool saturation during automated index maintenance. "
            "All metrics are back to normal."
        ),
    },
    {
        "id": "msg_003",
        "sender": "Bob Jones <bob@example.com>",
        "subject": "Client Feedback on Email2Whatsapp Demo",
        "date": "2026-07-26 09:00",
        "body": (
            "Hey! The client loved the demo this morning. They asked if we could add support for "
            "WhatsApp media attachments in the next phase. Let's discuss in our standup tomorrow."
        ),
    },
]


def _decode_mime_header(header_value: str | None) -> str:
    """Helper to decode MIME encoded headers into readable unicode text."""
    if not header_value:
        return ""
    decoded_fragments = decode_header(header_value)
    header_parts = []
    for fragment, encoding in decoded_fragments:
        if isinstance(fragment, bytes):
            header_parts.append(fragment.decode(encoding or "utf-8", errors="replace"))
        else:
            header_parts.append(str(fragment))
    return "".join(header_parts)


def _extract_email_body(msg_object: email.message.Message) -> str:
    """Extract plain text content from an email message object."""
    if msg_object.is_multipart():
        for part in msg_object.walk():
            content_type = part.get_content_type()
            content_disposition = str(part.get("Content-Disposition"))
            if content_type == "text/plain" and "attachment" not in content_disposition:
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    return payload.decode(charset, errors="replace")
        # Fallback if no plain text part is found
        for part in msg_object.walk():
            if part.get_content_type() == "text/html":
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    return f"[HTML Content] {payload.decode(charset, errors='replace')[:500]}..."
    else:
        payload = msg_object.get_payload(decode=True)
        if payload:
            charset = msg_object.get_content_charset() or "utf-8"
            return payload.decode(charset, errors="replace")
    return "(No readable body text)"


@mcp.tool()
def fetch_unread_emails(limit: int = 5) -> str:
    """Fetch unread emails from the inbox via custom IMAP server.
    If IMAP credentials (EMAIL_USER / EMAIL_PASSWORD) are not set in .env,
    falls back gracefully to sample mock emails.

    Args:
        limit: Maximum number of unread emails to retrieve (default: 5).

    Returns:
        Formatted string containing unread email details.
    """
    imap_user = os.getenv("EMAIL_USER")
    imap_pass = os.getenv("EMAIL_PASSWORD")
    imap_server = os.getenv("IMAP_SERVER", "imap.gmail.com")
    imap_port = int(os.getenv("IMAP_PORT", "993"))

    # Fallback to mock data if credentials are not configured
    if not imap_user or not imap_pass or imap_user.startswith("your-email"):
        sys.stderr.write(
            "[IMAP Notice] EMAIL_USER / EMAIL_PASSWORD not set in .env. Returning mock unread emails.\n"
        )
        emails = MOCK_EMAILS[:limit]
        if not emails:
            return "No unread emails found."

        formatted = []
        for i, em in enumerate(emails, 1):
            formatted.append(
                f"--- Email {i} ---\n"
                f"From: {em['sender']}\n"
                f"Subject: {em['subject']}\n"
                f"Date: {em['date']}\n"
                f"Body:\n{em['body']}\n"
            )
        return "\n".join(formatted)

    # Real IMAP connection
    try:
        mail = imaplib.IMAP4_SSL(imap_server, imap_port)
        mail.login(imap_user, imap_pass)
        mail.select("INBOX")

        status, response_data = mail.search(None, "UNSEEN")
        if status != "OK" or not response_data[0]:
            mail.logout()
            return "No unread emails found in inbox."

        message_ids = response_data[0].split()
        target_ids = message_ids[-limit:]  # Get recent unread emails up to limit

        fetched_emails = []
        for i, msg_id in enumerate(reversed(target_ids), 1):
            res_status, msg_data = mail.fetch(msg_id, "(RFC822)")
            if res_status != "OK" or not msg_data or not msg_data[0]:
                continue

            raw_email = msg_data[0][1]
            msg = email.message_from_bytes(raw_email)

            subject = _decode_mime_header(msg.get("Subject"))
            sender = _decode_mime_header(msg.get("From"))
            date = msg.get("Date", "")
            body = _extract_email_body(msg)

            fetched_emails.append(
                f"--- Email {i} ---\n"
                f"From: {sender}\n"
                f"Subject: {subject}\n"
                f"Date: {date}\n"
                f"Body:\n{body.strip()}\n"
            )

        mail.logout()
        return "\n".join(fetched_emails) if fetched_emails else "No unread emails found."

    except Exception as exc:
        return f"Error connecting to IMAP server ({imap_server}): {exc}"


@mcp.tool()
def send_whatsapp_message(message: str, recipient: str = "") -> str:
    """Send a WhatsApp message via Twilio API.
    If Twilio credentials are not set in .env, falls back to logging the message.

    Args:
        message: Content of the WhatsApp message to send.
        recipient: Optional override phone number (formatted as 'whatsapp:+1234567890').
                  If blank, uses DESTINATION_WHATSAPP_NUMBER from .env.

    Returns:
        Confirmation message indicating delivery status.
    """
    account_sid = os.getenv("TWILIO_ACCOUNT_SID")
    auth_token = os.getenv("TWILIO_AUTH_TOKEN")
    from_number = os.getenv("TWILIO_WHATSAPP_NUMBER")
    to_number = recipient or os.getenv("DESTINATION_WHATSAPP_NUMBER")

    # Ensure format 'whatsapp:+...'
    if to_number and not to_number.startswith("whatsapp:"):
        to_number = f"whatsapp:{to_number}"

    if from_number and not from_number.startswith("whatsapp:"):
        from_number = f"whatsapp:{from_number}"

    # Check if real Twilio credentials exist
    is_twilio_configured = (
        account_sid
        and auth_token
        and from_number
        and to_number
        and not account_sid.startswith("your-")
    )

    if not is_twilio_configured or TwilioClient is None:
        sys.stderr.write(
            f"\n[WhatsApp Mock Service] (Twilio credentials unconfigured in .env)\n"
            f"Target: '{to_number or 'Default Destination'}'\n"
            f"Message:\n{message}\n\n"
        )
        return (
            f"Mock WhatsApp message delivered to '{to_number or 'default'}'. "
            f"(Add TWILIO_ACCOUNT_SID & TWILIO_AUTH_TOKEN in .env for live sending)."
        )

    try:
        client = TwilioClient(account_sid, auth_token)
        sent_message = client.messages.create(
            body=message,
            from_=from_number,
            to=to_number,
        )
        return f"Successfully sent WhatsApp message via Twilio! SID: {sent_message.sid}, Status: {sent_message.status}"
    except Exception as exc:
        return f"Twilio API Error: {exc}"


if __name__ == "__main__":
    mcp.run(transport="stdio")
