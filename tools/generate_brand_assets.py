from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
RESOURCES = ROOT / "resources"


def draw_logo(size: int) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = int(size * 0.07)
    radius = int(size * 0.18)
    d.rounded_rectangle((pad, pad, size - pad, size - pad), radius=radius, fill=(15, 118, 110, 255))
    d.rounded_rectangle((pad, pad, size - pad, size - pad), radius=radius, outline=(15, 23, 42, 255), width=max(2, size // 32))
    bolt = [
        (int(size * 0.57), int(size * 0.13)),
        (int(size * 0.28), int(size * 0.55)),
        (int(size * 0.48), int(size * 0.55)),
        (int(size * 0.41), int(size * 0.87)),
        (int(size * 0.73), int(size * 0.40)),
        (int(size * 0.53), int(size * 0.40)),
    ]
    d.polygon(bolt, fill=(250, 204, 21, 255))
    d.line(bolt + [bolt[0]], fill=(255, 247, 237, 255), width=max(2, size // 36), joint="curve")
    d.line((int(size * 0.28), int(size * 0.78), int(size * 0.72), int(size * 0.78)), fill=(94, 234, 212, 255), width=max(3, size // 18))
    return img


def main() -> int:
    RESOURCES.mkdir(parents=True, exist_ok=True)
    logo = draw_logo(1024)
    logo.save(RESOURCES / "logo.png")
    logo.save(RESOURCES / "installer-logo.png")
    logo.save(RESOURCES / "uninstaller-logo.png")
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    icon_images = [draw_logo(size[0]).resize(size, Image.Resampling.LANCZOS) for size in sizes]
    icon_images[-1].save(RESOURCES / "punjab-electric.ico", sizes=sizes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
