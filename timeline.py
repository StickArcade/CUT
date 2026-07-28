import customtkinter as ctk
import tkinter as tk
from PIL import Image, ImageTk
import threading

class Timeline(ctk.CTkFrame):
    def __init__(self, master, on_scrub=None, get_frame_callback=None, get_multiple_frames_callback=None, **kwargs):
        super().__init__(master, **kwargs)
        self.on_scrub = on_scrub
        self.get_frame_callback = get_frame_callback
        self.get_multiple_frames_callback = get_multiple_frames_callback
        
        self.track_frame = ctk.CTkFrame(self, fg_color="#1a1a1a", height=60, corner_radius=6)
        self.track_frame.pack(fill="both", expand=True, padx=5, pady=5)
        self.track_frame.pack_propagate(False)

        self.canvas = tk.Canvas(self.track_frame, bg="#111111", highlightthickness=0, height=45)
        self.canvas.pack(fill="both", expand=True, padx=5, pady=(5, 0))

        self.playhead = self.canvas.create_line(0, 0, 0, 50, fill="#3b82f6", width=2)

        self.preview_label = None
        self._preview_timer = None
        self._scrub_timer = None
        
        self.canvas.bind("<Button-1>", self._on_click)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<Motion>", self._on_mouse_hover)
        self.canvas.bind("<Leave>", self._hide_preview)
        self.canvas.bind("<Configure>", self._on_canvas_resize)

        self.current_percentage = 0.0
        self.thumbnail_images = []
        self.cut_regions = []

    def set_cut_regions(self, regions):
        self.cut_regions = regions
        self.redraw_track()

    def _get_preview_label(self):
        if self.preview_label is None:
            root = self.winfo_toplevel()
            self.preview_label = tk.Label(root, bg="black", bd=2, relief="solid", highlightbackground="#00FFCC")
        return self.preview_label

    def _on_canvas_resize(self, event):
        self.redraw_track()

    def load_track_thumbnails(self):
        if not self.get_multiple_frames_callback:
            return
        
        canvas_w = self.canvas.winfo_width()
        if canvas_w <= 10:
            canvas_w = 800

        num_thumbs = max(5, canvas_w // 80)
        
        def fetch_thumbnails():
            frames = self.get_multiple_frames_callback(num_thumbs)
            self.after(0, lambda: self._render_thumbnails_on_canvas(frames, canvas_w))

        threading.Thread(target=fetch_thumbnails, daemon=True).start()

    def _render_thumbnails_on_canvas(self, frames, canvas_w):
        self.canvas.delete("thumb")
        self.thumbnail_images.clear()
        
        if not frames:
            return

        thumb_w = canvas_w // len(frames)
        thumb_h = 45

        for i, pil_img in enumerate(frames):
            if pil_img:
                pil_resized = pil_img.resize((thumb_w, thumb_h))
                img_tk = ImageTk.PhotoImage(pil_resized)
                self.thumbnail_images.append(img_tk)
                
                x_pos = i * thumb_w
                self.canvas.create_image(x_pos, 0, anchor="nw", image=img_tk, tags="thumb")

        self._draw_cut_dividers(canvas_w)
        self.canvas.tag_raise(self.playhead)
        self.set_progress(self.current_percentage)

    def _draw_cut_dividers(self, canvas_w):
        self.canvas.delete("cut_divider")
        for start_pct, end_pct in self.cut_regions:
            x1 = (start_pct / 100.0) * canvas_w
            x2 = (end_pct / 100.0) * canvas_w
            self.canvas.create_rectangle(x1, 0, x2, 45, outline="#10b981", width=2, tags="cut_divider")
            self.canvas.create_line(x1, 0, x1, 45, fill="#ef4444", width=2, tags="cut_divider")
            self.canvas.create_line(x2, 0, x2, 45, fill="#ef4444", width=2, tags="cut_divider")

    def _on_click(self, event):
        self._do_scrub(event.x)
        self._show_preview_at(event)

    def _on_drag(self, event):
        self._do_scrub(event.x)
        self._show_preview_at(event)

    def _on_mouse_hover(self, event):
        self._show_preview_at(event)

    def _do_scrub(self, mouse_x):
        canvas_w = self.canvas.winfo_width()
        if canvas_w <= 0: return
        
        bounded_x = max(0, min(mouse_x, canvas_w))
        percentage = (bounded_x / canvas_w) * 100
        self.set_progress(percentage)

        if self._scrub_timer:
            self.after_cancel(self._scrub_timer)
        self._scrub_timer = self.after(30, lambda: self._execute_scrub(percentage))

    def _execute_scrub(self, percentage):
        if self.on_scrub:
            self.on_scrub(percentage)

    def set_progress(self, percentage):
        self.current_percentage = percentage
        canvas_w = self.canvas.winfo_width()
        if canvas_w > 0:
            x = (percentage / 100.0) * canvas_w
            self.canvas.coords(self.playhead, x, 0, x, 50)

    def redraw_track(self):
        canvas_w = self.canvas.winfo_width()
        if canvas_w > 10:
            self._draw_cut_dividers(canvas_w)
        self.load_track_thumbnails()

    def _show_preview_at(self, event):
        if not self.get_frame_callback: return
            
        canvas_w = self.canvas.winfo_width()
        if canvas_w <= 1: return
            
        bounded_x = max(0, min(event.x, canvas_w))
        percentage = (bounded_x / canvas_w) * 100
        
        if self._preview_timer:
            self.after_cancel(self._preview_timer)
        self._preview_timer = self.after(15, lambda: self._render_preview(percentage, event.x_root))

    def _render_preview(self, percentage, mouse_x_root):
        img_tk = self.get_frame_callback(percentage)
        if not img_tk: return

        lbl = self._get_preview_label()
        lbl.configure(image=img_tk)
        lbl.image = img_tk  
        
        root = self.winfo_toplevel()
        rel_x = mouse_x_root - root.winfo_rootx() - 120
        rel_x = max(10, min(rel_x, root.winfo_width() - 250))
        
        timeline_y_root = self.winfo_rooty()
        rel_y = timeline_y_root - root.winfo_rooty() - 145  
        
        lbl.place(x=rel_x, y=rel_y)
        lbl.lift()

    def _hide_preview(self, event):
        if self._preview_timer:
            self.after_cancel(self._preview_timer)
            self._preview_timer = None
        if self.preview_label:
            self.preview_label.place_forget()