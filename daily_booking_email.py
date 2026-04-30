#!/usr/bin/env python3
"""
Sends a daily digest email of pending jet booking requests.
Run once a day via cron:  0 8 * * * /usr/bin/python3 /path/to/daily_booking_email.py
"""

import csv
import os
import smtplib
from datetime import date
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from dotenv import load_dotenv

load_dotenv()

SMTP_HOST = os.environ["SMTP_HOST"]
SMTP_PORT = int(os.environ.get("SMTP_PORT", 587))
SMTP_USER = os.environ["SMTP_USER"]
SMTP_PASSWORD = os.environ["SMTP_PASSWORD"]
RECIPIENT_EMAIL = os.environ["RECIPIENT_EMAIL"]
BOOKINGS_FILE = os.environ.get("BOOKINGS_FILE", "bookings.csv")


def load_pending_bookings():
    bookings = []
    with open(BOOKINGS_FILE, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("status", "").strip().lower() == "pending":
                bookings.append(row)
    return bookings


def build_html(bookings):
    today = date.today().strftime("%B %d, %Y")
    rows = ""
    for b in bookings:
        rows += (
            f"<tr>"
            f"<td>{b['customer_name']}</td>"
            f"<td>{b['customer_email']}</td>"
            f"<td>{b['from_location']}</td>"
            f"<td>{b['to_location']}</td>"
            f"<td>{b['requested_date']}</td>"
            f"<td>{b.get('passengers', '1')}</td>"
            f"<td>{b.get('notes', '')}</td>"
            f"</tr>\n"
        )

    if not rows:
        body = "<p>No pending jet booking requests today.</p>"
    else:
        body = f"""
        <table border="1" cellpadding="6" cellspacing="0" style="border-collapse:collapse;font-family:Arial,sans-serif;font-size:14px;">
          <thead style="background:#1a1a2e;color:#fff;">
            <tr>
              <th>Customer</th><th>Email</th><th>From</th><th>To</th>
              <th>Date</th><th>Passengers</th><th>Notes</th>
            </tr>
          </thead>
          <tbody>{rows}</tbody>
        </table>
        <p style="color:#666;font-size:12px;">Total pending: {len(bookings)}</p>
        """

    return f"""
    <html><body style="font-family:Arial,sans-serif;">
      <h2 style="color:#1a1a2e;">One Pound FishJets — Daily Booking Digest</h2>
      <p><strong>Date:</strong> {today}</p>
      {body}
    </body></html>
    """


def send_email(html: str, booking_count: int):
    today = date.today().strftime("%Y-%m-%d")
    subject = f"[FishJets] {booking_count} Pending Booking(s) — {today}"

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = SMTP_USER
    msg["To"] = RECIPIENT_EMAIL
    msg.attach(MIMEText(html, "html"))

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
        server.ehlo()
        server.starttls()
        server.login(SMTP_USER, SMTP_PASSWORD)
        server.sendmail(SMTP_USER, RECIPIENT_EMAIL, msg.as_string())

    print(f"Email sent to {RECIPIENT_EMAIL} — {booking_count} pending booking(s).")


def main():
    bookings = load_pending_bookings()
    html = build_html(bookings)
    send_email(html, len(bookings))


if __name__ == "__main__":
    main()
