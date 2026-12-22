"""Create a synthetic demo clip: python scripts/make_demo_video.py out.mp4"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from music_streamer.demo import create_demo_video

if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "demo_clip.mp4"
    print(create_demo_video(target))
