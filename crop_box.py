class CropBox:
    def __init__(self, canvas, start_x=0, start_y=0, box_height=450, on_change_callback=None, on_drag_start=None, on_drag_release=None, aspect_ratio=(9/16)):
        self.canvas = canvas
        self.on_change_callback = on_change_callback
        self.on_drag_start = on_drag_start
        self.on_drag_release = on_drag_release
        self.aspect_ratio = aspect_ratio 
        
        self.height = box_height
        self.width = int(self.height * self.aspect_ratio)
        
        self.hitbox_id = self.canvas.create_rectangle(
            start_x, start_y, 
            start_x + self.width, start_y + self.height,
            fill="", outline="", tags="crop_main"
        )

        self.rect_id = self.canvas.create_rectangle(
            start_x, start_y, 
            start_x + self.width, start_y + self.height,
            outline="#00FFCC", width=6, dash=(12, 6), tags="crop_main"
        )
        
        self.handle_tl = self.canvas.create_rectangle(0, 0, 0, 0, fill="#00FFCC", tags="crop_handle_tl")
        self.handle_tr = self.canvas.create_rectangle(0, 0, 0, 0, fill="#00FFCC", tags="crop_handle_tr")
        self.handle_bl = self.canvas.create_rectangle(0, 0, 0, 0, fill="#00FFCC", tags="crop_handle_bl")
        self.handle_br = self.canvas.create_rectangle(0, 0, 0, 0, fill="#00FFCC", tags="crop_handle_br")
        
        self._update_handles_coords()
        
        self.drag_data = {"x": 0, "y": 0, "action": None}
        
        self.canvas.tag_bind("crop_main", "<ButtonPress-1>", lambda e: self.on_press(e, "move"))
        self.canvas.tag_bind("crop_main", "<B1-Motion>", self.on_drag)
        self.canvas.tag_bind("crop_main", "<ButtonRelease-1>", self.on_release)

        for tag in ["crop_handle_tl", "crop_handle_tr", "crop_handle_bl", "crop_handle_br"]:
            self.canvas.tag_bind(tag, "<ButtonPress-1>", lambda e, t=tag: self.on_press(e, "resize"))
            self.canvas.tag_bind(tag, "<B1-Motion>", self.on_drag)
            self.canvas.tag_bind(tag, "<ButtonRelease-1>", self.on_release)

    def set_aspect_ratio(self, new_ratio):
        self.aspect_ratio = new_ratio
        video_border = self.canvas.find_withtag("video_tag")
        if video_border:
            vb_coords = self.canvas.coords(self.canvas.find_withtag("video_tag")[0])
            if len(vb_coords) == 4:
                vx1, vy1, vx2, vy2 = vb_coords
                v_w = vx2 - vx1
                v_h = vy2 - vy1
                
                if self.aspect_ratio > 1:
                    self.width = v_w
                    self.height = v_h
                    self.canvas.coords(self.rect_id, vx1, vy1, vx2, vy2)
                    self.canvas.coords(self.hitbox_id, vx1, vy1, vx2, vy2)
                else:
                    self.height = v_h
                    self.width = int(self.height * self.aspect_ratio)
                    start_x = vx1 + (v_w - self.width) // 2
                    self.canvas.coords(self.rect_id, start_x, vy1, start_x + self.width, vy1 + self.height)
                    self.canvas.coords(self.hitbox_id, start_x, vy1, start_x + self.width, vy1 + self.height)
                
                self._update_handles_coords()
                if self.on_change_callback:
                    self.on_change_callback()
                return

        coords = self.get_coordinates()
        if not coords: return
        x1, y1, _, _ = coords
        
        canvas_h = self.canvas.winfo_height()
        new_height = min(self.height, canvas_h - y1 if canvas_h > y1 else 450)
        new_width = int(new_height * self.aspect_ratio)
        
        self.height = new_height
        self.width = new_width
        self.canvas.coords(self.rect_id, x1, y1, x1 + self.width, y1 + self.height)
        self.canvas.coords(self.hitbox_id, x1, y1, x1 + self.width, y1 + self.height)
        self._update_handles_coords()
        if self.on_change_callback:
            self.on_change_callback()

    def _update_handles_coords(self):
        x1, y1, x2, y2 = self.canvas.coords(self.rect_id)
        sz = 12  
        self.canvas.coords(self.handle_tl, x1 - sz, y1 - sz, x1 + sz, y1 + sz)
        self.canvas.coords(self.handle_tr, x2 - sz, y1 - sz, x2 + sz, y1 + sz)
        self.canvas.coords(self.handle_bl, x1 - sz, y2 - sz, x1 + sz, y2 + sz)
        self.canvas.coords(self.handle_br, x2 - sz, y2 - sz, x2 + sz, y2 + sz)

    def on_press(self, event, action):
        self.drag_data["x"] = event.x
        self.drag_data["y"] = event.y
        self.drag_data["action"] = action

        self.canvas.itemconfig(self.rect_id, outline="#FF3333")
        self.canvas.itemconfig(self.handle_tl, fill="#FF3333")
        self.canvas.itemconfig(self.handle_tr, fill="#FF3333")
        self.canvas.itemconfig(self.handle_bl, fill="#FF3333")
        self.canvas.itemconfig(self.handle_br, fill="#FF3333")

        if self.on_drag_start:
            self.on_drag_start()

    def on_drag(self, event):
        if not self.drag_data["action"]: 
            return
        
        dx = event.x - self.drag_data["x"]
        dy = event.y - self.drag_data["y"]
        
        x1, y1, x2, y2 = self.get_coordinates()
        canvas_width = self.canvas.winfo_width()
        canvas_height = self.canvas.winfo_height()

        if self.drag_data["action"] == "move":
            new_x1 = x1 + dx
            new_y1 = y1 + dy
            new_x2 = x2 + dx
            new_y2 = y2 + dy

            if new_x1 < 0: dx = -x1
            elif new_x2 > canvas_width: dx = canvas_width - x2

            if new_y1 < 0: dy = -y1
            elif new_y2 > canvas_height: dy = canvas_height - y2

            self.canvas.move(self.rect_id, dx, dy)
            self.canvas.move(self.hitbox_id, dx, dy)
        
        elif self.drag_data["action"] == "resize":
            new_height = (y2 - y1) + dy
            if new_height < 50 or new_height > canvas_height:
                return
            new_width = new_height * self.aspect_ratio
            
            x2 = x1 + new_width
            y2 = y1 + new_height
            
            self.height = new_height
            self.width = new_width
            self.canvas.coords(self.rect_id, x1, y1, x2, y2)
            self.canvas.coords(self.hitbox_id, x1, y1, x2, y2)

        self._update_handles_coords()
        self.drag_data["x"] = event.x
        self.drag_data["y"] = event.y

        if self.on_change_callback:
            self.on_change_callback()

    def on_release(self, event):
        self.drag_data["action"] = None
        self.canvas.itemconfig(self.rect_id, outline="#00FFCC")
        self.canvas.itemconfig(self.handle_tl, fill="#00FFCC")
        self.canvas.itemconfig(self.handle_tr, fill="#00FFCC")
        self.canvas.itemconfig(self.handle_bl, fill="#00FFCC")
        self.canvas.itemconfig(self.handle_br, fill="#00FFCC")

        if self.on_drag_release:
            self.on_drag_release()

    def scale_box(self, factor):
        x1, y1, x2, y2 = self.get_coordinates()
        center_x = (x1 + x2) / 2
        center_y = (y1 + y2) / 2
        
        new_height = self.height * factor
        new_width = new_height * self.aspect_ratio
        
        canvas_height = self.canvas.winfo_height()
        if new_height > canvas_height or new_height < 50:
            return
            
        self.height = new_height
        self.width = new_width
        
        new_x1 = center_x - (self.width / 2)
        new_y1 = center_y - (self.height / 2)
        new_x2 = center_x + (self.width / 2)
        new_y2 = center_y + (self.height / 2)
            
        self.canvas.coords(self.rect_id, new_x1, new_y1, new_x2, new_y2)
        self.canvas.coords(self.hitbox_id, new_x1, new_y1, new_x2, new_y2)
        self._update_handles_coords()
        
        if self.on_change_callback:
            self.on_change_callback()

    def get_coordinates(self):
        return self.canvas.coords(self.rect_id)
        
    def update_size(self, new_height):
        coords = self.get_coordinates()
        if not coords: return
        x1, y1, _, _ = coords
        self.height = new_height
        self.width = int(self.height * self.aspect_ratio)
        self.canvas.coords(self.rect_id, x1, y1, x1 + self.width, y1 + self.height)
        self.canvas.coords(self.hitbox_id, x1, y1, x1 + self.width, y1 + self.height)
        self._update_handles_coords()
        
    def bring_to_front(self):
        self.canvas.tag_raise(self.hitbox_id)
        self.canvas.tag_raise(self.rect_id)
        self.canvas.tag_raise(self.handle_tl)
        self.canvas.tag_raise(self.handle_tr)
        self.canvas.tag_raise(self.handle_bl)
        self.canvas.tag_raise(self.handle_br)