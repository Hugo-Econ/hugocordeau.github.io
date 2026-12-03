# %% Setup
"""Make the web images of the site from photo.jpeg.

Run the whole file. Outputs go to assets/img/ and the site root.
To reframe a picture, change its crop box below and run again.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

try:
    SITE_DIR = Path(__file__).resolve().parent.parent
except NameError:  # running a single cell in Spyder: start it from the site folder
    SITE_DIR = Path.cwd()

PHOTO_FILE = SITE_DIR / "photo.jpeg"
IMAGE_DIR = SITE_DIR / "assets" / "img"
IMAGE_DIR.mkdir(parents=True, exist_ok=True)

ACCENT_COLOR = "#1a5e4a"   # same green as --accent in assets/css/site.css
INITIALS = "HC"
INITIALS_FONT = r"C:\Windows\Fonts\georgiab.ttf"

photo = Image.open(PHOTO_FILE)
photo = ImageOps.exif_transpose(photo).convert("RGB")
print("original photo:", photo.size)


# %% Portrait shown in the sidebar (4:5, waist up)
# Crop box in pixels of the original photo: (left, top, right, bottom).
PORTRAIT_BOX = (1003, 310, 1427, 840)
PORTRAIT_SIZE = (480, 600)

portrait = photo.crop(PORTRAIT_BOX)
portrait = portrait.resize(PORTRAIT_SIZE, Image.LANCZOS)
portrait.save(IMAGE_DIR / "portrait.jpg", quality=88, optimize=True, progressive=True)
print("portrait:", portrait.size)


# %% Round head-and-shoulders picture shown on phones (square)
AVATAR_BOX = (1075, 340, 1335, 600)
AVATAR_SIZE = (240, 240)

avatar = photo.crop(AVATAR_BOX)
avatar = avatar.resize(AVATAR_SIZE, Image.LANCZOS)
avatar.save(IMAGE_DIR / "avatar.jpg", quality=88, optimize=True, progressive=True)
print("avatar:", avatar.size)


# %% Card shown when the site is shared (LinkedIn, Slack, X): 1200 x 630
CARD_BOX = (0, 250, 2048, 1325)
CARD_SIZE = (1200, 630)

card = photo.crop(CARD_BOX)
card = card.resize(CARD_SIZE, Image.LANCZOS)
card.save(IMAGE_DIR / "social-card.jpg", quality=84, optimize=True, progressive=True)
print("social card:", card.size)


# %% Browser-tab icons: initials on the accent colour
def draw_icon(size):
    icon = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(icon)
    corner_radius = round(size * 0.19)
    draw.rounded_rectangle((0, 0, size - 1, size - 1), radius=corner_radius, fill=ACCENT_COLOR)
    font = ImageFont.truetype(INITIALS_FONT, round(size * 0.50))
    center = (size / 2, size / 2)
    draw.text(center, INITIALS, font=font, fill="white", anchor="mm")
    return icon


large_icon = draw_icon(512)
large_icon.resize((180, 180), Image.LANCZOS).save(IMAGE_DIR / "apple-touch-icon.png", optimize=True)
large_icon.resize((192, 192), Image.LANCZOS).save(IMAGE_DIR / "icon-192.png", optimize=True)
large_icon.resize((32, 32), Image.LANCZOS).save(IMAGE_DIR / "favicon-32.png", optimize=True)

# favicon.ico at the site root is what browsers ask for by default.
large_icon.save(SITE_DIR / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
print("icons written")


# %% Sizes on disk
for image_file in sorted(IMAGE_DIR.iterdir()):
    size_kb = image_file.stat().st_size / 1024
    print(f"{image_file.name:24s} {size_kb:7.1f} KB")
