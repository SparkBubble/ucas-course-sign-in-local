from __future__ import annotations

from qrcodegen import QrCode


def make_qr_svg(text: str, border: int = 2) -> bytes:
    if not text:
        raise ValueError("QR code content cannot be empty")
    if border < 0:
        raise ValueError("QR code border cannot be negative")

    qr = QrCode.encode_text(text, QrCode.Ecc.MEDIUM)
    size = qr.get_size()
    dimension = size + border * 2
    path = "".join(
        f"M{x + border},{y + border}h1v1h-1z"
        for y in range(size)
        for x in range(size)
        if qr.get_module(x, y)
    )
    svg = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {dimension} {dimension}" '
        'shape-rendering="crispEdges">'
        f'<rect width="{dimension}" height="{dimension}" fill="#fff"/>'
        f'<path d="{path}" fill="#111827"/>'
        "</svg>"
    )
    return svg.encode("utf-8")
