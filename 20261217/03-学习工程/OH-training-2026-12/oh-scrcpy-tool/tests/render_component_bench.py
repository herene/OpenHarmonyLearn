"""Compare the old and current Tk drawing paths on this host, not board FPS."""
import json
from pathlib import Path
import statistics
import sys
import time
import tkinter as tk
from types import SimpleNamespace
import zipfile

import av
from test_stream_lifecycle import ROOT
from gui.device_controller import DeviceController
from gui.video_display import VideoDisplay

old_package, report_path = map(Path, sys.argv[1:3])
with zipfile.ZipFile(old_package) as package:
    source = package.read('OpenHarmony_Scrcpy-robopi-trial/Client/gui/video_display.py')
old_namespace = {'__name__': 'snapshot_v3_display_baseline'}
exec(compile(source, 'snapshot-v3/video_display.py', 'exec'), old_namespace)
with av.open(str(ROOT / 'tests/fixtures/screen.hevc')) as clip:
    rgb = next(clip.decode(video=0)).to_ndarray(format='rgb24')

result = {'scope': 'Host Linux Tk 8.6 drawing components only; no Mac/board capture, network or decoder timing',
          'source': [720, 1280], 'runs': []}
for repeat in range(3):
    for name, display_type in [('snapshot-v3', old_namespace['VideoDisplay']), ('client-ui-v1', VideoDisplay)]:
        root = tk.Tk()
        root.geometry('881x745')
        canvas = tk.Canvas(root, highlightthickness=0)
        canvas.pack(fill='both', expand=True)
        label = tk.Label(root)
        label.pack()
        root.update()
        result['canvas'] = [canvas.winfo_width(), canvas.winfo_height()]
        controller = DeviceController(None)
        controller.bind_video_canvas(canvas)
        client = SimpleNamespace(last_data_time=time.time(), frame_count=0,
                                 frame_queue=SimpleNamespace(qsize=lambda: 0),
                                 get_current_frame=lambda **kw: rgb)
        manager = SimpleNamespace(is_connected=True, get_video_client=lambda: client)
        display = display_type(root, canvas, controller, label, manager)
        times = []
        for index in range(70):
            client.frame_count = index
            client.last_data_time = time.time()
            start = time.perf_counter()
            if name == 'snapshot-v3':
                root.after = lambda *args: None  # Manually drive each old render, not its timer chain.
                display.last_display_time = 0
                display._do_render()
            else:
                display._paint_frame(rgb)
                display.displayed_frames += 1
                display._update_stats(client)
            root.update_idletasks()
            if index >= 10:
                times.append((time.perf_counter() - start) * 1000)
        result['runs'].append({'path': name, 'repeat': repeat,
            'median_draw_ms': statistics.median(times),
            'p95_draw_ms': sorted(times)[int(len(times) * .95) - 1]})
        root.destroy()
for name in ['snapshot-v3', 'client-ui-v1']:
    values = [row['median_draw_ms'] for row in result['runs'] if row['path'] == name]
    result[name] = {'median_of_run_medians_ms': statistics.median(values)}
report_path.write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps(result, indent=2))
