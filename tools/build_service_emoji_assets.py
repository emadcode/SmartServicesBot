"""Build transparent 100x100 looped VP9 stickers from existing project marks.

Requires Pillow and ffmpeg when regenerating assets, not in production.
"""
import math
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from service_emoji_catalog import PACK_SPECS, ASSET_ZIP


def create_symbol(name):
    im = Image.new("RGBA", (240, 240), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if name == "@sim":
        d.polygon([(55, 15), (143, 15), (202, 74), (202, 219), (55, 219)], fill="#82B8F9", outline="#25476E", width=9)
        d.rounded_rectangle((78, 104, 180, 192), radius=14, fill="#FFE1A0", outline="#9B7835", width=6)
        d.line((129, 104, 129, 192), fill="#9B7835", width=6)
        d.line((78, 148, 180, 148), fill="#9B7835", width=6)
    elif name == "@camera":
        d.rounded_rectangle((24, 52, 156, 188), radius=25, fill="#86B6FD", outline="#285B93", width=8)
        d.polygon([(152, 96), (216, 67), (216, 173), (152, 144)], fill="#86B6FD", outline="#285B93", width=8)
        d.ellipse((49, 78, 132, 161), fill="#263B67")
        d.ellipse((65, 94, 116, 145), fill="#C7EDFF")
    elif name == "@palette":
        d.ellipse((19, 22, 221, 206), fill="#F4D6A8", outline="#8B5B31", width=8)
        d.ellipse((158, 138, 216, 194), fill=(0,0,0,0))
        for x,y,c in [(67,67,"#EA6459"),(135,59,"#5194E5"),(47,129,"#57BD8F"),(105,165,"#F0B72D")]:
            d.ellipse((x-19,y-19,x+19,y+19), fill=c)
    else:
        raise ValueError(name)
    return im


def source_image(filename):
    return create_symbol(filename) if filename.startswith("@") else Image.open(ROOT / "docs/logos" / filename).convert("RGBA")


def frames(logo):
    # Slight size pulse, no distortion or fake brand features.
    for idx in range(36):
        scale = 1 - 0.075 * (1 - math.cos(idx * 2 * math.pi / 36)) / 2
        work = logo.copy()
        work.thumbnail((round(82 * scale), round(82 * scale)), Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", (100,100), (0,0,0,0))
        # Neutral light badge keeps dark/colored logos visible in both themes.
        ImageDraw.Draw(canvas).rounded_rectangle((4,4,95,95), radius=20, fill=(240,244,250,255))
        canvas.alpha_composite(work, ((100-work.width)//2,(100-work.height)//2))
        yield canvas.tobytes()


def main():
    ASSET_ZIP.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(ASSET_ZIP, "w", zipfile.ZIP_STORED) as archive:
        for key, (filename, _, _) in PACK_SPECS.items():
            path = Path(tmp)/"sticker.webm"
            subprocess.run(["ffmpeg","-loglevel","error","-y","-f","rawvideo","-pix_fmt","rgba",
                "-s","100x100","-r","24","-i","-","-an","-c:v","libvpx-vp9","-pix_fmt","yuva420p",
                "-auto-alt-ref","0","-b:v","0","-crf","30","-threads","1",str(path)],
                input=b"".join(frames(source_image(filename))),check=True)
            raw = path.read_bytes()
            assert len(raw) <= 256*1024
            archive.writestr(key+".webm", raw)
    print(f"Built {len(PACK_SPECS)} stickers; archive {ASSET_ZIP.stat().st_size} bytes")

if __name__ == "__main__":
    main()
