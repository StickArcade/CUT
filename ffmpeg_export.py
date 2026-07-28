import os
import subprocess
import json
import time
import threading

def record_desktop_screen(output_path, fps=30):
    cmd = [
        "ffmpeg", "-y",
        "-f", "x11grab",
        "-video_size", "1920x1080",
        "-framerate", str(fps),
        "-i", ":0.0",
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-crf", "18",
        output_path
    ]
    return subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def record_segment(input_file, part_output_path, canvas_coords, video_box_coords, original_size, start_time, duration):
    x1, y1, x2, y2 = canvas_coords
    vx1, vy1, vx2, vy2 = video_box_coords
    orig_w, orig_h = original_size

    render_w = vx2 - vx1
    render_h = vy2 - vy1
    if render_w <= 0 or render_h <= 0:
        return

    scale_x = orig_w / render_w
    scale_y = orig_h / render_h

    rel_x = x1 - vx1
    rel_y = y1 - vy1
    rel_w = x2 - x1
    rel_h = y2 - y1

    real_x = int(rel_x * scale_x)
    real_y = int(rel_y * scale_y)
    real_w = int(rel_w * scale_x)
    real_h = int(rel_h * scale_y)

    real_x = max(0, min(real_x, orig_w - 2))
    real_y = max(0, min(real_y, orig_h - 2))
    
    if real_x + real_w > orig_w: real_w = orig_w - real_x
    if real_y + real_h > orig_h: real_h = orig_h - real_y

    real_w = real_w if real_w % 2 == 0 else real_w - 1
    real_h = real_h if real_h % 2 == 0 else real_h - 1
    
    if real_w < 10: real_w = 10
    if real_h < 10: real_h = 10

    cmd = [
        "ffmpeg", "-y",
        "-ss", str(start_time),
        "-i", input_file,
        "-t", str(duration),
        "-vf", f"crop={real_w}:{real_h}:{real_x}:{real_y}",
        "-c:v", "libx264", 
        "-preset", "fast",      
        "-crf", "18",          
        "-c:a", "aac", "-b:a", "192k", "-ac", "2",
        "-movflags", "+faststart", 
        part_output_path
    ]

    os.makedirs(os.path.dirname(os.path.abspath(part_output_path)), exist_ok=True)
    try:
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except subprocess.CalledProcessError as e:
        print(f"Erro ao gravar segmento: {e}")

def stop_segment(current_time=None):
    pass

def capture_image_crop(input_file, output_path, canvas_coords, video_box_coords, original_size, timestamp_sec=None):
    x1, y1, x2, y2 = canvas_coords
    vx1, vy1, vx2, vy2 = video_box_coords
    orig_w, orig_h = original_size

    render_w = vx2 - vx1
    render_h = vy2 - vy1
    if render_w <= 0 or render_h <= 0:
        return

    scale_x = orig_w / render_w
    scale_y = orig_h / render_h

    rel_x = x1 - vx1
    rel_y = y1 - vy1
    rel_w = x2 - x1
    rel_h = y2 - y1

    real_x = int(rel_x * scale_x)
    real_y = int(rel_y * scale_y)
    real_w = int(rel_w * scale_x)
    real_h = int(rel_h * scale_y)

    real_x = max(0, min(real_x, orig_w - 2))
    real_y = max(0, min(real_y, orig_h - 2))
    
    if real_x + real_w > orig_w: real_w = orig_w - real_x
    if real_y + real_h > orig_h: real_h = orig_h - real_y

    real_w = real_w if real_w % 2 == 0 else real_w - 1
    real_h = real_h if real_h % 2 == 0 else real_h - 1

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    cmd = ["ffmpeg", "-y"]
    if timestamp_sec is not None:
        cmd.extend(["-ss", str(timestamp_sec)])
    
    cmd.extend([
        "-i", input_file,
        "-vf", f"crop={real_w}:{real_h}:{real_x}:{real_y}",
        "-vframes", "1",
        output_path
    ])
    subprocess.run(cmd)

def save_final_shorts(output_file, list_of_segments, temp_folder, on_complete=None):
    def merge_videos():
        time.sleep(0.5)

        target_dir = os.path.dirname(os.path.abspath(output_file))
        os.makedirs(target_dir, exist_ok=True)

        final_video_name = os.path.splitext(os.path.basename(output_file))[0]
        base_dir = os.path.expanduser("~/.Cut")
        new_folder = os.path.join(base_dir, "cortes", final_video_name)

        target_folder = temp_folder
        if temp_folder != new_folder:
            try:
                os.makedirs(new_folder, exist_ok=True)
                if os.path.exists(temp_folder):
                    for f in os.listdir(temp_folder):
                        src_f = os.path.join(temp_folder, f)
                        dst_f = os.path.join(new_folder, f)
                        if os.path.exists(dst_f):
                            os.remove(dst_f)
                        os.rename(src_f, dst_f)
                    try:
                        os.rmdir(temp_folder)
                    except:
                        pass
                target_folder = new_folder
            except Exception as e:
                print(f"Aviso ao organizar pasta de cortes: {e}")

        updated_segments = []
        for seg in list_of_segments:
            base_name = os.path.basename(seg)
            updated_segments.append(os.path.join(target_folder, base_name))

        list_file = os.path.expanduser("~/.Cut/concat_list.txt")
        os.makedirs(os.path.dirname(list_file), exist_ok=True)
        
        valid_segments = []
        with open(list_file, "w") as f:
            for seg in updated_segments:
                if os.path.exists(seg) and os.path.getsize(seg) > 1024:
                    f.write(f"file '{os.path.abspath(seg)}'\n")
                    valid_segments.append(seg)

        if not valid_segments:
            print("Erro: Nenhum segmento válido encontrado para unir!")
            if on_complete:
                on_complete(output_file)
            return

        concat_cmd = [
            "ffmpeg", "-y", "-fflags", "+genpts", "-f", "concat", "-safe", "0",
            "-i", list_file, "-c:v", "libx264", "-preset", "fast", "-crf", "18",
            "-c:a", "aac", "-b:a", "192k", "-avoid_negative_ts", "make_zero", output_file
        ]
        print(f"Unindo partes em alta fidelidade em: {output_file}...")
        subprocess.run(concat_cmd)

        if os.path.exists(list_file):
            os.remove(list_file)

        print(f"Projeto salvo com sucesso em: {new_folder}")
        if on_complete:
            on_complete(output_file)

    threading.Thread(target=merge_videos, daemon=True).start()