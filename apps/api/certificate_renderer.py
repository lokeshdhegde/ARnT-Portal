import io

import qrcode
from PIL import Image, ImageDraw


def render_certificate_png(title, student, degree, grade, date, cert_id, platform="NIT", is_tampered=False, verify_url=None) -> bytes:
    """
    Draws a certificate image (PNG bytes). Used by the demo seed script and by the
    certificate download endpoint, so issued certificates look and OCR like the samples.
    With verify_url, a QR code of the link is printed above the footer, with the link in small type under it.
    """
    width, height = 1200, 800
    background = (253, 252, 248) if platform == "NIT" else (255, 255, 255)
    img = Image.new("RGB", (width, height), color=background)
    draw = ImageDraw.Draw(img)

    # Outer double border
    border_color = (194, 65, 12) if is_tampered else ((30, 41, 59) if platform == "NIT" else (0, 86, 210))
    draw.rectangle([(20, 20), (width - 20, height - 20)], outline=border_color, width=4)
    draw.rectangle([(28, 28), (width - 28, height - 28)], outline=(180, 160, 120) if platform == "NIT" else (200, 215, 240), width=2)

    # Header Title
    draw.text((width // 2, 90), title, fill=border_color, anchor="mm", font_size=32)
    draw.text((width // 2, 130), "ACCREDITED CREDENTIAL & TRANSCRIPT RECORD", fill=(100, 116, 139), anchor="mm", font_size=14)

    # Separator line
    draw.line([(width // 2 - 250, 160), (width // 2 + 250, 160)], fill=(180, 160, 120), width=2)

    # Presentation Statement
    draw.text((width // 2, 220), "THIS IS TO CERTIFY THAT", fill=(100, 116, 139), anchor="mm", font_size=16)

    # Student Name
    name_color = (220, 38, 38) if is_tampered else (15, 23, 42)
    draw.text((width // 2, 280), student, fill=name_color, anchor="mm", font_size=40)

    # Course / Degree Statement
    draw.text((width // 2, 350), "has successfully fulfilled all academic criteria for the degree of", fill=(71, 85, 105), anchor="mm", font_size=16)
    draw.text((width // 2, 410), degree, fill=(30, 58, 138), anchor="mm", font_size=28)

    # Grade / Classification
    grade_text = f"Classification / Merit: {grade}"
    draw.text((width // 2, 470), grade_text, fill=(5, 150, 105) if not is_tampered else (220, 38, 38), anchor="mm", font_size=20)

    # Verification QR code with the link under it, centered just above the footer line;
    # the code's border is its 4-module quiet zone, in the background color
    if verify_url:
        qr = qrcode.QRCode(box_size=3, border=4)
        qr.add_data(verify_url)
        qr_img = qr.make_image(fill_color=(15, 23, 42), back_color=background).get_image()
        link_y = height - 174
        img.paste(qr_img, (width // 2 - qr_img.width // 2, link_y - 8 - qr_img.height))
        draw.text((width // 2, link_y), verify_url, fill=(100, 116, 139), anchor="mm", font_size=11)

    # Date & ID Footer
    draw.line([(60, height - 160), (width - 60, height - 160)], fill=(226, 232, 240), width=1)
    draw.text((100, height - 110), f"Date of Conferment: {date}", fill=(71, 85, 105), font_size=15)
    draw.text((100, height - 80), f"Certificate Digest ID: {cert_id}", fill=(100, 116, 139), font_size=13)

    # Decorative Seal circle
    seal_x, seal_y = width - 180, height - 110
    draw.ellipse([(seal_x - 50, seal_y - 50), (seal_x + 50, seal_y + 50)], outline=(194, 120, 30), width=3)
    draw.text((seal_x, seal_y - 8), "SEAL OF", fill=(194, 120, 30), anchor="mm", font_size=11)
    draw.text((seal_x, seal_y + 10), "VERIFICATION", fill=(194, 120, 30), anchor="mm", font_size=10)

    if is_tampered:
        draw.text((width // 2, height // 2), "FORGED SAMPLE - TAMPERED GRADE", fill=(239, 68, 68, 100), anchor="mm", font_size=36)

    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()
