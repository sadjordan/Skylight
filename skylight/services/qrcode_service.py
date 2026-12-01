"""Terminal ASCII QR code rendering utility."""

from __future__ import annotations

import qrcode


def create_qr_code(content: str | None) -> None:
    """Render ``content`` as an ASCII QR code in the terminal."""
    if not content:
        return

    qr = qrcode.QRCode()
    qr.add_data(content)
    qr.make()
    qr.print_ascii()

