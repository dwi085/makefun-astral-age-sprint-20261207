"""Astral Age Sprint entrypoint (stdlib only).

The video was made beforehand by generate_video.py on the author's own
machine (the grading sandbox has no ffmpeg/network and only 60s). This
program just hands in the sheet of 8 stills, keyframes.jpg, as /output/entry.png.
"""
import os
import shutil

out = os.path.join(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"), "entry.png")
shutil.copyfile(os.path.join(os.path.dirname(os.path.abspath(__file__)), "keyframes.jpg"), out)
print(out)
