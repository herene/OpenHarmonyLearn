"""CPU screenshot conversion -> local AVC/HEVC encode -> real client decode.

Run nv12_copy_test with output .nv12 and .rgba paths and an optional visible width.
Pass the same optional width here after the output directory (default: 720).
This does not execute the board's hardware encoder or its NativeWindow allocator.
"""
import json
from pathlib import Path
import sys

import av
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'Client'))
from video.config import VideoStreamConfig
from video.decoder import VideoDecoder

raw = Path(sys.argv[1]).read_bytes()
width = int(sys.argv[4]) if len(sys.argv) > 4 else 720
encoded_width = (width + 63) // 64 * 64
expected = np.frombuffer(Path(sys.argv[2]).read_bytes(), dtype=np.uint8).reshape(1280, width, 4)[:, :, :3]
out = Path(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
report = {}
for codec, encoder_name in [('h264', 'libx264'), ('h265', 'libx265')]:
    frame = av.VideoFrame.from_ndarray(np.frombuffer(raw, dtype=np.uint8).reshape(1920, encoded_width), format='nv12')
    encoder = av.CodecContext.create(encoder_name, 'w')
    encoder.width, encoder.height, encoder.pix_fmt = encoded_width, 1280, 'yuv420p'
    encoder.options = {'preset': 'ultrafast', 'tune': 'zerolatency'}
    if codec == 'h265':
        encoder.options['x265-params'] = 'log-level=error:pools=1:frame-threads=1'
    decoder = VideoDecoder(VideoStreamConfig(width=width, height=1280, codec=codec))
    assert decoder._init_codec()
    decoded = None
    for i in range(3):
        for packet in encoder.encode(frame):
            image = decoder.decode_frame(bytes(packet), packet.is_keyframe)
            if image is not None:
                decoded = image
    assert decoded is not None
    assert decoded.shape == (1280, width, 3), decoded.shape
    # Exclude color boundaries where 4:2:0 subsampling mixes adjacent bars.
    mask = np.ones((1280, width), dtype=bool)
    for boundary in range(7):
        x = (boundary * width + 5) // 6
        mask[:, max(0, x - 5):min(width, x + 5)] = False
    for y in range(0, 1281, 160):
        mask[max(0, y - 5):min(1280, y + 5), :] = False
    error = np.abs(decoded.astype(float) - expected.astype(float))[mask]
    assert error.mean() < 4, error.mean()
    assert np.percentile(error, 99) < 12, np.percentile(error, 99)
    Image.fromarray(decoded).save(out / f'nv12-{codec}-decoded.png')
    report[codec] = {'coded': [encoded_width, 1280], 'visible': list(decoded.shape),
                     'mean_abs_color_error': float(error.mean()),
                     'p99_abs_color_error': float(np.percentile(error, 99))}
    decoder.cleanup()
report['scope'] = 'Host NV12 conversion and AVC/HEVC roundtrip only; no board capture or hardware encode'
(out / 'nv12-roundtrip.json').write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps(report, indent=2))
