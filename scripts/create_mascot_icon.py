from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "recipe_mascot.ico"


def draw(size):
    scale = size / 256
    im = Image.new("RGBA", (size, size), (18, 32, 43, 255))
    d = ImageDraw.Draw(im)
    def box(coords): return tuple(round(v * scale) for v in coords)
    def poly(points, fill): d.polygon([(round(x*scale), round(y*scale)) for x,y in points], fill=fill)
    def ellipse(coords, fill, outline=None, width=1):
        d.ellipse(box(coords), fill=fill, outline=outline, width=max(1, round(width*scale)) if outline else 1)
    # Original chibi survivor mascot: mint hair, warm scarf, and bright expression.
    ellipse((25, 18, 231, 226), (34, 76, 80, 255))
    poly([(45,105),(54,54),(91,29),(130,23),(175,40),(209,80),(216,117),(196,92),(180,66),(163,91),(139,70),(117,99),(91,73),(70,110)], (86, 201, 170, 255))
    ellipse((64, 57, 193, 190), (255, 224, 190, 255))
    poly([(62,92),(68,57),(104,32),(141,29),(171,45),(194,75),(198,103),(180,82),(161,62),(143,83),(119,61),(94,90),(78,77)], (86, 201, 170, 255))
    # hair tufts
    poly([(72,78),(47,62),(63,101)], (86,201,170,255))
    poly([(170,63),(207,58),(187,94)], (86,201,170,255))
    # face and eyes
    ellipse((91, 112, 103, 129), (42, 53, 61, 255))
    ellipse((153, 112, 165, 129), (42, 53, 61, 255))
    ellipse((94, 113, 98, 118), (255,255,255,255))
    ellipse((156, 113, 160, 118), (255,255,255,255))
    d.arc(box((116, 126, 143, 148)), 5, 165, fill=(191, 89, 93, 255), width=max(2,round(4*scale)))
    ellipse((75, 136, 92, 144), (244, 139, 135, 150))
    ellipse((164, 136, 181, 144), (244, 139, 135, 150))
    # small pink hair bow
    poly([(179,45),(195,26),(204,45),(223,39),(215,61),(197,58)], (255, 143, 173, 255))
    ellipse((193,42,202,52),(255,220,177,255))
    # teal jacket and collar
    poly([(60,217),(70,180),(96,163),(128,177),(160,163),(188,180),(201,217)], (74, 151, 166, 255))
    poly([(95,165),(128,193),(160,165),(149,216),(108,216)], (255, 143, 173, 255))
    ellipse((123,196,133,206),(255,226,188,255))
    # border
    d.rounded_rectangle(box((7,7,249,249)), radius=round(35*scale), outline=(226,244,220,255), width=max(2,round(5*scale)))
    return im

OUT.parent.mkdir(parents=True, exist_ok=True)
base = draw(256)
base.save(OUT, format="ICO", sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)], append_images=[draw(s) for s in (16,24,32,48,64,128)])
print(OUT)
