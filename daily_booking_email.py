#!/usr/bin/env python3
"""
Daily jet booking digest.

1. Connects to your email inbox via IMAP and fetches today's unread emails.
2. Uses Claude AI to extract booking details (name, contact, from, to, date, passengers).
3. Sends you a clean daily HTML digest with all parsed booking requests.

Schedule with cron:
    0 8 * * * /usr/bin/python3 /path/to/daily_booking_email.py
"""

import email
import imaplib
import os
import smtplib
from datetime import date, datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import anthropic
from dotenv import load_dotenv

load_dotenv()

IMAP_HOST = os.environ["IMAP_HOST"]
IMAP_PORT = int(os.environ.get("IMAP_PORT", 993))
SMTP_HOST = os.environ["SMTP_HOST"]
SMTP_PORT = int(os.environ.get("SMTP_PORT", 587))
EMAIL_ADDRESS = os.environ["EMAIL_ADDRESS"]
EMAIL_PASSWORD = os.environ["EMAIL_PASSWORD"]
RECIPIENT_EMAIL = os.environ.get("RECIPIENT_EMAIL", EMAIL_ADDRESS)
IMAP_FOLDER = os.environ.get("IMAP_FOLDER", "INBOX")

client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

SYSTEM_PROMPT = """You are a booking assistant for a private jet charter company called One Pound FishJets.
Your job is to read customer emails and extract jet booking request details.
Always respond with valid JSON only — no extra text, no markdown.
If a field is not mentioned in the email, use null for that field."""

EXTRACT_PROMPT = """Extract the booking details from this customer email and return JSON with these exact keys:
- customer_name: string or null
- customer_email: string or null (their reply-to/from address if not mentioned in body)
- from_location: string or null (departure city/airport)
- to_location: string or null (destination city/airport)
- travel_date: string or null (any date format they used)
- passengers: number or null
- notes: string or null (anything else relevant)
- is_booking_request: boolean (true if this is genuinely a jet booking inquiry, false otherwise)

Customer email:
From: {sender}
Subject: {subject}
Body:
{body}"""


def fetch_todays_emails():
    today = date.today().strftime("%d-%b-%Y")
    messages = []

    with imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT) as imap:
        imap.login(EMAIL_ADDRESS, EMAIL_PASSWORD)
        imap.select(IMAP_FOLDER)

        _, msg_ids = imap.search(None, f'(ON "{today}" UNSEEN)')
        for msg_id in msg_ids[0].split():
            _, msg_data = imap.fetch(msg_id, "(RFC822)")
            raw = msg_data[0][1]
            msg = email.message_from_bytes(raw)

            body = ""
            if msg.is_multipart():
                for part in msg.walk():
                    if part.get_content_type() == "text/plain":
                        body = part.get_payload(decode=True).decode(errors="replace")
                        break
            else:
                body = msg.get_payload(decode=True).decode(errors="replace")

            messages.append({
                "sender": msg.get("From", ""),
                "subject": msg.get("Subject", "(no subject)"),
                "body": body[:3000],
            })

    return messages


def parse_booking_with_ai(email_data: dict) -> dict:
    prompt = EXTRACT_PROMPT.format(
        sender=email_data["sender"],
        subject=email_data["subject"],
        body=email_data["body"],
    )

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=512,
        system=[
            {
                "type": "text",
                "text": SYSTEM_PROMPT,
                "cache_control": {"type": "ephemeral"},
            }
        ],
        messages=[{"role": "user", "content": prompt}],
    )

    import json
    try:
        return json.loads(response.content[0].text)
    except (json.JSONDecodeError, IndexError):
        return {"is_booking_request": False}


def build_html(bookings: list) -> str:
    today = date.today().strftime("%B %d, %Y")

    if not bookings:
        body = "<p style='color:#555;'>No jet booking requests received today.</p>"
    else:
        rows = ""
        for b in bookings:
            rows += (
                f"<tr>"
                f"<td>{b.get('customer_name') or '—'}</td>"
                f"<td>{b.get('customer_email') or '—'}</td>"
                f"<td>{b.get('from_location') or '—'}</td>"
                f"<td>{b.get('to_location') or '—'}</td>"
                f"<td>{b.get('travel_date') or '—'}</td>"
                f"<td>{b.get('passengers') or '—'}</td>"
                f"<td>{b.get('notes') or '—'}</td>"
                f"</tr>\n"
            )
        body = f"""
        <table border="1" cellpadding="8" cellspacing="0"
               style="border-collapse:collapse;font-family:Arial,sans-serif;font-size:14px;width:100%;">
          <thead style="background:#0d0d2b;color:#fff;">
            <tr>
              <th>Name</th><th>Email</th><th>From</th><th>To</th>
              <th>Date</th><th>Passengers</th><th>Notes</th>
            </tr>
          </thead>
          <tbody>{rows}</tbody>
        </table>
        <p style="color:#666;font-size:12px;margin-top:10px;">
          Total booking requests today: <strong>{len(bookings)}</strong>
        </p>"""

    return f"""
    <html>
    <body style="font-family:Arial,sans-serif;padding:20px;max-width:900px;">
      <h2 style="color:#0d0d2b;border-bottom:3px solid #0d0d2b;padding-bottom:8px;">
        ✈ One Pound FishJets — Daily Booking Digest
      </h2>
      <p style="color:#333;"><strong>Date:</strong> {today}</p>
      {body}
      <hr style="margin-top:30px;border:none;border-top:1px solid #ddd;">
      <p style="color:#aaa;font-size:11px;">Generated by your daily booking email script.</p>
    </body>
    </html>"""


def send_digest(html: str, count: int):
    today = date.today().strftime("%Y-%m-%d")
    subject = f"[FishJets] {count} Booking Request(s) Today — {today}"

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = EMAIL_ADDRESS
    msg["To"] = RECIPIENT_EMAIL
    msg.attach(MIMEText(html, "html"))

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
        server.ehlo()
        server.starttls()
        server.login(EMAIL_ADDRESS, EMAIL_PASSWORD)
        server.sendmail(EMAIL_ADDRESS, RECIPIENT_EMAIL, msg.as_string())

    print(f"Digest sent to {RECIPIENT_EMAIL} — {count} booking request(s).")


def main():
    print(f"Fetching today's emails from {IMAP_FOLDER}...")
    emails = fetch_todays_emails()
    print(f"Found {len(emails)} unread email(s). Parsing with AI...")

    bookings = []
    for e in emails:
        result = parse_booking_with_ai(e)
        if result.get("is_booking_request"):
            bookings.append(result)
            print(f"  Booking found: {result.get('from_location')} → {result.get('to_location')}")
        else:
            print(f"  Skipped (not a booking): {e['subject']}")

    html = build_html(bookings)
    send_digest(html, len(bookings))


if __name__ == "__main__":
    main()
