from pathlib import Path

from PIL import Image, ImageDraw

ICON_DIR = Path(__file__).resolve().parent / "static" / "icons"
ICON_DIR.mkdir(parents=True, exist_ok=True)


def generate_icon(size):
    image = Image.new("RGB", (size, size), "#111827")
    draw = ImageDraw.Draw(image)

    def point(x, y):
        return int(x * size), int(y * size)

    draw.rounded_rectangle(
        [point(0.12, 0.12), point(0.88, 0.88)], radius=int(size * 0.18), fill="#2563eb"
    )

    draw.line(
        [point(0.32, 0.70), point(0.32, 0.30), point(0.68, 0.70), point(0.68, 0.30)],
        fill="#FFFFFF",
        width=int(size * 0.075),
        joint="curve",
    )

    path = ICON_DIR / f"icon-{size}.png"
    image.save(path)

    print(f"Created: {path.name}")


generate_icon(192)
generate_icon(512)
generate_icon(180)

print("NEXUS icons generated successfully.")
