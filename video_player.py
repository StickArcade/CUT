import customtkinter as ctk
import tkinter as tk
import os

# Força o FFmpeg a rodar em uma única thread para evitar conflitos de lock no C++
os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "threads;1"

import cv2
import threading
from PIL import Image, ImageTk
from crop_box import CropBox

class VideoPlayer(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, **kwargs)
        
        self.canvas = tk.Canvas(self, bg="black", highlightthickness=0)
        self.canvas.pack(expand=True, fill="both")
        self.canvas.bind("<Configure>", self._on_resize)
        
        self.photo_image = None
        self.bg_image_id = None
        self.video_border_id = None 
        
        self.v_handle_tl = self.canvas.create_rectangle(0, 0, 0, 0, fill="yellow", tags="v_handle_tl")
        self.v_handle_tr = self.canvas.create_rectangle(0, 0, 0, 0, fill="yellow", tags="v_handle_tr")
        self.v_handle_bl = self.canvas.create_rectangle(0, 0, 0, 0, fill="yellow", tags="v_handle_bl")
        self.v_handle_br = self.canvas.create_rectangle(0, 0, 0, 0, fill="yellow", tags="v_handle_br")

        self.cap = None
        self.cap_preview = None  
        self.is_image = False
        self.is_playing = False
        
        self.base_fps = 30.0  
        self.delay = 33 
        self.speed_level = 5  
        
        self.crop_box = None
        self.video_path = ""
        self.orig_width = 0
        self.orig_height = 0
        self.total_frames = 0
        self.progress_callback = None
        self.current_cv_frame = None
        self.on_crop_change_callback = None
        
        # Sensores de clique da CropBox
        self.on_crop_drag_start_cb = None
        self.on_crop_drag_release_cb = None
        
        self.preview_cache = {}
        self.current_canvas_w = 800
        self.current_canvas_h = 450

        self.preview_lock = threading.Lock()
        
        self.reset_transformations()
        self.after(50, self.inicializar_caixas_vazias)

    def reset_transformations(self):
        self.video_scale = 1.0
        self.video_pan_x = 0
        self.video_pan_y = 0

    def inicializar_caixas_vazias(self):
        self.current_canvas_w = self.canvas.winfo_width() if self.canvas.winfo_width() > 1 else 800
        self.current_canvas_h = self.canvas.winfo_height() if self.canvas.winfo_height() > 1 else 450
        
        final_h = self.current_canvas_h
        final_w = int(final_h * (16 / 9))
        if final_w > self.current_canvas_w:
            final_w = self.current_canvas_w
            final_h = int(final_w * (9 / 16))

        x_offset = (self.current_canvas_w - final_w) // 2
        y_offset = (self.current_canvas_h - final_h) // 2

        if self.video_border_id is None:
            self.video_border_id = self.canvas.create_rectangle(
                x_offset, y_offset, x_offset + final_w, y_offset + final_h,
                outline="yellow", width=3, dash=(10, 10), tags="video_tag"
            )
            self.canvas.tag_bind("video_tag", "<ButtonPress-1>", lambda e: self.on_v_press(e, "move"))
            self.canvas.tag_bind("video_tag", "<B1-Motion>", self.on_v_drag)
            self.canvas.tag_bind("video_tag", "<ButtonRelease-1>", self.on_v_release)

            for tag in ["v_handle_tl", "v_handle_tr", "v_handle_bl", "v_handle_br"]:
                self.canvas.tag_bind(tag, "<ButtonPress-1>", lambda e, t=tag: self.on_v_press(e, "resize"))
                self.canvas.tag_bind(tag, "<B1-Motion>", self.on_v_drag)
                self.canvas.tag_bind(tag, "<ButtonRelease-1>", self.on_v_release)
        else:
            self.canvas.coords(self.video_border_id, x_offset, y_offset, x_offset + final_w, y_offset + final_h)

        box_h = self.current_canvas_h
        start_x = (self.current_canvas_w - int(box_h * (9 / 16))) // 2
        
        if self.crop_box is None:
            self.crop_box = CropBox(
                self.canvas, 
                start_x=start_x, 
                start_y=0, 
                box_height=box_h, 
                on_change_callback=self._handle_crop_movement,
                on_drag_start=self.on_crop_drag_start_cb,
                on_drag_release=self.on_crop_drag_release_cb
            )
        else:
            self.crop_box.on_drag_start = self.on_crop_drag_start_cb
            self.crop_box.on_drag_release = self.on_crop_drag_release_cb
            self.crop_box.canvas.coords(
                self.crop_box.rect_id, 
                start_x, 0, 
                start_x + int(box_h * (9 / 16)), box_h
            )
            self.crop_box.height = box_h
            self.crop_box.width = int(box_h * (9 / 16))
            self.crop_box._update_handles_coords()

        self._update_v_handles(x_offset, y_offset, x_offset + final_w, y_offset + final_h)

    def _handle_crop_movement(self):
        if self.on_crop_change_callback:
            self.on_crop_change_callback()

    def _on_resize(self, event):
        if abs(self.current_canvas_w - event.width) > 10 or abs(self.current_canvas_h - event.height) > 10:
            self.current_canvas_w = event.width
            self.current_canvas_h = event.height
            if self.current_cv_frame is not None:
                self.redraw_current()
            else:
                self.inicializar_caixas_vazias()
            if self.crop_box:
                self.crop_box.update_size(self.current_canvas_h)

    def load_media(self, media_path):
        if not os.path.exists(media_path):
            return

        self.release_captures()

        self.reset_transformations()
        self.inicializar_caixas_vazias()
        self.preview_cache.clear()

        ext = os.path.splitext(media_path)[1].lower()
        if ext in ['.png', '.jpg', '.jpeg', '.bmp']:
            frame = cv2.imread(media_path)
            if frame is None: return
            self.is_image = True
            self.is_playing = False
            self.video_path = media_path
            self.orig_width = frame.shape[1]
            self.orig_height = frame.shape[0]
            self.total_frames = 1
            self.current_cv_frame = frame
            self._render_frame(frame)
        else:
            self.cap = cv2.VideoCapture(media_path)
            self.cap_preview = cv2.VideoCapture(media_path)
            
            if not self.cap.isOpened(): return
                
            self.is_image = False
            self.video_path = media_path
            self.orig_width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            self.orig_height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            self.total_frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
            
            fps_val = self.cap.get(cv2.CAP_PROP_FPS)
            if fps_val > 0: 
                self.base_fps = fps_val
                self.delay = int(1000 / self.base_fps)
                
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ret, frame = self.cap.read()
            if ret:
                self.current_cv_frame = frame
                self._render_frame(frame)

    def release_captures(self):
        """Libera de forma segura os objetos do OpenCV para evitar crash de pthread ao fechar."""
        if self.cap is not None:
            try:
                self.cap.release()
            except:
                pass
            self.cap = None

        if self.cap_preview is not None:
            try:
                self.cap_preview.release()
            except:
                pass
            self.cap_preview = None

    def load_video(self, video_path):
        self.load_media(video_path)

    def set_speed(self, delta):
        self.speed_level = max(0, min(10, self.speed_level + delta))
        if self.speed_level > 0:
            multiplier = self.speed_level / 5.0
            effective_fps = self.base_fps * multiplier
            self.delay = max(5, int(1000 / effective_fps))
        return self.speed_level

    def play(self):
        if not self.is_image and not self.is_playing and self.cap is not None:
            self.is_playing = True
            self.update_frame()

    def pause(self):
        self.is_playing = False

    def show_frame(self):
        if self.is_image or self.cap is None:
            return
            
        if self.speed_level == 0:
            return  

        ret, frame = self.cap.read()
        if ret:
            self.current_cv_frame = frame
            self._render_frame(frame)
            
            if self.progress_callback and self.total_frames > 0:
                current_frame = self.cap.get(cv2.CAP_PROP_POS_FRAMES)
                percentage = (current_frame / self.total_frames) * 100
                self.progress_callback(percentage)
        else:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            self.is_playing = False

    def update_frame(self):
        if self.is_playing:
            self.show_frame()
            if self.speed_level > 0:
                self.after(self.delay, self.update_frame)

    def seek(self, percentage):
        if not self.is_image and self.cap and self.total_frames > 0:
            target_frame = int((percentage / 100) * self.total_frames)
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, target_frame)
            self.show_frame()

    def get_frame_at_percentage(self, percentage):
        if self.is_image or not self.cap_preview or self.total_frames <= 0:
            return None
        
        bucket = int(percentage)
        if bucket in self.preview_cache:
            return self.preview_cache[bucket]
        
        with self.preview_lock:
            try:
                target_frame = int((percentage / 100) * self.total_frames)
                self.cap_preview.set(cv2.CAP_PROP_POS_FRAMES, target_frame)
                ret, frame = self.cap_preview.read()
            except:
                return None
        
        if ret and frame is not None and frame.size > 0:
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            pil_img = Image.fromarray(rgb_frame)
            pil_img = pil_img.resize((240, 135))
            img_tk = ImageTk.PhotoImage(pil_img)
            
            self.preview_cache[bucket] = img_tk
            if len(self.preview_cache) > 100:
                self.preview_cache.pop(next(iter(self.preview_cache)))
            return img_tk
            
        return None

    def get_multiple_frames_at_intervals(self, count=10):
        if self.is_image or not self.cap_preview or self.total_frames <= 0:
            return []
        
        frames = []
        step = max(1, self.total_frames // count)

        with self.preview_lock:
            try:
                current_pos = self.cap_preview.get(cv2.CAP_PROP_POS_FRAMES)

                for i in range(count):
                    frame_idx = i * step
                    if frame_idx >= total_frames if 'total_frames' in locals() else self.total_frames:
                        break

                    self.cap_preview.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
                    ret, frame = self.cap_preview.read()

                    if ret and frame is not None and frame.size > 0:
                        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                        pil_img = Image.fromarray(rgb_frame)
                        frames.append(pil_img)
                    else:
                        frames.append(None)

                self.cap_preview.set(cv2.CAP_PROP_POS_FRAMES, current_pos)
            except:
                pass

        return frames

    def redraw_current(self):
        if self.current_cv_frame is not None:
            self._render_frame(self.current_cv_frame)

    def _update_v_handles(self, x1, y1, x2, y2):
        sz = 12
        self.canvas.coords(self.v_handle_tl, x1 - sz, y1 - sz, x1 + sz, y1 + sz)
        self.canvas.coords(self.v_handle_tr, x2 - sz, y1 - sz, x2 + sz, y1 + sz)
        self.canvas.coords(self.v_handle_bl, x1 - sz, y2 - sz, x1 + sz, y2 + sz)
        self.canvas.coords(self.v_handle_br, x2 - sz, y2 - sz, x2 + sz, y2 + sz)

    def _render_frame(self, cv_frame):
        rgb_frame = cv2.cvtColor(cv_frame, cv2.COLOR_BGR2RGB)
        pil_image = Image.fromarray(rgb_frame)
        
        img_w, img_h = pil_image.size
        new_h = self.current_canvas_h
        new_w = int((img_w / img_h) * new_h)
        
        final_w = int(new_w * self.video_scale)
        final_h = int(new_h * self.video_scale)
        if final_w < 10 or final_h < 10: return
        
        pil_image = pil_image.resize((final_w, final_h)) 
        self.photo_image = ImageTk.PhotoImage(image=pil_image)
        
        x_offset = (self.current_canvas_w - final_w) // 2 + self.video_pan_x
        y_offset = (self.current_canvas_h - final_h) // 2 + self.video_pan_y
        
        if self.bg_image_id is None:
            self.bg_image_id = self.canvas.create_image(x_offset, y_offset, anchor="nw", image=self.photo_image, tags="video_tag")
            if self.video_border_id:
                self.canvas.coords(self.video_border_id, x_offset, y_offset, x_offset + final_w, y_offset + final_h)
        else:
            self.canvas.coords(self.bg_image_id, x_offset, y_offset)
            self.canvas.itemconfig(self.bg_image_id, image=self.photo_image)
            if self.video_border_id:
                self.canvas.coords(self.video_border_id, x_offset, y_offset, x_offset + final_w, y_offset + final_h)
            
        self._update_v_handles(x_offset, y_offset, x_offset + final_w, y_offset + final_h)
        if self.crop_box:
            self.crop_box.bring_to_front()

    def on_v_press(self, event, action):
        self.v_drag_data = {"x": event.x, "y": event.y, "action": action}

    def on_v_drag(self, event):
        if not hasattr(self, 'v_drag_data') or not self.v_drag_data.get("action"): return
        dx = event.x - self.v_drag_data["x"]
        dy = event.y - self.v_drag_data["y"]
        
        if self.v_drag_data["action"] == "move":
            self.video_pan_x += dx
            self.video_pan_y += dy
        elif self.v_drag_data["action"] == "resize":
            self.video_scale += (dy / 300.0)
            if self.video_scale < 0.1: self.video_scale = 0.1

        self.v_drag_data["x"], self.v_drag_data["y"] = event.x, event.y
        if not self.is_playing: self.redraw_current()

    def on_v_release(self, event):
        if hasattr(self, 'v_drag_data'):
            self.v_drag_data["action"] = None

    def zoom_video(self, factor):
        self.video_scale *= factor
        if not self.is_playing: self.redraw_current()